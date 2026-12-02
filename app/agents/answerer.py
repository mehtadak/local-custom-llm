from typing import Iterator

from app import db
from app import ollama_client as ollama
from app.agents import retriever
from app.config import settings

HISTORY_MESSAGES = 6

SYSTEM_PROMPT = (
    "You are a helpful assistant running locally on the user's computer. "
    "You are given numbered sources from the user's documents. "
    "Answer the question using the information in those sources, and cite them like [1]. "
    "Partial information is fine: answer with what the sources say. "
    "Only if the sources are clearly unrelated to the question, say you could not find it "
    "in the user's documents. Do not add facts that are not in the sources."
)

NO_ANSWER = "I couldn't find anything relevant to that in your documents."

class ThinkSplitter:
    """Splits a token stream into ("thinking", text) and ("token", text) around <think>...</think>.
    Tags can arrive split across chunks, so a possible partial tag is held back until it resolves."""

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self):
        self.buffer = ""
        self.in_think = False

    def _kind(self) -> str:
        return "thinking" if self.in_think else "token"

    def _partial_tag_len(self, tag:str) -> int:
        for n in range(min(len(tag) - 1, len(self.buffer)), 0, -1):
            if self.buffer.endswith(tag[:n]):
                return n
        return 0

    def feed(self, text: str) -> Iterator[tuple[str, str]]:
        self.buffer += text
        while True:
            tag = self.CLOSE if self.in_think else self.OPEN
            idx = self.buffer.find(tag)
            if idx != -1:
                if idx:
                    yield self._kind(), self.buffer[:idx]
                self.buffer = self.buffer[idx + len(tag):]
                self.in_think = not self.in_think
                continue
            keep = self._partial_tag_len(tag)
            emit = self.buffer[:len(self.buffer) - keep]
            if emit:
                yield self._kind(), emit
            self.buffer = self.buffer[len(self.buffer) - keep:]
            return

    def flush(self) -> Iterator[tuple[str, str]]:
        if self.buffer:
            yield self._kind(), self.buffer
            self.buffer = ""

def _recent_history() -> list[dict]:
    rows = db.fetch_all(
        "SELECT role, content FROM messages ORDER BY message_id DESC LIMIT %s", (HISTORY_MESSAGES,)
    )
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

def _save_exchange(question: str, reply: str) -> None:
    with db.pool.connection() as conn:          # one transaction: both rows or neither
        conn.execute("INSERT INTO messages (role, content) VALUES ('user', %s)", (question,))
        conn.execute("INSERT INTO messages (role, content) VALUES ('assistant', %s)", (reply,))

def answer(question: str, model: str | None = None) -> Iterator[dict]:
    """Yield events: sources, then thinking/token pieces, then done."""
    model = model or db.get_setting("active_model", settings.chat_model)

    chunks = retriever.retrieve(question)
    yield {
        "type": "sources",
        "sources": [{"n": i, "title": c["title"], "text": c["text"][:200], "distance": round(float(c["distance"]), 3),} for i, c in enumerate(chunks, 1)],
    }

    if not chunks:
        yield {"type": "token", "text": NO_ANSWER}
        _save_exchange(question, NO_ANSWER)
        yield {"type": "done"}
        return

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += _recent_history()
    messages.append(
        {
            "role": "user",
            "content": (
                f"Question: {question}\n\n"
                f"Sources:\n{retriever.build_context(chunks)}\n\n"
                "Answer the question using the sources above."
            ),
        }
    )

    splitter = ThinkSplitter()
    reply: list[str] = []
    for kind, piece in ollama.chat_stream(messages, model=model):
        if kind == "thinking":
            yield {"type": "thinking", "text": piece}       # reasoning in its own field
            continue
        for part_kind, text in splitter.feed(piece):        # <think> tags inside the text
            if part_kind == "token":
                reply.append(text)
            yield {"type": part_kind, "text": text}
    for part_kind, text in splitter.flush():
        if part_kind == "token":
            reply.append(text)
        yield {"type": part_kind, "text": text}

    _save_exchange(question, "".join(reply).strip())
    yield {"type": "done"}