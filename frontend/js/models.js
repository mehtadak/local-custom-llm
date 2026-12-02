import { api } from "./api.js";
import { h, confirmButton } from "./dom.js";

const FIT = {
  good: "Runs well on this computer",
  slow: "Runs slowly on this computer",
  too_large: "Too large for this computer",
  cloud: "Runs on Ollama's servers",
  unknown: "Not rated",
};

// Friendlier names for Ollama's download steps.
const STEPS = [
  [/^verifying/, "Verifying"],
  [/^(writing manifest|success)/, "Finishing"],
];

let state = null;        // last response from GET /api/models
let install = null;      // { name, allowCloud, step, percent, error } while a download runs
let live = null;         // the status and bar elements of the row that is downloading
let cloudOpen = false;
let body, notice, flashMessage, flashTimer;

const busy = () => install !== null && !install.error;

export function initModels() {
  body = document.getElementById("models-body");
  notice = h("p", { class: "error", role: "alert", hidden: true });
  flashMessage = h("p", { class: "note", role: "status" });
  body.replaceChildren(h("p", { class: "empty", role: "status" }, "Checking Ollama and this computer"));
}

export async function refreshModels() {
  try {
    state = await api.getModels();
    notice.hidden = true;
    renderAll();
  } catch (err) {
    body.replaceChildren(
      h("p", { class: "empty error" }, `${err.message} `,
        h("button", { class: "btn btn-text", type: "button", onclick: refreshModels }, "Try again")),
    );
  }
}

/* ---------- messages ---------- */

function flash(text) {
  flashMessage.textContent = text;
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => { flashMessage.textContent = ""; }, 6000);
}

function showError(text) {
  notice.textContent = text;
  notice.hidden = false;
}

/* ---------- page ---------- */

function renderAll() {
  live = null;
  document.getElementById("models-meta").textContent = state.active ? `Using ${state.active}` : "";

  const models = [...state.models];
  if (install && !models.some((m) => m.name === install.name)) {
    // A model typed into the custom box isn't in the catalog yet; show its download anyway.
    models.unshift({
      name: install.name, description: "", size_gb: 0, local: true, thinking: null,
      fit: "unknown", installed: false, active: false,
    });
  }
  const installed = models.filter((m) => m.installed);
  const available = models.filter((m) => !m.installed && m.local);
  const cloud = models.filter((m) => !m.installed && !m.local);

  body.replaceChildren(
    h("div", { class: "grid" },
      h("div", { class: "col-main" },
        notice,
        flashMessage,
        state.ollama_running ? null : ollamaDown(),
        section("Installed", installed, "No models installed yet. Install one below to start asking questions."),
        section("Available for this computer", available, "Every local model in the list is installed."),
        cloudSection(cloud),
        customForm(),
      ),
      h("aside", { class: "col-margin" }, hardwarePanel(state.hardware)),
    ),
  );
  paintProgress();
}

function ollamaDown() {
  return h("p", { class: "empty" },
    "Ollama isn't running. Install it from ",
    h("a", { href: "https://ollama.com/download", target: "_blank", rel: "noopener" }, "ollama.com/download"),
    ", start it, then ",
    h("button", { class: "btn btn-text", type: "button", onclick: refreshModels }, "check again"),
    ".",
  );
}

function section(title, models, emptyText) {
  return h("section", { class: "models-section" },
    h("h2", {}, title),
    models.length
      ? h("ul", { class: "rows" }, ...models.map(modelRow))
      : h("p", { class: "empty" }, emptyText),
  );
}

function cloudSection(models) {
  if (!models.length) return null;
  const details = h("details", { class: "cloud", open: cloudOpen },
    h("summary", {}, "Cloud models, not local"),
    h("p", { class: "note" },
      "These run on Ollama's servers. Your questions, and the passages from your documents that go with them, leave this computer."),
    h("ul", { class: "rows" }, ...models.map(modelRow)),
  );
  details.addEventListener("toggle", () => { cloudOpen = details.open; });
  return details;
}

function hardwarePanel(hw) {
  const graphics = hw.gpu
    ? `${hw.gpu.name}, ${hw.gpu.vram_gb} GB`
    : hw.apple_silicon ? "Apple silicon, shares system memory" : "No NVIDIA GPU detected";
  const spec = (label, value) => h("div", { class: "spec" }, h("dt", {}, label), h("dd", {}, value));
  return h("div", { class: "hardware" },
    h("h2", {}, "This computer"),
    h("dl", {}, spec("Graphics", graphics), spec("Memory", `${hw.ram_gb} GB`), spec("System", hw.os)),
    h("p", { class: "note" },
      "Ratings compare each model's size with this memory. They are estimates, and a model rated slow still runs."),
  );
}

/* ---------- rows ---------- */

function modelRow(m) {
  const downloading = install?.name === m.name;
  const locked = !state.ollama_running || busy();

  const info = h("div", {},
    h("div", { class: "model-name" }, m.name),
    m.description ? h("div", { class: "row-desc" }, m.description) : null,
  );
  const row = h("li", { class: "row" }, info, h("div", { class: "row-actions" }, ...rowActions(m, downloading, locked)));

  if (downloading) {
    const status = h("div", { class: install.error ? "row-meta error" : "row-meta" }, install.error ?? "");
    const bar = h("div", { class: "progress", hidden: Boolean(install.error) }, h("span"));
    info.append(status);
    row.append(bar);
    if (!install.error) live = { status, bar };
  } else {
    info.append(metaLine(m));
  }
  return row;
}

function metaLine(m) {
  return h("div", { class: "meta-line" },
    m.size_gb ? h("span", { class: "row-meta" }, `${m.size_gb} GB`) : null,
    h("span", { class: "fit" }, FIT[m.fit] ?? FIT.unknown),
    m.thinking ? h("span", { class: "fit" }, "Shows its reasoning first") : null,
  );
}

function rowActions(m, downloading, locked) {
  if (downloading) {
    if (!install.error) return [];
    return [
      h("button", { class: "btn btn-text", type: "button", onclick: () => startInstall(install.name, install.allowCloud) }, "Retry"),
      h("button", { class: "btn btn-text", type: "button", onclick: () => { install = null; renderAll(); } }, "Dismiss"),
    ];
  }

  if (m.installed) {
    if (m.active) return [h("span", { class: "tag" }, "Active")];
    return [
      h("button", { class: "btn btn-quiet", type: "button", disabled: locked, "aria-label": `Use ${m.name}`, onclick: () => useModel(m.name) }, "Use"),
      confirmButton({
        label: "Remove", armedLabel: "Confirm remove",
        ariaLabel: `Remove ${m.name}`, armedAriaLabel: `Confirm removing ${m.name}`,
        disabled: locked, onConfirm: () => removeModel(m.name),
      }),
    ];
  }

  if (!m.local) {
    return [confirmButton({
      label: "Install", armedLabel: "Confirm, not local",
      ariaLabel: `Install ${m.name}`,
      armedAriaLabel: `Confirm installing ${m.name}, which runs on Ollama's servers`,
      className: "btn btn-quiet", disabled: locked, onConfirm: () => startInstall(m.name, true),
    })];
  }

  return [h("button", {
    class: "btn btn-quiet", type: "button", disabled: locked,
    "aria-label": `Install ${m.name}`, onclick: () => startInstall(m.name),
  }, m.fit === "too_large" ? "Install anyway" : "Install")];
}

/* ---------- actions ---------- */

async function useModel(name) {
  try {
    await api.setActiveModel(name);
    flash(`Now using ${name}`);
    await refreshModels();
  } catch (err) {
    showError(err.message);
  }
}

async function removeModel(name) {
  try {
    await api.removeModel(name);
    flash(`Removed ${name}`);
    await refreshModels();
  } catch (err) {
    showError(err.message);
  }
}

async function startInstall(name, allowCloud = false) {
  notice.hidden = true;
  install = { name, allowCloud, step: "Starting", percent: null, error: null };
  renderAll();
  try {
    for await (const event of api.installModel(name, allowCloud)) {
      if (event.type === "error") throw new Error(event.message);
      if (event.type === "progress") {
        install.percent = event.percent;
        install.step = STEPS.find(([pattern]) => pattern.test(event.status))?.[1] ?? install.step;
        paintProgress();                         // update in place so keyboard focus isn't lost
      }
    }
    install = null;
    flash(`Installed ${name}`);
    await refreshModels();
  } catch (err) {
    install.error = err.message;
    renderAll();
  }
}

function paintProgress() {
  if (!live || !install) return;
  live.status.textContent =
    install.percent != null ? `Downloading ${Math.round(install.percent)}%` : install.step;
  live.bar.classList.toggle("is-indeterminate", install.percent == null);
  live.bar.style.setProperty("--pct", `${install.percent ?? 0}%`);
}

/* ---------- custom model ---------- */

function customForm() {
  const locked = !state.ollama_running || busy();
  const input = h("input", {
    class: "field", type: "text", name: "model", autocomplete: "off", spellcheck: "false",
    placeholder: "deepseek-r1:7b", "aria-labelledby": "custom-title", "aria-describedby": "custom-hint",
  });
  const message = h("p", { class: "error", role: "alert", hidden: true });

  const form = h("form", { class: "custom" },
    h("h2", { id: "custom-title" }, "Install another model"),
    h("p", { class: "note", id: "custom-hint" },
      "Use any name from ollama.com/library, or a GGUF model from Hugging Face as hf.co/user/repo."),
    h("div", { class: "custom-row" }, input,
      h("button", { class: "btn btn-primary", type: "submit", disabled: locked }, "Install")),
    message,
  );

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const name = input.value.trim();
    if (!name) return;
    if (name.endsWith(":cloud")) {
      message.textContent = "Cloud models run off this computer. Install them from the cloud list above.";
      message.hidden = false;
      return;
    }
    startInstall(name);
  });
  return form;
}