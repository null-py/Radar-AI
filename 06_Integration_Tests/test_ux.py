import html
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from radar.presentation import find_offer, offer_view, summary_view
from radar.webapp import RadarWeb, form_request


class UXTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.web = RadarWeb(lambda: None, Path(cls.directory.name))
        cls.execution, cls.folder, cls.choices = cls.web.results[cls.web.demo["key"]]

    def test_demo_prioritizes_value_and_hides_ids_and_machine_codes(self):
        view = self.web.demo
        self.assertTrue(view["simulation"])
        self.assertEqual((view["dates_reviewed"], view["offers_found"]), (31, 6))
        self.assertEqual(view["cards"]["daily"]["price"], "US$95.00")
        self.assertEqual(view["cards"]["daily"]["daily"], "US$4.52")
        self.assertEqual(view["cards"]["lowest"]["price"], "US$90.00")
        self.assertEqual(view["cards"]["longest"]["price"], "US$160.00")
        self.assertEqual(view["difference"], {"price": "US$5.00", "days": "11", "base_days": "10"})
        raw = json.dumps(view)
        for code in ("RAD-", "RATE-", "PASS_SIMULADO", "4.5238"):
            self.assertNotIn(code, raw)
        self.assertIn("1 oferta quedó pendiente", view["warnings"][0])

    def test_details_include_unknown_costs_and_deposit_in_its_own_currency(self):
        choice = self.choices[self.web.demo["cards"]["daily"]["choice"]]
        offer, audit = find_offer(self.execution, self.folder, choice)
        detail = offer_view(offer)
        terms = {item["label"]: item["value"] for item in detail["items"]}
        self.assertEqual(terms["Depósito"], "€250.00 de depósito.")
        self.assertEqual(terms["Tarjeta"], "Por confirmar.")
        self.assertEqual(terms["Cargos locales adicionales"], "Por confirmar.")
        self.assertIn("19 dic. 2026", terms["Cancelación gratuita"])
        self.assertTrue(any(item["label"] == "Cancelación" for item in detail["evidence"]))
        self.assertTrue((audit / "daily.md").is_file())

    def test_sandbox_and_incidents_are_not_presented_as_production_recommendations(self):
        run = deepcopy(self.execution)
        run.update(mode="api_autorizada", environment="test.ean.com", status="incident")
        view, choices = summary_view(run)
        self.assertFalse(view["simulation"])
        self.assertTrue(view["test_environment"])
        self.assertEqual(choices, [])
        self.assertEqual(view["cards"], {})
        self.assertTrue(view["warnings"])

    def test_friendly_report_is_preserved_beside_audit(self):
        result = (self.folder / "resultado.md").read_text()
        self.assertIn("US$4.52", result)
        self.assertIn("simulación", result)
        self.assertIn("[Detalles técnicos para auditoría](daily.md)", result)
        self.assertNotIn("RATE-", result)
        self.assertIn("PASS_SIMULADO", html.unescape((self.folder / "daily.md").read_text()))

    def test_form_validates_locations_and_uses_airport_local_zone(self):
        form = {"pickup_airport": "VCE", "dropoff_airport": "VCE",
                "pickup_date": "2026-12-20", "dropoff_date": "2027-01-20",
                "pickup_time": "12:00", "dropoff_time": "11:00",
                "driver_age": 55, "country_code": "DO", "category": "suv"}
        request = form_request(form)
        self.assertEqual(request["itinerary"]["dropoff"]["date_time"], "2027-01-20T11:00:00+01:00")
        self.assertEqual(request["itinerary"]["driver_age"], 55)
        self.assertEqual(request["preferences"]["vehicle_categories"], ["suv"])
        self.assertEqual(request["source"]["country_code"], "DO")
        with self.assertRaises(ValueError):
            form_request({**form, "pickup_airport": "invalid"})
        with self.assertRaises(ValueError):
            form_request({**form, "pickup_date": "2027-03-28", "pickup_time": "02:30"})


if __name__ == "__main__":
    unittest.main()
