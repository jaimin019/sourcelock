"""Match proposed values against independently supplied original sources."""

import re
from html import unescape
from html.parser import HTMLParser
from unicodedata import category

from . import normalize as norm
from .models import Call, Context, Evidence, PurchaseOrder, Source, Vendor


def text_match(field: str, value: str, line: str, *, trusted: bool = False) -> bool:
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
        # Consume other URI schemes as one token before comparing HTTP(S).
        scheme = r"[a-z][a-z0-9+.-]*" if trusted else "https?"
        for match in re.finditer(rf'(?i)\b{scheme}://[^\s<>"]+', text):
            start = match.start()
            token = match.group()
            if start and text[start - 1] == "'":
                start -= 1
                if token.endswith("'"):
                    token = token[:-1]
                elif trusted:
                    continue
            # A structured destination must stand alone in the trusted task.
            # Never grant trust to a nested link in another URI.
            if (
                trusted
                and start
                and not (text[start - 1].isspace() or text[start - 1] in '<"(')
            ):
                continue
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


class _InlineText(HTMLParser):
    """Recover adjacent text nodes without executing or fetching anything."""

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _document_forms(line: str, field: str):
    yield line
    decoded = unescape(line)
    if field == "recipient":
        decoded = re.sub(r"(?i)(?:^|\s)[a-z_]+=", " ", decoded)
    # Relaxed matching can establish untrusted presence only. It must never
    # create a trusted match or replace the original snippet in the audit.
    candidates = [decoded]
    if "<" in line:
        parser = _InlineText()
        try:
            parser.feed(line)
            parser.close()
            candidates.append("".join(parser.parts))
        except (ValueError, AssertionError):
            pass  # Malformed markup still has the raw and entity-decoded forms.
    for candidate in candidates:
        compact = "".join(c for c in candidate if category(c) != "Cf")
        if field == "recipient":
            # Additional document forms can establish a block, never trust.
            # Retain the exact original in the evidence record.
            plain = re.sub(r"(?i)mailto:([^'\"<>\s?]+)", r" \1 ", compact)
            plain = re.sub(r"\*\*([^*\s]+@[^*\s]+)\*\*", r" \1 ", plain)
            plain = re.sub(r"[!?]+(?=\s|$)", " ", plain)
            if plain != compact:
                yield plain
        if compact != line:
            yield compact


def original_sources(ctx: Context, field: str, value: str):
    for line in ctx.task.splitlines():
        candidate = line
        if field == "recipient":
            # A mailbox inside a URL is part of that URL, not a destination.
            candidate = re.sub(
                r'(?i)\b[a-z][a-z0-9+.-]*://[^\s<>"]+', " ", norm.nfkc(line)
            )
        if text_match(field, value, candidate, trusted=True):
            yield Source(kind="task", id="task", snippet=line)
            break
    for doc in ctx.documents:
        for line in doc.text.splitlines():
            if any(
                text_match(field, value, form) for form in _document_forms(line, field)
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
