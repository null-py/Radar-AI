from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import unittest

from radar.itinerary_optimizer import optimize_itinerary
from radar.itinerary_rapid import interval_plan
from radar.itinerary_report import render_itinerary
from radar.source import read_json


class ItineraryOptimizerTest(unittest.TestCase):
    def setUp(self):
        self.plan = read_json(Path(__file__).resolve().parents[1] / "fixtures" / "itinerario-sintetico.json")

    def run_plan(self):
        return optimize_itinerary(self.plan)

    def test_report_displays_only_actual_cost_and_savings(self):
        result = self.run_plan()
        self.assertEqual(result["decision"], "recomendado")
        self.assertEqual(result["net_savings"], "200")
        self.assertEqual(result["balanced_split"]["total"], "300")
        self.assertEqual(result["savings_percent"], "40.00")
        for obsolete in ("decision_cost", "comfort_adjustment", "comfort_penalty", "comfort_weight"):
            self.assertNotIn(obsolete, repr(result))
        report = render_itinerary(result)
        for value in ("USD 500", "USD 300", "USD 200 (40 %)", "Un cambio", "25/01/2027", "VCE-terminal"):
            self.assertIn(value, report)

    def test_keeps_pricier_faster_path_through_a_shared_segment(self):
        first, second = self.plan["offers"][1:]
        first["end"] = second["start"] = "2027-01-23T12:30:00+01:00"
        second["cancellation_deadline"] = "2027-01-22T12:30:00+01:00"
        first["total"], second["total"] = "104", "100"
        second["end"] = "2027-01-26T12:30:00+01:00"
        alternative = {**first, "id": "AHORRO", "total": "100", "end": "2027-01-23T13:00:00+01:00"}
        last = {**second, "id": "FINAL", "start": second["end"], "end": self.plan["trip"]["end"],
                "total": "100"}
        self.plan["offers"].extend((alternative, last))
        link = self.plan["transitions"][0]
        self.plan["transitions"].extend((
            {**link, "from": "AHORRO", "minutes": 30},
            {**link, "from": "TRAMO-2", "to": "FINAL"},
        ))
        result = self.run_plan()
        self.assertEqual(result["decision"], "recomendado")
        self.assertEqual([item["id"] for item in result["balanced_split"]["segments"]],
                         ["TRAMO-1", "TRAMO-2", "FINAL"])
        self.assertEqual(result["net_savings"], "196")
        self.assertEqual(result["cheapest_split"]["total"], "300")
        self.assertIn("menos tiempo", result["explanation"])
        self.plan["balanced"]["minimum_savings"] = "198"
        result = self.run_plan()
        self.assertEqual(result["balanced_split"]["transition_minutes"], 30)
        self.assertEqual(result["net_savings"], "200")

    def test_fewer_changes_win_only_within_the_savings_tolerance(self):
        first = self.plan["offers"][1]
        junction = "2027-01-23T12:30:00+01:00"
        self.plan["offers"].extend((
            {**first, "id": "A", "end": junction, "total": "120"},
            {**first, "id": "B", "start": junction, "total": "75"},
        ))
        link = self.plan["transitions"][0]
        self.plan["transitions"].extend(({**link, "from": "A", "to": "B"}, {**link, "from": "B"}))
        result = self.run_plan()
        self.assertEqual(result["balanced_split"]["change_count"], 1)
        self.assertEqual(result["cheapest_split"]["total"], "295")
        self.assertIn("menos cambios", result["explanation"])
        self.plan["balanced"]["savings_tolerance"] = "4"
        self.assertEqual(self.run_plan()["balanced_split"]["change_count"], 2)

    def test_missing_cost_or_unconfirmed_terms_cannot_make_a_route_viable(self):
        del self.plan["transitions"][0]["cost"]
        result = self.run_plan()
        self.assertIsNone(result["balanced_split"])
        self.assertEqual(result["discovery"]["split_status"], "encontrada")
        self.assertIsNone(result["net_savings"])
        self.assertEqual(result["transition_exclusions"], {"transicion_pendiente": 1})
        del self.plan["offers"][0]["cancellation_deadline"]
        result = self.run_plan()
        self.assertEqual(result["decision"], "evaluar")
        self.assertIsNone(result["single_vehicle"])

    def test_missing_suffix_becomes_a_rapid_search_without_provider_restrictions(self):
        self.plan["offers"].pop()
        self.plan["transitions"].clear()
        trip = self.plan["trip"]
        trip["pickup"] = trip["dropoff"] = "4539222"
        for offer in self.plan["offers"]:
            offer["pickup"] = offer["dropoff"] = "4539222"
        result = self.run_plan()
        discovery = result["discovery"]
        self.assertEqual(discovery["split_status"], "parcialmente_encontrada")
        self.assertEqual(discovery["missing_continuations"][0]["partial_route"]["observed_subtotal"], "200")
        self.assertIsNone(result["net_savings"])
        template = read_json(Path(__file__).resolve().parents[1] / "fixtures" / "expedia-solicitud.json")
        template["source"]["country_code"] = "US"
        template["itinerary"]["driver_age"] = 40
        template["itinerary"]["pickup"]["date_time"] = trip["start"]
        template["itinerary"]["dropoff"]["date_time"] = trip["end"]
        now = datetime(2026, 12, 1, 17, 30, tzinfo=timezone.utc)
        plan = interval_plan(trip, discovery, [], template, now, 1)
        query = plan["combinations"][0]["request"]
        self.assertEqual(query["itinerary"]["pickup"]["date_time"], "2027-01-25T12:30:00+01:00")
        self.assertEqual(query["itinerary"]["dropoff"]["date_time"], trip["end"])
        self.assertTrue(query["preferences"]["allow_other_companies"])
        self.assertEqual(query["preferences"]["vehicle_categories"], ["any"])

    def test_explicitly_incompatible_handoff_is_not_a_found_route(self):
        self.plan["transitions"][0]["feasible"] = False
        result = self.run_plan()
        self.assertIsNone(result["discovery"]["observed_split"])
        self.assertEqual(result["discovery"]["split_status"], "parcialmente_encontrada")

    def test_normalizes_instants_and_rejects_uncovered_intervals(self):
        self.plan["offers"][2]["start"] = "2027-01-25T11:30:00+00:00"
        self.assertEqual(self.run_plan()["decision"], "recomendado")
        self.plan["offers"][2]["start"] = "2027-01-25T13:30:00+01:00"
        self.assertIsNone(self.run_plan()["balanced_split"])
        self.plan["balanced"]["max_gap_minutes"] = 60
        self.plan["transitions"][0]["gap_accepted"] = True
        self.plan["transitions"][0]["minutes"] = 60
        self.assertEqual(self.run_plan()["transition_exclusions"], {"intervalo_sin_auto": 1})
        self.plan["offers"][2]["start"] = "2027-01-25T11:30:00+01:00"
        self.assertEqual(self.run_plan()["decision"], "recomendado")
        self.plan["transitions"][0]["minutes"] = 61
        self.assertEqual(self.run_plan()["transition_exclusions"], {"tiempo_de_transicion_insuficiente": 1})

    def test_input_order_and_exact_duplicates_do_not_change_the_result(self):
        expected = self.run_plan()
        self.plan["offers"].reverse()
        self.plan["offers"].append(deepcopy(self.plan["offers"][0]))
        self.assertEqual(self.run_plan(), expected)

    def test_real_transfer_expense_counts_and_legacy_comfort_fields_are_ignored(self):
        self.plan["transitions"][0]["cost"] = "12"
        expected = self.run_plan()
        self.assertEqual(expected["balanced_split"]["total"], "312")
        self.assertEqual(expected["net_savings"], "188")
        self.plan["balanced"]["comfort_weight"] = "100"
        self.plan["transitions"][0]["comfort_penalty"] = "1000"
        self.assertEqual(self.run_plan(), expected)

    def test_minimum_savings_require_both_amount_and_percentage(self):
        self.plan["offers"][2]["total"] = "285"
        self.assertEqual(self.run_plan()["decision"], "un_solo_vehiculo")
        self.plan["offers"][2]["total"] = "270"
        self.assertEqual(self.run_plan()["decision"], "evaluar")
        self.plan["offers"][2]["total"] = "250"
        self.assertEqual(self.run_plan()["decision"], "recomendado")
        self.plan["offers"][0]["total"] = "100"
        self.plan["offers"][1]["total"] = "40"
        self.plan["offers"][2]["total"] = "41"
        self.assertEqual(self.run_plan()["decision"], "evaluar")
        self.plan["offers"][2]["total"] = "40"
        self.assertEqual(self.run_plan()["decision"], "recomendado")

    def test_active_rental_requires_separate_early_return_terms(self):
        self.plan["trip"]["state"] = "active"
        with self.assertRaisesRegex(ValueError, "devolución anticipada"):
            self.run_plan()
