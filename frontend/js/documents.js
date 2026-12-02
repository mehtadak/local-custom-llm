import { api } from "./api.js";
import { h, formatDate } from "./dom.js";

const ALLOWED = [".txt", ".md", ".pdf"];
const MAX_BYTES = 20 * 1024 * 1024;   // mirrors the backend limit; the server stays the authority

let dropzone, fileInput, queue, notice, list;
let pending = Promise.resolve();      // uploads run one at a time, in order

export function initDocuments() {
  fileInput = h("input", { type: "file", multiple: true, accept: ALLOWED.join(","), hidden: true });
  const pick = h("button", { class: "btn btn-quiet", type: "button", onclick: () => fileInput.click() }, "Choose files");

  dropzone = h("div", { class: "dropzone" },
    h("h2", {}, "Drop files here"),
    h("p", {}, "Text, Markdown or PDF, up to 20 MB each."),
    h("div", { class: "dropzone-actions" }, pick),
    fileInput,
  );
  queue = h("ul", { class: "rows", "aria-live": "polite" });
  notice = h("p", { class: "error", role: "alert", hidden: true });
  list = h("ul", { class: "rows" });

  document.getElementById("documents-body").replaceChildren(
    h("div", { class: "grid" },
      h("div", { class: "col-main" }, dropzone, queue, notice, list),
      h("aside", { class: "col-margin notes" },
        h("p", {}, "Each file is split into short passages and indexed with a model running on this computer. Nothing is sent anywhere else."),
        h("p", {}, "Uploading a file with the same name replaces the older copy."),
        h("p", {}, "PDFs that are scans of paper can't be read yet."),
      ),
    ),
  );

  bindDrop();
  fileInput.addEventListener("change", () => {
    upload([...fileInput.files]);
    fileInput.value = "";             // lets the same file be chosen again later
  });
}

export async function refreshDocuments() {
  try {
    renderList(await api.listDocuments());
    notice.hidden = true;
  } catch (err) {
    list.replaceChildren(
      h("li", { class: "empty error" }, `${err.message} `,
        h("button", { class: "btn btn-text", type: "button", onclick: refreshDocuments }, "Try again")),
    );
  }
}

/* ---------- drag and drop ---------- */

function bindDrop() {
  // Without this, dropping a file slightly outside the zone makes the browser open it.
  for (const type of ["dragover", "drop"]) window.addEventListener(type, (e) => e.preventDefault());

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("is-over");
  });
  dropzone.addEventListener("dragleave", (e) => {
    if (!dropzone.contains(e.relatedTarget)) dropzone.classList.remove("is-over");
  });
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("is-over");
    upload([...e.dataTransfer.files]);
  });
}

/* ---------- uploading ---------- */

function upload(files) {
  if (!files.length) return;
  const items = files.map((file) => ({ file, row: makeQueueRow(file.name) }));
  pending = pending.then(() => processAll(items));
}

async function processAll(items) {
  for (const { file, row } of items) {
    const problem = check(file);
    if (problem) {
      row.failed(problem);
      continue;
    }
    row.working();
    try {
      const result = await api.uploadDocument(file);
      if (result.status === "ok") {
        row.done();
        await refreshDocuments();
      } else {
        row.failed(result.message);
      }
    } catch (err) {
      row.failed(err.message);
    }
  }
}

function check(file) {
  const dot = file.name.lastIndexOf(".");
  const ext = dot === -1 ? "" : file.name.slice(dot).toLowerCase();
  if (!ALLOWED.includes(ext)) return "Unsupported type. Use .txt, .md or .pdf.";
  if (file.size === 0) return "The file is empty.";
  if (file.size > MAX_BYTES) return "Larger than 20 MB.";
  return null;
}

function makeQueueRow(name) {
  const status = h("span", { class: "row-meta" }, "Waiting");
  const bar = h("div", { class: "progress is-indeterminate", hidden: true }, h("span"));
  const action = h("div");
  const el = h("li", { class: "row" },
    h("div", {}, h("div", { class: "row-title" }, name), status),
    action,
    bar,
  );
  queue.append(el);

  return {
    working() {
      status.textContent = "Reading and indexing";
      bar.hidden = false;
    },
    done() {
      el.remove();
    },
    failed(message) {
      bar.hidden = true;
      status.textContent = message;
      status.classList.add("error");
      action.replaceChildren(
        h("button", { class: "btn btn-text", type: "button", onclick: () => el.remove() }, "Dismiss"),
      );
    },
  };
}

/* ---------- document list ---------- */

function renderList(docs) {
  if (!docs.length) {
    list.replaceChildren(
      h("li", { class: "empty" }, "No documents yet. Drop a file above and it will appear here once it's indexed."),
    );
    return;
  }
  list.replaceChildren(...docs.map(documentRow));
}

function documentRow(doc) {
  const passages = `${doc.chunk_count} ${doc.chunk_count === 1 ? "passage" : "passages"}`;
  return h("li", { class: "row" },
    h("div", {},
      h("div", { class: "row-title" }, doc.source),
      h("div", { class: "row-meta" }, `${passages}, added ${formatDate(doc.created_at)}`),
    ),
    removeButton(doc),
  );
}

/** Two clicks to delete: the first arms the button, the second confirms. It disarms itself after 4 seconds. */
function removeButton(doc) {
  const btn = h("button", { class: "btn btn-text", type: "button", "aria-label": `Remove ${doc.source}` }, "Remove");
  let timer;

  const disarm = () => {
    btn.classList.remove("is-danger");
    btn.textContent = "Remove";
    btn.setAttribute("aria-label", `Remove ${doc.source}`);
  };

  btn.addEventListener("click", async () => {
    if (!btn.classList.contains("is-danger")) {
      btn.classList.add("is-danger");
      btn.textContent = "Confirm remove";
      btn.setAttribute("aria-label", `Confirm removing ${doc.source}`);
      timer = setTimeout(disarm, 4000);
      return;
    }
    clearTimeout(timer);
    btn.disabled = true;
    try {
      await api.deleteDocument(doc.document_id);
      await refreshDocuments();
    } catch (err) {
      btn.disabled = false;
      disarm();
      notice.textContent = err.message;
      notice.hidden = false;
    }
  });
  return btn;
}