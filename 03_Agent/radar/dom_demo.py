from html import escape

PERIODS = {
    "10": ("2026-12-30", "90.00", "9.00"),
    "21": ("2027-01-10", "95.00", "4.52"),
    "31": ("2027-01-20", "160.00", "5.16"),
}


def label(name, value):
    return f"<p><strong>{escape(name)}:</strong> {escape(value)}</p>"


def card(provider, vehicle, total, daily, *, payment=None):
    rows = [
        ("Proveedor", provider), ("Vehículo", vehicle), ("Categoría", "Compacto"),
        ("Transmisión", "Automática"), ("Pasajeros", "5"), ("Equipaje", "2 maletas"),
        ("Aire acondicionado", "Sí"), ("Precio total", f"{total} USD"),
        ("Precio diario", f"{daily} USD"), ("Impuestos", "Incluidos"),
        ("Cancelación", "Gratuita hasta 2026-12-19T12:00:00+01:00"),
        ("Disponibilidad", "Disponible"), ("Depósito", "250 EUR"),
        ("Kilometraje", "Ilimitado"), ("Combustible", "Lleno a lleno"),
    ]
    if payment:
        rows.append(("Pago", payment))
    return (
        '<article data-radar-offer><h2>' + escape(vehicle) + '</h2>'
        + ''.join(label(name, value) for name, value in rows)
        + '<template><p>Control de prueba fuera del DOM visible</p></template>'
        + '<p hidden>Cargo oculto de prueba</p></article>'
    )


def demo_page(period):
    dropoff, total, daily = PERIODS[period]
    search = {
        "Lugar de recogida": "Venecia Marco Polo (VCE)",
        "Lugar de devolución": "Venecia Marco Polo (VCE)",
        "Recogida": "2026-12-20T12:00:00+01:00",
        "Devolución": f"{dropoff}T12:00:00+01:00",
        "Moneda": "USD",
        "Duración": f"{period} días",
    }
    links = "".join(
        f'<a href="?period={days}"' + (' aria-current="page"' if days == period else '')
        + f'>{days} días</a>' for days in PERIODS
    )
    return f"""<!doctype html>
<html lang="es">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Radar AI · Alquileres de prueba</title>
<style>
  * {{ box-sizing: border-box }}
  body {{ margin: 0 auto; padding: 36px 24px; max-width: 850px; background: #f7f6f0;
          color: #172c24; font: 16px/1.5 system-ui, sans-serif }}
  h1, h2 {{ font-family: Georgia, serif; font-weight: 400; line-height: 1.1 }}
  h1 {{ font-size: 38px }}
  nav {{ display: flex; flex-wrap: wrap; gap: 9px; margin: 19px 0 }}
  a, article {{ border: 1px solid #ccd2c8; border-radius: 9px; background: #fffefa }}
  a {{ color: inherit; padding: 7px 13px }}
  a[aria-current] {{ color: white; background: #173c30 }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; margin-top: 18px }}
  article {{ padding: 17px }}
  p {{ margin: 4px 0 }}
</style>
<main data-radar-demo>
  <h1>Autos en Venecia Marco Polo</h1>
  <p>Datos ficticios. Abre Radar AI y pulsa «Enviar página» en cada período que quieras comparar.</p>
  <nav aria-label="Período de alquiler">{links}</nav>
  <section data-radar-search aria-label="Datos de la búsqueda">
    {''.join(label(name, value) for name, value in search.items())}
  </section>
  <div class="cards">
    {card("Avis", "Compacto automático", total, daily, payment="Pago al recoger, sin prepago obligatorio")}
    {card("Proveedor alternativo", "Compacto de prueba", "81.00", f"{81 / int(period):.2f}")}
  </div>
</main>
"""
