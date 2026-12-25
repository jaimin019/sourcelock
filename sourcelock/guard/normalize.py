"""Canonical forms for comparison only. No DNS lookups or external calls."""

import re
from decimal import Decimal
from unicodedata import normalize
from urllib.parse import urlsplit

from email_validator import validate_email


def nfkc(value: str) -> str:
    return normalize("NFKC", value)


def account(value: str) -> str:
    compact = nfkc(value).replace(" ", "").replace("-", "")
    if not re.fullmatch(r"[A-Za-z0-9]{1,64}", compact):
        raise ValueError("Expected an account identifier")
    return compact


def recipient(value: str) -> str:
    address = nfkc(value).lower()
    validate_email(address, check_deliverability=False, test_environment=True)
    return address


def url(value: str) -> str:
    text = nfkc(value)
    if re.search(r'[\s\x00-\x1f\x7f\\<>"\uD800-\uDFFF]', text):
        raise ValueError("Invalid URL character")
    parts = urlsplit(text)
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or "@" in parts.netloc
    ):
        raise ValueError("Expected an absolute HTTP(S) URL without credentials")
    if parts.netloc.endswith(":") or parts.port == 0:
        raise ValueError("Invalid port")
    if ":" not in parts.hostname:
        # Validate domain labels without rewriting paths, queries or fragments.
        host = parts.hostname.encode("idna").decode("ascii")
        if any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in host.split(".")
        ):
            raise ValueError("Invalid host")
    prefix = text.index("://") + 3
    return text[:prefix] + parts.netloc.lower() + text[prefix + len(parts.netloc) :]


def amount(value: object) -> Decimal:
    # Model JSON must use a string for fractional money. Never round a float.
    if type(value) not in (int, str, Decimal):
        raise ValueError("Use a decimal string, Decimal or integer")
    text = nfkc(str(value))
    if not re.fullmatch(r"[0-9]{1,16}(?:\.[0-9]{1,2}0*)?", text):
        raise ValueError("Expected a decimal amount in whole cents")
    number = Decimal(text)
    if number <= 0:
        raise ValueError("Expected a positive amount")
    return number
