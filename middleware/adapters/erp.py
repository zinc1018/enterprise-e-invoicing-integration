"""Map a canonical invoice to the target message and simulate a durable inbox."""
from ..canonical import Invoice, business_key
from ..exceptions import ReceiverConflict


def project(doc: Invoice, vendor: str, country: str, revision: str) -> dict:
    return dict(buyerCountry=country, profile=revision, key=business_key(doc),
                vendor=vendor, reference=doc["number"], order=doc["po"],
                date=doc["issued"], currency=doc["currency"], amountMinor=doc["gross"],
                netMinor=doc["net"], vatMinor=doc["tax"], lines=doc["lines"],
                adjustments=doc["adjustments"], vatGroups=doc["taxes"])


def deliver(db, ref, key, message):
    db.execute("INSERT INTO receiver VALUES(?,?,?) ON CONFLICT(business_key) DO NOTHING",
               (key, message, "ACK-" + ref))
    existing = db.execute("SELECT * FROM receiver WHERE business_key=?", (key,)).fetchone()
    if existing["message"] != message:
        raise ReceiverConflict("Receiver conflict")
    return existing["acknowledgement"]
