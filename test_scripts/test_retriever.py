from app import db
from app.agents import ingestor, retriever

db.init_db()

docs = {
    "cooking.txt": "Sourdough bread needs flour, water, salt and a live starter. Let the dough rise overnight, then bake it in a hot Dutch oven for a crisp crust. " * 3,
    "databases.txt": "PostgreSQL is a relational database. The pgvector extension adds a vector column type so embeddings can be stored and searched by similarity. " * 3,
}

ids = [ingestor.ingest_file(name, text.encode())["document_id"] for name, text in docs.items()]

for q in ["How do I bake sourdough?", "How are embeddings searched?", "Who won the 1998 World Cup?"]:
    print(f"\nQ: {q}")
    for r in retriever.retrieve(q, k=3, max_distance=None):
        print(f'{r["distance"]:.3f} {r["title"]:<10} {r["text"][:50]}')

    print("\n---Context Preview---")
    print(retriever.build_context(retriever.retrieve("How are embeddings searched?", k=2))[:300])

for i in ids:
    ingestor.delete_document(i)
db.close_db()