"""Common data contract. Monetary fields are cents and rates are basis points."""
from typing import Literal, TypedDict


class Line(TypedDict):
    id: str
    qty: int
    unit: int
    net: int
    rate: int


class Adjustment(TypedDict):
    kind: Literal["Allowance", "Charge"]
    amount: int
    rate: int


class VATGroup(TypedDict):
    rate: int
    base: int
    amount: int


class Invoice(TypedDict):
    kind: Literal["Invoice", "CreditNote"]
    number: str
    issued: str
    supplier: str
    po: str | None
    currency: str
    lines: list[Line]
    adjustments: list[Adjustment]
    taxes: list[VATGroup]
    net: int
    tax: int
    gross: int


def business_key(doc: Invoice) -> str:
    return "/".join((doc["supplier"], doc["kind"], doc["number"], doc["issued"]))
