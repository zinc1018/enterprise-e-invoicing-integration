"""Purchase and receiving controls plus the handoff eligibility decision."""
from .adapters.reference import ORDERS


def match(doc, vendor):
    if doc["kind"] == "CreditNote":
        return "Credit review"
    if not doc["po"]:
        return "Non-PO review"
    order = ORDERS.get(doc["po"])
    if not order or order[:2] != (vendor, doc["currency"]):
        return "Order or supplier mismatch"
    expected = order[2]
    if set(expected) != {x["id"] for x in doc["lines"]}:
        return "Line set mismatch"
    for line in doc["lines"]:
        units, received, price = expected[line["id"]]
        if (units, price) != (line["qty"], line["unit"]):
            return "PO variance"
        if received != line["qty"]:
            return "Receipt variance"
    return "Matched"



def hold_reason(duplicate, vendor, checks, result, allocated):
    if duplicate:
        return "Possible duplicate"
    if not vendor:
        return "Unmapped supplier"
    if "FAIL" in checks.values():
        return "Financial variance"
    if set(checks) != {"Lines", "Net", "VAT", "Gross"} or set(checks.values()) != {"PASS"}:
        return "Incomplete evidence"
    if result != "Matched":
        return result
    if allocated:
        return "PO already allocated"
    return None
