from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import urlopen
from urllib.error import HTTPError

from app import BASE, ThreadingHTTPServer, handler, report
from invoice import parse
from ledger import check, connect, dispatch, stage

RAW = (BASE / "samples/INV-21.xml").read_bytes()
DOC = parse(RAW)


class Lab(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "lab.sqlite"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)

    def test_bad_xml(self):
        for raw in [RAW[:100], RAW*100, b"<!DOCTYPE Invoice>"+RAW,
                    RAW.replace(b"EUR", b"USD"), RAW.replace(b"125<", b"125.001<"),
                    RAW.replace(b"<cbc:ID>", b"<cbc:ID>X</cbc:ID><cbc:ID>", 1),
                    RAW.replace(b"</Invoice>", b"<Unknown/></Invoice>")]:
            with self.subTest(raw=raw[:12]), self.assertRaises(ValueError):
                parse(raw)

    def test_seed(self):
        for p in (BASE / "samples").glob("*.xml"):
            stage(self.db, parse(p.read_bytes()))
        dispatch(self.db)
        rows = report(self.db)
        self.assertEqual(len(rows), 5)
        self.assertEqual(sum(r["gross"] for r in rows), 782161)
        self.assertEqual(sum(r["gross"] for r in rows if r["state"] == "Review"), 608401)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM mock_inbox").fetchone()[0], 2)
        self.assertEqual({r["number"]:r["reasons"] for r in rows if r["reasons"]},
                         {"INV-22":["Receipt shortage"], "INV-23":["Unit price mismatch"],
                          "INV-24":["Net plus tax differs from gross"]})

    def test_reference_checks(self):
        self.assertIn("Unknown order", check(DOC, None))
        self.assertIn("Supplier differs from PO", check(DOC, ("OTHER",10,10,12500)))
        self.assertIn("Line amount differs from net", check(replace(DOC,net=0), None))

    def test_replay_conflict(self):
        self.assertEqual(stage(self.db, DOC), "Queued")
        self.assertEqual(stage(self.db, DOC), "Replay")
        self.assertEqual(stage(self.db, replace(DOC,gross=1)), "Conflict")
        self.assertEqual(report(self.db)[0]["gross"], 150000)
        self.assertEqual(len(report(self.db)[0]["events"]), 3)

    def test_concurrent_replays(self):
        def run(_):
            with closing(connect(self.path)) as db:
                return stage(db, DOC)
        with ThreadPoolExecutor(4) as pool:
            self.assertCountEqual(pool.map(run, range(4)), ["Queued"]+["Replay"]*3)

    def test_po_reuse(self):
        stage(self.db, DOC)
        self.assertEqual(stage(self.db, replace(DOC,number="INV-99")), "Review")
        self.assertEqual(report(self.db)[0]["reasons"], ["Order already allocated"])

    def test_lost_ack_and_restart(self):
        stage(self.db, DOC)
        with self.assertRaises(TimeoutError):
            dispatch(self.db, True)
        self.assertEqual(report(self.db)[0]["state"], "Queued")
        self.db.close()
        with closing(connect(self.path)) as db:
            dispatch(db)
            dispatch(db)
            self.assertEqual(db.execute("SELECT count(*) FROM mock_inbox").fetchone()[0], 1)
            self.assertEqual(report(db)[0]["state"], "Delivered")

    def test_http(self):
        stage(self.db, DOC)
        with ThreadingHTTPServer(("127.0.0.1",0), handler(self.path)) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                with urlopen(base+"/api/invoices",timeout=3) as response:
                    self.assertEqual(json.load(response)[0]["number"], "INV-21")
                with self.assertRaises(HTTPError) as error:
                    urlopen(base+"/data/demo.sqlite",timeout=3)
                self.assertEqual(error.exception.code, 404)
                self.db.close()
                self.path.unlink()
                with self.assertRaises(HTTPError) as error:
                    urlopen(base+"/health",timeout=3)
                self.assertEqual(error.exception.code, 503)
            finally:
                server.shutdown()
                thread.join()
