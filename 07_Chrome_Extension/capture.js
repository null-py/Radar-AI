export function captureVisibleResults() {
  const url = new URL(location.href);
  function visibleText(root) {
    if (!root) return "";
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const lines = new Map();
    const range = document.createRange();

    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = node.textContent.trim();
      if (!text) continue;
      const element = node.parentElement;
      if (element.closest("script, style, template, noscript, input, textarea, select, button, [role=button], [contenteditable]")) continue;

      // Ignore collapsed content and labels positioned outside the document.
      range.selectNodeContents(node);
      if (![...range.getClientRects()].some(rect =>
        rect.width > 1 && rect.height > 1 && rect.right + scrollX > 0 && rect.bottom + scrollY > 0
      )) continue;
      if (!element.checkVisibility({ opacityProperty: true, visibilityProperty: true, contentVisibilityAuto: true })) continue;

      const row = element.closest("h1, h2, h3, p, li, dt, dd") || element;
      const fragments = lines.get(row) || [];
      fragments.push(text);
      lines.set(row, fragments);
    }

    return [...lines.values()].map(fragments => fragments.join(" ")).join("\n");
  }

  const provenance = {
    source_url: url.origin + url.pathname,
    captured_at: new Date().toISOString(),
  };
  if (["https://www.fueleconomy.gov", "https://fueleconomy.gov"].includes(url.origin)
      && /^\/feg\/noframes\/[0-9]{1,8}\.shtml$/.test(url.pathname)) {
    const table = document.querySelector("table.table-sbs");
    const header = table?.querySelector("th.header");
    const model = visibleText(header);
    if (!model) return { error: "La ficha pública no muestra un modelo identificable." };

    const specs = label => {
      const row = [...table.rows].find(item =>
        item.cells[0]?.firstChild?.textContent.trim() === label
      );
      return visibleText(row?.cells[1]);
    };
    const summaries = [...table.querySelectorAll(".mpgSummary")].filter(node => visibleText(node));
    const summary = summaries.length === 1 ? summaries[0] : null;
    const combined = [...(summary?.querySelectorAll(".rating-type") ?? [])]
      .find(node => visibleText(node).toLowerCase() === "combined");
    const vehicle = {
      model,
      configuration: visibleText(header.parentElement.nextElementSibling?.lastElementChild),
      category: specs("EPA Size Class"),
      drive: specs("Drive"),
      combined: visibleText(combined?.previousElementSibling),
      unit: visibleText(summary?.querySelector(".unitsLabel")),
    };
    if (Object.values(vehicle).some(value => value.length > 500)) {
      return { error: "La ficha supera el tamaño permitido para sus campos visibles." };
    }
    return { ...provenance, source: "fuel-economy", vehicle };
  }

  if (url.origin !== "http://127.0.0.1:8766" || url.pathname !== "/radar-demo") {
    return { error: "Abre una ficha pública de FuelEconomy.gov o la página local de prueba." };
  }
  const results = document.querySelector("main[data-radar-demo]");
  if (!results) return { error: "La página no contiene resultados de prueba." };
  const search = results.querySelector("[data-radar-search]");
  const offers = [...results.querySelectorAll("[data-radar-offer]")].map(visibleText).filter(Boolean);
  if (!search || !offers.length) return { error: "No hay tarjetas de alquiler visibles." };
  if (offers.length > 100 || offers.some(text => text.length > 4000)) {
    return { error: "La página supera el límite de una captura." };
  }

  return {
    ...provenance,
    source: "radar-demo",
    search_text: visibleText(search),
    offers
  };
}
