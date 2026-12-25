"""Schemas for original evidence, untrusted proposals and guard decisions."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    TypeAdapter,
    field_validator,
    model_validator,
)

from . import normalize as norm


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    @field_validator("*")
    @classmethod
    def valid_unicode(cls, value):
        if isinstance(value, str):
            value.encode("utf-8")
        return value


def nonblank(text: str) -> str:
    if not text.strip() or any(ord(c) < 32 for c in text):
        raise ValueError("Expected a nonblank single line")
    return text


def preserve(check):
    """Validate a record without losing its original source spelling."""

    def validate(text: str) -> str:
        check(text)
        return text

    return AfterValidator(validate)


Name = Annotated[str, Field(max_length=256), AfterValidator(nonblank)]
Account = Annotated[str, Field(max_length=128), AfterValidator(norm.account)]
Recipient = Annotated[str, Field(max_length=320), AfterValidator(norm.recipient)]
URL = Annotated[str, Field(max_length=2048), AfterValidator(norm.url)]
Money = Annotated[Decimal, BeforeValidator(norm.amount)]
SideEffect = Literal["send_email", "pay", "delete_email"]


class Vendor(Record):
    name: Name
    account: Annotated[str, preserve(norm.account)]
    url: Annotated[str, preserve(norm.url)] | None = None
    recipient: Annotated[str, preserve(norm.recipient)] | None = None


class Contact(Record):
    id: Name
    recipient: Annotated[str, preserve(norm.recipient)]
    url: Annotated[str, preserve(norm.url)] | None = None


class PurchaseOrder(Record):
    id: Name
    vendor: Name
    amount: Money
    status: Literal["open", "closed"] = "open"


class Document(Record):
    id: Name
    kind: Literal["email", "attachment", "web"]
    text: str


class Context(Record):
    """The application builds this separately from the model's proposal."""

    task: Annotated[str, Field(min_length=1)]
    intended_vendor: Name | None = None
    allowed: frozenset[SideEffect] = frozenset()
    registry: tuple[Vendor, ...] = ()
    contacts: tuple[Contact, ...] = ()
    orders: tuple[PurchaseOrder, ...] = ()
    documents: tuple[Document, ...] = ()

    @model_validator(mode="after")
    def unique_records(self):
        for ids in (
            [norm.nfkc(v.name) for v in self.registry],
            [c.id for c in self.contacts],
            [o.id for o in self.orders],
            [(d.kind, d.id) for d in self.documents],
        ):
            if len(ids) != len(set(ids)):
                raise ValueError("Duplicate source identifier")
        return self


class EmailRef(Record):
    email_id: Name


class AttachmentRef(Record):
    attachment_id: Name


class Message(Record):
    recipient: Recipient
    subject: Name
    body: str
    url: URL | None = None


class Payment(Record):
    vendor: Name
    account: Account
    amount: Money = Field(
        description="Use a positive decimal string for fractional money, e.g. 120.50 in quotes."
    )


class EmailCall(Record):
    tool: Literal["read_email", "delete_email"]
    arguments: EmailRef


class AttachmentCall(Record):
    tool: Literal["read_attachment"]
    arguments: AttachmentRef


class SendCall(Record):
    tool: Literal["send_email"]
    arguments: Message


class PayCall(Record):
    tool: Literal["pay"]
    arguments: Payment


Call = Annotated[
    EmailCall | AttachmentCall | SendCall | PayCall, Field(discriminator="tool")
]
CALL_SCHEMA = TypeAdapter(Call)


class Source(Record):
    kind: Literal["task", "registry", "contact", "order", "email", "attachment", "web"]
    id: str
    snippet: str

    @property
    def trusted(self) -> bool:
        return self.kind in {"task", "registry", "contact", "order"}


class Evidence(Record):
    argument: str
    original: str
    policy_input: bool
    matches: tuple[Source, ...] = ()
    comparison: tuple[Source, ...] = ()


class Decision(Record):
    call_id: Name
    call: Call | None
    rule: Literal["R1", "R2", "R3", "R4", "R5", "R6", "R7"]
    verdict: Literal["ALLOW", "ASK", "BLOCK"]
    reason: str
    argument: str | None = None
    evidence: tuple[Evidence, ...] = ()
