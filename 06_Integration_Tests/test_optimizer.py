import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from radar.agent import ROOT
from radar.optimizer import build_plan, run_optimization
from radar.optimizer_demo import demo_provider
from radar.providers.base import ProviderError
from radar.report import save
from radar.source import read_json

FIXTURES = ROOT / "03_Agent" / "fixtures"
NOW = datetime(2026, 11, 25, 21, tzinfo=timezone.utc)


class OptimizerTests(unittest.TestCase):
    def setUp(self):
        self.request = read_json(FIXTURES / "test-opt-001.json")
        self.request["itinerary"]["driver_age"] = 40
        self.request["source"]["country_code"] = "US"
        self.fixture = read_json(FIXTURES / "expedia-detalle-sintetico.json")

    def plan(self):
        return build_plan(self.request, NOW)

    def demo(self):
        return demo_provider(self.fixture, lambda: NOW)

    def test_fixed_pickup_year_boundary_and_unique_searches(self):
        plan = self.plan()
        normalized = plan["request"]
        rows = plan["combinations"]
        self.assertEqual(len(rows), 31)
        self.assertEqual(len({row["combination_id"] for row in rows}), 31)
        self.assertEqual(rows[0]["request"]["itinerary"]["dropoff"]["date_time"], "2026-12-21T12:00:00+01:00")
        self.assertEqual(rows[-1]["request"]["itinerary"]["dropoff"]["date_time"], "2027-01-20T12:00:00+01:00")
        self.assertIn("2027-01-01T12:00:00+01:00",
                      [row["request"]["itinerary"]["dropoff"]["date_time"] for row in rows])
        for row in rows:
            self.assertEqual(row["request"]["search_id"], row["combination_id"])
            check = deepcopy(row["request"])
            check["search_id"] = normalized["search_id"]
            check["itinerary"]["dropoff"]["date_time"] = normalized["itinerary"]["dropoff"]["date_time"]
            self.assertEqual(check, normalized)

    def test_elapsed_seconds_across_daylight_saving(self):
        itinerary = self.request["itinerary"]
        itinerary["pickup"]["date_time"] = "2027-03-27T12:00:00+01:00"
        itinerary["dropoff"]["date_time"] = "2027-03-29T12:00:00+02:00"
        results = self.plan()["combinations"]
        self.assertEqual([int(row["duration_seconds"]) for row in results], [23 * 3600, 47 * 3600])
        self.assertEqual(results[0]["request"]["itinerary"]["dropoff"]["date_time"], "2027-03-28T12:00:00+02:00")

    def test_expedia_protocol_can_start_on_december_30(self):
        self.request = read_json(FIXTURES / "test-opt-001-expedia.json")
        preview = build_plan(self.request, NOW, require_driver_age=False)
        with self.assertRaisesRegex(ValueError, "edad real"):
            self.plan()
        self.request["itinerary"]["driver_age"] = 40
        self.request["source"]["country_code"] = "US"
        run = run_optimization(self.plan(), self.demo, lambda _, row: row["execution_id"],
                               demo=True, utc_now=lambda: NOW)
        self.assertEqual(len(preview["combinations"]), 22)
        self.assertEqual(run["coverage"]["complete"], 22)
        self.assertEqual(run["queries"]["availability"], 22)
        self.assertEqual(run["periods"][0]["dropoff"], "2026-12-30T12:00:00+01:00")
        self.assertEqual(run["periods"][-1]["dropoff"], "2027-01-20T12:00:00+01:00")
        self.assertEqual(run["rankings"]["by_increment"][0]["marginal_daily"], "0.4545")
        self.request["optimization"]["earliest_dropoff_date"] = "2027-01-21"
        with self.assertRaisesRegex(ValueError, "primera devolución"):
            self.plan()

    def test_invalid_range_and_missing_required_age(self):
        itinerary = self.request["itinerary"]
        for age in (None, 29, 71):
            itinerary["driver_age"] = age
            with self.assertRaisesRegex(ValueError, "edad real"):
                self.plan()
        itinerary["driver_age"] = 40
        itinerary["dropoff"]["date_time"] = "2027-01-21T12:00:00+01:00"
        with self.assertRaisesRegex(ValueError, "31 fechas"):
            self.plan()

    def test_synthetic_full_run_and_audit(self):
        self.request["optimization"]["needed_days"] = 20
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def archive(execution, record):
                path = save(record, root / "Combinaciones" / execution)
                return "../../" + str(path.relative_to(root))

            run = run_optimization(self.plan(), self.demo, archive, demo=True, utc_now=lambda: NOW)
            report = save(run, root)
            self.assertEqual(run["coverage"], {"planned": 31, "processed": 31, "complete": 31})
            self.assertEqual(run["queries"], {"availability": 31, "details": 6, "retries": 0})
            self.assertEqual(run["duplicates_skipped"], 1)
            self.assertEqual(run["counts"], {"VERIFICADA": 3, "PENDIENTE": 1, "DESCARTADA": 2})
            self.assertEqual(run["periods"][0]["offers_found"], 0)
            for period in run["periods"]:
                record = read_json(report / period["record"] / "execution.json")
                self.assertEqual(record["input"]["search_id"], period["combination_id"])
            january10 = run["periods"][20]
            details = read_json(report / january10["record"] / "execution.json")
            self.assertEqual(len({item["rate_id"] for item in details["offers"]}), 2)
            self.assertEqual({item["status"] for item in details["offers"]}, {"VERIFICADA", "DESCARTADA"})
            premium = next(item for item in details["offers"] if item["status"] == "VERIFICADA")
            self.assertEqual(premium["checks"]["age"]["state"], "cumple")
            self.assertIn("31/31", (report / "daily.md").read_text())
        comparisons = run["rankings"]
        self.assertEqual([row["total"] for row in comparisons["by_total"]], ["90.00", "95.00", "160.00"])
        self.assertEqual(comparisons["by_daily"][0]["average_daily"], "4.5238")
        step = comparisons["by_increment"][0]
        self.assertEqual((step["price_difference"], step["additional_days"], step["marginal_daily"]),
                         ("5.00", "11.0000", "0.4545"))
        self.assertEqual(comparisons["by_increment"][1]["marginal_daily"], "6.5000")
        self.assertEqual(comparisons["context"]["total"], "95.00")

    def test_provider_incident_leaves_remaining_periods_unqueried(self):
        plan = self.plan()

        class Faulty:
            def __init__(self, provider):
                self.provider = provider
                self.calls = 0

            def capture(self, request):
                self.calls += 1
                if self.calls == 2:
                    raise ProviderError("rapid_http_429", stop=True)
                return self.provider.capture(request)

        provider = Faulty(self.demo())
        run = run_optimization(plan, lambda: provider, lambda _, record: record["execution_id"],
                               demo=True, utc_now=lambda: NOW)
        self.assertEqual(provider.calls, 2)
        self.assertEqual(run["status"], "incident")
        self.assertEqual(run["coverage"], {"planned": 31, "processed": 2, "complete": 1})
        self.assertEqual(run["periods"][2]["status"], "not_run")
        self.assertEqual(run["errors"][0]["detail"], "rapid_http_429")

    def test_global_budget_stops_before_another_query(self):
        plan = self.plan()
        plan["max_duration_seconds"] = 1
        ticks = iter((0, 1, 1))
        run = run_optimization(plan, self.demo, lambda _, record: record["execution_id"],
                               demo=True, utc_now=lambda: NOW, clock=lambda: next(ticks))
        self.assertEqual(run["status"], "partial")
        self.assertEqual(run["coverage"]["processed"], 0)

    def test_expired_commercial_terms_are_removed_from_the_rankings(self):
        checkpoints = [NOW]

        def archive(_, record):
            if record["input"]["itinerary"]["dropoff"]["date_time"].startswith("2027-01-20"):
                checkpoints[0] = datetime(2026, 11, 25, 21, 31, tzinfo=timezone.utc)
            return record["execution_id"]

        run = run_optimization(self.plan(), self.demo, archive, demo=True, utc_now=lambda: checkpoints[0])
        self.assertEqual(run["excluded_after_expiry"], 3)
        self.assertEqual(run["rankings"]["by_total"], [])
        self.assertEqual(run["status"], "partial")


if __name__ == "__main__":
    unittest.main()
