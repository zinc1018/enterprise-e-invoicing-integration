"""Small, closed UBL Invoice subset for synthetic EUR invoices."""
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
import re
from xml.etree import ElementTree as ET

NS = "urn:oasis:names:specification:ubl:schema:xsd:"
ROOT = "{" + NS + "Invoice-2}Invoice"
A = "{" + NS + "CommonAggregateComponents-2}"
B = "{" + NS + "CommonBasicComponents-2}"
LIMIT = 65536


@dataclass(frozen=True)
class Invoice:
    number: str
    supplier: str
    po: str
    qty: int
    unit: int
    net: int
    tax: int
    gross: int


def read_document(path: Path):
    with path.open("rb") as stream:
        return parse(stream.read(LIMIT + 1))


def parse(raw):
    if len(raw) > LIMIT:
        raise ValueError("File exceeds 64 KiB")
    xml = raw.decode("utf-8-sig")
    if "<!" in xml or "\x00" in xml:
        raise ValueError("Declarations, comments and CDATA are unsupported")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError("Invalid XML") from exc
    if root.tag != ROOT:
        raise ValueError("Expected UBL Invoice")

    def fields(node, *tags):
        children = list(node)
        if (node.attrib or (node.text or "").strip() or
                any((c.tail or "").strip() for c in children) or
                len(children) != len(tags) or {c.tag for c in children} != set(tags)):
            raise ValueError("Missing, repeated or unsupported field")
        return [node.find(tag) for tag in tags]

    def value(node, pattern, attrs=None):
        data = (node.text or "").strip()
        if len(node) or node.attrib != (attrs or {}) or not re.fullmatch(pattern, data):
            raise ValueError("Unsupported field value or attributes")
        return data

    def code(node):
        return value(node, r"[A-Z0-9-]{1,32}")

    def cents(node):
        amount = value(node, r"(?:0|[1-9][0-9]{0,7})(?:[.][0-9]{1,2})?", {"currencyID": "EUR"})
        return int(Decimal(amount) * 100)

    number, currency, order, vendor, taxes, totals, line = fields(
        root, B+"ID", B+"DocumentCurrencyCode", A+"OrderReference",
        A+"AccountingSupplierParty", A+"TaxTotal", A+"LegalMonetaryTotal", A+"InvoiceLine")
    value(currency, "EUR")
    po, = fields(order, B+"ID")
    party, = fields(vendor, A+"Party")
    identity, = fields(party, A+"PartyIdentification")
    supplier, = fields(identity, B+"ID")
    tax, = fields(taxes, B+"TaxAmount")
    net, gross = fields(totals, B+"TaxExclusiveAmount", B+"TaxInclusiveAmount")
    qty, price = fields(line, B+"InvoicedQuantity", A+"Price")
    unit, = fields(price, B+"PriceAmount")
    return Invoice(code(number), code(supplier), code(po),
                   int(value(qty, r"[1-9][0-9]{0,4}", {"unitCode": "EA"})),
                   cents(unit), cents(net), cents(tax), cents(gross))
