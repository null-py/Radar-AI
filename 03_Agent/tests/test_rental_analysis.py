import csv
import io
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from radar.itinerary_optimizer import optimize_itinerary
from radar.rental_analysis import run_csv_analysis
from radar.rental_evidence import normalize_capture
from radar.rental_price_history import price_history
from radar.rental_replacement import evaluate_replacement
from radar.source import read_json
from radar.web_scraper_csv import _observed_price


class RentalAnalysisTest(unittest.TestCase):
    def capture(self, total, timestamp, *, days=10, currency="USD", category="Compacto", duplicate=False):
        end = f"2026-12-{20 + days:02d}"
        url = (f"https://www.expedia.com/carsearch?pickupIATACode=VCE&dpln=4539222&d1=2026-12-20"
               f"&d2={end}&time1=1230PM&time2=1230PM")
        row = dict(web_scraper_start_url=url, web_scraper_order="1", capturado_en=timestamp,
                   precio_total_mostrado=f"{currency} {total}", plazas="5", transmision="Automatic",
                   categoria=category, modelo_anunciado="Fiat Panda o similar", arrendadora="Proveedor de prueba",
                   tarifa_id="confirmada-v1", recogida_sucursal="VCE", devolucion_sucursal="4539222",
                   impuestos_texto="Incluidos", cargos_texto="Sin cargos", pago_texto="Pay at pick-up",
                   cancelacion_texto="Free cancellation", cancelacion_limite="2026-12-19T12:30:00+01:00",
                   kilometraje_texto="Ilimitado", combustible_texto="Lleno a lleno", proteccion_texto="Básica")
        contents = io.StringIO()
        writer = csv.DictWriter(contents, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)
        if duplicate:
            writer.writerow({**row, "web_scraper_order": "2"})
        return contents.getvalue().encode()

    def test_extracts_only_explicit_totals_and_rejects_conflicts(self):
        sample = {"precio_texto_original": "The current price is $17",
                  "tarjeta_texto_original": "$17 per day$233 totalincludes taxes & fees"}
        price, state, evidence = _observed_price(sample)
        self.assertEqual((str(price[0]), price[1], state), ("233", "$", "observado"))
        self.assertEqual(evidence, [("tarjeta_texto_original", "$233 total")])
        self.assertEqual(_observed_price({"precio_texto_original": "The current price is $17"})[:2],
                         (None, "no_encontrado"))
        self.assertEqual(_observed_price({**sample, "precio_total_mostrado": "$234"})[:2],
                         (None, "contradictorio"))

    def test_price_changes_and_non_equivalence(self):
        rows = []
        for day, value in ((1, 248), (2, 218), (3, 230)):
            raw = self.capture(value, f"2026-12-0{day}T16:00:00Z", duplicate=True)
            offers, audit = normalize_capture(raw, source=f"test-{day}.csv")
            self.assertEqual(audit["duplicados"], 1)
            rows.extend(offers)
        for changes in ({"category": "SUV"}, {"currency": "EUR"}, {"days": 11}):
            offers, _ = normalize_capture(self.capture(100, "2026-12-04T16:00:00Z", **changes), source="otra.csv")
            rows.extend(offers)
        report = price_history(rows)
        changes = report["variaciones"]
        self.assertEqual([(row["diferencia"], row["variacion_pct"]) for row in changes],
                         [("-30", "-12.10"), ("12", "5.50")])
        self.assertEqual(len(report["pendientes"]), 3)
        self.assertFalse(report["marginales"])

    def test_daily_average_and_marginal_are_independent(self):
        stamp = "2026-12-01T16:00:00Z"
        rows = []
        for days, total in ((9, 223), (10, 248)):
            rows.extend(normalize_capture(self.capture(total, stamp, days=days), source="test.csv")[0])
        self.assertEqual(rows[1]["promedio_diario"], "24.80")
        self.assertEqual(price_history(rows)["marginales"][0]["costo_marginal_diario"], "25.00")

    def test_replacement_requires_evidence_and_confirmations(self):
        now = datetime(2026, 12, 2, 16, tzinfo=timezone.utc)
        common = dict(moneda="USD", inicio="2026-12-20T12:30:00+01:00", fin="2026-12-30T12:30:00+01:00",
                      recogida="VCE", devolucion="VCE", fuente="TEST")
        current = {**common, "id": "actual", "estado": "confirmada", "total": "500",
                   "cancelacion_gratuita": True, "cancelacion_limite": "2026-12-19T12:30:00+01:00",
                   "prepago_realizado": False}
        new = {**common, "id": "nueva", "total": "380", "disponible": True,
               "condiciones_equivalentes": True, "verificada_en": now.isoformat()}
        case = {"actual": current, "nueva": new, "cargos_adicionales": "0", "fuente_cargos": "TEST"}
        evaluated = evaluate_replacement(case, now)
        self.assertEqual(evaluated["ahorro_neto"], "120")
        self.assertFalse(evaluated["sustitucion_completada"])
        current["cancelacion_limite"] = "2026-12-01T12:30:00+01:00"
        self.assertIsNone(evaluate_replacement(case, now)["ahorro_neto"])
        current["penalizacion"] = "35"
        self.assertEqual(evaluate_replacement(case, now)["ahorro_neto"], "85")
        current["estado"] = "iniciada"
        self.assertEqual(evaluate_replacement(case, now)["estado"], "evaluar_devolucion_anticipada")
        new["verificada_en"] = "2026-12-01T12:30:00+01:00"
        self.assertIn("vigencia_nueva_oferta", evaluate_replacement(case, now)["pendientes"])

    def test_optimizer_supports_four_segments_with_verified_costs(self):
        path = Path(__file__).resolve().parents[1] / "fixtures" / "itinerario-sintetico.json"
        plan = read_json(path)
        endpoints = [plan["trip"]["start"], "2027-01-22T12:30:00+01:00", "2027-01-24T12:30:00+01:00",
                     "2027-01-26T12:30:00+01:00", plan["trip"]["end"]]
        baseline, sample = plan["offers"][:2]
        plan["offers"] = [baseline, *[{**sample, "id": f"ETAPA-{i}", "start": start, "end": end, "total": "70"}
                                      for i, (start, end) in enumerate(zip(endpoints, endpoints[1:]))]]
        link = plan["transitions"][0]
        plan["transitions"] = [{**link, "from": f"ETAPA-{i}", "to": f"ETAPA-{i+1}", "cost": "2"} for i in range(3)]
        result = optimize_itinerary(plan, include_candidates=True)
        self.assertEqual(result["balanced_split"]["total"], "286")
        self.assertEqual(result["balanced_split"]["change_count"], 3)
        self.assertEqual(result["net_savings"], "214")
        del plan["transitions"][1]["cost"]
        self.assertIsNone(optimize_itinerary(plan)["net_savings"])

    def test_run_preserves_original_and_identifies_old_duplicate_capture(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            raw = self.capture(248, "2026-12-01T16:00:00Z")
            source = root / "captura.csv"
            source.write_bytes(raw)
            time = datetime(2026, 12, 2, 16, tzinfo=timezone.utc)
            plan = {"trip": dict(start="2026-12-20T12:30:00+01:00", end="2026-12-30T12:30:00+01:00",
                                 pickup="VCE", dropoff="4539222", currency="USD", as_of=time.isoformat())}
            path, report = run_csv_analysis([source, source], plan, root / "salida", now=time)
            self.assertEqual(next((path / "01_RAW").iterdir()).read_bytes(), raw)
            self.assertEqual(report["fuentes"][1]["estado"], "archivo_duplicado")
            self.assertEqual(report["optimizacion"]["decision"], "sin_datos_suficientes")
            self.assertIsNone(report["optimizacion"]["net_savings"])
            with (path / "02_NORMALIZED" / "ofertas_normalizadas.csv").open(encoding="utf-8-sig") as f:
                self.assertIn('"vigencia": "caducado"', next(csv.DictReader(f))["estados"])

    def test_observed_symbol_routes_stay_within_one_capture_and_keep_each_segment_count(self):
        time = datetime(2026, 12, 2, 16, tzinfo=timezone.utc)
        stamp = time.isoformat()
        source_rows = []
        for start, end, price in ((20, 23, 70), (20, 21, 20), (21, 23, 20), (21, 22, 15), (22, 23, 15)):
            data = self.capture(price, stamp, days=end - 20, currency="$").decode().replace("$ ", "$")
            row = next(csv.DictReader(io.StringIO(data)))
            row["web_scraper_start_url"] = row["web_scraper_start_url"].replace("d1=2026-12-20", f"d1=2026-12-{start}")
            source_rows.append(row)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            sources = [root / "primera.csv", root / "segunda.csv"]
            for path, rows in zip(sources, (source_rows, [{**source_rows[-1], "precio_total_mostrado": "$1"}])):
                with path.open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
            plan = {"trip": dict(start="2026-12-20T12:30:00+01:00", end="2026-12-23T12:30:00+01:00",
                                 pickup="VCE", dropoff="4539222", currency="USD", as_of=stamp)}
            _, report = run_csv_analysis(sources, plan, root / "salida", now=time)
            comparison, = report["comparaciones_observadas"]
            self.assertEqual(comparison["unidad"], "$")
            self.assertEqual([(len(r["segments"]), r["observed_subtotal"]) for r in comparison["rutas"]],
                             [(1, "70"), (2, "40"), (3, "50")])
            self.assertEqual(comparison["rutas"][1]["diferencia_frente_a_continuo"], "30")
            self.assertIsNone(report["optimizacion"]["net_savings"])
