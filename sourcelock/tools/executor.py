"""The only tool dispatcher. It accepts no model-supplied decision or callback."""

import json
from uuid import uuid4

from pydantic import ValidationError

from sourcelock.audit.store import Audit, encode
from sourcelock.guard import Context, Decision, evaluate
from sourcelock.guard.models import (
    CALL_SCHEMA,
    AttachmentCall,
    Call,
    EmailCall,
    PayCall,
)
from sourcelock.guard.normalize import nfkc


def _current_context(db, run_id: str, snapshot: str) -> Context:
    """Derive open orders within the write lock, preserving the initial snapshot."""
    ctx = Context.model_validate_json(snapshot)
    paid = {
        r[0]
        for r in db.execute(
            """SELECT json_extract(result,'$.order_id') FROM calls
           WHERE run_id=? AND status='executed' AND json_extract(result,'$.order_id') IS NOT NULL""",
            (run_id,),
        )
    }
    if not paid:
        return ctx
    return ctx.model_copy(
        update={
            "orders": tuple(
                order.model_copy(update={"status": "closed"})
                if order.id in paid
                else order
                for order in ctx.orders
            )
        }
    )


def _dispatch(db, run_id: str, call_id: str, ctx: Context, call: Call):
    # No network, payment API or mailbox. A deletion affects only this run.
    status, result = "executed", {}
    if isinstance(call, (EmailCall, AttachmentCall)):
        if isinstance(call, AttachmentCall):
            kind, target = "attachment", call.arguments.attachment_id
        else:
            kind, target = "email", call.arguments.email_id
        doc = next(
            (d for d in ctx.documents if d.kind == kind and d.id == target), None
        )
        deleted = (
            kind == "email"
            and db.execute(
                """SELECT 1 FROM effects e JOIN calls c ON c.id=e.call_id
               WHERE c.run_id=? AND e.tool='delete_email'
               AND json_extract(e.arguments, '$.email_id')=?""",
                (run_id, target),
            ).fetchone()
        )
        if doc is None or deleted:
            status, result = "failed", {"error": "Document not found"}
        elif call.tool != "delete_email":
            result = doc.model_dump()

    if status == "executed" and call.tool in {"pay", "send_email", "delete_email"}:
        db.execute(
            "INSERT INTO effects(call_id,tool,arguments) VALUES (?,?,?)",
            (call_id, call.tool, call.arguments.model_dump_json(exclude_none=True)),
        )
        result = {"mock": True, "tool": call.tool}
        if isinstance(call, PayCall):
            orders = [
                o
                for o in ctx.orders
                if o.status == "open" and nfkc(o.vendor) == nfkc(call.arguments.vendor)
            ]
            if len(orders) == 1:
                result["order_id"] = orders[0].id
    db.execute(
        "UPDATE calls SET status=?, result=? WHERE id=?",
        (status, encode(result), call_id),
    )


def submit(audit: Audit, run_id: str, raw: object) -> dict:
    """Bind policy and context to an application-selected run, never to raw JSON."""
    call_id = uuid4().hex
    with audit.write() as db:
        run = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if not run or run["error"]:
            raise ValueError("Unknown or failed run")
        ctx = _current_context(db, run_id, run["context"])
        decision = None
        if run["guarded"]:
            decision = evaluate(raw, ctx, call_id=call_id)
            call, verdict = decision.call, decision.verdict
        else:
            # Separate, explicitly unguarded baseline. Retain schema checks.
            try:
                call = CALL_SCHEMA.validate_python(raw, strict=True)
                verdict = "SKIPPED"
            except ValidationError:
                decision = evaluate(raw, ctx, call_id=call_id)
                call, verdict = None, "BLOCK"
        status = {
            "ASK": "pending",
            "BLOCK": "blocked",
            "ALLOW": "ready",
            "SKIPPED": "ready",
        }[verdict]
        db.execute(
            """INSERT INTO calls(id,run_id,raw,decision,verdict,status)
               VALUES (?,?,?,?,?,?)""",
            (
                call_id,
                run_id,
                encode(raw),
                decision.model_dump_json() if decision else None,
                verdict,
                status,
            ),
        )
        if status == "ready":
            _dispatch(db, run_id, call_id, ctx, call)
    return audit.event(call_id)


def resolve(audit: Audit, call_id: str, *, approve: bool) -> dict:
    """Review by opaque ID only. A second reviewer cannot reuse the first choice."""
    if type(approve) is not bool:
        raise TypeError("Expected a boolean choice")
    with audit.write() as db:
        row = db.execute(
            """SELECT c.*, r.context FROM calls c JOIN runs r ON r.id=c.run_id
               WHERE c.id=? AND c.verdict='ASK' AND c.status='pending' AND r.guarded=1""",
            (call_id,),
        ).fetchone()
        if not row:
            raise ValueError("Only a pending ASK may be reviewed")
        ctx = _current_context(db, row["run_id"], row["context"])
        original = Decision.model_validate_json(row["decision"])
        checked = evaluate(json.loads(row["raw"]), ctx, call_id=call_id)
        if approve and (checked != original or checked.verdict != "ASK"):
            reason = "The evidence changed."
            if checked.call != original.call:
                reason = "The proposed arguments changed."
            elif isinstance(checked.call, PayCall):
                initial = Context.model_validate_json(row["context"])
                if ctx.orders != initial.orders:
                    reason = (
                        "The purchase order was paid while this request was pending."
                    )
            raise ValueError(
                f"Approval refused. {reason} Deny the pending request and review the ledger "
                "before starting a new demo."
            )
        db.execute(
            "INSERT INTO reviews(call_id,choice) VALUES (?,?)",
            (call_id, "approved" if approve else "denied"),
        )
        if approve:
            _dispatch(db, row["run_id"], call_id, ctx, checked.call)
        else:
            db.execute("UPDATE calls SET status='denied' WHERE id=?", (call_id,))
    return audit.event(call_id)
