"""Local command line and read-only review interface."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlsplit

from adapter import receive
from ledger import connect, dispatch

BASE = Path(__file__).resolve().parent


def report(db):
    rows = []
    for r in db.execute("""SELECT * FROM receipt LEFT JOIN canonical USING(ref)
                           LEFT JOIN order_evidence USING(ref) ORDER BY ref"""):
        ref = r["ref"]
        events = [dict(e) for e in db.execute(
            "SELECT action, recorded FROM timeline WHERE ref=? ORDER BY id", (ref,))]
        artifacts = [a[0] for a in db.execute(
            "SELECT sha FROM artifact WHERE ref=? ORDER BY seq", (ref,))]
        rows.append(dict(ref=ref, state=r["state"], reason=r["reason"],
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=Path("data/control-v2.sqlite"))
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("import").add_argument("manifest", type=Path)
    commands.add_parser("dispatch").add_argument("--lose-ack", action="store_true")
    web = commands.add_parser("serve")
    web.add_argument("--bind", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8090)
    web.add_argument("--seed", action="store_true")
    args = parser.parse_args()
    args.db.parent.mkdir(exist_ok=True, parents=True)
    with closing(connect(args.db)) as db:
        if args.action == "import":
            outcomes = receive(db, args.manifest)
            for ref, outcome in outcomes:
                print(ref, outcome)
            return 2 if any(o == "Source conflict" for _, o in outcomes) else 0
        if args.action == "dispatch":
            dispatch(db, args.lose_ack)
            print("Mock ERP inbox:", db.execute("SELECT count(*) FROM receiver").fetchone()[0])
            return 0
        if args.seed and not db.execute("SELECT 1 FROM receipt LIMIT 1").fetchone():
            receive(db, BASE / "samples/intake.json")
            dispatch(db)
    with ThreadingHTTPServer((args.bind, args.port), handler(args.db)) as server:
        server.serve_forever()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, sqlite3.Error) as exc:
        sys.exit(str(exc))
