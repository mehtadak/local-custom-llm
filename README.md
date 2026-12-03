# Local LLM

A web app that runs open-source language models on your own computer and answers questions about documents you upload. Ollama runs the models, and PostgreSQL with pgvector stores the document passages. Every answer shows the passages it was based on.

Your documents and questions stay on your machine. The only network traffic is downloading models, plus any cloud model you choose to install.

## What it does

The interface has three pages.

- Documents: drag in `.txt`, `.md` or `.pdf` files, up to 20 MB each. Each file is split into passages and indexed. Uploading a file with the same name replaces the earlier copy.
- Models: lists the models in a built-in catalog next to your computer's memory, and rates each as running well, running slowly, or too large. You can install, switch and remove models from the browser, or type any name Ollama can pull. Cloud models, which run on Ollama's servers, sit in a separate section and need a second click to install.
- Ask: answers come only from your documents. The passages used appear beside each answer with a similarity score. If nothing matches closely enough, the app says so without calling the model. Models that report their reasoning, such as `deepseek-r1` and `qwen3`, show it in a collapsible Thinking block.

## Requirements

- Python 3.10 or newer
- Docker Desktop with Compose v2, for the database
- Ollama

Developed and tested on Windows with an RTX 3070 laptop GPU (8 GB VRAM) and 15 GB of RAM. macOS and Linux have not been tested.

## Quick start

1. Install and start [Docker Desktop](https://docs.docker.com/get-docker/) and [Ollama](https://ollama.com/download).

2. Pull the embedding model. The app does not do this for you yet.

   ```
   ollama pull nomic-embed-text
   ```

3. Clone the repository and install the dependencies.

   ```
   git clone https://github.com/mehtadak/local-custom-llm.git
   cd local-custom-llm
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

   On macOS or Linux, activate with `source .venv/bin/activate`.

4. Start everything.

   ```
   python run.py
   ```

5. The browser opens at http://127.0.0.1:8000. On the Models page, install a chat model (`llama3.2:3b` is about 2 GB). On the Documents page, upload a file. Then ask a question on the Ask page.

`run.py` copies `.env.example` to `.env` if there is no `.env`, starts PostgreSQL with `docker compose up -d --wait`, prints a warning if Ollama is not running, and serves the app on `127.0.0.1:8000`. Add `--dev` to reload on code changes. Ctrl+C stops the app and leaves the database running. Stop the database with `docker compose stop`.

Set `DB_PASSWORD` in `.env` before the first start if you want something other than the default. PostgreSQL reads the password only when it first creates its data volume, so changing it later means running `docker compose down -v`, which deletes the stored documents.

## Configuration

Settings are read from `.env`. The defaults are in `.env.example`.

| Variable | Default | Purpose |
|---|---|---|
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | `localllm`, `localllm`, `change-me` | Database credentials |
| `DB_PORT` | `5433` | Host port for PostgreSQL |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Where Ollama listens |
| `CHAT_MODEL` | `llama3.2:3b` | Chat model used until you pick another in the UI |
| `EMBED_MODEL` | `nomic-embed-text` | Model that turns text into vectors |
| `EMBED_DIM` | `768` | Vector size, which must match `vector(768)` in `db/schema.sql` |
| `RETRIEVAL_MAX_DISTANCE` | `0.58` | Passages farther than this from the question are dropped |

To use a different embedding model, change `EMBED_MODEL` and `EMBED_DIM`, edit the dimension in `db/schema.sql`, and upload your documents again, because vectors from different models cannot be compared.

## How it works

When you upload a file, the backend extracts its text (with `pypdf` for PDFs) and cuts it into passages of up to 1,000 characters with 200 characters of overlap, breaking at paragraph and sentence boundaries where it can. Ollama embeds the passages in batches of 32. The passages and vectors are saved in one database transaction, so a failed upload leaves nothing behind.

When you ask a question, the app embeds it with the same model and compares it with every stored passage by cosine distance, using an HNSW index. It keeps the five closest passages whose distance is at most 0.58. I chose that cutoff by measuring two small test documents, so adjust it if you index a large collection. If no passage passes, the app replies that it found nothing and does not call the model. Otherwise it sends the numbered passages, the question and the last six messages to the active model, and streams the reply to the browser as Server-Sent Events. A reply that finishes is saved to the `messages` table. A stopped or failed reply is not saved.

All model management goes through Ollama's HTTP API: listing, pulling with progress, and deleting. The active model's name is stored in a `settings` table, so switching models does not need a restart. The embedding model cannot be selected or removed from the interface, because removing it would break search.

The catalog in `app/data/catalog.json` is plain data. Model names change, so edit that file to add or retire entries. The hardware rating compares each entry's file size with GPU memory and with RAM plus GPU memory combined. It only detects NVIDIA GPUs (through `nvidia-smi`), so AMD and Intel GPUs are rated as if the machine had none. The ratings are estimates.

## Project layout

```
run.py                  start script
docker-compose.yml      PostgreSQL with pgvector
db/                     init.sql (enables pgvector) and schema.sql
app/
  main.py               FastAPI routes
  config.py             settings from .env
  db.py                 connection pool, schema setup, settings helpers
  ollama_client.py      all calls to Ollama
  hardware.py           RAM and GPU detection, model ratings
  agents/
    ingestor.py         text extraction, chunking, embedding, storage
    retriever.py        similarity search
    answerer.py         prompt, streaming, reasoning-block handling
    model_manager.py    install, activate, remove
  data/catalog.json     model catalog
frontend/               plain HTML, CSS and JavaScript, no build step
scripts/fetch_fonts.py  downloads the font files
test_scripts/           manual check scripts
```

## API

The interactive reference is at http://127.0.0.1:8000/docs while the app is running.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/documents` | List documents |
| POST | `/api/documents` | Upload files |
| DELETE | `/api/documents/{id}` | Delete a document and its passages |
| GET | `/api/models` | Catalog, installed models, active model, hardware |
| POST | `/api/models/install` | Pull a model (streams progress) |
| POST | `/api/models/active` | Set the active model |
| DELETE | `/api/models/{name}` | Remove a model |
| POST | `/api/chat` | Ask a question (streams the answer) |
| GET, DELETE | `/api/messages` | Read or clear the conversation |

## Security

The app has no login. `run.py` binds it to `127.0.0.1`, and the Compose file publishes PostgreSQL on `127.0.0.1` only. Do not expose either to a network. The default database password is a placeholder. Uploaded files are not kept, only their extracted text and vectors.

## Known limitations

- PDFs that are scans of paper have no text layer and are rejected. OCR is not supported.
- Retrieval uses only your latest message, so a follow-up like "what about the second one?" finds nothing.
- Answers are shown as plain text, so Markdown from the model appears as raw symbols.
- Small models sometimes ignore the instruction to cite sources as `[1]`. The passages still appear beside the answer.
- The embedding model has to be pulled by hand, as in the quick start.
- Names in the form `hf.co/user/repo` are passed straight to Ollama, and I have not tested them.
- Only one model download runs at a time, and the progress bar restarts for each layer Ollama downloads.
- The bundled fonts contain Latin characters only. Other scripts fall back to system fonts.
- Hardware ratings for Apple silicon are untested.

## Checks

`test_scripts/` holds manual check scripts, not an automated test suite. Run them from the project root with PostgreSQL and Ollama up, for example:

```
python -m test_scripts.test_retriever
```

The others are `test_ollama`, `test_hardware`, `test_ingest`, `test_answerer` and `test_model_manager`. `test_answerer` clears the saved conversation, and `test_model_manager` downloads and then removes `llama3.2:1b`.

## License

MIT, see `LICENSE`. The fonts in `frontend/fonts` are under the SIL Open Font License, see `frontend/fonts/NOTICE.txt`. If that folder has no `.woff2` files, run `python scripts/fetch_fonts.py`.