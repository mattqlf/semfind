#!/usr/bin/env python3
"""semfind — semantic search across every file type.

Usage:
    semfind "query" [directory]          Search (indexes automatically on first run)
    semfind index [directory]            Index/re-index a directory
    semfind stats                        Show index stats

Options:
    -n, --top N                          Number of results (default: 10)
    -t, --type TYPE                      Filter by file type: text, image, pdf, video, audio
    --chunks                             Show individual chunks instead of per-file dedup
    --ignore PATTERN                     Glob pattern to ignore (repeatable)
    --no-default-ignore                  Don't apply default ignore patterns
    --index-dir DIR                      Where to store the index (default: .semfind/)
    --reindex                            Force re-index even if files unchanged
"""

import argparse
import fnmatch
import os
import sys
import time
from pathlib import Path

from engine import OmnisearchEngine

DEFAULT_IGNORE = [
    # Python
    "venv", ".venv", "env", ".env", "__pycache__", "*.pyc", ".eggs", "*.egg-info",
    # Node
    "node_modules", ".npm", "bower_components",
    # Build artifacts
    "dist", "build", "_build", ".next", ".nuxt", "out", "target",
    # IDE / editor
    ".idea", ".vscode", ".vs", "*.swp", "*.swo", "*~",
    # Version control
    ".git", ".svn", ".hg",
    # OS
    ".DS_Store", "Thumbs.db", "desktop.ini",
    # Package managers
    ".cargo", ".gradle", ".m2", ".cache", ".local",
    # Containers
    ".docker", ".vagrant",
    # Misc
    "*.min.js", "*.min.css", "*.map", "*.lock",
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "Pipfile.lock", "poetry.lock",
    # Large binary blobs
    "*.whl", "*.tar.gz", "*.zip", "*.rar", "*.7z",
    "*.so", "*.dylib", "*.dll", "*.o", "*.a",
    # Data files that aren't useful to search
    "*.npy", "*.npz", "*.pkl", "*.pickle", "*.h5", "*.hdf5",
    "*.parquet", "*.arrow", "*.feather",
    # Semfind's own index
    ".semfind",
]


def should_ignore(path: Path, base_dir: Path, ignore_patterns: list[str]) -> bool:
    """Check if a path matches any ignore pattern."""
    rel = path.relative_to(base_dir)
    parts = rel.parts
    for pattern in ignore_patterns:
        # Match against each path component (for directory patterns like "node_modules")
        for part in parts:
            if fnmatch.fnmatch(part, pattern):
                return True
        # Match against the full relative path (for glob patterns like "*.min.js")
        if fnmatch.fnmatch(str(rel), pattern):
            return True
        if fnmatch.fnmatch(rel.name, pattern):
            return True
    return False


class SemfindEngine(OmnisearchEngine):
    """OmnisearchEngine with ignore-pattern support."""

    def __init__(self, ignore_patterns: list[str] | None = None):
        super().__init__()
        self.ignore_patterns = ignore_patterns or []

    def discover_files(self, directory: str) -> list[tuple[Path, str]]:
        from engine import _get_file_category

        dir_path = Path(directory).resolve()
        files = []
        for path in sorted(dir_path.rglob("*")):
            if not path.is_file():
                continue
            if any(part.startswith(".") for part in path.relative_to(dir_path).parts):
                continue
            if self.ignore_patterns and should_ignore(path, dir_path, self.ignore_patterns):
                continue
            cat = _get_file_category(path)
            if cat:
                files.append((path, cat))
        return files


def get_index_dir(args_index_dir: str | None, search_dir: str) -> str:
    if args_index_dir:
        return args_index_dir
    return os.path.join(search_dir, ".semfind")


def format_score(score: float) -> str:
    if score >= 0.7:
        return f"\033[32m{score:.3f}\033[0m"  # green
    if score >= 0.5:
        return f"\033[33m{score:.3f}\033[0m"  # yellow
    return f"\033[90m{score:.3f}\033[0m"  # gray


TYPE_ICONS = {
    "text": "\033[32mTXT\033[0m",
    "image": "\033[33mIMG\033[0m",
    "pdf": "\033[35mPDF\033[0m",
    "video": "\033[34mVID\033[0m",
    "audio": "\033[31mAUD\033[0m",
}


def cmd_search(args):
    directory = os.path.abspath(args.directory or ".")
    index_dir = get_index_dir(args.index_dir, directory)

    ignore = list(DEFAULT_IGNORE) if not args.no_default_ignore else []
    ignore.extend(args.ignore or [])

    engine = SemfindEngine(ignore_patterns=ignore)

    # Load existing index or build one
    if not args.reindex and engine.load(index_dir):
        # Incremental update
        engine.ignore_patterns = ignore
        engine.index_directory(directory)
    else:
        engine.index_directory(
            directory,
            progress_callback=lambda c, t, n: print(
                f"\r  Indexing [{c}/{t}] {n[:50]:<50}", end="", flush=True
            ),
        )
        if engine.indexed_count > 0:
            print()

    # Save updated index
    if engine.indexed_count > 0:
        engine.save(index_dir)

    if engine.indexed_count == 0:
        print("No supported files found.", file=sys.stderr)
        sys.exit(1)

    # Search — fetch more candidates when type-filtering
    query = args.query
    fetch_k = args.top * 10 if args.type else args.top
    t0 = time.time()
    if args.chunks:
        results = engine.search_chunks(query, top_k=fetch_k)
    else:
        results = engine.search(query, top_k=fetch_k)
    elapsed = time.time() - t0

    # Filter by type
    if args.type:
        results = [r for r in results if r["chunk_type"] == args.type]
    results = results[:args.top]

    # Display
    if not results:
        print("No results.", file=sys.stderr)
        sys.exit(1)

    # Make paths relative to cwd for cleaner display
    cwd = os.getcwd()
    for r in results:
        icon = TYPE_ICONS.get(r["chunk_type"], r["chunk_type"])
        score = format_score(r["score"])
        fp = r["file_path"]
        try:
            fp = os.path.relpath(fp, cwd)
        except ValueError:
            pass

        chunk_info = ""
        if r["total_chunks"] > 1:
            chunk_info = f" (chunk {r['chunk_index']+1}/{r['total_chunks']})"

        print(f"  {score}  [{icon}]  {fp}{chunk_info}")

        # Show preview for text
        if r["chunk_type"] == "text" and r.get("preview"):
            preview = r["preview"][:120].replace("\n", " ")
            print(f"         \033[90m{preview}\033[0m")

    print(f"\n\033[90m{len(results)} results in {elapsed*1000:.0f}ms ({engine.indexed_count} chunks indexed)\033[0m")


def cmd_index(args):
    directory = os.path.abspath(args.directory or ".")
    index_dir = get_index_dir(args.index_dir, directory)

    ignore = list(DEFAULT_IGNORE) if not args.no_default_ignore else []
    ignore.extend(args.ignore or [])

    engine = SemfindEngine(ignore_patterns=ignore)

    if not args.reindex and engine.load(index_dir):
        print(f"Loaded existing index ({engine.indexed_count} chunks)")
        engine.ignore_patterns = ignore

    t0 = time.time()
    engine.index_directory(
        directory,
        progress_callback=lambda c, t, n: print(
            f"\r  Indexing [{c}/{t}] {n[:50]:<50}", end="", flush=True
        ),
    )
    elapsed = time.time() - t0

    if engine.indexed_count > 0:
        engine.save(index_dir)
        print(f"\n  Indexed {engine.indexed_count} chunks in {elapsed:.1f}s")
        counts = engine.file_type_counts
        for ftype, count in sorted(counts.items()):
            print(f"    {ftype}: {count} files")
    else:
        print("No supported files found.")


def cmd_stats(args):
    directory = os.path.abspath(args.directory or ".")
    index_dir = get_index_dir(args.index_dir, directory)

    engine = SemfindEngine()
    if not engine.load(index_dir):
        print("No index found. Run `semfind index` first.", file=sys.stderr)
        sys.exit(1)

    counts = engine.file_type_counts
    total_files = sum(counts.values())
    print(f"Index: {index_dir}")
    print(f"  {total_files} files, {engine.indexed_count} chunks")
    for ftype, count in sorted(counts.items()):
        print(f"    {ftype}: {count}")


def main():
    parser = argparse.ArgumentParser(
        prog="semfind",
        description="Semantic search across every file type.",
    )
    parser.add_argument("--index-dir", help="Index storage directory")
    parser.add_argument("--ignore", action="append", help="Glob pattern to ignore (repeatable)")
    parser.add_argument("--no-default-ignore", action="store_true", help="Don't apply default ignore patterns")
    parser.add_argument("--reindex", action="store_true", help="Force full re-index")

    sub = parser.add_subparsers(dest="command")

    # Search (default when first arg doesn't match a subcommand)
    search_p = sub.add_parser("search", help="Search indexed files")
    search_p.add_argument("query", help="Search query")
    search_p.add_argument("directory", nargs="?", help="Directory to search (default: .)")
    search_p.add_argument("-n", "--top", type=int, default=10, help="Number of results")
    search_p.add_argument("-t", "--type", choices=["text", "image", "pdf", "video", "audio"])
    search_p.add_argument("--chunks", action="store_true", help="Show chunks instead of per-file dedup")

    # Index
    index_p = sub.add_parser("index", help="Index a directory")
    index_p.add_argument("directory", nargs="?", help="Directory to index (default: .)")

    # Stats
    stats_p = sub.add_parser("stats", help="Show index stats")
    stats_p.add_argument("directory", nargs="?")

    # First, try to detect if the user is using the shorthand: semfind "query" [dir]
    # by checking if the first non-flag arg is NOT a known subcommand
    raw_args = sys.argv[1:]
    known_commands = {"search", "index", "stats", "-h", "--help"}
    first_positional = None
    for a in raw_args:
        if not a.startswith("-"):
            first_positional = a
            break

    if first_positional and first_positional not in known_commands:
        # Treat as shorthand search
        search_p2 = argparse.ArgumentParser(prog="semfind")
        search_p2.add_argument("query")
        search_p2.add_argument("directory", nargs="?")
        search_p2.add_argument("-n", "--top", type=int, default=10)
        search_p2.add_argument("-t", "--type", choices=["text", "image", "pdf", "video", "audio"])
        search_p2.add_argument("--chunks", action="store_true")
        search_p2.add_argument("--index-dir")
        search_p2.add_argument("--ignore", action="append")
        search_p2.add_argument("--no-default-ignore", action="store_true")
        search_p2.add_argument("--reindex", action="store_true")
        args = search_p2.parse_args(raw_args)
        args.command = "search"
    else:
        args = parser.parse_args()

    if args.command == "search":
        cmd_search(args)
    elif args.command == "index":
        cmd_index(args)
    elif args.command == "stats":
        cmd_stats(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
