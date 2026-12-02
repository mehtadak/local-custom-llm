import { api } from "./api.js";
import { initDocuments, refreshDocuments } from "./documents.js";
import { initModels, refreshModels } from "./models.js";
import { initAsk, refreshAsk } from "./ask.js";

const VIEWS = ["ask", "documents", "models"];
const TITLES = { ask: "Ask", documents: "Documents", models: "Models" };
const main = document.getElementById("main");

function currentRoute() {
  const name = location.hash.replace(/^#\//, "");
  return VIEWS.includes(name) ? name : "ask";
}

function render({ moveFocus }) {
  const route = currentRoute();
  for (const name of VIEWS) {
    document.getElementById(`view-${name}`).hidden = name !== route;
  }
  document.querySelectorAll("[data-route]").forEach((link) => {
    if (link.dataset.route === route) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  document.title = `${TITLES[route]} - Local LLM`;
  if (route === "documents") refreshDocuments();
  if (route === "models") refreshModels();
  if (route === "ask") refreshAsk();
  if (moveFocus) main.focus();                   // keyboard and screen-reader users land on the new page
}

async function refreshStatus() {
  const el = document.getElementById("status");
  try {
    const { ollama_running: running } = await api.getModels();
    el.textContent = running ? "Ollama is running" : "Ollama isn't running";
  } catch {
    el.textContent = "Can't reach the server";
  }
}

window.addEventListener("hashchange", () => render({ moveFocus: true }));
initDocuments();
initModels();
initAsk();
render({ moveFocus: false });
refreshStatus();
setTimeout(() => document.documentElement.classList.remove("booting"), 900);