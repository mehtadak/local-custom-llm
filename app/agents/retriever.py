from pgvector import Vector

from app import db
from app import ollama_client as ollama
from app.config import settings

DEFAULT_K = 5

def retrieve(question: str, k: int = DEFAULT_K, max_distance: float | None = settings.retrieval_max_distance) -> list[dict]:
    """Return the k chunks closest in meaning to the question, closest first."""
    question = question.strip()
    if not question:
        return []
    query_vec = Vector(ollama.embed([question])[0])
    rows = db.fetch_all(
        """
        SELECT c.chunk_id, c.chunk_index, c.text, d.document_id, d.title,
        c.embedding <=> %s AS distance
        FROM chunks c
        JOIN documents d on d.document_id = c.document_id
        ORDER BY c.embedding <=> %s
        LIMIT %s
        """,
        (query_vec, query_vec, k),
    )
    if max_distance is not None:
        rows = [r for r in rows if r["distance"] <= max_distance]
    return rows

def build_context(chunks: list[dict]) -> str:
    """Format chunks as numbered sources for the Answerer's prompt."""
    return "\n\n".join(
        f"[{i}] ({c['title']})\n{c['text']}" for i, c in enumerate(chunks, start=1)
    )