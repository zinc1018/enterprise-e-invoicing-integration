"""Fingerprint source packages, keep original bytes and identify repeat deliveries."""
import hashlib
from .persistence import event


def capture(db, ref, files, eligible, country, revision):
    hashes = [hashlib.sha256(raw).hexdigest() for raw in files]
    fingerprint = hashlib.sha256((country + str(eligible) + "".join(hashes)).encode()).hexdigest()
    prior = db.execute("SELECT digest FROM receipt WHERE ref=?", (ref,)).fetchone()
    if prior:
        action = "Replay" if prior[0] == fingerprint else "Source conflict"
        if action == "Source conflict":
            db.execute("""UPDATE receipt SET state='Held',reason='Source conflict'
                          WHERE ref=? AND state='Ready'""", (ref,))
        event(db, ref, action, fingerprint)
        return action
    db.execute("INSERT INTO receipt VALUES(?,?,?,?,?,?)",
               (ref, fingerprint, country, revision, "Received", ""))
    event(db, ref, "Received", fingerprint)
    for i, raw in enumerate(files):
        db.execute("INSERT INTO artifact VALUES(?,?,?,?)", (ref, i, hashes[i], raw))
    return None
