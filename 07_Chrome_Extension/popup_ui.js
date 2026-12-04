const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const isTabView = () => document.documentElement.classList.contains("view-tab");

export function icon(name, className = "icon") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", className);
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#${name}`);
  svg.append(use);
  return svg;
}

let toastTimer;

export function toast(message) {
  const element = $("#toast");
  const text = $("#toast-text");
  if (!element || !text) return;
  text.textContent = message;
  element.classList.add("is-visible");
  clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => element.classList.remove("is-visible"), 2600);
}

export async function copyText(text) {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return;
    } catch {
      // Fallback para contextos sin permisos de portapapeles.
    }
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.append(area);
  area.select();
  const copied = document.execCommand("copy");
  area.remove();
  if (!copied) throw new Error("No se pudo copiar");
}

export function activateTab(name) {
  const tab = $(`.tab[data-tab="${name}"]`);
  if (tab) tab.click();
}

/* ------------------------------- Acordeones ------------------------------ */

export function setupAccordion(acc) {
  const head = $(".acc-head", acc);
  const body = $(".acc-body", acc);
  if (!head || !body) return;

  const setOpen = (open) => {
    acc.classList.toggle("is-open", open);
    head.setAttribute("aria-expanded", String(open));
    body.toggleAttribute("inert", !open);
  };

  setOpen(acc.classList.contains("is-open"));
  if (acc.hasAttribute("data-open-on-tab") && isTabView()) setOpen(true);

  head.addEventListener("click", () => {
    setOpen(!acc.classList.contains("is-open"));
  });

  Object.defineProperty(acc, "open", {
    configurable: true,
    get: () => acc.classList.contains("is-open"),
    set: (value) => setOpen(Boolean(value)),
  });
}

function setupAccordions(root = document) {
  $$(".acc", root).forEach(setupAccordion);
}

/* ---------------------------------- Tabs --------------------------------- */

function setupTabs(initialTab) {
  const tabs = $$(".tab");
  const panels = $$(".panel");
  const names = tabs.map((tab) => tab.dataset.tab);

  const activate = (name, focus = false) => {
    tabs.forEach((tab) => {
      const active = tab.dataset.tab === name;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      if (active && focus) tab.focus();
    });

    panels.forEach((panel) => {
      panel.hidden = panel.dataset.panel !== name;
    });

    document.body.dataset.tab = name;
    const main = $("#app-main");
    if (main) main.scrollTop = 0;
  };

  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => activate(tab.dataset.tab));
    tab.addEventListener("keydown", (event) => {
      let next = null;
      if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
      if (event.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
      if (event.key === "Home") next = 0;
      if (event.key === "End") next = tabs.length - 1;
      if (next !== null) {
        event.preventDefault();
        activate(tabs[next].dataset.tab, true);
      }
    });
  });

  const initial = location.hash.replace("#", "");
  activate(names.includes(initial) ? initial : initialTab);
}

function setupHeader() {
  const toggle = $("#view-toggle");
  if (!toggle) return;

  if (isTabView()) {
    toggle.href = "popup.html?view=popup";
    toggle.target = "_self";
    toggle.title = "Ver en tamaño popup";
    toggle.setAttribute("aria-label", "Ver en tamaño popup");
  } else {
    toggle.href = "popup.html?view=tab";
    toggle.target = "_blank";
    toggle.title = "Abrir en pestaña";
    toggle.setAttribute("aria-label", "Abrir en pestaña");
  }
}

export function setupPopup(initialTab) {
  setupAccordions();
  setupTabs(initialTab);
  setupHeader();
}
