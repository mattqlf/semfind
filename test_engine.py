"""Quick smoke test for the engine."""
from engine import OmnisearchEngine

engine = OmnisearchEngine()

print("Indexing sample_data/...")
engine.index_directory("sample_data")
print(f"Indexed {engine.indexed_count} chunks across {sum(engine.file_type_counts.values())} files")
print(f"File types: {engine.file_type_counts}")

queries = [
    "revenue declining",
    "payment processing code",
    "kubernetes infrastructure",
    "customer churn",
]

for q in queries:
    print(f"\n--- Query: '{q}' ---")
    results = engine.search(q, top_k=3)
    for r in results:
        print(f"  [{r['score']:.3f}] {r['file_name']} (chunk {r['chunk_index']+1}/{r['total_chunks']})")
        print(f"         {r['preview'][:80]}...")
