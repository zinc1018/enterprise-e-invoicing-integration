"""Local command line and read-only review interface."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlsplit

from invoice import read_document
from ledger import connect, dispatch, stage

BASE = Path(__file__).resolve().parent


def report(db):
    rows = []
    for r in db.execute("SELECT * FROM invoices ORDER BY state='Review' DESC, ref"):
        events = [dict(e) for e in db.execute(
            "SELECT action, recorded FROM events WHERE ref=? ORDER BY id", (r["ref"],))]
        rows.append(dict(json.loads(r["payload"]), order=json.loads(r["snapshot"]),
                         reasons=json.loads(r["reasons"]), state=r["state"], events=events))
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
                        db.execute("SELECT ref FROM invoices LIMIT 1")
                        db.execute("SELECT action FROM events LIMIT 1")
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
    parser.add_argument("--db", type=Path, default=Path("data/demo.sqlite"))
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("import").add_argument("files", nargs="+", type=Path)
    commands.add_parser("dispatch").add_argument("--lose-ack", action="store_true")
    web = commands.add_parser("serve")
    web.add_argument("--bind", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8090)
    web.add_argument("--seed", action="store_true")
    args = parser.parse_args()
    args.db.parent.mkdir(exist_ok=True, parents=True)
    with closing(connect(args.db)) as db:
        if args.action == "import":
            docs = [read_document(p) for p in args.files]
            results = [stage(db, doc) for doc in docs]
            for doc, outcome in zip(docs, results):
                print(doc.number, outcome)
            return 2 if "Conflict" in results else 0
        if args.action == "dispatch":
            dispatch(db, args.lose_ack)
            print("Mock ERP inbox:", db.execute("SELECT count(*) FROM mock_inbox").fetchone()[0])
            return 0
        if args.seed and not db.execute("SELECT 1 FROM invoices LIMIT 1").fetchone():
            for path in sorted((BASE / "samples").glob("*.xml")):
                stage(db, read_document(path))
            dispatch(db)
    with ThreadingHTTPServer((args.bind, args.port), handler(args.db)) as server:
        server.serve_forever()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, sqlite3.Error) as exc:
        sys.exit(str(exc))
