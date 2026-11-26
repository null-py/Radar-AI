"use strict";

const $ = (id) => document.getElementById(id);
const screens = ["results", "search", "detail"];
let current;
let demo;
let ready = false;

function element(tag, text, style) {
  const node = document.createElement(tag);
  if (text !== null && text !== undefined) node.textContent = text;
  if (style) node.className = style;
  return node;
}

function button(text, style, action) {
  const node = element("button", text, style);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}

function link(text, url, style) {
  const node = element("a", text, style);
  node.href = url;
  return node;
}

function heading(tag, text, id) {
  const node = element(tag, text);
  node.id = id;
  node.tabIndex = -1;
  return node;
}

function show(screen, focus) {
  for (const name of screens) $(name).hidden = name !== screen;
  $("loading").hidden = true;
  if (focus) $(focus)?.focus();
}

async function request(url, options) {
  const response = await fetch(url, options);
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || "Algo salió mal. Intenta de nuevo.");
  return value;
}

function endpoint(part) {
  return `/api/results/${current.key}/${part}`;
}

function conditions(card) {
  const tags = element("div", null, "tags");
  for (const text of [card.company, "Automático", "Cancelación gratuita", "Pago al recoger"]) {
    tags.append(element("span", text, "tag"));
  }
  return tags;
}

function metric(amount, label) {
  const block = element("div", null, "metric");
  block.append(element("strong", amount), element("span", label));
  return block;
}

function highlight(card, difference, also) {
  const hero = element("article", null, "hero");
  const principal = element("div", null, "hero-main");
  principal.append(
    element("p", "Mejor relación precio / duración", "hero-label"),
    element("p", card.price, "hero-price"),
    element("h2", `${card.days} días de alquiler`),
    element("p", card.dates, "hero-dates"),
  );
  if (also.length) principal.append(element("p", also.join(" · "), "hero-label hero-also"));
  const figures = element("div", null, "hero-metrics");
  figures.append(metric(card.daily, "Costo promedio diario"));
  if (difference) figures.append(metric(difference.price, `Más que la opción de ${difference.base_days} días`));
  const bottom = element("div", null, "hero-bottom");
  bottom.append(conditions(card), button("Ver oferta ↗", "button button-light", () => detail(card)));
  if (card.notice) bottom.append(element("p", card.notice, "hero-notice"));
  hero.append(principal, figures, bottom);
  return hero;
}

function option(card, title) {
  const node = element("article", null, "option");
  const label = element("h3", title);
  const prices = element("div", null, "option-price");
  prices.append(element("strong", card.price), element("span", `${card.daily}/día`));
  node.append(label, element("p", `${card.dates} · ${card.days} días`), prices,
              button("Ver oferta ↗", "text-button", () => detail(card)));
  return node;
}

function notice(result) {
  const info = element("aside", null, "disclosure");
  if (result.simulation) {
    info.append(element("strong", "Resultados de una simulación"),
                element("span", "Los importes son de ejemplo y Expedia no los ha confirmado."));
  } else if (result.test_environment) {
    info.append(element("strong", "Entorno de pruebas de Expedia"),
                element("span", "Estos resultados no son cotizaciones de producción."));
  } else {
    info.append(element("span", "Los precios y la disponibilidad pueden cambiar tras la consulta."));
  }
  return info;
}

function technical() {
  const disclosure = element("details", null, "technical");
  const pane = element("div", null, "technical-links");
  const report = element("pre", null, "technical-report");
  report.hidden = true;
  const url = endpoint("technical");
  const reveal = button("Mostrar informe técnico", "text-button", async () => {
    report.hidden = false;
    reveal.hidden = true;
    report.textContent = "Cargando informe…";
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error();
      report.textContent = await response.text();
    } catch {
      report.textContent = "El informe técnico no está disponible.";
    }
  });
  pane.append(reveal, link("Descargar informe técnico", endpoint("daily")),
              link("Descargar datos de auditoría", endpoint("audit")));
  disclosure.append(element("summary", "Detalles técnicos para auditoría"), pane, report);
  return disclosure;
}

function results(result, focus = true) {
  current = result;
  const view = $("results");
  view.replaceChildren();
  const masthead = element("header", null, "results-header");
  const intro = element("div");
  const meta = element("div", null, "top-status");
  meta.append(element("span", result.status, "status"));
  intro.append(meta, heading("h1", "Tu búsqueda de alquiler", "results-title"),
               element("p", result.location, "location"));
  if (result.dropoff_location !== result.location) {
    intro.append(element("p", `Devolución en ${result.dropoff_location}`, "muted"));
  }
  const dates = element("div", null, "itinerary");
  dates.append(element("strong", result.window), element("p", result.hours));
  masthead.append(intro, dates);
  view.append(masthead);
  if (result.simulation || result.test_environment) view.append(notice(result));
  if (result.cards.daily) {
    const also = [];
    if (result.cards.daily.choice === result.cards.lowest.choice) also.push("También es el menor precio total");
    if (result.cards.daily.choice === result.cards.longest.choice) also.push("Mayor duración");
    view.append(highlight(result.cards.daily, result.difference, also));
  }

  const other = element("section", null, "other");
  const options = element("div", null, "options");
  for (const [key, label] of [["lowest", "Menor precio total"], ["longest", "Mayor duración"]]) {
    const row = result.cards[key];
    if (row && row.choice !== result.cards.daily.choice
        && !(key === "longest" && row.choice === result.cards.lowest.choice)) {
      options.append(option(row, label));
    }
  }
  if (options.childElementCount) {
    other.append(element("h2", "Otras opciones encontradas"), options);
    view.append(other);
  }
  const advice = element("section", null, "advice");
  const coverage = `Se revisaron ${result.dates_reviewed} fechas de devolución y se encontraron ${result.offers_found} ofertas.`;
  advice.append(element("h2", result.cards.daily ? "¿Qué opción te conviene?" : "Resultados de tu búsqueda"),
                element("p", result.advice), element("p", coverage, "muted"));
  if (result.preference) {
    const preferred = result.cards.preferred;
    if (preferred) {
      advice.append(button(`Ver opción de tu preferencia: ${result.preference} ↗`, "text-button",
                           () => detail(preferred)));
    } else {
      advice.append(element("p", `La categoría ${result.preference} no aparece entre las ofertas verificadas.`, "muted"));
    }
  }
  for (const warning of result.warnings) advice.append(element("p", warning, "warning"));
  view.append(advice);
  if (!result.simulation && !result.test_environment) view.append(notice(result));
  view.append(technical());
  show("results", focus ? "results-title" : null);
}

async function detail(card) {
  const panel = $("detail");
  const back = button("← Volver a resultados", "text-button", () => results(current));
  panel.replaceChildren(back, heading("h1", "Detalles de la oferta", "detail-title"),
                        element("p", "Cargando las condiciones…", "muted"));
  show("detail", "detail-title");
  const key = current.key;
  try {
    const data = await request(endpoint(`offer/${card.choice}`));
    if ($("detail").hidden || key !== current.key || !panel.contains(back)) return;
    const hero = element("div", null, "detail-intro");
    hero.append(element("p", data.status, "status"), element("h2", data.company),
                element("p", `${card.dates} · ${card.days} días`, "muted"),
                element("strong", card.price));
    const list = element("dl", null, "detail-list");
    for (const item of data.items) list.append(element("dt", item.label), element("dd", item.value));
    const evidence = element("details", null, "technical");
    evidence.append(element("summary", "Ver evidencias de verificación"));
    const proof = element("ul", null, "proof");
    for (const entry of data.evidence) {
      const item = element("li");
      item.append(element("strong", entry.label), element("span", `Consultada el ${entry.seen}`));
      if (!current.simulation) {
        const source = link("Referencia de origen ↗", entry.url);
        source.target = "_blank";
        source.rel = "noreferrer noopener";
        item.append(source);
      }
      item.append(element("p", entry.summary));
      const original = element("details", null, "original");
      original.append(element("summary", current.simulation ? "Dato original simulado" : "Dato original"));
      if (entry.quote) original.append(element("blockquote", entry.quote));
      if (entry.data !== undefined && entry.data !== null) {
        original.append(element("pre", JSON.stringify(entry.data, null, 2)));
      }
      item.append(original);
      proof.append(item);
    }
    evidence.append(proof);
    panel.lastElementChild.remove();
    if (current.simulation || current.test_environment) panel.append(notice(current));
    panel.append(hero, list, evidence, technical());
  } catch (error) {
    if (panel.contains(back)) panel.lastElementChild.textContent = error.message;
  }
}

function status(text) {
  $("form-status").textContent = text;
}

$("new-search").addEventListener("click", () => show("search", "search-title"));
$("return-results").addEventListener("click", () => current && results(current));
$("show-demo").addEventListener("click", () => demo && results(demo));
$("search-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!ready) return;
  const form = Object.fromEntries(new FormData(event.currentTarget));
  form.driver_age = Number(form.driver_age);
  form.needed_days = form.needed_days ? Number(form.needed_days) : null;
  $("submit").disabled = true;
  status("Estamos revisando las fechas y condiciones. Puede tomar unos minutos.");
  try {
    const result = await request("/api/search", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(form),
    });
    status("");
    results(result);
  } catch (error) {
    status(error.message);
  } finally {
    $("submit").disabled = false;
  }
});

request("/api/demo").then((data) => {
  demo = data.result;
  ready = data.ready;
  $("submit").disabled = !ready;
  if (!ready) status("El acceso autorizado a Expedia aún no está configurado. Puedes explorar el ejemplo simulado.");
  results(demo, false);
}).catch((error) => {
  $("loading").textContent = error.message;
});
