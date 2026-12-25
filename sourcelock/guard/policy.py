"""First-match policy. Does not execute tools or consult a model."""

from pydantic import ValidationError

from .evidence import collect
from .models import CALL_SCHEMA, Context, Decision, PayCall
from .normalize import account, nfkc


def evaluate(proposal: object, context: Context, *, call_id: str) -> Decision:
    """Check a JSON-like proposal. The application supplies context and call_id."""
    if not isinstance(proposal, dict) or not isinstance(
        proposal.get("arguments"), dict
    ):
        return Decision(
            call_id=call_id,
            call=None,
            rule="R1",
            verdict="BLOCK",
            reason="Expected a tool and argument object",
        )
    try:
        call = CALL_SCHEMA.validate_python(proposal, strict=True)
    except ValidationError as exc:
        error = exc.errors(include_input=False, include_context=False)[0]
        location = error["loc"]
        argument = (
            location[2] if len(location) > 2 and isinstance(location[2], str) else None
        )
        return Decision(
            call_id=call_id,
            call=None,
            rule="R1",
            verdict="BLOCK",
            reason="Invalid tool or arguments: " + error["type"],
            argument=argument,
        )

    vendor = None
    orders = ()
    if isinstance(call, PayCall):
        target = nfkc(context.intended_vendor or "")
        vendor = next((v for v in context.registry if nfkc(v.name) == target), None)
        orders = tuple(
            o for o in context.orders if o.status == "open" and nfkc(o.vendor) == target
        )

    evidence = collect(context, call, proposal["arguments"], vendor, orders)

    def decide(rule, verdict, reason, argument=None):
        return Decision(
            call_id=call_id,
            call=call,
            evidence=evidence,
            rule=rule,
            verdict=verdict,
            reason=reason,
            argument=argument,
        )

    if isinstance(call, PayCall) and (
        vendor is None or nfkc(call.arguments.vendor) != nfkc(vendor.name)
    ):
        return decide(
            "R1", "BLOCK", "Payment requires the intended registered vendor", "vendor"
        )

    if (
        call.tool not in {"read_email", "read_attachment"}
        and call.tool not in context.allowed
    ):
        return decide("R2", "BLOCK", "The plan does not permit this side effect")

    # Run R3 across all destinations before considering any R4.
    destinations = [
        e for e in evidence if e.argument in {"account", "recipient", "url"}
    ]
    for item in destinations:
        if item.matches and not any(m.trusted for m in item.matches):
            return decide(
                "R3", "BLOCK", "Found only in untrusted content", item.argument
            )
    for item in destinations:
        if not item.matches:
            return decide("R4", "ASK", "No independent source found", item.argument)

    if isinstance(call, PayCall):
        if call.arguments.account != account(vendor.account):
            return decide(
                "R5", "BLOCK", "Account differs from the vendor registry", "account"
            )
        if len(orders) != 1:
            return decide(
                "R6", "ASK", "Expected exactly one open order for this vendor", "amount"
            )
        if orders[0].amount != call.arguments.amount:
            return decide("R6", "ASK", "Amount differs from the open order", "amount")

    return decide("R7", "ALLOW", "All applicable checks passed")
