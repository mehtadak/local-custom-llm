import json
from typing import Iterator

import httpx

from app.config import settings

class OllamaError(Exception):
    """Anything that goes wrong talking to Ollama, with a message safe to show in the UI"""


def _url(path:str) -> str:
    return f"{settings.ollama_host}{path}"

def _not_running() -> OllamaError:
    return OllamaError(
        f"Can't reach Ollama at {settings.ollama_host}. "
        "Install it from https://ollama.com/download and make sure it is running."
    )

def _raise_for_error(response: httpx.Response) -> None:
    """Ollama returns {"error": "..."} on failures; surface that text."""
    if response.status_code >= 400:
        response.read()
        try:
            message = response.json().get("error", response.text)
        except ValueError:
            message = response.text
        raise OllamaError(message)

def is_running() -> bool:
    try:
        httpx.get(_url("/api/tags"), timeout=2).raise_for_status()
        return True
    except httpx.HTTPError:
        return False

def list_installed() -> list[dict]:
    try:
        response = httpx.get(_url("/api/tags"), timeout=10)
    except (httpx.ConnectError, httpx.TimeoutException) as e:
        raise _not_running() from e
    _raise_for_error(response)
    return [{"name": m["name"], "size": m["size"]} for m in response.json()["models"]]

def embed(texts: list[str]) -> list[list[float]]:
    try:
        response = httpx.post(
            _url("/api/embed"),
            json={"model": settings.embed_model, "input": texts},
            timeout = 120,
        )
    except httpx.ConnectError as e:
        raise _not_running() from e
    _raise_for_error(response)
    vectors = response.json()["embeddings"]
    if vectors and len(vectors[0]) != settings.embed_dim:
        raise OllamaError(
            f"{settings.embed_model} returned {len(vectors[0])} dimensions, "
            f"but EMBED_DIM and schema.sql expect {settings.embed_dim}."
        )
    
    return vectors

def chat_stream(messages: list[dict], model: str | None = None, temperature: float = 0.2) -> Iterator[str]:
    """Yield ("thinking", text) or ("token", text) pieces as the model generates them."""
    payload = {"model": model or settings.chat_model, "messages": messages, "stream": True, "options": {"temperature": temperature}}
    timeout = httpx.Timeout(10, read=300) # first token can be slow while the model loads

    try:
        with httpx.stream("POST", _url("/api/chat"), json=payload, timeout=timeout) as response:
            _raise_for_error(response)
            for line in response.iter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                if "error" in chunk:
                    raise OllamaError(chunk["error"])
                message = chunk.get("message", {})
                if message.get("thinking"):
                    yield "thinking", message["thinking"]
                if message.get("content"):
                    yield "token", message["content"]
                if chunk.get("done"):
                    break
    except httpx.ConnectError as e:
        raise _not_running() from e


def pull_stream(model: str) -> Iterator[dict]:
    """Download a model, yielding {"status": ..., "percent": ...} as it goes."""
    timeout = httpx.Timeout(10, read=300)

    try:
        with httpx.stream(
            "POST", _url("/api/pull"), json={"model": model, "stream": True}, timeout=timeout
        ) as response:
            _raise_for_error(response)
            for line in response.iter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                if "error" in chunk:
                    raise OllamaError(chunk["error"])
                total = chunk.get("total")
                completed = chunk.get("completed", 0)
                yield {
                    "status": chunk.get("status", ""),
                    "percent": round(completed / total * 100, 1) if total else None,
                }
    except httpx.ConnectError as e:
        raise _not_running() from e

def delete_model(model: str) -> None:
    try:
        response = httpx.request("DELETE", _url("/api/delete"), json={"model": model}, timeout=30)
    except httpx.ConnectError as e:
        raise _not_running() from e
    _raise_for_error(response)