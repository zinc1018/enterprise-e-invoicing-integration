"""SQLite staging, three-way controls and a replayable mock delivery queue."""
from contextlib import contextmanager
from dataclasses import asdict
import json
import sqlite3

# Supplier, ordered units, received units, PO unit price in euro cents.
ORDERS = {
    "PO-21": ("DEMO-A", 10, 10, 12500),
    "PO-22": ("DEMO-B", 8, 6, 42500),
    "PO-23": ("DEMO-C", 4, 4, 20000),
    "PO-24": ("DEMO-A", 5, 5, 17000),
    "PO-25": ("DEMO-B", 2, 2, 9900),
}


def connect(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    db.row_factory = sqlite3.Row
    db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS invoices(
            ref TEXT PRIMARY KEY, po TEXT NOT NULL, payload TEXT NOT NULL,
            snapshot TEXT NOT NULL, reasons TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('Review','Queued','Delivered')));
        CREATE UNIQUE INDEX IF NOT EXISTS matched_order ON invoices(po)
            WHERE state IN ('Queued','Delivered');
        CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY, ref TEXT REFERENCES invoices,
            action TEXT NOT NULL, recorded TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS mock_inbox(
            ref TEXT PRIMARY KEY REFERENCES invoices, payload TEXT NOT NULL);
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


def check(inv, order):
    issues = []
    if inv.qty * inv.unit != inv.net:
        issues.append("Line amount differs from net")
    if inv.net + inv.tax != inv.gross:
        issues.append("Net plus tax differs from gross")
    if not inv.unit or not inv.gross:
        issues.append("Zero price or gross")
    if not order:
        return issues + ["Unknown order"]
    supplier, ordered, received, unit = order
    if supplier != inv.supplier:
        return issues + ["Supplier differs from PO"]
    if ordered != inv.qty:
        issues.append("Order quantity mismatch")
    if received != inv.qty:
        issues.append("Receipt shortage" if received < inv.qty else "Receipt exceeds invoice")
    if unit != inv.unit:
        issues.append("Unit price mismatch")
    return issues


def event(db, ref, action):
    db.execute("INSERT INTO events(ref,action) VALUES (?,?)", (ref, action))


def stage(db, inv):
    ref = f"{inv.supplier}/{inv.number}"
    payload = json.dumps(asdict(inv), sort_keys=True)
    with write(db):
        old = db.execute("SELECT payload FROM invoices WHERE ref=?", (ref,)).fetchone()
        if old:
            outcome = "Replay" if old[0] == payload else "Conflict"
        else:
            order = ORDERS.get(inv.po)
            reasons = check(inv, order)
            if db.execute("SELECT 1 FROM invoices WHERE po=? AND state!='Review'",
                          (inv.po,)).fetchone():
                reasons.append("Order already allocated")
            outcome = "Review" if reasons else "Queued"
            db.execute("INSERT INTO invoices VALUES(?,?,?,?,?,?)",
                       (ref, inv.po, payload, json.dumps(order), json.dumps(reasons), outcome))
        event(db, ref, outcome)
        return outcome


def dispatch(db, lose_ack=False):
    """Simulate a committed receiver write followed by a lost acknowledgement."""
    pending = db.execute("SELECT * FROM invoices WHERE state='Queued' ORDER BY ref").fetchall()
    for row in pending:
        ref = row["ref"]
        with write(db):
            db.execute("INSERT INTO mock_inbox VALUES(?,?) ON CONFLICT(ref) DO NOTHING",
                       (ref, row["payload"]))
            if db.execute("SELECT payload FROM mock_inbox WHERE ref=?", (ref,)).fetchone()[0] != row["payload"]:
                raise ValueError("Receiver key conflict")
        if lose_ack:
            with write(db):
                event(db, ref, "Acknowledgement lost")
            raise TimeoutError("Retry dispatch to recover")
        with write(db):
            if db.execute("UPDATE invoices SET state='Delivered' WHERE ref=? AND state='Queued'",
                          (ref,)).rowcount:
                event(db, ref, "Delivered")
