import { initCsvReceipts } from "./csv_receipts.js";
import { initExpediaPlanner } from "./expedia_planner.js";
import { setupPopup } from "./popup_ui.js";

async function request(path, method = "GET", data) {
  const headers = { "X-Radar-Client": "chrome-extension" };
  const file = data instanceof File;
  if (data) headers["Content-Type"] = file ? "text/csv" : "application/json";
  const response = await fetch("http://127.0.0.1:8766" + path, {
    method,
    headers,
    body: file ? data : data ? JSON.stringify(data) : undefined,
    signal: AbortSignal.timeout(method === "POST" ? 30000 : 8000),
  });
  const body = await response.json();
  if (!response.ok) {
    const error = new Error(typeof body.detail === "string" ? body.detail : "Radar rechazó la solicitud.");
    error.status = response.status;
    throw error;
  }
  return body;
}

const importView = new URLSearchParams(location.search).has("csv");
setupPopup(importView ? "csv" : "plan");

initExpediaPlanner();
initCsvReceipts(request);
