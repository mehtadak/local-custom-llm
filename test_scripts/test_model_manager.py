from app import db
from app.agents import model_manager as mm
from app.agents.model_manager import ModelError

db.init_db()
state = mm.list_models()
print("ollama running:", state["ollama_running"], "| active:", state["active"])
for m in state["models"]:
    print(f'{m["name"]:26} fit={m["fit"]:9} installed={m["installed"]!s:5} active={m["active"]}')

mm.set_active("llama3.2:3b")
checks = [
    ("remove active model", lambda: mm.remove("llama3.2:3b")),
    ("remove embedding model", lambda: mm.remove("nomic-embed-text")),
    ("cloud without consent", lambda: mm.install("kimi-k2.6:cloud")),
    ("invalid name", lambda: mm.install("rm -rf /")),
    ("activate not-installed model", lambda: mm.set_active("deepseek-r1:32b")),
]
for label, call in checks:
    try:
        call()
        print(f"{label}: NOT BLOCKED")
    except ModelError as e:
        print(f"{label}: blocked -> {e}")

print("\ninstalling llama3.2:1b (about 1.3 GB)...")
last = None
for ev in mm.install("llama3.2:1b"):
    if ev["status"] != last:
        print(" ", ev["status"], ev["percent"] or "")
        last = ev["status"]
mm.remove("llama3.2:1b")
print("removed llama3.2:1b")
db.close_db()