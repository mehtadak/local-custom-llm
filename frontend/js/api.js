async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(path, options);
  } catch (err) {
    if (err.name === "AbortError") throw err;     // a deliberate stop, not a network failure
    throw new Error("Can't reach the app server. Check that it is still running.");
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status}).`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch { /* body wasn't JSON; keep the default message */ }
    throw new Error(detail);
  }
  return res;
}

const json = (path, options) => request(path, options).then((r) => r.json());

const post = (path, body) =>
  json(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

/** POST, then yield each Server-Sent Event as an object. (EventSource can't POST.) */
async function* stream(path, body, signal) {
  const res = await request(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop();                         // keep any half-received event
    for (const event of events) {
      if (event.startsWith("data: ")) yield JSON.parse(event.slice(6));
    }
  }
}

let modelsRequest = null;
export const api = {
  // documents
  listDocuments: () => json("/api/documents"),
  async uploadDocument(file) {                     // one file per request, so the UI can show per-file status
    const form = new FormData();
    form.append("files", file);
    const results = await json("/api/documents", { method: "POST", body: form });
    return results[0];
  },
  deleteDocument: (id) => json(`/api/documents/${id}`, { method: "DELETE" }),

  // models
  getModels() {
    modelsRequest ??= json("/api/models").finally(() => { modelsRequest = null; });
    return modelsRequest;
  },
  installModel: (name, allowCloud = false) => stream("/api/models/install", { name, allow_cloud: allowCloud }),
  setActiveModel: (name) => post("/api/models/active", { name }),
  removeModel: (name) => json(`/api/models/${encodeURIComponent(name)}`, { method: "DELETE" }),

  // chat
  ask: (question, signal) => stream("/api/chat", { question }, signal),
  getMessages: () => json("/api/messages"),
  clearMessages: () => json("/api/messages", { method: "DELETE" }),
};