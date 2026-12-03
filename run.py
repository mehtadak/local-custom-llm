"""Start everything with one command:  python run.py   (add --dev for auto-reload)"""
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST, PORT = "127.0.0.1", 8000      # localhost only: the app has no login


def say(message: str) -> None:
    print(f"[local-llm] {message}", flush=True)


def ensure_env() -> None:
    env, example = ROOT / ".env", ROOT / ".env.example"
    if not env.exists():
        shutil.copy(example, env)
        say("Created .env from .env.example. To use a different DB_PASSWORD, edit it before the first start.")

def wait_for_docker(timeout: int = 90) -> None:
    """Docker Desktop can take a minute to start its engine after a reboot or restart."""
    deadline = time.time() + timeout
    announced = False
    while subprocess.run(["docker", "info"], capture_output=True, cwd=ROOT).returncode != 0:
        if time.time() > deadline:
            sys.exit(
                "Docker is installed but its engine isn't responding. "
                "Restart Docker Desktop, wait for 'Engine running', then try again."
            )
        if not announced:
            say("Waiting for Docker Desktop's engine to start...")
            announced = True
        time.sleep(3)


def start_database() -> None:
    if shutil.which("docker") is None:
        wait_for_docker()
        sys.exit("Docker wasn't found. Install Docker Desktop from https://docs.docker.com/get-docker/ and try again.")
    say("Starting PostgreSQL in Docker (the first run downloads the image)...")
    result = subprocess.run(["docker", "compose", "up", "-d", "--wait"], cwd=ROOT)
    if result.returncode != 0:
        sys.exit("Couldn't start the database. Make sure Docker Desktop is running, then try again.")


def check_ollama() -> None:
    import httpx
    from app.config import settings

    try:
        httpx.get(f"{settings.ollama_host}/api/tags", timeout=2)
    except httpx.HTTPError:
        say("Ollama isn't running. The app will still start. Install it from https://ollama.com/download when you're ready.")


def open_browser_when_ready(url: str) -> None:
    for _ in range(60):
        try:
            with socket.create_connection((HOST, PORT), timeout=1):
                break
        except OSError:
            time.sleep(0.5)
    else:
        return
    webbrowser.open(url)


def main() -> None:
    os.chdir(ROOT)                  # so .env and the frontend folder are found from anywhere
    sys.path.insert(0, str(ROOT))
    ensure_env()
    start_database()
    check_ollama()

    url = f"http://{HOST}:{PORT}"
    say(f"Opening {url}. Press Ctrl+C to stop the app (the database keeps running; stop it with: docker compose stop).")
    threading.Thread(target=open_browser_when_ready, args=(url,), daemon=True).start()

    import uvicorn
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload="--dev" in sys.argv)


if __name__ == "__main__":
    main()