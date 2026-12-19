"""Jurisdiction routing, replay identity and mock delivery boundaries."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from middleware.adapters.documents import envelopes
from middleware.orchestration import dispatch, receive, stage
from middleware.persistence import connect
from middleware.profiles import PROFILES, Profile
from workbench.server import report

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
RAW = (SAMPLES / "AP-101.xml").read_bytes()


class Routing(unittest.TestCase):
    def test_previews_run_shared_checks_but_never_enqueue(self):
        with closing(connect(":memory:")) as db:
            receive(db, SAMPLES / "intake.json")
            preview = [r for r in report(db) if r["country"] != "FR"]
            self.assertEqual({r["country"] for r in preview}, {"DE","NL","BE"})
            for r in preview:
                self.assertEqual(set(r["checks"].values()), {"PASS"})
                self.assertEqual(r["matching"], "Matched")
                self.assertEqual(r["reason"], "Preview only")
            dispatch(db)
            messages = [json.loads(row[0]) for row in db.execute("SELECT message FROM receiver")]
            self.assertEqual(len(messages), 2)
            self.assertTrue(all(m["buyerCountry"] == "FR" and m["profile"] == "FR-demo-v1"
                                for m in messages))

    def test_no_country_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            manifest = Path(folder) / "batch.json"
            record = dict(source="FR-101", version=1, files=[], released=True)
            for extra in ({}, {"country":"fr"}, {"country":None}, {"country":"FRA"}):
                manifest.write_text(json.dumps([{**record, **extra}]))
                with self.assertRaises(ValueError):
                    list(envelopes(manifest))
        with closing(connect(":memory:")) as db:
            stage(db, "FR-101", [RAW], country="ZZ")
            self.assertEqual(report(db)[0]["reason"], "Unsupported country")
            self.assertIsNone(db.execute("SELECT 1 FROM outbox").fetchone())

    def test_country_change_is_a_conflict(self):
        with closing(connect(":memory:")) as db:
            stage(db, "X", [RAW], country="FR")
            self.assertEqual(stage(db, "X", [RAW], country="DE"), "Source conflict")
            dispatch(db)
            self.assertEqual(report(db)[0]["state"], "Held")
            self.assertIsNone(db.execute("SELECT 1 FROM receiver").fetchone())

    def test_recheck_revision_before_delivery(self):
        with closing(connect(":memory:")) as db:
            stage(db, "X", [RAW], country="FR")
            with patch.dict(PROFILES, FR=Profile("FR-demo-v2", mock_delivery=True)):
                dispatch(db)
            self.assertEqual(report(db)[0]["reason"], "Profile changed")
            self.assertIsNone(db.execute("SELECT 1 FROM receiver").fetchone())
