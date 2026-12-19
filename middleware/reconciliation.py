"""Recalculate net, VAT groups and gross independently."""
from decimal import Decimal, ROUND_HALF_UP
from .canonical import Invoice


def reconcile(doc: Invoice):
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
