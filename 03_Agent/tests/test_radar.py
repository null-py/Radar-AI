import copy
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from radar.agent import ROOT, run_search
from radar.input import read_request
from radar.report import save
from radar.source import extract, read_json
from radar.verify import compare, verify

NOW = datetime(2026, 11, 25, 16, tzinfo=timezone.utc)
EXAMPLES = ROOT / "03_Agent" / "examples"


class RadarTest(unittest.TestCase):
    def setUp(self):
        self.raw_request = read_json(EXAMPLES / "solicitud.json")
        self.request = read_request(self.raw_request, NOW)
        self.raw_offer = read_json(EXAMPLES / "captura.json")["offers"][0]

    def status(self):
        return verify(extract(self.raw_offer, NOW, 1800), self.request, NOW, 1800)["status"]

    def test_demo_records_three_states_and_skill_versions(self):
        run = run_search(EXAMPLES / "solicitud.json", EXAMPLES / "captura.json", NOW, demo=True)
        self.assertEqual(run["counts"], {"VERIFICADA": 1, "PENDIENTE": 1, "DESCARTADA": 1})
        self.assertEqual(len(run["skill_versions"]), 15)
        with tempfile.TemporaryDirectory() as folder:
            location = save(run, folder)
            self.assertEqual(read_json(location / "execution.json"), run)
            self.assertIn("USD 250.00", (location / "daily.md").read_text())
            other = run_search(EXAMPLES / "solicitud.json", EXAMPLES / "captura.json", NOW, demo=True)
            self.assertNotEqual(location, save(other, folder))

    def test_missing_or_expired_evidence(self):
        self.raw_offer["claims"]["payment"]["evidence"]["observed_at"] = "2026-11-25T15:20:00Z"
        self.assertEqual(self.status(), "PENDIENTE")

    def test_price_requires_mandatory_charges(self):
        self.raw_offer["claims"]["price"]["value"]["includes_mandatory_charges"] = False
        self.assertEqual(self.status(), "PENDIENTE")

    def test_foreign_currency_is_rejected(self):
        self.raw_offer["claims"]["price"]["value"]["currency"] = "EUR"
        self.assertEqual(self.status(), "DESCARTADA")

    def test_rejection_takes_precedence(self):
        self.raw_offer["claims"]["payment"]["value"]["mandatory_prepayment"] = True
        del self.raw_offer["claims"]["cancellation"]
        self.assertEqual(self.status(), "DESCARTADA")

    def test_cancellation_requires_live_deadline(self):
        policy = self.raw_offer["claims"]["cancellation"]["value"]
        del policy["deadline"]
        self.assertEqual(self.status(), "PENDIENTE")
        policy["deadline"] = "2026-11-25T11:59:00-04:00"
        self.assertEqual(self.status(), "DESCARTADA")

    def test_deposit_is_reported_separately(self):
        self.assertEqual(self.status(), "VERIFICADA")
        del self.raw_offer["claims"]["deposit"]
        self.assertEqual(self.status(), "PENDIENTE")

    def test_unavailable_and_manual_are_rejected(self):
        for field, value in (("availability", False), ("transmission", "manual")):
            with self.subTest(field=field):
                original = copy.deepcopy(self.raw_offer)
                self.raw_offer["claims"][field]["value"] = value
                self.assertEqual(self.status(), "DESCARTADA")
                self.raw_offer = original

    def test_time_zone_and_date_order(self):
        for updates in (
            {"pickup": "2026-12-10T10:00:00-05:00"},
            {"return": "2026-12-10T10:00:00-04:00"},
            {"timezone": "America/New_York", "pickup": "2027-03-14T02:30:00-05:00",
             "return": "2027-03-16T10:00:00-04:00"},
            {"currency": ""},
        ):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                read_request({**self.raw_request, **updates}, NOW)

    def test_verified_prices_are_sorted_numerically(self):
        more = copy.deepcopy(self.raw_offer)
        more["id"] = "DEMO-expensive"
        more["claims"]["price"]["value"]["total"] = "200.01"
        results = [verify(extract(offer, NOW, 1800), self.request, NOW, 1800)
                   for offer in (more, self.raw_offer)]
        self.assertEqual([offer["id"] for offer in compare(results)],
                         ["DEMO-01", "DEMO-expensive"])

    def test_extraction_emergency_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            capture = Path(folder) / "capture.json"
            capture.write_text(json.dumps({"offers": [{}, {}, {}, self.raw_offer]}))
            run = run_search(EXAMPLES / "solicitud.json", capture, NOW)
            self.assertEqual(run["status"], "incident")
            self.assertEqual(len(run["errors"]), 3)
            self.assertEqual(run["offers"], [])

    def test_recurrence_proposes_a_change_without_applying_it(self):
        versions = {path: path.read_bytes()
                    for path in (ROOT / "00_Governance" / "Skills").glob("*/SKILL.md")}
        del self.raw_offer["claims"]["cancellation"]
        other = {**self.raw_offer, "id": "DEMO-other"}
        with tempfile.TemporaryDirectory() as folder:
            capture = Path(folder) / "capture.json"
            capture.write_text(json.dumps({"offers": [self.raw_offer, other]}))
            run = run_search(EXAMPLES / "solicitud.json", capture, NOW)
        self.assertIn("cancellation", run["proposals"][0])
        self.assertEqual(versions, {path: path.read_bytes() for path in versions})


if __name__ == "__main__":
    unittest.main()
