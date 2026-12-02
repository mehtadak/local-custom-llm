import re
from typing import Iterator

from app import db, hardware
from app import ollama_client as ollama
from app.config import settings

# Letters, digits and . _ : / @ - only. Allows tags like "llama3.2:3b" and "hf.co/user/repo:Q4_K_M".
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@-]{0,199}$")
BYTES_PER_GB = 1024 ** 3


class ModelError(Exception):
    """A model operation was refused, with a message safe to show in the UI."""


def _key(name: str) -> str:
    """Normalize so "llama3.2" and "llama3.2:latest" compare equal."""
    return name if ":" in name.rsplit("/", 1)[-1] else f"{name}:latest"


def get_active() -> str:
    return db.get_setting("active_model", settings.chat_model)


def list_models() -> dict:
    """Everything the Models page needs in one call."""
    try:
        installed = {_key(m["name"]): m for m in ollama.list_installed()}
        running = True
    except ollama.OllamaError:
        installed, running = {}, False
    embed_key = _key(settings.embed_model)
    active_key = _key(get_active())

    models, catalog_keys = [], set()
    for entry in hardware.catalog_with_fit():
        key = _key(entry["name"])
        catalog_keys.add(key)
        models.append({**entry, "installed": key in installed, "active": key == active_key, "custom": False})

    for key, m in installed.items():             # installed models that aren't in the catalog
        if key in catalog_keys or key == embed_key:
            continue
        models.append({
            "name": m["name"], "family": "Custom", "size_gb": round(m["size"] / BYTES_PER_GB, 1),
            "min_ram_gb": None, "local": True, "thinking": None,
            "description": "Installed outside the catalog.", "fit": "unknown",
            "installed": True, "active": key == active_key, "custom": True,
        })

    return {"ollama_running": running, "hardware": hardware.detect(), "active": get_active(), "models": models}


def set_active(name: str) -> None:
    key = _key(name)
    if key == _key(settings.embed_model):
        raise ModelError(f"{name} is the embedding model used for search, not a chat model.")
    if key not in {_key(m["name"]) for m in ollama.list_installed()}:
        raise ModelError(f"{name} isn't installed yet.")
    db.set_setting("active_model", name)


def install(name: str, allow_cloud: bool = False) -> Iterator[dict]:
    """Validate now (errors raise immediately), then return a stream of progress events."""
    name = name.strip()
    if not NAME_PATTERN.match(name):
        raise ModelError("That doesn't look like a valid model name.")
    if name.endswith(":cloud") and not allow_cloud:
        raise ModelError(f"{name} runs on Ollama's servers, not on this computer. Confirm to install it anyway.")
    return _install_stream(name)


def _install_stream(name: str) -> Iterator[dict]:
    yield from ollama.pull_stream(name)
    installed = {_key(m["name"]) for m in ollama.list_installed()}
    if _key(get_active()) not in installed:      # first model installed becomes the active one
        db.set_setting("active_model", name)
        yield {"status": "activated", "percent": 100}
    yield {"status": "done", "percent": 100}


def remove(name: str) -> None:
    key = _key(name)
    if key == _key(settings.embed_model):
        raise ModelError("The embedding model is needed for document search and can't be removed here.")
    if key == _key(get_active()):
        raise ModelError("This is the active model. Switch to another model first.")
    ollama.delete_model(name)