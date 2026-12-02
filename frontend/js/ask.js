import { api } from "./api.js";
import { h, confirmButton } from "./dom.js";

let thread, emptyEl, noteEl, input, sendBtn, stopBtn, clearBtn;
let ready = false;            // Ollama up, a model installed, at least one document
let streaming = false;
let controller = null;
let historyLoaded = false;
let turnCount = 0;
let turnCounter = 0;          // unique ids, so source anchors never collide across turns

export function initAsk() {
  emptyEl = h("p", { class: "empty" },
    "Ask a question about your documents. Each answer shows the passages it came from, beside the answer.");
  thread = h("div", { class: "thread" }, emptyEl);
  noteEl = h("p", { class: "note", role: "status", hidden: true });

  input = h("textarea", {
    class: "field composer-input", rows: "1", maxlength: "4000",
    placeholder: "Ask about your documents", "aria-label": "Your question",
  });
  sendBtn = h("button", { class: "btn btn-primary", type: "submit" }, "Send");
  stopBtn = h("button", { class: "btn btn-quiet", type: "button", hidden: true, onclick: () => controller?.abort() }, "Stop");
  clearBtn = confirmButton({
    label: "Clear conversation", armedLabel: "Confirm clear",
    ariaLabel: "Clear conversation", armedAriaLabel: "Confirm clearing the whole conversation",
    onConfirm: clearConversation,
  });

  const form = h("form", { class: "composer-form" },
    h("div", { class: "composer-row" }, input, sendBtn, stopBtn),
    h("div", { class: "composer-foot" },
      h("span", { class: "meta" }, "Enter to send, Shift+Enter for a new line"),
      clearBtn),
  );

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const question = input.value.trim();
    if (!question || !ready || streaming) return;
    input.value = "";
    autosize();
    send(question);
  });
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  document.getElementById("ask-body").replaceChildren(
    thread,
    h("div", { class: "composer" },
      h("div", { class: "grid" }, h("div", { class: "col-main" }, noteEl, form))),
  );
  updateComposer();
}

export async function refreshAsk() {
  try {
    const [state, docs] = await Promise.all([api.getModels(), api.listDocuments()]);
    document.getElementById("ask-meta").textContent = state.active ? `Using ${state.active}` : "";

    let problem = null;
    if (!state.ollama_running) {
      problem = ["Ollama isn't running. Start it, then ",
        h("button", { class: "btn btn-text", type: "button", onclick: refreshAsk }, "check again"), "."];
    } else if (!state.models.some((m) => m.active && m.installed)) {
      problem = ["No model is installed. Install one on the ", h("a", { href: "#/models" }, "Models page"), "."];
    } else if (docs.length === 0) {
      problem = ["Answers come only from your documents. ", h("a", { href: "#/documents" }, "Add a document"), " first."];
    }
    ready = problem === null;
    noteEl.replaceChildren(...(problem ?? []));
    noteEl.hidden = ready;
  } catch (err) {
    ready = false;
    noteEl.textContent = err.message;
    noteEl.hidden = false;
  }
  if (!historyLoaded && !streaming) await loadHistory();
  updateComposer();
}

/* ---------- composer ---------- */

function autosize() {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 160)}px`;
}

function updateComposer() {
  input.disabled = !ready;
  sendBtn.hidden = streaming;
  sendBtn.disabled = !ready;
  stopBtn.hidden = !streaming;
  clearBtn.disabled = streaming || turnCount === 0;
}

async function clearConversation() {
  try {
    await api.clearMessages();
    thread.replaceChildren(emptyEl);
    turnCount = 0;
  } catch (err) {
    noteEl.textContent = err.message;
    noteEl.hidden = false;
  }
  updateComposer();
}

/* ---------- scrolling ---------- */

const nearBottom = () => innerHeight + scrollY >= document.documentElement.scrollHeight - 160;
const scrollToBottom = () => scrollTo({ top: document.documentElement.scrollHeight });

/* ---------- history ---------- */

async function loadHistory() {
  try {
    const messages = await api.getMessages();
    for (let i = 0; i < messages.length - 1; i++) {
      if (messages[i].role === "user" && messages[i + 1].role === "assistant") {
        addTurn(messages[i].content).restore(messages[i + 1].content);
        i++;
      }
    }
    historyLoaded = true;
    if (turnCount) scrollToBottom();
  } catch { /* history is a convenience; try again on the next visit */ }
}

/* ---------- sending ---------- */

async function send(question) {
  streaming = true;
  controller = new AbortController();
  updateComposer();

  const turn = addTurn(question);
  scrollToBottom();
  let answerText = "";
  let thinkingText = "";
  let sources = [];

  try {
    for await (const event of api.ask(question, controller.signal)) {
      const stick = nearBottom();                    // only follow the stream if the reader hasn't scrolled away
      if (event.type === "sources") {
        sources = event.sources;
        turn.showSources(sources);
        turn.setStatus(sources.length ? "Writing an answer" : "");
      } else if (event.type === "thinking") {
        thinkingText += event.text;
        turn.showThinking(thinkingText);
        turn.setStatus("Thinking");
      } else if (event.type === "token") {
        answerText += event.text;
        turn.setAnswer(answerText);
        turn.setStatus("");
      } else if (event.type === "error") {
        throw new Error(event.message);
      }
      if (stick) scrollToBottom();
    }
    turn.finish(answerText, sources);
  } catch (err) {
    if (err.name === "AbortError") {
      turn.finish(answerText, sources, "Stopped");
    } else {
      turn.failed(err.message, () => {
        turn.remove();
        send(question);
      });
    }
  } finally {
    streaming = false;
    controller = null;
    updateComposer();
    refreshAsk();                                    // recheck Ollama and models after a failure
  }
}

/* ---------- one question and answer ---------- */

function addTurn(question) {
  const id = ++turnCounter;
  emptyEl.remove();
  turnCount++;

  const thinkingText = h("div", { class: "thinking-text" });
  const thinking = h("details", { class: "thinking", hidden: true }, h("summary", {}, "Thinking"), thinkingText);
  const answer = h("div", { class: "answer" });
  const status = h("p", { class: "row-meta turn-status", role: "status" }, "Searching your documents");
  const sourceList = h("ol", { class: "source-list" });
  const margin = h("aside", { class: "col-margin sources", "aria-label": "Sources for this answer" }, sourceList);

  const el = h("article", { class: "turn" },
    h("div", { class: "grid" },
      h("div", { class: "col-main" }, h("h2", { class: "question" }, question), thinking, answer, status),
      margin));
  thread.append(el);

  const setStatus = (text, isError = false) => {
    status.hidden = !text;
    status.classList.toggle("error", isError);
    status.replaceChildren(text);
  };

  return {
    setStatus,
    setAnswer(text) {
      if (thinking.open && !thinking.dataset.collapsed) {
        thinking.open = false;
        thinking.dataset.collapsed = "true";
      }
      answer.textContent = text;
    },
    showThinking(text) {
      if (thinking.hidden) {
        thinking.hidden = false;
        thinking.open = true;
      }
      thinkingText.textContent = text;
    },
    showSources(sources) {
      sourceList.replaceChildren(...sources.map((s) =>
        h("li", { class: "source", id: `src-${id}-${s.n}`, tabindex: "-1" },
          h("span", { class: "source-num" }, String(s.n)),
          h("div", {},
            h("div", { class: "source-title" }, s.title),
            s.distance != null ? h("div", { class: "row-meta" }, `${Math.round((1 - s.distance) * 100)}% similar`) : null,
            h("div", { class: "source-text" }, s.text)))));
      if (!sources.length) margin.append(h("p", { class: "note" }, "No matching passages found."));
    },
    finish(text, sources, note = "") {
      linkCitations(answer, text, sources, id);
      setStatus(!text.trim() && !note ? "The model returned no answer." : note, !text.trim() && !note);
    },
    failed(message, retry) {
      status.hidden = false;
      status.classList.add("error");
      status.replaceChildren(`${message} `,
        h("button", { class: "btn btn-text", type: "button", onclick: retry }, "Try again"));
    },
    restore(text) { answer.textContent = text; status.hidden = true; },
    remove() { el.remove(); if (--turnCount === 0) thread.append(emptyEl); updateComposer(); },
  };
}

/** Turn "[2]" in the finished answer into a button that highlights source 2 in the margin. */
function linkCitations(answerEl, text, sources, turnId) {
  const known = new Set(sources.map((s) => s.n));
  const parts = [];
  let last = 0;
  for (const match of text.matchAll(/\[(\d+)\]/g)) {
    const n = Number(match[1]);
    if (!known.has(n)) continue;
    parts.push(text.slice(last, match.index));
    parts.push(h("button", {
      class: "cite", type: "button", "aria-label": `Show source ${n}`,
      onclick: () => highlightSource(turnId, n),
    }, String(n)));
    last = match.index + match[0].length;
  }
  parts.push(text.slice(last));
  answerEl.replaceChildren(...parts);
}

function highlightSource(turnId, n) {
  const el = document.getElementById(`src-${turnId}-${n}`);
  if (!el) return;
  el.scrollIntoView({ block: "nearest" });
  el.focus({ preventScroll: true });
  el.classList.add("is-flash");
  setTimeout(() => el.classList.remove("is-flash"), 1200);
}