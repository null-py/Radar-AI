import { captureVisibleResults } from "./capture.js";

const base = "http://127.0.0.1:8766";
const demoPath = "/radar-demo";
const publicHosts = ["https://www.fueleconomy.gov", "https://fueleconomy.gov"];
const supportedPage = "Abre una ficha pública de FuelEconomy.gov o la página local de prueba.";
const elements = Object.fromEntries(
  [...document.querySelectorAll("[id]")].map(element => [element.id, element])
);
const shortDate = new Intl.DateTimeFormat("es", { day: "numeric", month: "short", timeZone: "UTC" });
const captureDate = new Intl.DateTimeFormat("es", { dateStyle: "short", timeStyle: "short" });
let sessionId, session, connected = false, busy = false;
let retryCapture;

async function request(path, method = "GET", data) {
  const headers = { "X-Radar-Client": "chrome-extension" };
  if (data) headers["Content-Type"] = "application/json";
  const response = await fetch(base + path, {
    method,
    headers,
    body: data ? JSON.stringify(data) : undefined,
    signal: AbortSignal.timeout(8000),
  });
  const body = await response.json();
  if (!response.ok) {
    const error = new Error(typeof body.detail === "string" ? body.detail : "Radar rechazó la solicitud.");
    error.status = response.status;
    throw error;
  }
  return body;
}

function updateControls() {
  elements.connection.textContent = connected ? "Conectado" : "Sin conexión";
  elements.send.disabled = !connected || busy || Boolean(session?.closed);
  elements["manual-send"].disabled = elements.send.disabled;
  elements.finish.disabled = !connected || busy || !session?.captures || session.closed;
  elements.new.hidden = !session?.closed;
  elements.new.disabled = busy;
  elements["copy-session"].disabled = busy || !session?.closed;
}

function dates(start, end) {
  if (!start || !end) return "Fechas pendientes";
  return [start, end].map(date => shortDate.format(new Date(date.slice(0, 10) + "T12:00:00Z"))).join(" – ");
}

function currency(amount, code) {
  return new Intl.NumberFormat("es", { style: "currency", currency: code, currencyDisplay: "code" }).format(amount);
}

function list(parent, values) {
  parent.replaceChildren(...values.map(value => {
    const item = document.createElement("li");
    item.textContent = value;
    return item;
  }));
}

function ranking(label, rows, open = false) {
  const details = document.createElement("details");
  details.open = open;
  const summary = document.createElement("summary");
  summary.textContent = label;
  const content = document.createElement("ol");
  list(content, rows);
  details.append(summary, content);
  return details;
}

function analysis(result) {
  elements.analysis.hidden = !result;
  const vehicleResults = result?.vehicles ?? [];
  const vehicleView = elements["vehicle-analysis"];
  vehicleView.replaceChildren();
  if (vehicleResults.length) {
    const choices = vehicleResults.map(row => {
      const values = Object.fromEntries(Object.entries(row.fields).map(([name, field]) => [name, field.value]));
      const economy = values.combined === null ? "Consumo combinado pendiente" : `${values.combined} ${values.unit} combinados`;
      return [values.model, economy, values.category, values.configuration?.replaceAll("\n", " ")].filter(Boolean).join(" · ");
    });
    vehicleView.append(ranking("Fichas técnicas de FuelEconomy.gov", choices, true));
  }
  const rankings = [];
  if (result?.groups.some(group => group.offers[0].source === "radar-demo") ||
      result?.pending.some(row => row.source === "radar-demo")) {
    const scope = document.createElement("p");
    scope.className = "hint";
    scope.textContent = "Alquileres ficticios de la demo local · Cobertura parcial.";
    rankings.push(scope);
  }
  for (const group of result?.groups ?? []) {
    const offers = new Map(group.offers.map(row => [row.id, row]));
    const describe = row => `${row.provider} · ${row.vehicle} · ${dates(row.pickup, row.dropoff)}`;
    const conditions = document.createElement("p");
    const first = group.offers[0].fields;
    conditions.className = "hint";
    const source = group.offers[0].source === "expedia-manual" ? "Expedia · captura sin verificar" : "Demo local";
    conditions.textContent = `${source} · ${first.cancellation.value} · ${first.payment.value}`;
    rankings.push(conditions);
    rankings.push(ranking("Menor precio total", group.by_total.map(id => {
      const row = offers.get(id);
      return `${currency(row.total, row.currency)} · ${describe(row)}`;
    }), true));
    rankings.push(ranking("Menor precio por día", group.by_daily.map(id => {
      const row = offers.get(id);
      return `${currency(row.daily, row.currency)} por día · ${describe(row)}`;
    })));
    if (group.incremental.length) {
      rankings.push(ranking("Costo por día adicional", group.incremental.map(row => {
        const start = offers.get(row.from);
        const end = offers.get(row.to);
        return `${Number(start.days)} → ${Number(end.days)} días · ${currency(row.per_extra_day, row.currency)} por día adicional · ${currency(row.extra_total, row.currency)} de diferencia`;
      })));
    }
  }
  if (result?.pending.length) {
    const names = {
      provider: "proveedor", vehicle: "vehículo", total: "precio total", transmission: "transmisión",
      cancellation: "cancelación", payment: "pago", availability: "disponibilidad", pickup: "recogida",
      dropoff: "devolución", pickup_location: "lugar de recogida", dropoff_location: "lugar de devolución",
      currency: "moneda", duration: "duración",
      driver_age: "edad del conductor", point_of_sale: "punto de venta", age_eligibility: "elegibilidad de edad",
      capacity: "capacidad de 2 a 5 plazas",
      category: "categoría", deposit: "depósito", mileage: "kilometraje", fuel: "combustible",
      insurance: "seguro", deductible: "franquicia", mandatory_extras: "cargos obligatorios",
      restrictions: "restricciones",
    };
    rankings.push(ranking(`Ofertas pendientes (${result.pending.length})`, result.pending.map(row => {
      const price = row.daily ? ` · ${currency(row.daily, row.currency)}/día observado` : "";
      const source = row.source === "expedia-manual" ? "Expedia" : "Demo local";
      return `${source} · ${row.provider || "Proveedor sin identificar"} · ${row.vehicle || "Vehículo sin identificar"}${price} · Revisar ${row.pending_fields.map(field => names[field]).join(", ")}`;
    }), !result.groups.length));
  }
  elements.rankings.replaceChildren(...rankings);
}

function render() {
  elements.searches.textContent = session?.searches.length ?? "0";
  elements.offers.textContent = session?.offers ?? "0";
  const vehicles = session?.vehicles ?? [];
  elements.vehicles.textContent = vehicles.length;
  elements["vehicle-count"].hidden = !vehicles.length;
  list(elements["vehicle-list"], vehicles.map(vehicle => vehicle.model));
  list(elements.captures, (session?.searches ?? []).map(search => (
    `${search.source === "expedia-manual" ? "Expedia · " : ""}${dates(search.pickup, search.dropoff)} · ${search.offers} ofertas`
  )));
  const last = elements["last-capture"];
  last.hidden = !session?.last_capture;
  last.textContent = session?.last_capture
    ? `Última captura · ${captureDate.format(new Date(session.last_capture))}`
    : "";
  analysis(session?.analysis);
  updateControls();
}

async function act(action) {
  busy = true;
  updateControls();
  elements.message.textContent = "";
  try {
    await action();
  } catch (error) {
    if (!(error instanceof Error) || (!error.status && (error.name === "TimeoutError" || error instanceof TypeError))) {
      elements.message.textContent = "Radar local no respondió. Revisa FastAPI y vuelve a intentarlo.";
    } else {
      elements.message.textContent = error.message;
    }
  } finally {
    busy = false;
    render();
  }
}

async function startSession() {
  sessionId = crypto.randomUUID();
  await chrome.storage.local.set({ sessionId });
  session = undefined;
  retryCapture = undefined;
  elements["session-reference"].hidden = true;
}

async function initialize() {
  await request("/health");
  connected = true;
  ({ sessionId } = await chrome.storage.local.get("sessionId"));
  if (!sessionId) {
    await startSession();
    return;
  }
  try {
    session = await request(`/sessions/${sessionId}`);
  } catch (error) {
    if (error.status !== 404) throw error;
  }
}

async function send() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.url || !tab.id) throw new Error(supportedPage);
  const url = new URL(tab.url);
  const isDemo = url.origin === base && url.pathname === demoPath;
  const isPublic = publicHosts.includes(url.origin) && /^\/feg\/noframes\/[0-9]{1,8}\.shtml$/.test(url.pathname);
  if (!isDemo && !isPublic) {
    throw new Error(supportedPage);
  }
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: captureVisibleResults,
  });
  if (!result || result.error) throw new Error(result?.error ?? "No se pudo leer la página.");
  await submitCapture(result);
}

async function submitCapture(result) {
  const { captured_at: _, ...content } = result;
  const key = JSON.stringify(content);
  if (retryCapture?.key !== key) {
    retryCapture = { key, payload: { ...result, capture_id: crypto.randomUUID() } };
  }
  session = await request(`/sessions/${sessionId}/captures`, "POST", retryCapture.payload);
  retryCapture = undefined;
  elements.message.textContent = "Captura recibida.";
}

elements.send.addEventListener("click", () => act(send));
elements["manual-capture"].addEventListener("submit", event => {
  event.preventDefault();
  act(async () => {
    const search = elements["manual-search"];
    const entries = elements["manual-offers"];
    const offers = entries.value.split(/^---[ \t]*$/m).map(text => text.trim()).filter(Boolean);
    await submitCapture({
      source: "expedia-manual",
      source_url: "https://www.expedia.com/carsearch",
      captured_at: new Date().toISOString(),
      search_text: search.value,
      offers,
    });
    entries.value = "";
  });
});
elements.finish.addEventListener("click", () => act(async () => {
  session = await request(`/sessions/${sessionId}/finalize`, "POST");
  elements.message.textContent = "Análisis listo.";
}));
elements.new.addEventListener("click", () => act(startSession));
elements["copy-session"].addEventListener("click", async () => {
  if (!session?.closed) return;
  const reference = elements["session-reference"];
  reference.value = `Radar, analiza mi sesión de Chrome ${session.session_id}`;
  try {
    await navigator.clipboard.writeText(reference.value);
    elements.message.textContent = "Referencia copiada. Pégala en el chat de Radar.";
  } catch {
    reference.hidden = false;
    reference.select();
    elements.message.textContent = "Copia la referencia seleccionada y pégala en el chat de Radar.";
  }
});
act(initialize);
