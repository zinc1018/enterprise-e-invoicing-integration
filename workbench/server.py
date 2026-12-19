"""Read the control store using a consistent read-only snapshot."""
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

BASE = Path(__file__).resolve().parent


def report(db):
    rows = []
    for r in db.execute("""SELECT * FROM receipt LEFT JOIN canonical USING(ref)
                           LEFT JOIN order_evidence USING(ref) ORDER BY receipt.rowid"""):
        ref = r["ref"]
        events = [dict(e) for e in db.execute(
            "SELECT action, recorded FROM timeline WHERE ref=? ORDER BY id", (ref,))]
        artifacts = [a[0] for a in db.execute(
            "SELECT sha FROM artifact WHERE ref=? ORDER BY seq", (ref,))]
        rows.append(dict(ref=ref, country=r["country"], profile=r["profile"], state=r["state"], reason=r["reason"],
                         doc=json.loads(r["document"] or "null"),
                         checks=json.loads(r["checks"] or "{}"), vendor=r["vendor"],
                         order=json.loads(r["quantities"] or "{}"),
                         matching=r["matching"], artifacts=artifacts, events=events))
    return rows


def handler(path):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            route = urlsplit(self.path).path
            status, mime = 200, "application/json"
            if route == "/":
                body = (BASE / "index.html").read_bytes()
                mime = "text/html"
            elif route in ("/api/invoices", "/health"):
                try:
                    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                        db.row_factory = sqlite3.Row
                        db.execute("BEGIN")
                        db.execute("SELECT ref FROM receipt LIMIT 1")
                        db.execute("SELECT action FROM timeline LIMIT 1")
                        body = json.dumps(report(db) if route == "/api/invoices" else {"status":"ok"}).encode()
                except sqlite3.Error:
                    status, body = 503, b'{"status":"unavailable"}'
            else:
                return self.send_error(404)
            self.send_response(status)
            self.send_header("Content-Type", mime+"; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    return Handler



def serve(path, bind, port):
    with ThreadingHTTPServer((bind, port), handler(path)) as server:
        server.serve_forever()
