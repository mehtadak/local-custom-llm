from pgvector import Vector

from app import db
from app import ollama_client as ollama
from app.agents import ingestor

db.init_db()

sample = (
    "Bread is made from flour, water, yeast and salt. " * 30
    + "\n\n"
    + "PostgreSQL stores embeddings in a vector column using the pgvector extension. " * 30
).encode()

result = ingestor.ingest_file("sample.txt", sample)
print("ingest:", result)
print("documents:", ingestor.list_documents())

question = Vector(ollama.embed(["How are embeddings stored?"])[0])
rows = db.fetch_all(
    "SELECT text, embedding <=> %s AS distance FROM chunks ORDER BY distance LIMIT 2",
    (question,),
)
for r in rows:
    print(round(r["distance"], 3), r["text"][:70])

print("deleted:", ingestor.delete_document(result["document_id"]))
print("chunks_left:", db.fetch_one("SELECT COUNT(*) AS n FROM chunks")["n"])
db.close_db()