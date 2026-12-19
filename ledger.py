"""Receipt, original bytes, canonical records and delivery have distinct keys."""
from contextlib import contextmanager
import hashlib
import json
import sqlite3

from invoice import parse, reconcile

SUPPLIERS = {"FR-A": "V001", "FR-B": "V002"}
# Order, receipt and price per invoice line. No currency conversion.
ORDERS = {
    "7201": ("V001", "EUR", {"1": (2, 2, 5000), "2": (1, 1, 8000)}),
    "7202": ("V002", "EUR", {"1": (5, 3, 1000)}),
    "7203": ("V001", "EUR", {"1": (1, 1, 10000)}),
    "7204": ("V001", "CAD", {"1": (1, 1, 10000)}),
}


def connect(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    db.row_factory = sqlite3.Row
    db.executescript("""
    PRAGMA foreign_keys=ON;
    CREATE TABLE IF NOT EXISTS receipt(
      ref TEXT PRIMARY KEY, digest TEXT NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS artifact(
      ref TEXT REFERENCES receipt, seq INTEGER, sha TEXT, original BLOB, PRIMARY KEY(ref,seq));
    CREATE TABLE IF NOT EXISTS canonical(
      ref TEXT PRIMARY KEY REFERENCES receipt, business_key TEXT, document TEXT, checks TEXT,
      vendor TEXT, matching TEXT);
    CREATE INDEX IF NOT EXISTS business_lookup ON canonical(business_key);
    CREATE TABLE IF NOT EXISTS order_evidence(
      ref TEXT PRIMARY KEY REFERENCES receipt, quantities TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS outbox(
      ref TEXT PRIMARY KEY REFERENCES receipt, business_key TEXT UNIQUE, po TEXT UNIQUE, message TEXT);
    CREATE TABLE IF NOT EXISTS receiver(
      business_key TEXT PRIMARY KEY, message TEXT, acknowledgement TEXT UNIQUE);
    CREATE TABLE IF NOT EXISTS timeline(
      id INTEGER PRIMARY KEY, ref TEXT REFERENCES receipt, action TEXT, fingerprint TEXT,
      recorded TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    return db


@contextmanager
def write(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def event(db, ref, action, fingerprint=None):
    db.execute("INSERT INTO timeline(ref,action,fingerprint) VALUES(?,?,?)",
               (ref, action, fingerprint))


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


def stage(db, ref, files, eligible=True):
    hashes = [hashlib.sha256(raw).hexdigest() for raw in files]
    fingerprint = hashlib.sha256((str(eligible) + "".join(hashes)).encode()).hexdigest()
    with write(db):
        prior = db.execute("SELECT digest FROM receipt WHERE ref=?", (ref,)).fetchone()
        if prior:
            action = "Replay" if prior[0] == fingerprint else "Source conflict"
            if action == "Source conflict":
                db.execute("""UPDATE receipt SET state='Held',reason='Source conflict'
                              WHERE ref=? AND state='Ready'""", (ref,))
            event(db, ref, action, fingerprint)
            return action
        db.execute("INSERT INTO receipt VALUES(?,?,?,?)", (ref, fingerprint, "Received", ""))
        event(db, ref, "Received", fingerprint)
        for i, raw in enumerate(files):
            db.execute("INSERT INTO artifact VALUES(?,?,?,?)", (ref, i, hashes[i], raw))

        def finish(state, reason):
            db.execute("UPDATE receipt SET state=?,reason=? WHERE ref=?", (state, reason, ref))
            event(db, ref, reason)
            return state

        if not eligible:
            return finish("Held", "Source not released")
        if len(files) != 1:
            return finish("Held", "Ambiguous XML" if files else "Missing XML")
        try:
            doc = parse(files[0])
        except ValueError:
            return finish("Held", "Invalid XML profile")
        key = "/".join(doc[k] for k in ("supplier", "kind", "number", "issued"))
        prior = db.execute("SELECT 1 FROM canonical WHERE business_key=?", (key,)).fetchone()
        vendor = SUPPLIERS.get(doc["supplier"])
        checks = reconcile(doc)
        result = match(doc, vendor)
        db.execute("INSERT INTO canonical VALUES(?,?,?,?,?,?)",
                   (ref, key, json.dumps(doc), json.dumps(checks), vendor, result))
        order = ORDERS.get(doc["po"])
        if order and order[:2] == (vendor, doc["currency"]):
            db.execute("INSERT INTO order_evidence VALUES(?,?)", (ref, json.dumps(order[2])))
        event(db, ref, "Extracted")
        if prior:
            return finish("Held", "Possible duplicate")
        if not vendor:
            return finish("Held", "Unmapped supplier")
        if "FAIL" in checks.values():
            return finish("Held", "Financial variance")
        if "MISSING" in checks.values():
            return finish("Held", "Incomplete evidence")
        if result != "Matched":
            return finish("Held", result)
        if db.execute("SELECT 1 FROM outbox WHERE po=?", (doc["po"],)).fetchone():
            return finish("Held", "PO already allocated")
        message = dict(key=key, vendor=vendor, reference=doc["number"], order=doc["po"],
                       date=doc["issued"], currency=doc["currency"], amountMinor=doc["gross"],
                       netMinor=doc["net"], vatMinor=doc["tax"], lines=doc["lines"],
                       adjustments=doc["adjustments"], vatGroups=doc["taxes"])
        db.execute("INSERT INTO outbox VALUES(?,?,?,?)", (ref, key, doc["po"], json.dumps(message)))
        return finish("Ready", "Handoff prepared")


def dispatch(db, lose_ack=False):
    for row in db.execute("""SELECT o.* FROM outbox o JOIN receipt r USING(ref)
                              WHERE state='Ready' ORDER BY ref""").fetchall():
        ref, key = row["ref"], row["business_key"]
        with write(db):
            if db.execute("SELECT state FROM receipt WHERE ref=?", (ref,)).fetchone()[0] != "Ready":
                continue
            ack = "ACK-" + ref
            db.execute("INSERT INTO receiver VALUES(?,?,?) ON CONFLICT(business_key) DO NOTHING",
                       (key, row["message"], ack))
            existing = db.execute("SELECT * FROM receiver WHERE business_key=?", (key,)).fetchone()
            if existing["message"] != row["message"]:
                raise ValueError("Receiver conflict")
        if lose_ack:
            with write(db):
                event(db, ref, "Acknowledgement lost")
            raise TimeoutError("Retry dispatch to recover")
        with write(db):
            if db.execute("""UPDATE receipt SET state='Acknowledged',reason=?
                             WHERE ref=? AND state='Ready'""", (existing["acknowledgement"], ref)).rowcount:
                event(db, ref, existing["acknowledgement"])
