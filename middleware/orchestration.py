"""Coordinate per-document decisions and replayable ERP delivery."""
import json
from .adapters import erp
from .adapters.documents import envelopes
from .adapters.reference import ORDERS, SUPPLIERS
from .canonical import business_key
from .exceptions import AcknowledgementLost, ReceiverConflict
from .extraction import parse
from .ingestion import capture
from .persistence import event, finish, save_document, write
from .profiles import profile_for, routing_hold
from .reconciliation import reconcile
from .validation import hold_reason, match


def receive(db, manifest):
    return [(ref, stage(db, ref, files, released, country=country))
            for ref, files, released, country in envelopes(manifest)]


def stage(db, ref, files, eligible=True, *, country):
    """Commit original bytes, decision and any outbox message together."""
    with write(db):
        revision = profile_for(country).revision
        outcome = capture(db, ref, files, eligible, country, revision)
        if outcome:
            return outcome
        if not eligible:
            return finish(db, ref, "Held", "Source not released")
        if len(files) != 1:
            return finish(db, ref, "Held", "Ambiguous XML" if files else "Missing XML")
        try:
            doc = parse(files[0])
        except ValueError:
            return finish(db, ref, "Held", "Invalid XML profile")

        key = business_key(doc)
        duplicate = db.execute("SELECT 1 FROM canonical WHERE business_key=?", (key,)).fetchone()
        allocated = db.execute("SELECT 1 FROM outbox WHERE po=?", (doc["po"],)).fetchone()
        vendor = SUPPLIERS.get(doc["supplier"])
        checks = reconcile(doc)
        result = match(doc, vendor)
        save_document(db, ref, key, doc, checks, vendor, result, ORDERS.get(doc["po"]))
        reason = hold_reason(duplicate, vendor, checks, result, allocated) or routing_hold(country, revision)
        if reason:
            return finish(db, ref, "Held", reason)
        message = erp.project(doc, vendor, country, revision)
        db.execute("INSERT INTO outbox VALUES(?,?,?,?)", (ref, key, doc["po"], json.dumps(message)))
        return finish(db, ref, "Ready", "Handoff prepared")


def dispatch(db, lose_ack=False):
    """The mock receiver commits before the local acknowledgement."""
    pending = db.execute("""SELECT o.* FROM outbox o JOIN receipt r USING(ref)
                            WHERE state='Ready' ORDER BY ref""").fetchall()
    for row in pending:
        ref = row["ref"]
        with write(db):
            if db.execute("SELECT state FROM receipt WHERE ref=?", (ref,)).fetchone()[0] != "Ready":
                continue
            route = db.execute("SELECT country, profile FROM receipt WHERE ref=?", (ref,)).fetchone()
            reason = routing_hold(route["country"], route["profile"])
            if reason:
                finish(db, ref, "Held", reason)
                continue
            try:
                ack = erp.deliver(db, ref, row["business_key"], row["message"])
            except ReceiverConflict:
                finish(db, ref, "Held", "Receiver conflict")
                continue
        if lose_ack:
            with write(db):
                event(db, ref, "Acknowledgement lost")
            raise AcknowledgementLost("Retry dispatch to recover")
        with write(db):
            if db.execute("""UPDATE receipt SET state='Acknowledged',reason=?
                             WHERE ref=? AND state='Ready'""", (ack, ref)).rowcount:
                event(db, ref, ack)
