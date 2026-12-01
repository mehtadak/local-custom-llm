import io
from pathlib import Path

from pgvector import Vector
from pypdf import PdfReader

from app import db
from app import ollama_client as ollama

SUPPORTED = {".txt", ".md", ".pdf"}
MAX_BYTES = 20 * 1024 * 1024
CHUNK_SIZE = 1000     # characters per chunk
CHUNK_OVERLAP = 200   # characters shared between neighboring chunks
EMBED_BATCH = 32      # chunks sent to Ollama per request


class IngestError(Exception):
    """A problem with the uplaoded file, with a message to show in the UI"""


def extract_text(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED:
        raise IngestError(f"Unsupported file type '{ext}'. Supported: .txt, .md, .pdf")
    if ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(data))
            text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as e:
            raise IngestError(f"Could not read this PDF: {e}") from e

    else:
        text = data.decode("utf-8", errors="replace")
    return text.replace("\x00", "").strip()


def chunk_text(text:str, size:int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    text = text.replace("\r\n", "\n").strip()
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            # Prevents cutting mid sentence
            window_start = start + size // 2
            for sep in ("\n\n", "\n", ".", " "):
                cut = text.rfind(sep, window_start, end)
                if cut != -1:
                    end = cut + len(sep)
                    break

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end-overlap, start + 1)

    return chunks

def embed_chunks(chunks: list[str]) -> list[list[float]]:
    vectors = []
    for i in range(0, len(chunks), EMBED_BATCH):
        vectors.extend(ollama.embed(chunks[i:i + EMBED_BATCH]))
    return vectors

def ingest_file(filename: str, data:bytes) -> dict:
    filename = Path(filename).name
    if not data:
        raise IngestError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise IngestError("The file is larger than 20 MB.")

    chunks = chunk_text(extract_text(filename, data))
    if not chunks:
        raise IngestError("No readable text found. Scanned PDFs need OCR, which isn't supported yet.")

    vectors = embed_chunks(chunks)

    with db.pool.connection() as conn:
        conn.execute("DELETE FROM documents WHERE source = %s", (filename,))
        row = conn.execute(
            "INSERT INTO documents (source, title) VALUES (%s, %s) RETURNING document_id",
            (filename, Path(filename).stem),
        ).fetchone()
        document_id = row["document_id"]
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO chunks (document_id, chunk_index, text, embedding) VALUES (%s, %s, %s, %s)",
                [(document_id, i, chunk, Vector(vec)) for i, (chunk, vec) in enumerate(zip(chunks, vectors))],
            )

    return {"document_id":document_id, "title": Path(filename).stem, "chunks": len(chunks)}

def list_documents() -> list[dict]:
    return db.fetch_all(
        """
        SELECT d.document_id, d.title, d.source, d.created_at, COUNT(c.chunk_id) AS chunk_count
        FROM documents d
        LEFT JOIN chunks c ON c.document_id = d.document_id
        GROUP BY d.document_id
        ORDER BY d.created_at DESC
        """
    )

def delete_document(document_id: int) -> bool:
    row = db.fetch_one("DELETE FROM documents WHERE document_id = %s RETURNING document_id", (document_id,))
    return row is not None