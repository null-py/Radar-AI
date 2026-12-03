"""Build a Web Scraper job from Radar's fixed-pickup date plan."""

from urllib.parse import urlencode

from .model import instant


_MORE_BUTTON = "button:not(:disabled):not([aria-disabled='true']):visible"
_MORE_SELECTOR = ", ".join(_MORE_BUTTON + match for match in (
    "#paginationShowMoreBtn",
    "[aria-label='Cargar más resultados']",
    "[aria-label='Mostrar más autos']",
    ":contains('Mostrar más')",
    "[aria-label='Load more results']",
    "[aria-label='Show more cars']",
    ":contains('Show more')",
))
_VENDORS = (
    "alamo rent a car", "avis", "budget", "dollar rent a car",
    "europcar", "hertz", "sixt", "thrifty car rental",
)


def _url(itinerary):
    pickup, dropoff = (instant(itinerary[key]["date_time"]) for key in ("pickup", "dropoff"))

    def clock(value):
        return f"{value.hour % 12 or 12}{value.minute:02d}{'AM' if value.hour < 12 else 'PM'}"

    query = {
        "locn": "Venecia, Italia (VCE-Marco Polo)",
        "pickupIATACode": "VCE",
        "olat": "45.504621",
        "olon": "12.340189",
        "dpln": itinerary["dropoff"]["location_id"],
        "d1": pickup.date().isoformat(), "d2": dropoff.date().isoformat(),
        "date1": pickup.strftime("%m/%d/%Y"), "date2": dropoff.strftime("%m/%d/%Y"),
        "time1": clock(pickup), "time2": clock(dropoff),
        "sort": "TOTAL_PRICE_LOW_TO_HIGH",
        "selPageIndex": "0", "selCap": "TWO_TO_FIVE", "selOpt": "AUTO_TRANSMISSION",
        "selCan": "FREE_CANCELLATION", "selVen": _VENDORS,
    }
    return "https://www.expedia.com/carsearch?" + urlencode(query, doseq=True)


def build_sitemap(plan, *, infinite_scroll=False):
    itineraries = [item["request"]["itinerary"] for item in plan["combinations"]]
    start = itineraries[0]["dropoff"]["date_time"][:10]
    end = itineraries[-1]["dropoff"]["date_time"][:10]
    selectors = [
        {"id": "filtro_cancelacion_gratuita", "type": "SelectorElementClick", "selector": "body",
         "clickElementSelector": (
             "input[type='checkbox'][aria-label^='Política de cancelación: Cancelación gratuita']:not(:checked), "
             "[role='checkbox'][aria-label^='Política de cancelación: Cancelación gratuita'][aria-checked='false'], "
             "label:contains('Cancelación gratuita') input[type='checkbox']:not(:checked), "
             "input[type='checkbox'][aria-label^='Cancellation policy: Free cancellation']:not(:checked), "
             "[role='checkbox'][aria-label^='Cancellation policy: Free cancellation'][aria-checked='false'], "
             "label:contains('Free cancellation') input[type='checkbox']:not(:checked)"),
         "clickType": "clickOnce", "clickActionType": "real", "clickElementUniquenessType": "uniqueCSSSelector",
         "delay": 2500, "discardInitialElements": "discard-when-click-element-exists", "multiple": False,
         "parentSelectors": ["_root"]},
        {"id": "tarifa", "type": "SelectorElementClick",
         "selector": 'li.offer-card-desktop, div.uitk-card:has(a.uitk-card-link[href*="/carsearch/details"])',
         "clickElementSelector": _MORE_SELECTOR,
         "clickType": "clickMore", "clickActionType": "real",
         "clickElementUniquenessType": "uniqueCSSSelector", "delay": 5000,
         "discardInitialElements": "do-not-discard", "multiple": True,
         "parentSelectors": ["filtro_cancelacion_gratuita"]},
    ]
    if infinite_scroll:
        cards = selectors[1]
        pagination = {
            "id": "mostrar_mas", "type": "SelectorPagination", "paginationType": "clickMore",
            "selector": cards["clickElementSelector"],
            "parentSelectors": [*cards["parentSelectors"], "mostrar_mas"],
        }
        selectors[1:] = [pagination, {
            "id": cards["id"], "type": "SelectorElement", "selector": cards["selector"],
            "multiple": True, "scroll": True, "elementLimit": 0,
            "parentSelectors": [pagination["id"]],
        }]
    for name, selector in (
        ("categoria", "h3"), ("modelo_anunciado", "div.uitk-spacing-margin-blockend-one"),
        ("precio_total_mostrado", "span.total-price, div.uitk-type-end:contains('Total:')"),
        ("precio_diario_anunciado", "span.per-day-price, div.is-visually-hidden:contains('El precio actual') + span"),
        ("precio_texto_original", ".total-price-container span.is-visually-hidden, div.is-visually-hidden:contains('El precio actual')"),
        ("plazas", "span.uitk-spacing[aria-hidden='true'], div.truncate-lines-2:first"),
        ("transmision", "span.uitk-spacing:contains('Automático'), span.uitk-spacing:contains('Estándar'), div.truncate-lines-2:contains('Automático'), div.truncate-lines-2:contains('Estándar')"),
        ("recogida_texto", "#location-text, div.uitk-spacing-padding-blockstart-half:contains('terminal'), div.uitk-spacing-padding-blockstart-half:contains('traslado')"),
        ("kilometraje_texto", "div.truncate-lines-2:contains('ilimitado'), span.uitk-spacing:contains('ilimitado')"),
        ("pago_texto", "div.uitk-type-start:contains('Paga al recoger'), div.uitk-type-start:contains('Paga hoy'), span.uitk-text:contains('Paga al recoger'), span.uitk-text:contains('Paga hoy')"),
        ("cancelacion_texto", "button[aria-label*='Cancelación gratuita'], .uitk-type-start:contains('Cancelación gratuita'), span.uitk-text:contains('Cancelación gratuita')"),
        ("tarjeta_texto_original", "_parent_"),
    ):
        selectors.append({"id": name, "type": "SelectorText", "selector": selector,
                          "multipleType": "singleColumn", "parentSelectors": ["tarifa"]})
    selectors.append({"id": "arrendadora", "type": "SelectorElementAttribute",
                      "selector": "img[alt][src*='/cars/logos/']", "extractAttribute": "alt",
                      "multipleType": "singleColumn", "parentSelectors": ["tarifa"]})
    for name, selector in (
        ("plazas_etiqueta", "[aria-label$=' pasajeros'], [aria-label$=' passengers']"),
        ("puertas_etiqueta", "[aria-label$=' puertas'], [aria-label$=' doors']"),
        ("equipaje_etiqueta", "[aria-label$=' maletas'], [aria-label$=' bags']"),
    ):
        selectors.append({"id": name, "type": "SelectorElementAttribute", "selector": selector,
                          "extractAttribute": "aria-label", "multipleType": "singleColumn",
                          "parentSelectors": ["tarifa"]})
    selectors.append({"id": "url_oferta", "type": "SelectorElementAttribute",
                      "selector": 'a[href*="/carsearch/details"]', "extractAttribute": "href",
                      "multipleType": "singleColumn", "parentSelectors": ["tarifa"]})
    suffix = "-mostrar-mas-scroll" if infinite_scroll else ""
    # Web Scraper opens the last queued start URL first.
    return {"_id": f"expedia-vce-{start}-a-{end}-filtros{suffix}-cronologico",
            "startUrl": [_url(item) for item in reversed(itineraries)],
            "selectors": selectors}
