import { copyText, toast } from "./popup_ui.js";

const DAY = 86_400_000;
const MAX_DAYS = 31;
const MODES = {
  exacto: "Genera una búsqueda con las fechas elegidas.",
  "cierre-fijo": "Busca el primer día por separado y después, desde cada día intermedio, hasta la devolución final.",
  tramos: "Incluye el alquiler continuo y todos los tramos posibles entre las fechas elegidas.",
};
const DATE_LABEL = new Intl.DateTimeFormat("es", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
});

function dateStamp(value) {
  const stamp = /^\d{4}-\d{2}-\d{2}$/.test(value) ? Date.parse(value) : NaN;
  if (!Number.isFinite(stamp) || new Date(stamp).toISOString().slice(0, 10) !== value) {
    throw new Error("Elige fechas válidas para la recogida y la devolución.");
  }
  return stamp;
}

function isoDate(stamp) {
  return new Date(stamp).toISOString().slice(0, 10);
}

export function buildIntervals(start, end, mode) {
  const first = dateStamp(start);
  const last = dateStamp(end);
  const days = (last - first) / DAY;
  if (days < 1) throw new Error("La devolución debe ser posterior a la recogida.");
  if (days > MAX_DAYS) throw new Error("El rango de búsqueda admite hasta 31 días.");
  if (mode === "exacto") return [[start, end]];

  const dates = Array.from({ length: days + 1 }, (_, i) => isoDate(first + i * DAY));
  if (mode === "cierre-fijo") {
    return [[start, dates[1]], ...dates.slice(1, -1).map(date => [date, end])];
  }
  if (mode === "tramos") {
    return dates.flatMap((date, index) => dates.slice(index + 1).map(dropoff => [date, dropoff]));
  }
  throw new Error("Selecciona un tipo de búsqueda disponible.");
}

function verifyIntervals(start, end, intervals, mode) {
  const days = (dateStamp(end) - dateStamp(start)) / DAY + 1;
  const expected = mode === "tramos" ? days * (days - 1) / 2 : mode === "cierre-fijo" ? days - 1 : 1;
  const unique = new Set(intervals.map(([pickup, dropoff]) => `${pickup}/${dropoff}`));
  if (intervals.length !== expected || unique.size !== expected ||
      intervals.some(([pickup, dropoff]) => pickup < start || pickup >= dropoff || dropoff > end)) {
    throw new Error("El plan contiene intervalos faltantes, repetidos o fuera del rango.");
  }
  return { days, expected };
}

function usDate(date) {
  const [year, month, day] = date.split("-");
  return `${month}/${day}/${year}`;
}

export function buildSitemap(template, intervals, mode) {
  const start = intervals[0][0];
  const end = intervals.at(-1)[1];
  const seed = template.startUrl[0];
  // Web Scraper abre primero la última entrada de la lista.
  const startUrl = [...intervals].reverse().map(([start, end]) => {
    const url = new URL(seed);
    url.searchParams.set("d1", start);
    url.searchParams.set("date1", usDate(start));
    url.searchParams.set("d2", end);
    url.searchParams.set("date2", usDate(end));
    return url.href;
  });
  for (const [index, value] of startUrl.entries()) {
    const [pickup, dropoff] = intervals.at(-1 - index);
    const query = new URL(value).searchParams;
    if (query.get("d1") !== pickup || query.get("d2") !== dropoff ||
        query.get("date1") !== usDate(pickup) || query.get("date2") !== usDate(dropoff)) {
      throw new Error("Las fechas de las URLs difieren de los intervalos del plan.");
    }
  }
  return { ...template, _id: `expedia-vce-${start}-a-${end}-${mode}`, startUrl };
}

function formatDate(value) {
  return DATE_LABEL.format(dateStamp(value)).replace(/\.$/, "");
}

function plural(count, one, many) {
  return `${count.toLocaleString("es")} ${count === 1 ? one : many}`;
}

export async function initExpediaPlanner() {
  const byId = id => document.getElementById(id);
  const form = byId("planner-form");
  const start = byId("planner-start");
  const end = byId("planner-end");
  const modeSelect = byId("planner-mode");
  const modeHelp = byId("planner-mode-help");
  const modeLabel = byId("planner-mode-label");
  const preview = byId("planner-preview");
  const previewStatus = byId("planner-preview-status");
  const previewCount = byId("preview-count");
  const rangeHelp = byId("range-help");
  const status = byId("planner-status");
  const badge = byId("plan-badge");
  const statSearches = byId("stat-searches");
  const statDates = byId("stat-dates");
  const statUrls = byId("stat-urls");
  const footerSummary = byId("footer-summary");
  const copy = byId("planner-copy");
  const download = byId("planner-download");

  let sitemap;
  let template;

  const radios = [...form.querySelectorAll('input[name="planner-mode"]')];

  // Mantiene el puente sincronizado también con asignaciones directas al select.
  for (const property of ["value", "selectedIndex"]) {
    const control = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, property);
    Object.defineProperty(modeSelect, property, {
      configurable: true,
      get: () => control.get.call(modeSelect),
      set(value) {
        const previous = modeSelect.value;
        control.set.call(modeSelect, value);
        if (modeSelect.value !== previous) modeSelect.dispatchEvent(new Event("input", { bubbles: true }));
      },
    });
  }

  function setStatus(message, kind = "") {
    status.textContent = message;
    status.classList.toggle("is-success", kind === "success");
    status.classList.toggle("is-error", kind === "error");
  }

  function render() {
    const mode = modeSelect.value;
    for (const radio of radios) radio.checked = radio.value === mode;
    modeHelp.textContent = MODES[mode] ?? "";
    modeLabel.textContent = modeSelect.selectedOptions[0]?.textContent ?? "";

    preview.replaceChildren();
    sitemap = null;

    try {
      const first = start.value ? dateStamp(start.value) : null;
      const earliest = first === null ? "" : isoDate(first + DAY);
      const latest = first === null ? "" : isoDate(first + MAX_DAYS * DAY);
      // Cambiar los límites sin necesidad puede borrar una fecha mientras se escribe.
      if (end.min !== earliest) end.min = earliest;
      if (end.max !== latest) end.max = latest;

      if (!start.value || !end.value) {
        throw new Error("Elige las fechas para calcular las búsquedas.");
      }

      const intervals = buildIntervals(start.value, end.value, mode);
      const { days, expected } = verifyIntervals(start.value, end.value, intervals, mode);
      if (template) sitemap = buildSitemap(template, intervals, mode);

      const count = expected.toLocaleString("es");
      statSearches.textContent = count;
      statDates.textContent = days.toLocaleString("es");
      statUrls.textContent = sitemap ? `${count}/${count}` : "—";
      rangeHelp.textContent = `${plural(days, "fecha", "fechas")} · ${plural(days - 1, "noche", "noches")}`;

      const formula = mode === "tramos" ? ` · ${days} × ${days - 1} ÷ 2` : "";
      previewStatus.textContent = `${plural(expected, "búsqueda", "búsquedas")}${formula}${sitemap ? ` · ${count}/${count} URLs verificadas` : ""}`;
      previewCount.textContent = count;
      footerSummary.textContent = sitemap ? plural(expected, "búsqueda lista", "búsquedas listas") : "Preparando…";
      badge.textContent = sitemap ? "Listo" : "Preparando";
      badge.className = sitemap ? "badge badge-success" : "badge badge-soft";

      const fragment = document.createDocumentFragment();
      intervals.forEach(([pickup, dropoff], index) => {
        const item = document.createElement("li");
        item.className = "preview-row";

        const position = document.createElement("span");
        position.className = "preview-index";
        position.textContent = String(index + 1).padStart(2, "0");

        const range = document.createElement("span");
        range.className = "preview-range";
        range.textContent = `${formatDate(pickup)} → ${formatDate(dropoff)}`;

        const duration = document.createElement("span");
        duration.className = "preview-duration";
        duration.textContent = `${(dateStamp(dropoff) - dateStamp(pickup)) / DAY} d`;

        item.append(position, range, duration);
        fragment.append(item);
      });
      preview.append(fragment);

      copy.disabled = download.disabled = !sitemap;
      setStatus("");
    } catch (error) {
      statSearches.textContent = "—";
      statDates.textContent = "—";
      statUrls.textContent = "—";
      rangeHelp.textContent = "Rango no válido · 1 a 31 días";
      previewStatus.textContent = error.message;
      previewCount.textContent = "0";
      footerSummary.textContent = "Revisa las fechas";
      badge.textContent = "Revisar";
      badge.className = "badge badge-danger";
      copy.disabled = true;
      download.disabled = true;
      setStatus(error.message, "error");
    }
  }

  form.addEventListener("input", (event) => {
    if (event.target.name === "planner-mode") {
      modeSelect.value = event.target.value;
      return;
    }
    render();
  });
  modeSelect.addEventListener("change", render);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!sitemap) return;

    try {
      await copyText(JSON.stringify(sitemap));
      setStatus("Sitemap copiado. Pégalo en Import sitemap de Web Scraper.", "success");
      toast("Sitemap copiado");
    } catch {
      setStatus("No se pudo copiar. Usa Descargar JSON y pega su contenido.", "error");
      toast("No se pudo copiar");
    }
  });

  download.addEventListener("click", () => {
    if (!sitemap) return;
    const blob = new Blob([`${JSON.stringify(sitemap, null, 2)}\n`], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${sitemap._id}.json`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    setStatus("JSON descargado. Abre el archivo y pega su contenido en Import sitemap.", "success");
    toast("JSON descargado");
  });


  render();
  try {
    const response = await fetch(new URL("./expedia-vce-exacto.sitemap.json", import.meta.url));
    if (!response.ok) throw new Error();
    template = await response.json();
    render();
  } catch {
    setStatus("No se pudo cargar la plantilla. Vuelve a cargar Radar AI en Chrome.", "error");
    badge.textContent = "Revisar";
    badge.className = "badge badge-danger";
    footerSummary.textContent = "Plantilla no disponible";
  }
}
