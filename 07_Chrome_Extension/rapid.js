export async function initRapid(request) {
  const form = document.querySelector("#rapid-form");
  const status = document.querySelector("#rapid-status");
  const submit = document.querySelector("#rapid-submit");
  const result = document.querySelector("#rapid-result");
  const mode = form.elements.namedItem("mode");
  const age = form.elements.namedItem("driver_age");
  let ready = false;

  function syncMode() {
    const periods = mode.value === "periods";
    document.querySelector("#rapid-earliest").hidden = !periods;
    age.required = periods;
    age.min = periods ? 30 : 1;
    age.max = periods ? 70 : 120;
    age.placeholder = periods ? "30 a 70" : "Opcional";
  }

  function addText(element, value) {
    const paragraph = document.createElement("p");
    paragraph.textContent = value;
    element.append(paragraph);
  }

  function render(outcome) {
    result.replaceChildren();
    result.hidden = false;
    const { counts, coverage, queries, record, rankings } = outcome;
    if (!record) {
      addText(result, outcome.message || "Radar no pudo completar la consulta.");
      return;
    }

    addText(result, `${counts.VERIFICADA} verificadas · ${counts.PENDIENTE} pendientes · ${counts.DESCARTADA} descartadas`);
    const calls = `${queries.availability ?? 0} consultas de disponibilidad · ${queries.details ?? 0} detalles`;
    const scope = coverage.planned === undefined
      ? coverage.status === "completed" ? "Conjunto devuelto revisado" : "Cobertura parcial"
      : `${coverage.complete}/${coverage.planned} períodos completos`;
    addText(result, `${scope} · ${calls}`);
    for (const row of outcome.best ?? []) {
      addText(result, `${row.provider} · ${row.vehicle || "Vehículo según disponibilidad"} · ${row.passengers} plazas · ${row.currency} ${row.total} total · ${row.daily}/día`);
      addText(result, `Pago al recoger · Cancelación gratuita hasta ${row.deadline}`);
    }
    if (rankings) {
      const total = rankings.by_total[0];
      const daily = rankings.by_daily[0];
      const marginal = rankings.by_increment[0];
      if (total) addText(result, `Menor total · ${total.currency} ${total.total} · ${total.provider}`);
      if (daily) addText(result, `Menor precio diario · ${daily.currency} ${daily.average_daily} · ${daily.provider}`);
      if (marginal) addText(result, `Menor costo marginal · ${marginal.to.currency} ${marginal.marginal_daily} por día adicional`);
    }

    const copy = document.createElement("button");
    copy.type = "button";
    copy.textContent = "Copiar informe para el chat";
    copy.addEventListener("click", async () => {
      const reference = `Radar, analiza la consulta Rapid guardada en ${record}`;
      try {
        await navigator.clipboard.writeText(reference);
        copy.textContent = "Referencia copiada";
      } catch {
        const input = document.createElement("input");
        input.readOnly = true;
        input.setAttribute("aria-label", "Referencia para el chat");
        input.value = reference;
        copy.replaceWith(input);
        input.select();
      }
    });
    result.append(copy);
  }

  async function follow(job) {
    submit.disabled = true;
    status.textContent = "Consultando disponibilidad y detalles de las tarifas…";
    for (;;) {
      const outcome = await request(`/rapid/jobs/${job}`);
      if (outcome.status !== "running") {
        await chrome.storage.local.set({ rapidResult: outcome });
        await chrome.storage.local.remove("rapidJob");
        status.textContent = outcome.status === "completed" ? "Consulta completada." : "Consulta incompleta.";
        render(outcome);
        return;
      }
      await new Promise(resolve => setTimeout(resolve, 1500));
    }
  }

  mode.addEventListener("change", syncMode);
  syncMode();
  form.addEventListener("submit", async event => {
    event.preventDefault();
    submit.disabled = true;
    result.hidden = true;
    try {
      const values = Object.fromEntries(new FormData(form));
      values.driver_age = values.driver_age ? Number(values.driver_age) : null;
      values.earliest_dropoff_date = values.mode === "periods" ? values.earliest_dropoff_date || null : null;
      const { job } = await request("/rapid/jobs", "POST", values);
      await chrome.storage.local.set({ rapidJob: job });
      await follow(job);
    } catch (error) {
      status.textContent = error.message;
    } finally {
      submit.disabled = !ready;
    }
  });
  try {
    ({ ready } = await request("/rapid/status"));
    const { rapidJob, rapidResult } = await chrome.storage.local.get(["rapidJob", "rapidResult"]);
    const blocked = "Falta acceso de producción a Expedia Rapid. Radar aún no ha enviado consultas.";
    status.textContent = ready ? "Rapid de producción configurado." : blocked;
    if (rapidJob) await follow(rapidJob);
    else if (rapidResult) render(rapidResult);
  } catch (error) {
    status.textContent = error.status ? error.message : "El servicio local de Radar no respondió.";
    if (error.status === 404) await chrome.storage.local.remove("rapidJob");
  } finally {
    submit.disabled = !ready;
  }
}
