import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import parse_qs, urlsplit

from radar.expedia_sitemap import build_sitemap
from radar.optimizer import build_plan
from radar.source import read_json
from radar.web_scraper_csv import audit_export


class WebScraperCoverageTest(unittest.TestCase):
    def setUp(self):
        request = read_json(Path(__file__).resolve().parents[1] / "fixtures" / "expedia-solicitud.json")
        request["itinerary"]["pickup"]["date_time"] = "2026-12-20T12:30:00+01:00"
        request["itinerary"]["dropoff"]["date_time"] = "2027-01-20T12:30:00+01:00"
        self.plan = build_plan(request, datetime(2026, 12, 1, tzinfo=timezone.utc), require_driver_age=False)
        self.sitemap = build_sitemap(self.plan)

    def audit(self, rows):
        with TemporaryDirectory() as folder:
            csv_path = Path(folder) / "export.csv"
            with csv_path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(("web_scraper_start_url", "precio_total_mostrado", "plazas",
                                 "transmision", "cancelacion_texto", "web_scraper_order"))
                writer.writerows([*row, index] for index, row in enumerate(rows))
            return audit_export(csv_path, self.sitemap)

    def test_dates_are_contiguous_across_year_and_filters_precede_pagination(self):
        first = datetime(2026, 12, 21).date()
        actual = []
        for url in self.sitemap["startUrl"]:
            params = parse_qs(urlsplit(url).query)
            actual.append(params["d2"][0])
            for key, value in (("d1", "2026-12-20"), ("time1", "1230PM"), ("time2", "1230PM"),
                               ("selCap", "TWO_TO_FIVE"), ("selOpt", "AUTO_TRANSMISSION")):
                self.assertEqual(params[key], [value])
        self.assertEqual(actual, [(first + timedelta(days=i)).isoformat() for i in reversed(range(31))])
        cancellation, pagination, *_ = self.sitemap["selectors"]
        self.assertEqual(cancellation["clickType"], "clickOnce")
        self.assertIn("Cancelación gratuita", cancellation["clickElementSelector"])
        self.assertEqual(pagination["parentSelectors"], [cancellation["id"]])
        self.assertEqual(pagination["clickType"], "clickMore")

    def test_scroll_sitemap_preserves_periods_and_scopes_fields_to_cards(self):
        sitemap = build_sitemap(self.plan, infinite_scroll=True)
        self.assertEqual(sitemap["startUrl"], self.sitemap["startUrl"])
        self.assertNotEqual(sitemap["_id"], self.sitemap["_id"])
        cancellation, pagination, cards, *fields = sitemap["selectors"]
        self.assertEqual(pagination["type"], "SelectorPagination")
        self.assertEqual(pagination["paginationType"], "clickMore")
        self.assertIn("paginationShowMoreBtn", pagination["selector"])
        self.assertTrue(all(":visible" in part and ":not(:disabled)" in part
                            for part in pagination["selector"].split(", ")))
        self.assertEqual(pagination["parentSelectors"], [cancellation["id"], pagination["id"]])
        self.assertEqual(cards["parentSelectors"], [pagination["id"]])
        self.assertEqual(cards["type"], "SelectorElement")
        self.assertTrue(cards["scroll"])
        self.assertTrue(cards["multiple"])
        self.assertEqual(cards["elementLimit"], 0)
        self.assertTrue(all(field["parentSelectors"] == [cards["id"]] for field in fields))
        self.assertTrue({"tarjeta_texto_original", "url_oferta"} <= {field["id"] for field in fields})

    def test_requires_each_date_and_does_not_count_blank_or_unfiltered_rows(self):
        expected = [
            [url, "Total: $123", "5", "Automático", "Cancelación gratuita"]
            for url in self.sitemap["startUrl"]
        ]
        self.assertTrue(self.audit(expected)["completo"])
        partial = self.audit([expected[-2], expected[-1]])
        self.assertEqual(partial["con_precio"], 2)
        self.assertEqual(len(partial["pendientes"]), 29)
        self.assertEqual(partial["pendientes"][0]["estado"], "sin_filas_exportadas")
        self.assertFalse(partial["completo"])

        expected[0][1] = ""
        expected[1][2] = "7"
        expected[2][4] = "No reembolsable"
        expected[3][3] = "Estándar"
        bad = self.audit(expected)
        self.assertEqual([row["estado"] for row in bad["pendientes"]],
                         ["sin_total_legible"] + ["filtros_sin_confirmar"] * 3)
        self.assertEqual(bad["filas_sin_filtros_confirmados"], 3)

    def test_same_dates_without_requested_query_filters_do_not_count(self):
        url = self.sitemap["startUrl"][0].replace("TWO_TO_FIVE", "SIX_OR_MORE")
        result = self.audit([[url, "$123", "5", "Automático", "Cancelación gratuita"]])
        self.assertEqual(result["con_precio"], 0)
        self.assertEqual(result["urls_fuera_del_sitemap"], 1)
        self.assertFalse(result["completo"])

    def test_counts_cards_per_interval_without_counting_pagination_duplicates(self):
        first, second = self.sitemap["startUrl"][-1:-3:-1]
        offer = [first, "$123", "5", "Automático", "Cancelación gratuita"]
        result = self.audit([offer, offer, [second, "", "", "", ""]])
        self.assertEqual(result["tarjetas_sin_duplicados_exactos"], 1)
        self.assertEqual(result["filas_exportadas"], 3)
        first_period, second_period, *_ = result["periodos"]
        self.assertEqual(first_period["tarjetas_exportadas"], 2)
        self.assertEqual(first_period["tarjetas_sin_duplicados_exactos"], 1)
        self.assertEqual(second_period["estado"], "sin_filas_exportadas")
        self.assertEqual(second_period["tarjetas_exportadas"], 0)
