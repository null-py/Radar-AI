import { activateTab, icon, setupAccordion, toast } from "./popup_ui.js";

const endpoint = "/csv-expedia";
const localDate = new Intl.DateTimeFormat("es-DO", { dateStyle: "long", timeZone: "UTC" });

function dateRange(start, end) {
  const format = day => localDate.format(new Date(`${day.slice(0, 10)}T12:00:00Z`));
  return `Del ${format(start)} al ${format(end)}`;
}

function dateAt(value, timeZone) {
  const instant = new Date(value);
  const date = new Intl.DateTimeFormat("es-DO", { dateStyle: "long", timeZone });
  const time = new Intl.DateTimeFormat("es-DO", { timeStyle: "short", hour12: true, timeZone });
  return `${date.format(instant)} a las ${time.format(instant)}`;
}

function describe(record) {
  const zone = record.zona_horaria_alquiler;
  const place = record.ciudad_alquiler ?? zone;
  const dayCount = Number(record.dias_alquiler);
  const days = new Intl.NumberFormat("es-DO", { maximumFractionDigits: 6 }).format(dayCount);
  return `Registrado el ${dateAt(record.recibido_en, "America/Santo_Domingo")}, hora de Santo Domingo. ` +
    `La cotización cubre del ${dateAt(record.recogida, zone)} al ${dateAt(record.devolucion, zone)}, ` +
    `hora de ${place}. Duración de alquiler de ${days} ${dayCount === 1 ? "día" : "días"}. ` +
    "Se conservaron los precios y las filas del CSV original.";
}

function periodLabel(record) {
  const zone = record.zona_horaria_alquiler;
  return `${dateAt(record.recogida, zone)} → ${dateAt(record.devolucion, zone)} · ${zone}`;
}

function normalizeOffer(offer) {
  const name = offer.modelo || offer.categoria || "Vehículo sin modelo indicado";
  const similar = /\s+(?:o similar|or similar)$/i;
  return {
    model: name.replace(similar, ""),
    similar: similar.test(name),
    provider: (offer.arrendadora ?? "").replace(/^arrendadora\s+/i, ""),
    price: Number(offer.total),
    currency: offer.moneda,
    tags: [offer.modelo && offer.categoria, offer.transmision,
      offer.plazas && `${offer.plazas} ${offer.plazas === "1" ? "pasajero" : "pasajeros"}`,
      offer.pago, offer.cancelacion].filter(Boolean),
  };
}

function offerRow(offer, rank, isBest) {
  const item = document.createElement("li");
  item.className = "offer";

  const position = document.createElement("span");
  position.className = "offer-rank";
  position.textContent = String(rank).padStart(2, "0");

  const main = document.createElement("div");
  main.className = "offer-main";

  const top = document.createElement("div");
  top.className = "offer-top";

  const title = document.createElement("h3");
  title.className = "offer-title";
  title.textContent = offer.model;
  if (offer.similar) {
    const similar = document.createElement("span");
    similar.className = "offer-similar";
    similar.textContent = " o similar";
    title.append(similar);
  }
  top.append(title);

  if (isBest) {
    const best = document.createElement("span");
    best.className = "badge badge-success best-badge";
    best.textContent = "Mejor precio";
    top.append(best);
  }

  const price = document.createElement("span");
  price.className = "offer-price";
  const digits = new Intl.NumberFormat("es-DO", { maximumFractionDigits: 2 }).format(offer.price);
  price.textContent = offer.currency === "$" ? `$${digits}` : `${offer.currency} ${digits}`;
  top.append(price);

  const provider = document.createElement("p");
  provider.className = "offer-provider";
  provider.textContent = offer.provider ? `Arrendadora ${offer.provider}` : "";
  provider.hidden = !offer.provider;

  const tags = document.createElement("ul");
  tags.className = "tag-list";
  offer.tags.forEach((tag) => {
    const chip = document.createElement("li");
    chip.textContent = tag;
    tags.append(chip);
  });

  main.append(top, provider, tags);
  item.append(position, main);
  return item;
}

export function initCsvReceipts(request) {
  const byId = id => document.getElementById(id);
  const panel = byId("csv-panel");
  const form = byId("csv-form");
  const picker = byId("csv-file");
  const folderPicker = byId("csv-folder");
  const zone = byId("csv-zone");
  const status = byId("csv-status");
  const list = byId("csv-receipts");
  const folders = byId("csv-folders");
  const folderSection = byId("csv-folder-section");
  const errors = byId("csv-errors");
  const submit = byId("csv-submit");
  const submitLabel = byId("csv-submit-label");
  const periodForm = byId("csv-period");
  const pickup = byId("pickup");
  const dropoff = byId("dropoff");
  const selector = byId("offer-file");
  const selectorLabel = byId("offer-file-label");
  const offerStatus = byId("offer-status");
  const ranking = byId("csv-offers");
  const connection = byId("connection");
  const search = byId("offers-search");
  const sort = byId("offers-sort");
  const warning = byId("currency-warning");
  const count = byId("offers-count");
  const empty = byId("offers-empty");
  const sourceSummary = byId("source-summary");
  const sourcePeriod = byId("source-period");
  const sourceZone = byId("source-zone");
  const sourceFile = byId("source-file");
  const sourceCurrency = byId("source-currency");
  let queryId = 0;
  let selection;
  let offers = [];

  function setConnection(connected) {
    connection.textContent = connected ? "Conectado" : "Sin conexión";
    byId("connection-pill").classList.toggle("is-offline", !connected);
  }

  function setStatus(message, kind = "") {
    status.textContent = message;
    status.classList.toggle("is-success", kind === "success");
    status.classList.toggle("is-error", kind === "error");
  }

  function renderOffers() {
    const term = search.value.trim().toLocaleLowerCase("es");
    const order = sort.value;
    const minPrice = Math.min(...offers.map(offer => offer.price));
    const filtered = offers.filter(offer => [offer.model, offer.provider, ...offer.tags]
      .join(" ").toLocaleLowerCase("es").includes(term));
    filtered.sort((left, right) => {
      if (order === "price-desc") return right.price - left.price;
      if (order === "model") return left.model.localeCompare(right.model, "es");
      if (order === "provider") {
        return left.provider.localeCompare(right.provider, "es") || left.price - right.price;
      }
      return left.price - right.price;
    });
    ranking.replaceChildren(...filtered.map((offer, index) =>
      offerRow(offer, index + 1, offer.price === minPrice)));
    ranking.hidden = filtered.length === 0;
    empty.hidden = !offers.length || filtered.length > 0;
    count.textContent = term && offers.length
      ? `${filtered.length} ${filtered.length === 1 ? "resultado" : "resultados"}`
      : selection ? `${offers.length} de ${selection.ofertas_visibles}` : "0";
    byId("offers-tab-count").textContent = offers.length;
    if (offers.length) {
      offerStatus.textContent = term
        ? `${filtered.length} de ${offers.length} ofertas visibles · Precios observados.`
        : `${offers.length} de ${selection.ofertas_visibles} ofertas con total · Precios observados.`;
    }
  }

  function updateSource() {
    const zoneName = selection?.zona_horaria_alquiler;
    const currency = offers[0]?.currency;
    sourceSummary.textContent = sourceZone.textContent = zoneName ?? "—";
    sourcePeriod.textContent = selection
      ? `${dateAt(selection.recogida, zoneName)} → ${dateAt(selection.devolucion, zoneName)}`
      : "—";
    sourceFile.textContent = selection?.archivo ?? "—";
    sourceCurrency.textContent = currency === "$" ? "$ por confirmar" : currency ?? "—";
    warning.hidden = currency !== "$";
    renderOffers();
  }

  search.addEventListener("input", renderOffers);
  sort.addEventListener("change", renderOffers);

  function renderFolders(records, highlighted) {
    const openFolders = new Set([...folders.children].filter(acc => acc.open).map(acc => acc.dataset.folder));
    folderSection.hidden = records.length === 0;
    byId("folders-count").textContent = records.length;
    byId("csv-tab-count").textContent = records.length;
    folders.replaceChildren();

    records.forEach((folder, folderIndex) => {
      const acc = document.createElement("div");
      acc.className = "acc folder-acc";
      acc.dataset.folder = folder.carpeta;

      const head = document.createElement("button");
      head.type = "button";
      head.className = "acc-head folder-head";
      head.id = `folder-head-${folderIndex}`;
      head.setAttribute("aria-expanded", "false");
      head.setAttribute("aria-controls", `folder-body-${folderIndex}`);

      const folderIcon = document.createElement("span");
      folderIcon.className = "folder-icon";
      folderIcon.append(icon("i-folder"));

      const main = document.createElement("span");
      main.className = "folder-main";

      const name = document.createElement("span");
      name.className = "folder-name";
      name.textContent = folder.nombre_original;
      name.title = folder.nombre_original;

      const meta = document.createElement("span");
      meta.className = "folder-meta";
      meta.textContent = `${dateRange(folder.desde, folder.hasta)} · ${folder.validos}/${folder.archivos.length} búsquedas`;

      main.append(name, meta);

      const badge = document.createElement("span");
      badge.className = `badge ${folder.validos === folder.archivos.length ? "badge-success" : "badge-warning"}`;
      badge.textContent = `${folder.validos}/${folder.archivos.length}`;

      const chevron = icon("i-chevron", "icon chev");

      head.append(folderIcon, main, badge, chevron);

      const body = document.createElement("div");
      body.className = "acc-body";
      body.id = `folder-body-${folderIndex}`;
      body.setAttribute("role", "region");
      body.setAttribute("aria-labelledby", head.id);

      const inner = document.createElement("div");
      inner.className = "acc-inner";

      const content = document.createElement("div");
      content.className = "acc-content";

      const fileList = document.createElement("ul");
      fileList.className = "file-list";

      const files = [...folder.archivos].sort((left, right) =>
        (left.recogida ?? "").localeCompare(right.recogida ?? "") ||
        (left.devolucion ?? "").localeCompare(right.devolucion ?? ""));
      for (const file of files) {
        const row = document.createElement("li");
        row.className = "file-row";

        const fileMain = document.createElement("div");
        fileMain.className = "file-main";

        const fileName = document.createElement("span");
        fileName.className = "file-name";
        fileName.textContent = file.original;

        const fileMeta = document.createElement("p");
        fileMeta.className = "file-meta";
        fileMeta.textContent = file.archivo
          ? `${periodLabel(file)} · ${file.ofertas_visibles} ofertas con total`
          : file.error;

        fileMain.append(fileName, fileMeta);

        row.append(fileMain);
        if (file.archivo) {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "btn btn-small secondary";
          button.textContent = "Ver ofertas";
          button.addEventListener("click", () => {
            activateTab("offers");
            byId("tab-offers").focus();
            showPeriod(file, file.archivo);
          });
          row.append(button);
        }
        fileList.append(row);
      }

      const archive = document.createElement("p");
      archive.className = "file-meta";
      archive.textContent = folder.carpeta;
      content.append(fileList, archive);
      inner.append(content);
      body.append(inner);
      acc.append(head, body);
      folders.append(acc);

      setupAccordion(acc);
      acc.open = folder.carpeta === highlighted || openFolders.has(folder.carpeta);
    });
  }

  async function query(file) {
    if (!periodForm.reportValidity()) return;
    const current = ++queryId;
    const params = new URLSearchParams({ recogida: pickup.value, devolucion: dropoff.value });
    if (file) params.set("archivo", file);
    offerStatus.textContent = "Consultando archivos registrados…";
    selection = null;
    offers = [];
    updateSource();
    selectorLabel.hidden = true;
    try {
      const result = await request(`${endpoint}/ofertas?${params}`);
      if (current !== queryId) return;
      setConnection(true);
      const { seleccion, ofertas, archivos } = result;
      if (!seleccion) {
        offerStatus.textContent = "No hay un CSV con esas fechas de recogida y devolución.";
        return;
      }
      selector.replaceChildren(...archivos.map(record => {
        const text = `${record.ciudad_alquiler ?? record.zona_horaria_alquiler} · ` +
          `${record.recogida.slice(11, 16)}–${record.devolucion.slice(11, 16)} · ${record.ofertas_visibles} ofertas con total`;
        return new Option(`${text} · ${record.archivo}`, record.archivo);
      }));
      selector.value = seleccion.archivo;
      selectorLabel.hidden = archivos.length < 2;
      selection = seleccion;
      offers = ofertas.map(normalizeOffer);
      updateSource();
      if (!offers.length) {
        offerStatus.textContent = "El CSV carece de totales comparables en una sola moneda.";
      }
    } catch (error) {
      if (current !== queryId) return;
      if (!error.status) setConnection(false);
      offerStatus.textContent = error.status ? error.message : "No se pudo consultar el historial local.";
    }
  }

  async function refresh(highlighted) {
    try {
      const { archivos: records, carpetas } = await request(endpoint);
      setConnection(true);
      renderFolders(carpetas, highlighted);
      byId("receipts-count").textContent = records.length;
      list.replaceChildren(...records.map(record => {
        const item = document.createElement("li");
        item.className = "receipt";
        const title = document.createElement("strong");
        const body = document.createElement("p");
        title.textContent = record.archivo;
        body.textContent = describe(record);
        item.append(title, body);
        return item;
      }));
      return records;
    } catch {
      setConnection(false);
      setStatus("No se pudieron leer los archivos. Comprueba que Radar local esté conectado.", "error");
      return null;
    }
  }

  periodForm.addEventListener("submit", event => {
    event.preventDefault();
    query();
  });
  selector.addEventListener("change", () => query(selector.value));
  pickup.addEventListener("change", () => { dropoff.min = pickup.value; });

  function showPeriod(record, file) {
    pickup.value = record.recogida.slice(0, 10);
    dropoff.min = pickup.value;
    dropoff.value = record.devolucion.slice(0, 10);
    return query(file);
  }

  refresh().then(records => {
    if (records?.length && !pickup.value && !dropoff.value) return showPeriod(records[0]);
    if (records?.length === 0 && !submit.disabled) setStatus("Importa un CSV para consultar ofertas.");
  });

  const folderControl = byId("folder-picker");
  const fileControl = byId("file-picker");
  const folderText = byId("folder-picker-text");
  const folderHint = byId("folder-picker-hint");
  const fileText = byId("file-picker-text");
  const fileHint = byId("file-picker-hint");
  const submitIcon = submit.querySelector("use");
  const currentSource = () => form.querySelector('input[name="csv-source"]:checked').value;

  function updatePicker() {
    const source = currentSource();
    folderControl.hidden = source !== "folder";
    fileControl.hidden = source !== "file";
    submitLabel.textContent = source === "folder" ? "Registrar carpeta" : "Registrar archivo";
    submitIcon.setAttribute("href", source === "folder" ? "#i-folder" : "#i-file");
  }

  function showFolderSelection() {
    const files = [...folderPicker.files];
    const label = folderControl.querySelector(".file-picker-label");

    if (!files.length) {
      folderText.textContent = "Elegir carpeta de CSV";
      folderHint.textContent = "Todos los CSV y subcarpetas";
      label?.classList.remove("has-file");
      return;
    }

    const root = files[0].webkitRelativePath.split("/")[0] || "Carpeta";
    folderText.textContent = root;
    folderHint.textContent = `${files.length} ${files.length === 1 ? "archivo" : "archivos"} seleccionados`;
    label?.classList.add("has-file");
  }

  function showFileSelection() {
    const file = picker.files[0];
    const label = fileControl.querySelector(".file-picker-label");

    if (!file) {
      fileText.textContent = "Elegir un CSV";
      fileHint.textContent = "Hasta 500 archivos por importación";
      label?.classList.remove("has-file");
      return;
    }

    fileText.textContent = file.name;
    fileHint.textContent = `${Math.max(1, Math.round(file.size / 1024))} KB · CSV de Web Scraper`;
    label?.classList.add("has-file");
  }

  form.addEventListener("change", (event) => {
    if (event.target.name === "csv-source") {
      updatePicker();
      setStatus("");
    }
  });
  folderPicker.addEventListener("change", () => {
    showFolderSelection();
    setStatus("");
  });
  picker.addEventListener("change", () => {
    showFileSelection();
    setStatus("");
  });
  updatePicker();

  async function importFolder(params) {
    const files = Array.from(folderPicker.files).filter(file => /\.csv$/i.test(file.name));
    if (!files.length) {
      setStatus("La carpeta seleccionada no contiene archivos CSV.", "error");
      return;
    }
    if (files.length > 500) {
      setStatus("Selecciona una carpeta con hasta 500 CSV por importación.", "error");
      return;
    }
    const name = files[0].webkitRelativePath.split("/")[0];
    const entries = [];
    for (const file of files) {
      setStatus(`Evaluando CSV ${entries.length + 1} de ${files.length}…`);
      const original = file.webkitRelativePath.slice(name.length + 1).slice(0, 500);
      try {
        const { archivo } = await request(endpoint + params, "POST", file);
        entries.push({ original, archivo: archivo.archivo });
      } catch (error) {
        if (!error.status) throw error;
        entries.push({ original, error: error.message.slice(0, 500) });
      }
    }
    if (entries.every(entry => !entry.archivo)) {
      setStatus("Ningún CSV de la carpeta tiene un período válido para registrar.", "error");
      errors.replaceChildren(...entries.map(entry => {
        const item = document.createElement("li");
        item.textContent = `${entry.original} · ${entry.error}`;
        return item;
      }));
      return;
    }
    const batch = await request(`${endpoint}/carpetas`, "POST", { nombre: name, archivos: entries });
    await refresh(batch.carpeta);
    setStatus(`${dateRange(batch.desde, batch.hasta)} · ${batch.validos} de ${entries.length} CSV registrados.`, "success");
    panel.open = true;
    toast("Carpeta registrada");
    folderPicker.value = "";
    showFolderSelection();
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (submit.disabled) return;
    const isFolder = currentSource() === "folder";
    const file = isFolder ? null : picker.files[0];
    if (isFolder ? !folderPicker.files.length : !file) {
      setStatus("Selecciona una carpeta o un CSV.", "error");
      return;
    }
    submit.disabled = true;
    setStatus("Identificando los períodos de las cotizaciones…");
    const params = zone.value.trim() ? `?${new URLSearchParams({ zona: zone.value.trim() })}` : "";
    errors.replaceChildren();
    try {
      if (!file) {
        await importFolder(params);
        return;
      }
      const batchParams = new URLSearchParams(params);
      batchParams.set("lote", file.name);
      const { lote } = await request(`${endpoint}?${batchParams}`, "POST", file);
      await refresh(lote.carpeta);
      setStatus(`${dateRange(lote.desde, lote.hasta)} · ${lote.validos} de ${lote.archivos.length} búsquedas registradas.`, "success");
      panel.open = true;
      toast("Archivo registrado");
      if (lote.validos === 1) {
        const record = lote.archivos.find(entry => entry.archivo);
        await showPeriod(record, record.archivo);
      }
      picker.value = "";
      showFileSelection();
    } catch (error) {
      setStatus(error.status ? error.message : "No se pudo conectar con Radar local para registrar el archivo.", "error");
    } finally {
      submit.disabled = false;
    }
  });
}
