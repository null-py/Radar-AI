const NAMES = { ktemia: "Ktemia", octotrip: "OctoTrip", cheapcarrent: "CheapCarRent" };
const STATES = {
  ok: "Respondió",
  no_results: "Sin resultados",
  not_configured: "Falta configurar la clave",
  unavailable: "Fuente no disponible",
  incompatible: "Itinerario incompatible",
};
const REASONS = {
  only_noon: "Solo admite las 12:00.",
  only_eur_preview: "Su vista previa usa EUR.",
  airport_not_supported: "La fuente no admite este aeropuerto.",
  maximum_30_days: "Admite hasta 30 días.",
  rate_limit: "Se alcanzó el límite de solicitudes.",
  access_rejected: "La fuente rechazó el acceso.",
  market_required: "Selecciona un país de venta.",
  half_hour_times_only: "Admite horas en punto o a la media.",
  timeout: "Agotó el tiempo de espera.",
};
const LIMIT = 6;

function render(container, result) {
  container.replaceChildren();
  for (const source of result.sources) {
    const details = document.createElement("details");
    const title = document.createElement("summary");
    const coverage = source.coverage === "partial" ? " · Cobertura parcial" : "";
    title.textContent = `${NAMES[source.source]} · ${STATES[source.status] ?? source.status}${coverage}`;
    details.append(title);
    details.open = source.offers.length > 0;
    const note = document.createElement("p");
    const usable = source.offers.filter(offer => offer.verification === "pendiente");
    note.textContent = REASONS[source.reason] ?? (
      `${source.returned} tarifas · ${usable.length} pendientes · ${source.returned - usable.length} descartadas`
    );
    details.append(note);
    if (source.offers.length) {
      const offers = document.createElement("ol");
      for (const row of source.offers.slice(0, LIMIT)) {
        const item = document.createElement("li");
        const price = row.total ? `${row.total.currency} ${row.total.amount}` : "Precio pendiente";
        item.textContent = `${row.seller || "Vendedor pendiente"} · ${row.vehicle || "Vehículo pendiente"} · ${price} · ${row.verification}`;
        offers.append(item);
      }
      details.append(offers);
    }
    container.append(details);
  }
  const copy = document.createElement("button");
  copy.type = "button";
  copy.textContent = "Copiar referencia para el chat";
  copy.addEventListener("click", async () => {
    const reference = `Radar, revisa los resultados de ${result.record}`;
    try {
      await navigator.clipboard.writeText(reference);
      copy.textContent = "Referencia copiada";
    } catch {
      const field = document.createElement("textarea");
      field.readOnly = true;
      field.value = reference;
      field.setAttribute("aria-label", "Referencia para el chat");
      copy.replaceWith(field);
      field.select();
    }
  });
  container.append(copy);
}

export async function initRentalSearch(request) {
  const form = document.querySelector("#rental-search-form");
  const button = document.querySelector("#rental-search-button");
  const status = document.querySelector("#rental-search-status");
  const result = document.querySelector("#rental-search-results");
  try {
    await request("/health");
    button.disabled = false;
  } catch {
    status.textContent = "Radar local está desconectado.";
    return;
  }
  form.addEventListener("submit", async event => {
    event.preventDefault();
    button.disabled = true;
    status.textContent = "Consultando fuentes…";
    result.replaceChildren();
    try {
      const query = Object.fromEntries(new FormData(form));
      for (const code of ["airport", "currency", "market"]) query[code] = query[code].trim().toUpperCase();
      query.market ||= null;
      query.timezone = query.timezone.trim() || null;
      query.driver_age = query.driver_age === "" ? null : Number(query.driver_age);
      const record = await request("/rental-sources/search", "POST", query, 42000);
      status.textContent = "Búsqueda guardada. Revisa el resultado por fuente.";
      render(result, record);
    } catch (error) {
      status.textContent = error.status ? error.message : "No se pudo completar la búsqueda.";
    } finally {
      button.disabled = false;
    }
  });
}
