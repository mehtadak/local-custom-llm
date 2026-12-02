import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Iterator

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import db
from app.agents import answerer, ingestor, model_manager
from app.agents.ingestor import MAX_BYTES, IngestError
from app.agents.model_manager import ModelError
from app.ollama_client import OllamaError

import mimetypes
mimetypes.add_type("application/javascript", ".js")

log = logging.getLogger("uvicorn.error")
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()        # runs once at startup
    yield
    db.close_db()       # runs once at shutdown


app = FastAPI(title="Local LLM", lifespan=lifespan)


# ---------- error handling ----------

@app.exception_handler(OllamaError)
async def ollama_error_handler(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=503)


@app.exception_handler(ModelError)
async def model_error_handler(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)


# ---------- streaming helper ----------

def sse(events: Iterator[dict]) -> StreamingResponse:
    """Send a stream of dicts to the browser as server sent Events."""
    def stream():
        try:
            for event in events:
                yield f"data: {json.dumps(event)}\n\n"
        except (OllamaError, ModelError) as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
        except Exception:
            log.exception("Unexpected error while streaming")
            yield f"data: {json.dumps({'type': 'error', 'message': 'Something went wrong. Check the server log.'})}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------- request bodies ----------

class InstallRequest(BaseModel):
    name: str
    allow_cloud: bool = False


class ActiveRequest(BaseModel):
    name: str


class ChatRequest(BaseModel):
    question: str


# ---------- documents ----------

@app.get("/api/documents")
def get_documents():
    return ingestor.list_documents()


@app.post("/api/documents")
def upload_documents(files: list[UploadFile] = File(...)):
    results = []
    for f in files:
        name = f.filename or "unnamed"
        data = f.file.read(MAX_BYTES + 1)    # one byte over the limit is enough to detect "too big"
        try:
            results.append({"filename": name, "status": "ok", **ingestor.ingest_file(name, data)})
        except (IngestError, OllamaError) as e:
            results.append({"filename": name, "status": "error", "message": str(e)})
    return results


@app.delete("/api/documents/{document_id}")
def remove_document(document_id: int):
    if not ingestor.delete_document(document_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"deleted": document_id}


# ---------- models ----------

@app.get("/api/models")
def get_models():
    return model_manager.list_models()


def _install_events(stream: Iterator[dict]) -> Iterator[dict]:
    for ev in stream:
        yield {"type": "done"} if ev["status"] == "done" else {"type": "progress", **ev}


@app.post("/api/models/install")
def install_model(body: InstallRequest):
    stream = model_manager.install(body.name, body.allow_cloud)   # bad input raises here -> clean 400
    return sse(_install_events(stream))


@app.post("/api/models/active")
def activate_model(body: ActiveRequest):
    model_manager.set_active(body.name)
    return {"active": body.name}


@app.delete("/api/models/{name:path}")
def delete_model(name: str):
    model_manager.remove(name)
    return {"removed": name}


# ---------- chat ----------

@app.post("/api/chat")
def chat(body: ChatRequest):
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question is empty.")
    return sse(answerer.answer(question[:4000]))


@app.get("/api/messages")
def get_messages():
    rows = db.fetch_all(
        "SELECT role, content, created_at FROM messages ORDER BY message_id DESC LIMIT 50"
    )
    return list(reversed(rows))


@app.delete("/api/messages")
def clear_messages():
    db.execute("DELETE FROM messages")
    return {"cleared": True}


# ---------- frontend (must be last, so it doesn't shadow /api routes) ----------

if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")