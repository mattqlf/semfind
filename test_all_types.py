"""Full end-to-end test across all file types."""
from engine import OmnisearchEngine

engine = OmnisearchEngine()

print("=== Indexing sample_data/ (all file types) ===\n")


def on_progress(current, total, name):
    print(f"  [{current}/{total}] {name}")


engine.index_directory("sample_data", progress_callback=on_progress)

print(f"\nIndexed {engine.indexed_count} chunks across {sum(engine.file_type_counts.values())} files")
print(f"File types: {engine.file_type_counts}\n")

# Cross-modal queries: text queries that should find non-text results
queries = [
    ("declining revenue trend", "Should find: chart image, financial PDF, meeting notes"),
    ("software architecture microservices", "Should find: whiteboard image, architecture.md"),
    ("kubernetes deployment pods", "Should find: deployment video, architecture.md"),
    ("team meeting standup", "Should find: team photo, meeting notes, audio files"),
    ("payment processing stripe API", "Should find: server.py"),
    ("data center servers infrastructure", "Should find: server rack image, architecture.md"),
    ("product roadmap 2026 priorities", "Should find: roadmap PDF"),
    ("engineering sprint planning", "Should find: standup audio, team photo"),
]

for query, expected in queries:
    print(f'--- Query: "{query}" ---')
    print(f"    Expected: {expected}")
    results = engine.search(query, top_k=5)
    for r in results:
        icon = {"text": "TXT", "image": "IMG", "pdf": "PDF", "video": "VID", "audio": "AUD"}[
            r["chunk_type"]
        ]
        print(f"    [{r['score']:.3f}] [{icon}] {r['file_name']}")
    print()
