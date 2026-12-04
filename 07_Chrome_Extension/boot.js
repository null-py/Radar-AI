// Se ejecuta antes de pintar el body para evitar el salto de ancho
// cuando la vista se abre como pestaña: popup.html?view=tab
const view = new URLSearchParams(location.search);
if (view.get("view") === "tab" || view.has("plan") || view.has("csv")) {
  document.documentElement.classList.add("view-tab");
} else if (!view.has("view")) {
  document.documentElement.classList.add("action-popup");
}
