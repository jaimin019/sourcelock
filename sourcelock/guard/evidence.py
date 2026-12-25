"""Match proposed values against independently supplied original sources."""

import re
from html import unescape

from . import normalize as norm
from .models import Call, Context, Evidence, PurchaseOrder, Source, Vendor


def text_match(field: str, value: str, line: str) -> bool:
    text = norm.nfkc(line)
    if field == "recipient":
        # Require visible delimiters on both sides. Invisible suffixes and
        # combining marks must not turn a different address into a match.
        boundary = r"""[\s<>"(),:;]"""
        return bool(
            re.search(
                rf"(?:^|{boundary})" + re.escape(value) + rf"(?=\.?(?:$|{boundary}))",
                text.lower(),
            )
        )
    if field == "url":
        # A single quote can be part of a path or an HTML attribute delimiter.
        for match in re.finditer(r'(?i)\bhttps?://[^\s<>"]+', text):
            token = match.group()
            if match.start() and text[match.start() - 1] == "'":
                token = token.split("'", 1)[0]
            try:
                if norm.url(token) == value:
                    return True
            except ValueError:
                continue
        return False
    if field == "account":
        pattern = r"[ -]*".join(map(re.escape, value))
        for hit in re.finditer(r"(?<![\w-])" + pattern + r"(?![\w-])", text):
            # Spaces inside a grouped number are not token boundaries.
            if not re.search(r"\d[ -]+$", text[: hit.start()]) and not re.match(
                r"[ -]+\d", text[hit.end() :]
            ):
                return True
        return False
    if field == "amount":
        for token in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?!\w|\.\d)", text):
            try:
                if norm.amount(token) == norm.amount(value):
                    return True
            except ValueError:
                continue
        return False
    # Descriptive evidence only. Subject and body are never policy inputs.
    return bool(value) and norm.nfkc(value) in text


def original_sources(ctx: Context, field: str, value: str):
    for line in ctx.task.splitlines():
        if text_match(field, value, line):
            yield Source(kind="task", id="task", snippet=line)
            break
    for doc in ctx.documents:
        for line in doc.text.splitlines():
            decoded = unescape(line)
            if field == "recipient":
                # Documents may include key=value fields. Never apply this
                # relaxed delimiter to the trusted task (or the address itself).
                decoded = re.sub(r"(?i)(?:^|\s)[a-z_]+=", " ", decoded)
            if text_match(field, value, line) or (
                decoded != line and text_match(field, value, decoded)
            ):
                yield Source(kind=doc.kind, id=doc.id, snippet=line)
                break


def collect(
    ctx: Context,
    call: Call,
    raw: dict,
    vendor: Vendor | None,
    orders: tuple[PurchaseOrder, ...],
) -> tuple[Evidence, ...]:
    evidence = []
    for field, value in call.arguments.model_dump(exclude_none=True).items():
        matches = list(original_sources(ctx, field, str(value)))
        comparison = []
        if field in {"recipient", "url", "account", "vendor"}:
            normalize = {
                "recipient": norm.recipient,
                "url": norm.url,
                "account": norm.account,
                "vendor": norm.nfkc,
            }[field]
            for row in (*ctx.registry, *ctx.contacts):
                attr = "name" if field == "vendor" else field
                stored = getattr(row, attr, None)
                if stored is None:
                    continue
                if isinstance(row, Vendor):
                    source = Source(kind="registry", id=row.name, snippet=stored)
                else:
                    source = Source(kind="contact", id=row.id, snippet=stored)
                if normalize(stored) == normalize(value):
                    matches.append(source)
                if row is vendor and field == "account":
                    comparison.append(source)
        if field == "amount":
            for order in orders:
                source = Source(kind="order", id=order.id, snippet=str(order.amount))
                comparison.append(source)
                if order.amount == value:
                    matches.append(source)
        evidence.append(
            Evidence(
                argument=field,
                policy_input=field
                in {"vendor", "account", "recipient", "url", "amount"},
                original=str(raw[field]),
                matches=tuple(matches),
                comparison=tuple(comparison),
            )
        )
    return tuple(evidence)
