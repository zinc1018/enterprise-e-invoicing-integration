"""SQLite control store and per-receipt transaction boundary."""
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3

SCHEMA = Path(__file__).resolve().parents[1] / "database/schema/control.sql"


def connect(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        columns = {row[1] for row in db.execute("PRAGMA table_info(receipt)")}
        if columns and not {"country", "profile"} <= columns:
            raise ValueError("Legacy store preserved. Use a fresh database for country profiles.")
        db.executescript(SCHEMA.read_text(encoding="utf-8"))
    except Exception:
        db.close()
        raise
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



def finish(db, ref, state, reason):
    db.execute("UPDATE receipt SET state=?,reason=? WHERE ref=?", (state, reason, ref))
    event(db, ref, reason)
    return state


def save_document(db, ref, key, doc, checks, vendor, result, order):
    db.execute("INSERT INTO canonical VALUES(?,?,?,?,?,?)",
               (ref, key, json.dumps(doc), json.dumps(checks), vendor, result))
    if order and order[:2] == (vendor, doc["currency"]):
        db.execute("INSERT INTO order_evidence VALUES(?,?)", (ref, json.dumps(order[2])))
    event(db, ref, "Extracted")
