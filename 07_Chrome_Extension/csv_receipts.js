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

function offerItem(offer) {
  const item = document.createElement("li");
  const title = document.createElement("strong");
  const total = document.createElement("strong");
  const conditions = document.createElement("p");
  title.textContent = offer.modelo || offer.categoria || "Vehículo sin modelo indicado";
  const digits = new Intl.NumberFormat("es-DO", { maximumFractionDigits: 2 }).format(Number(offer.total));
  total.className = "total";
  total.textContent = offer.moneda === "$" ? `$${digits}` : `${offer.moneda} ${digits}`;
  conditions.textContent = [offer.arrendadora, offer.modelo && offer.categoria, offer.transmision,
    offer.pago, offer.cancelacion].filter(Boolean).join(" · ");
  item.append(title, total, conditions);
  return item;
}

export function initCsvReceipts(request, importView) {
  const panel = document.getElementById("csv-panel");
  const form = document.getElementById("csv-form");
  const picker = document.getElementById("csv-file");
  const folderPicker = document.getElementById("csv-folder");
  const zone = document.getElementById("csv-zone");
  const status = document.getElementById("csv-status");
  const list = document.getElementById("csv-receipts");
  const folders = document.getElementById("csv-folders");
  const folderSection = document.getElementById("csv-folder-section");
  const errors = document.getElementById("csv-errors");
  const submit = form.querySelector("button");
  const periodForm = document.getElementById("csv-period");
  const pickup = document.getElementById("pickup");
  const dropoff = document.getElementById("dropoff");
  const selector = document.getElementById("offer-file");
  const selectorLabel = document.getElementById("offer-file-label");
  const offerStatus = document.getElementById("offer-status");
  const ranking = document.getElementById("csv-offers");
  const connection = document.getElementById("connection");
  let queryId = 0;

  function renderFolders(records, highlighted) {
    folderSection.hidden = records.length === 0;
    folders.replaceChildren(...records.map(folder => {
      const group = document.createElement("details");
      const heading = document.createElement("summary");
      const archive = document.createElement("p");
      const files = document.createElement("ul");
      group.open = folder.carpeta === highlighted;
      heading.textContent = `${folder.nombre_original} · ${dateRange(folder.desde, folder.hasta)} · ${folder.validos}/${folder.archivos.length} CSV`;
      archive.className = "hint";
      archive.textContent = folder.carpeta;
      for (const record of folder.archivos) {
        const row = document.createElement("li");
        const filename = document.createElement("strong");
        const detail = document.createElement("p");
        filename.textContent = record.original;
        detail.textContent = record.archivo
          ? `${dateRange(record.recogida, record.devolucion)} · ${record.ofertas_visibles} ofertas con total`
          : record.error;
        row.append(filename, detail);
        if (record.archivo) {
          const consult = document.createElement("button");
          consult.type = "button";
          consult.textContent = "Ver ofertas de este CSV";
          consult.addEventListener("click", async () => {
            await showPeriod(record, record.archivo);
            periodForm.scrollIntoView({ block: "start" });
          });
          row.append(consult);
        }
        files.append(row);
      }
      group.append(heading, archive, files);
      return group;
    }));
  }

  async function query(file) {
    if (!periodForm.reportValidity()) return;
    const current = ++queryId;
    const params = new URLSearchParams({ recogida: pickup.value, devolucion: dropoff.value });
    if (file) params.set("archivo", file);
    offerStatus.textContent = "Consultando archivos registrados…";
    ranking.replaceChildren();
    selectorLabel.hidden = true;
    try {
      const result = await request(`${endpoint}/ofertas?${params}`);
      if (current !== queryId) return;
      connection.textContent = "Conectado";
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
      const source = `${seleccion.archivo} · ${seleccion.recogida.slice(11, 16)}–${seleccion.devolucion.slice(11, 16)}`;
      if (!ofertas.length) {
        offerStatus.textContent = `${source}. El CSV carece de totales comparables en una sola moneda.`;
        return;
      }
      const currencyNote = ofertas[0].moneda === "$" ? " La moneda del símbolo $ está por confirmar." : "";
      offerStatus.textContent = `${ofertas.length} de ${seleccion.ofertas_visibles} ofertas con total, de menor a mayor. ` +
        `${source}. Precios observados.${currencyNote}`;
      ranking.replaceChildren(...ofertas.map(offerItem));
    } catch (error) {
      if (current !== queryId) return;
      if (!error.status) connection.textContent = "Sin conexión";
      offerStatus.textContent = error.status ? error.message : "No se pudo consultar el historial local.";
    }
  }

  async function refresh(received, folder) {
    try {
      const { archivos, carpetas } = await request(endpoint);
      connection.textContent = "Conectado";
      renderFolders(carpetas, folder);
      const records = received ? [received, ...archivos.filter(record => record.archivo !== received.archivo)] : archivos;
      list.replaceChildren(...records.map(record => {
        const item = document.createElement("li");
        const title = document.createElement("strong");
        const body = document.createElement("p");
        title.textContent = record.archivo;
        body.textContent = describe(record);
        item.append(title, body);
        return item;
      }));
      return records;
    } catch {
      connection.textContent = "Sin conexión";
      status.textContent = "No se pudieron leer los archivos. Comprueba que Radar local esté conectado.";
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
    if (records?.length === 0) status.textContent = "Importa un CSV para consultar ofertas.";
  });

  if (!importView) return;
  document.body.classList.add("import-workspace");
  document.getElementById("csv-open").hidden = true;
  form.hidden = false;
  panel.open = true;

  folderPicker.addEventListener("change", () => {
    if (folderPicker.files.length) picker.value = "";
    submit.textContent = folderPicker.files.length ? "Registrar carpeta" : "Registrar archivo";
  });
  picker.addEventListener("change", () => {
    if (picker.files.length) folderPicker.value = "";
    submit.textContent = "Registrar archivo";
  });

  async function importFolder(params) {
    const files = Array.from(folderPicker.files).filter(file => /\.csv$/i.test(file.name));
    if (!files.length) {
      status.textContent = "La carpeta seleccionada no contiene archivos CSV.";
      return;
    }
    if (files.length > 500) {
      status.textContent = "Selecciona una carpeta con hasta 500 CSV por importación.";
      return;
    }
    const name = files[0].webkitRelativePath.split("/")[0];
    const entries = [];
    for (const file of files) {
      status.textContent = `Evaluando CSV ${entries.length + 1} de ${files.length}…`;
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
      status.textContent = "Ningún CSV de la carpeta tiene un período válido para registrar.";
      errors.replaceChildren(...entries.map(entry => {
        const item = document.createElement("li");
        item.textContent = `${entry.original} · ${entry.error}`;
        return item;
      }));
      return;
    }
    const batch = await request(`${endpoint}/carpetas`, "POST", { nombre: name, archivos: entries });
    await refresh(null, batch.carpeta);
    status.textContent = `${dateRange(batch.desde, batch.hasta)} · ${batch.validos} de ${entries.length} CSV registrados.`;
    folderPicker.value = "";
    submit.textContent = "Registrar archivo";
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const file = picker.files[0];
    if (!file && !folderPicker.files.length) {
      status.textContent = "Selecciona una carpeta o un CSV.";
      return;
    }
    submit.disabled = true;
    status.textContent = "Validando período de la cotización…";
    const params = zone.value.trim() ? `?${new URLSearchParams({ zona: zone.value.trim() })}` : "";
    errors.replaceChildren();
    try {
      if (!file) {
        await importFolder(params);
        return;
      }
      const result = await request(endpoint + params, "POST", file);
      status.textContent = result.nuevo ? "Archivo registrado." : "Este archivo ya estaba registrado.";
      await Promise.all([refresh(result.archivo), showPeriod(result.archivo)]);
      picker.value = "";
    } catch (error) {
      status.textContent = error.status ? error.message : "No se pudo conectar con Radar local para registrar el archivo.";
    } finally {
      submit.disabled = false;
    }
  });
}
