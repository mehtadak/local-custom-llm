from app import db
from app.agents import answerer, ingestor

db.init_db()
db.set_setting("active_model", "llama3.2:3b")

text = ("Sourdough bread needs flour, water, salt and a live starter. "
        "Let the dough rise overnight, then bake it in a hot Dutch oven for a crisp crust. ") * 3
doc = ingestor.ingest_file("cooking.txt", text.encode())

for q in ["How do I bake sourdough?", "Who won the 1998 World Cup?"]:
    print(f"\nQ: {q}\nA: ", end="")
    for ev in answerer.answer(q):
        if ev["type"] == "sources":
            print(f"({len(ev['sources'])} sources) {ev['sources']}\n", end="")
        elif ev["type"] in ("token", "thinking"):
            print(ev["text"], end="", flush=True)
    print()

ingestor.delete_document(doc["document_id"])
db.execute("DELETE FROM messages")
db.close_db()