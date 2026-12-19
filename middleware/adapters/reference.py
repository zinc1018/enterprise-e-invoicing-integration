"""Synthetic group supplier and PO records."""
SUPPLIERS = {"FR-A": "V001", "FR-B": "V002"}
# Order, receipt and price per invoice line. No currency conversion.
ORDERS = {
    "7201": ("V001", "EUR", {"1": (2, 2, 5000), "2": (1, 1, 8000)}),
    "7202": ("V002", "EUR", {"1": (5, 3, 1000)}),
    "7203": ("V001", "EUR", {"1": (1, 1, 10000)}),
    **{str(po): ("V001", "EUR", {"1": (1, 1, 10000)}) for po in (7301, 7302, 7303)},
    "7204": ("V001", "CAD", {"1": (1, 1, 10000)}),
}
