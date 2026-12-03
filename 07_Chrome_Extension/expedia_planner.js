const DAY = 86_400_000;
const MAX_DAYS = 31;
const MODES = {
  exacto: "Genera una búsqueda con las fechas elegidas.",
  "cierre-fijo": "Busca el primer día por separado y después, desde cada día intermedio, hasta la devolución final.",
  tramos: "Incluye el alquiler continuo y todos los tramos posibles entre las fechas elegidas.",
};
const DATE_LABEL = new Intl.DateTimeFormat("es", {
  day: "numeric", month: "short", timeZone: "UTC",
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
  return { ...template, _id: `expedia-vce-${start}-a-${end}-${mode}`, startUrl };
}

export async function initExpediaPlanner() {
  const byId = id => document.getElementById(id);
  const panel = byId("expedia-planner");
  const form = byId("planner-form");
  const start = byId("planner-start");
  const end = byId("planner-end");
  const mode = byId("planner-mode");
  const preview = byId("planner-preview");
  const previewStatus = byId("planner-preview-status");
  const status = byId("planner-status");
  const copy = byId("planner-copy");
  const download = byId("planner-download");
  let template;
  let sitemap;

  function render() {
    byId("planner-mode-help").textContent = MODES[mode.value];
    byId("planner-mode-label").textContent = mode.selectedOptions[0].textContent;
    end.min = start.value ? isoDate(dateStamp(start.value) + DAY) : "";
    end.max = start.value ? isoDate(dateStamp(start.value) + MAX_DAYS * DAY) : "";
    preview.replaceChildren();
    previewStatus.textContent = "";
    sitemap = null;
    if (start.value && end.value) {
      try {
        const intervals = buildIntervals(start.value, end.value, mode.value);
        previewStatus.textContent = intervals.length === 1 ? "1 búsqueda" : `${intervals.length} búsquedas`;
        const visible = intervals.length > 5 ? [...intervals.slice(0, 3), null, intervals.at(-1)] : intervals;
        for (const interval of visible) {
          const row = document.createElement("li");
          if (interval) {
            row.textContent = interval.map(date => DATE_LABEL.format(dateStamp(date))).join(" → ");
          } else {
            row.className = "planner-gap";
            row.textContent = `… ${intervals.length - 4} intervalos más`;
          }
          preview.append(row);
        }
        if (template) sitemap = buildSitemap(template, intervals, mode.value);
      } catch (error) {
        previewStatus.textContent = error.message;
      }
    }
    copy.disabled = download.disabled = !sitemap;
  }

  form.addEventListener("input", () => {
    if (template) status.textContent = "";
    render();
  });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!sitemap) return;
    try {
      await navigator.clipboard.writeText(JSON.stringify(sitemap));
      status.textContent = "Sitemap copiado. Pégalo en Import sitemap de Web Scraper.";
    } catch {
      status.textContent = "No se pudo copiar. Usa Descargar JSON y pega su contenido en Web Scraper.";
    }
  });
  download.addEventListener("click", () => {
    if (!sitemap) return;
    const blob = new Blob([JSON.stringify(sitemap, null, 2) + "\n"], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${sitemap._id}.json`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    status.textContent = "JSON descargado. Abre el archivo y pega su contenido en Import sitemap.";
  });

  panel.hidden = false;
  render();
  try {
    const response = await fetch(new URL("./expedia-vce-exacto.sitemap.json", import.meta.url));
    if (!response.ok) throw new Error();
    template = await response.json();
    status.textContent = "";
    render();
  } catch {
    status.textContent = "No se pudo cargar la plantilla. Vuelve a cargar Radar AI en Chrome.";
  }
}
