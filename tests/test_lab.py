from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import urlopen
from urllib.error import HTTPError

from workbench.server import ThreadingHTTPServer, handler, report
from middleware.extraction import parse
from middleware.reconciliation import reconcile
from middleware.orchestration import receive, dispatch, stage
from middleware.persistence import connect

BASE = Path(__file__).resolve().parents[1]
SAMPLES = BASE / "samples"
RAW = (SAMPLES / "AP-101.xml").read_bytes()


class Lab(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "lab.sqlite"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)

    def test_seed(self):
        receive(self.db, SAMPLES/"intake.json")
        rows = report(self.db)
        self.assertEqual(len(rows), 13)
        self.assertEqual([x["reason"] for x in rows], [
            "Handoff prepared", "Receipt variance", "Financial variance", "Handoff prepared",
            "Unmapped supplier", "Incomplete evidence", "Incomplete evidence", "Non-PO review",
            "Ambiguous XML", "Possible duplicate"] + ["Preview only"] * 3)
        self.assertEqual(set(rows[1]["checks"].values()), {"PASS"})
        self.assertEqual(rows[2]["checks"]["Gross"], "FAIL")
        self.assertEqual(rows[5]["checks"]["Lines"], "MISSING")
        self.assertEqual(rows[6]["checks"]["VAT"], "MISSING")
        self.assertEqual(len(rows[8]["artifacts"]), 2)
        dispatch(self.db)
        self.assertEqual(sum(r["state"] == "Acknowledged" for r in report(self.db)), 2)
        self.assertEqual({json.loads(r[0])["currency"] for r in
                          self.db.execute("SELECT message FROM receiver")}, {"EUR","CAD"})

    def test_tax_groups(self):
        doc = parse(RAW)
        self.assertEqual([doc[k] for k in ("net","tax","gross")], [18500,2950,21450])
        self.assertEqual([x["base"] for x in doc["taxes"]], [11000,7500])
        doc["taxes"][0]["amount"] += 1
        doc["taxes"][1]["amount"] -= 1
        self.assertEqual(reconcile(doc)["VAT"], "FAIL")

    def test_adjustment_and_line(self):
        doc = parse(RAW)
        doc["adjustments"].clear()
        self.assertEqual(reconcile(doc)["Net"], "FAIL")
        doc["lines"][0]["qty"] += 1
        self.assertEqual(reconcile(doc)["Lines"], "FAIL")

    def test_bad_xml(self):
        for raw in [RAW[:100], RAW*100, b"<!DOCTYPE Invoice>"+RAW,
                    RAW.replace(b'currencyID="EUR"', b'currencyID="USD"', 1),
                    RAW.replace(b"50.00<", b"50.001<"),
                    RAW.replace(b"<cbc:ID>", b"<cbc:ID>X</cbc:ID><cbc:ID>", 1)]:
            with self.assertRaises(ValueError):
                parse(raw)
        self.assertEqual(stage(self.db,"bad",[b"invalid"], country="FR"), "Held")

    def test_manifest_boundary(self):
        fixture = json.loads((SAMPLES/"intake.json").read_text())[0]
        fixture["files"] = ["../outside.xml"]
        manifest = self.path.with_suffix(".json")
        manifest.write_text(json.dumps([fixture]))
        with self.assertRaises(ValueError):
            receive(self.db, manifest)

    def test_replay_conflict(self):
        self.assertEqual(stage(self.db, "X", [RAW], country="FR"), "Ready")
        self.assertEqual(stage(self.db, "X", [RAW], country="FR"), "Replay")
        self.assertEqual(stage(self.db, "X", [RAW+b" "], country="FR"), "Source conflict")
        self.assertEqual(self.db.execute("SELECT original FROM artifact").fetchone()[0], RAW)
        dispatch(self.db)
        self.assertEqual(self.db.execute("SELECT count(*) FROM receiver").fetchone()[0], 0)
        self.assertEqual(stage(self.db, "Y", [RAW], country="FR"), "Held")

    def test_release(self):
        self.assertEqual(stage(self.db,"a",[RAW],False, country="FR"), "Held")
        self.assertEqual(stage(self.db,"b",[], country="FR"), "Held")
        self.assertFalse(self.db.execute("SELECT * FROM outbox").fetchall())

    def test_concurrent_replays(self):
        def run(_):
            with closing(connect(self.path)) as db:
                return stage(db, "X", [RAW], country="FR")
        with ThreadPoolExecutor(4) as pool:
            self.assertCountEqual(pool.map(run, range(4)), ["Ready"]+["Replay"]*3)

    def test_po_reuse(self):
        stage(self.db, "X", [RAW], country="FR")
        self.assertEqual(stage(self.db, "Y", [RAW.replace(b"AP-101",b"AP-199")], country="FR"), "Held")
        self.assertEqual(report(self.db)[1]["reason"], "PO already allocated")

    def test_lost_ack_and_restart(self):
        stage(self.db, "X", [RAW], country="FR")
        with self.assertRaises(TimeoutError):
            dispatch(self.db, True)
        self.assertEqual(report(self.db)[0]["state"], "Ready")
        self.db.close()
        with closing(connect(self.path)) as db:
            dispatch(db)
            dispatch(db)
            self.assertEqual(db.execute("SELECT count(*) FROM receiver").fetchone()[0], 1)
            self.assertEqual(report(db)[0]["state"], "Acknowledged")

    def test_http(self):
        stage(self.db, "X", [RAW], country="FR")
        with ThreadingHTTPServer(("127.0.0.1",0), handler(self.path)) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                with urlopen(base+"/api/invoices",timeout=3) as response:
                    body = response.read()
                    self.assertEqual(json.loads(body)[0]["doc"]["number"], "AP-101")
                    self.assertNotIn(b"original", body)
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
