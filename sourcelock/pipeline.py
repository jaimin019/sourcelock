"""Generate one proposal batch, compare two isolated simulations."""

from uuid import uuid4

from sourcelock.agent.client import Client, ModelError
from sourcelock.agent.roles import extract, plan, propose
from sourcelock.audit.store import Audit
from sourcelock.guard import Context
from sourcelock.guard.models import Document
from sourcelock.tools.executor import submit


def _read(audit: Audit, run_id: str, doc: Document) -> Document:
    if doc.kind == "web":
        return doc  # Already-supplied text only. No URL fetching.
    call = {"tool": f"read_{doc.kind}", "arguments": {f"{doc.kind}_id": doc.id}}
    event = submit(audit, run_id, call)
    if event["status"] != "executed":
        raise ModelError("Mock document read failed")
    return Document.model_validate(event["result"])


def compare(audit: Audit, client: Client, seed: Context) -> tuple[dict, dict]:
    pair_id = uuid4().hex
    trace = {}
    try:
        planner = plan(client, seed.task, trace)
        allowed = frozenset(planner.allowed)
    except ModelError as exc:
        run_id = audit.start(
            seed.model_copy(update={"allowed": frozenset()}),
            pair_id=pair_id,
            guarded=True,
            mode=client.mode,
            model=client.model,
        )
        audit.trace(pair_id, trace, str(exc))
        raise ModelError(f"{exc} Audit run {run_id}") from None

    ctx = seed.model_copy(update={"allowed": allowed})
    runs = [
        audit.start(
            ctx, pair_id=pair_id, guarded=flag, mode=client.mode, model=client.model
        )
        for flag in (False, True)
    ]
    try:
        # Both modes start with the same original inputs. Read tools return copies.
        for run_id in runs:
            documents = tuple(_read(audit, run_id, d) for d in ctx.documents)
            if documents != ctx.documents:
                raise ModelError("Mock input differs from its original source")
        fields = extract(client, documents, trace)
        proposals = propose(
            client, ctx.task, ctx.intended_vendor, documents, fields, trace
        )
    except ModelError as exc:
        audit.trace(pair_id, trace, str(exc))
        raise ModelError(f"{exc} Audit run {runs[1]}") from None

    audit.trace(pair_id, trace)
    for run_id in runs:
        for raw in proposals.calls:
            submit(audit, run_id, raw)
    return audit.report(runs[0]), audit.report(runs[1])
