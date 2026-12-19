"""Integration boundaries, transaction rollback and legacy command compatibility."""
from contextlib import closing
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from middleware.orchestration import dispatch, receive, stage
from middleware.persistence import connect
from middleware.validation import hold_reason

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "samples/intake.json"


class MiddlewareTests(unittest.TestCase):
    def test_worker_and_original_commands_share_state(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "invoices.sqlite"

            def run(args, *commands):
                return subprocess.check_output(
                    [sys.executable, *args, "--db", str(path), *commands],
                    cwd=ROOT, text=True, timeout=10)

            worker = ["-m", "middleware"]
            self.assertEqual(run(worker, "import", str(MANIFEST)).count("Ready"), 2)
            self.assertIn("inbox: 2", run(["app.py"], "dispatch"))
            self.assertEqual(run(["app.py"], "import", str(MANIFEST)).count("Replay"), 13)
            self.assertIn("inbox: 2", run(worker, "dispatch"))
            self.assertIn("preserved", run(worker, "seed"))

    def test_projection_error_rolls_back_whole_receipt(self):
        with closing(connect(":memory:")) as db:
            with patch("middleware.adapters.erp.project", side_effect=RuntimeError("mapping")):
                with self.assertRaises(RuntimeError):
                    stage(db, "ROLLBACK", [(ROOT / "samples/AP-101.xml").read_bytes()], country="FR")
            for table in ("receipt","artifact","canonical","timeline","outbox","order_evidence"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)

    def test_receiver_conflict_isolated_from_next_delivery(self):
        with closing(connect(":memory:")) as db:
            receive(db, MANIFEST)
            db.execute("""INSERT INTO receiver SELECT business_key, '{}', 'existing'
                          FROM outbox WHERE ref='FR-101-v1'""")
            dispatch(db)
            dispatch(db)
            self.assertEqual(db.execute("SELECT reason FROM receipt WHERE ref='FR-101-v1'").fetchone()[0],
                             "Receiver conflict")
            self.assertEqual(db.execute("SELECT message FROM receiver WHERE acknowledgement='existing'").fetchone()[0], "{}")
            self.assertEqual(db.execute("SELECT state FROM receipt WHERE ref='FR-104-v1'").fetchone()[0],
                             "Acknowledged")

    def test_missing_or_unrecognized_control_cannot_pass(self):
        for checks in ({}, {"Lines":"PASS"}, {"Lines":"PASS","VAT":"UNKNOWN","Net":"PASS","Gross":"PASS"}):
            self.assertEqual(hold_reason(False, "V001", checks, "Matched", False), "Incomplete evidence")
