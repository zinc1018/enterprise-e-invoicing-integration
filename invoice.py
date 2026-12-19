"""Constrained XML adapter and independent accounting controls."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re
from xml.etree import ElementTree as ET

BASE = "urn:oasis:names:specification:ubl:schema:xsd:"
A = "{" + BASE + "CommonAggregateComponents-2}"
B = "{" + BASE + "CommonBasicComponents-2}"
LIMIT = 65536


def one(node, path):
    found = node.findall(path)
    if len(found) != 1:
        raise ValueError("Missing or repeated field")
    return found[0]


def value(node, path, pattern=r"[A-Z0-9-]{1,32}"):
    field = one(node, path)
    result = (field.text or "").strip()
    if len(field) or not re.fullmatch(pattern, result):
        raise ValueError("Unsupported value")
    return result


def only(node, *tags):
    if any(c.tag not in tags for c in node):
        raise ValueError("Unsupported element")


def parse(raw):
    if len(raw) > LIMIT:
        raise ValueError("Oversize")
    xml = raw.decode("utf-8-sig")
    if "<!" in xml or "\x00" in xml:
        raise ValueError("Unsupported XML")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError("Malformed XML") from exc
    kind = next((k for k in ("Invoice", "CreditNote")
                 if root.tag == f"{{{BASE}{k}-2}}{k}"), None)
    if not kind:
        raise ValueError("Unsupported root")
    credit = kind == "CreditNote"
    line_tag = A + kind + "Line"
    only(root, B+"ID", B+"IssueDate", B+"DocumentCurrencyCode", A+"OrderReference",
         A+"AccountingSupplierParty", A+"AllowanceCharge", A+"TaxTotal",
         A+"LegalMonetaryTotal", line_tag)
    currency = value(root, B+"DocumentCurrencyCode", "EUR|CAD|USD")
    issued = value(root, B+"IssueDate", r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    date.fromisoformat(issued)
    identity = one(one(one(root, A+"AccountingSupplierParty"), A+"Party"),
                   A+"PartyIdentification")
    supplier = value(identity, B+"ID")
    if one(identity, B+"ID").get("schemeID") != "DEMO":
        raise ValueError("Synthetic suppliers only")

    def cents(node, name):
        if one(node, B+name).attrib != {"currencyID": currency}:
            raise ValueError("Mixed or missing currency")
        return int(100 * Decimal(value(node, B+name, r"[0-9]{1,9}(?:[.][0-9]{1,2})?")))

    def rate(node):
        return int(100 * Decimal(value(node, A+"TaxCategory/"+B+"Percent",
                                       r"[0-9]{1,2}(?:[.][0-9]{1,2})?")))

    lines, adjustments, taxes = [], [], []
    quantity = B+("CreditedQuantity" if credit else "InvoicedQuantity")
    for line in root.findall(line_tag):
        only(line, B+"ID", quantity, B+"LineExtensionAmount", A+"Price", A+"TaxCategory")
        if one(line, quantity).attrib != {"unitCode": "EA"}:
            raise ValueError("Unit must be EA")
        price = one(line, A+"Price")
        only(price, B+"PriceAmount")
        lines.append(dict(id=value(line, B+"ID"), qty=int(value(line, quantity, "[1-9][0-9]{0,4}")),
                          unit=cents(price, "PriceAmount"), net=cents(line, "LineExtensionAmount"),
                          rate=rate(line)))
    if len({line["id"] for line in lines}) != len(lines):
        raise ValueError("Duplicate line")
    for adj in root.findall(A+"AllowanceCharge"):
        only(adj, B+"ChargeIndicator", B+"Amount", A+"TaxCategory")
        charge = value(adj, B+"ChargeIndicator", "true|false") == "true"
        adjustments.append(dict(kind="Charge" if charge else "Allowance",
                                amount=cents(adj, "Amount"), rate=rate(adj)))
    tax = one(root, A+"TaxTotal")
    only(tax, B+"TaxAmount", A+"TaxSubtotal")
    for group in tax.findall(A+"TaxSubtotal"):
        only(group, B+"TaxableAmount", B+"TaxAmount", A+"TaxCategory")
        taxes.append(dict(rate=rate(group), base=cents(group, "TaxableAmount"),
                          amount=cents(group, "TaxAmount")))
    total = one(root, A+"LegalMonetaryTotal")
    only(total, B+"TaxExclusiveAmount", B+"TaxInclusiveAmount")
    order = value(root, A+"OrderReference/"+B+"ID") if root.findall(A+"OrderReference") else None
    return dict(kind=kind, number=value(root, B+"ID"), issued=issued, supplier=supplier,
                po=order, currency=currency, lines=lines, adjustments=adjustments, taxes=taxes,
                net=cents(total, "TaxExclusiveAmount"), tax=cents(tax, "TaxAmount"),
                gross=cents(total, "TaxInclusiveAmount"))


def reconcile(doc):
    checks = {}
    bases = {}
    for line in doc["lines"]:
        bases[line["rate"]] = bases.get(line["rate"], 0) + line["net"]
    for adj in doc["adjustments"]:
        sign = 1 if adj["kind"] == "Charge" else -1
        bases[adj["rate"]] = bases.get(adj["rate"], 0) + sign * adj["amount"]

    def result(available, match):
        return ("PASS" if match else "FAIL") if available else "MISSING"

    checks["Lines"] = result(doc["lines"], all(
        x["net"] == x["qty"] * x["unit"] for x in doc["lines"]))
    checks["Net"] = result(doc["lines"], sum(bases.values()) == doc["net"])
    groups = doc["taxes"]
    valid = len(groups) == len(bases) and {g["rate"] for g in groups} == set(bases)
    for group in groups:
        expected = (Decimal(group["base"] * group["rate"]) / 10000).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP)
        valid &= group["base"] == bases.get(group["rate"]) and group["amount"] == expected
    checks["VAT"] = result(groups and doc["lines"], valid and
                           sum(g["amount"] for g in groups) == doc["tax"])
    checks["Gross"] = result(True, doc["net"] + doc["tax"] == doc["gross"])
    return checks
