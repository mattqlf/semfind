#!/usr/bin/env python3
"""semfind — semantic search across every file type.

Usage:
    semfind "query" [directory]          Search (indexes automatically on first run)
    semfind index [directory]            Index/re-index a directory
    semfind stats                        Show index stats
    semfind daemon start|stop|status     Manage the background daemon

Options:
    -n, --top N                          Number of results (default: 10)
    -t, --type TYPE                      Filter by file type: text, image, pdf, video, audio
    --chunks                             Show individual chunks instead of per-file dedup
    --ignore PATTERN                     Glob pattern to ignore (repeatable)
    --no-default-ignore                  Don't apply default ignore patterns
    --index-dir DIR                      Where to store the index (default: .semfind/)
    --reindex                            Force re-index even if files unchanged
    --no-daemon                          Don't use the background daemon
"""

import argparse
import fnmatch
import os
import shutil
import sys
import time
from pathlib import Path

DEFAULT_IGNORE = [
    # Python
    "venv", ".venv", "env", ".env", "__pycache__", "*.pyc", ".eggs", "*.egg-info",
    # Node
    "node_modules", ".npm", "bower_components",
    # Build artifacts / generated code
    "dist", "build", "_build", ".next", ".nuxt", "out", "target",
    "coverage", "*.min.js", "__generated__", ".turbo",
    "*.d.ts", "*.js.map", "*.d.ts.map",
    "coverage-final.json", "*.lcov",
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

# ── Colors & formatting ──────────────────────────────────────────

DIM = "\033[90m"
RESET = "\033[0m"
BOLD = "\033[1m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
BLUE = "\033[34m"
MAGENTA = "\033[35m"
RED = "\033[31m"
CYAN = "\033[36m"


def supports_color() -> bool:
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


NO_COLOR = not supports_color()


def c(code: str, text: str) -> str:
    if NO_COLOR:
        return text
    return f"{code}{text}{RESET}"


TYPE_ICONS = {
    "text": c(GREEN, "TXT"),
    "image": c(YELLOW, "IMG"),
    "pdf": c(MAGENTA, "PDF"),
    "video": c(BLUE, "VID"),
    "audio": c(RED, "AUD"),
}


def format_score(score: float) -> str:
    if score >= 0.7:
        return c(GREEN, f"{score:.3f}")
    if score >= 0.5:
        return c(YELLOW, f"{score:.3f}")
    return c(DIM, f"{score:.3f}")


# ── Progress bar ─────────────────────────────────────────────────

def make_progress_bar(current: int, total: int, width: int = 30) -> str:
    if total == 0:
        return ""
    frac = current / total
    filled = int(width * frac)
    bar = "█" * filled + "░" * (width - filled)
    pct = int(frac * 100)
    return f"{bar} {pct:3d}%"


def print_index_progress(current: int, total: int, name: str, t0: float, phase: str = "Indexing"):
    term_width = shutil.get_terminal_size((80, 24)).columns
    elapsed = time.time() - t0
    if current > 0 and elapsed > 0:
        rate = current / elapsed
        remaining = (total - current) / rate if rate > 0 else 0
        eta = f"  {c(DIM, f'ETA {remaining:.0f}s')}"
    else:
        eta = ""

    bar = make_progress_bar(current, total)
    counter = f"{current}/{total}"

    max_name = term_width - len(phase) - len(counter) - 40
    if max_name < 10:
        max_name = 10
    display_name = name[:max_name] if len(name) > max_name else name

    line = f"  {c(BOLD, phase)}  {bar}  {counter}  {c(DIM, display_name)}{eta}"
    print(f"\r{line:<{term_width}}", end="", flush=True)


# ── Ignore logic ─────────────────────────────────────────────────

def should_ignore(path: Path, base_dir: Path, ignore_patterns: list[str]) -> bool:
    rel = path.relative_to(base_dir)
    parts = rel.parts
    for pattern in ignore_patterns:
        for part in parts:
            if fnmatch.fnmatch(part, pattern):
                return True
        if fnmatch.fnmatch(str(rel), pattern):
            return True
        if fnmatch.fnmatch(rel.name, pattern):
            return True
    return False


class SemfindEngine:
    """Lazy-import engine wrapper to avoid loading heavy deps in the daemon path."""

    def __new__(cls, ignore_patterns=None):
        from semfind_pkg.engine import OmnisearchEngine, _get_file_category

        class _Engine(OmnisearchEngine):
            def __init__(self, ignore_patterns=None):
                super().__init__()
                self.ignore_patterns = ignore_patterns or []

            def discover_files(self, directory):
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

        return _Engine(ignore_patterns)


# ── Helpers ──────────────────────────────────────────────────────

def get_index_dir(args_index_dir, search_dir):
    if args_index_dir:
        return args_index_dir
    return os.path.join(search_dir, ".semfind")


def get_ignore(args):
    ignore = list(DEFAULT_IGNORE) if not args.no_default_ignore else []
    ignore.extend(args.ignore or [])
    return ignore


# ── Result display ───────────────────────────────────────────────

def display_results(results, elapsed_ms, indexed_chunks):
    if not results:
        print(c(DIM, "  No results."), file=sys.stderr)
        sys.exit(1)

    print()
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
            chunk_info = c(DIM, f" (chunk {r['chunk_index']+1}/{r['total_chunks']})")

        print(f"  {score}  [{icon}]  {fp}{chunk_info}")

        if r["chunk_type"] == "text" and r.get("preview"):
            preview = r["preview"][:120].replace("\n", " ")
            print(f"         {c(DIM, preview)}")

    print(f"\n{c(DIM, f'  {len(results)} results in {elapsed_ms}ms · {indexed_chunks} chunks indexed')}")


# ── Daemon-based commands ────────────────────────────────────────

def try_daemon_search(args) -> bool:
    """Try to search via daemon. Returns True if successful."""
    from semfind_pkg.daemon import is_daemon_running, ensure_daemon, send_request

    if not ensure_daemon():
        return False

    directory = os.path.abspath(args.directory or ".")
    index_dir = get_index_dir(args.index_dir, directory)

    request = {
        "cmd": "search",
        "directory": directory,
        "index_dir": index_dir,
        "query": args.query,
        "top_k": args.top,
        "type_filter": args.type,
        "chunks": args.chunks,
        "ignore": get_ignore(args),
        "reindex": args.reindex,
    }

    try:
        resp = send_request(request, timeout=60.0)
    except Exception:
        return False

    if resp.get("status") != "ok":
        print(c(RED, f"  {resp.get('message', 'Unknown error')}"), file=sys.stderr)
        sys.exit(1)

    display_results(resp["results"], resp["elapsed_ms"], resp["indexed_chunks"])
    return True


def try_daemon_index(args) -> bool:
    from semfind_pkg.daemon import is_daemon_running, ensure_daemon, send_request

    if not ensure_daemon():
        return False

    directory = os.path.abspath(args.directory or ".")
    index_dir = get_index_dir(args.index_dir, directory)

    try:
        resp = send_request({
            "cmd": "index",
            "directory": directory,
            "index_dir": index_dir,
            "ignore": get_ignore(args),
            "reindex": args.reindex,
        }, timeout=300.0)
    except Exception:
        return False

    if resp.get("status") != "ok":
        print(c(RED, f"  {resp.get('message', 'Unknown error')}"), file=sys.stderr)
        sys.exit(1)

    counts = resp["file_type_counts"]
    total_files = sum(counts.values())
    summary = "  ".join(f"{c(DIM, str(v))} {k}" for k, v in sorted(counts.items()))
    print(f"  {c(GREEN, '✓')} Indexed {c(BOLD, str(total_files))} files ({resp['indexed_chunks']} chunks) in {resp['elapsed_s']}s")
    print(f"    {summary}")
    return True


def try_daemon_stats(args) -> bool:
    from semfind_pkg.daemon import is_daemon_running, ensure_daemon, send_request

    if not ensure_daemon():
        return False

    directory = os.path.abspath(args.directory or ".")
    index_dir = get_index_dir(args.index_dir, directory)

    try:
        resp = send_request({"cmd": "stats", "index_dir": index_dir}, timeout=5.0)
    except Exception:
        return False

    if resp.get("status") != "ok":
        print(c(RED, f"  {resp.get('message', 'Unknown error')}"), file=sys.stderr)
        sys.exit(1)

    counts = resp["file_type_counts"]
    total_files = sum(counts.values())
    print(f"\n  {c(BOLD, 'semfind')} index: {c(DIM, resp['index_dir'])}")
    print(f"  {c(BOLD, str(total_files))} files, {c(BOLD, str(resp['indexed_chunks']))} chunks\n")
    for ftype, count in sorted(counts.items()):
        icon = TYPE_ICONS.get(ftype, ftype)
        bar_len = int(count / total_files * 30) if total_files > 0 else 0
        bar = "█" * bar_len
        print(f"    [{icon}]  {count:>4}  {c(DIM, bar)}")
    print()
    return True


# ── Fallback (no daemon) commands ────────────────────────────────

def cmd_search_direct(args):
    directory = os.path.abspath(args.directory or ".")
    index_dir = get_index_dir(args.index_dir, directory)
    ignore = get_ignore(args)
    engine = SemfindEngine(ignore_patterns=ignore)

    loaded = not args.reindex and engine.load(index_dir)

    if loaded:
        from semfind_pkg.engine import _file_hash
        files = engine.discover_files(directory)
        new_count = sum(
            1 for p, _ in files
            if str(p) not in engine._file_hashes or engine._file_hashes[str(p)] != _file_hash(p)
        )
        if new_count > 0:
            print(c(DIM, f"  Updating index ({new_count} new/changed files)..."))
            t0 = time.time()
            engine.index_directory(
                directory,
                progress_callback=lambda cur, tot, name: print_index_progress(cur, tot, name, t0),
            )
            print()
        else:
            engine.index_directory(directory)
    else:
        print(c(DIM, f"  Building index for {directory}"))
        t0 = time.time()
        engine.index_directory(
            directory,
            progress_callback=lambda cur, tot, name: print_index_progress(cur, tot, name, t0),
        )
        if engine.indexed_count > 0:
            elapsed = time.time() - t0
            counts = engine.file_type_counts
            summary = "  ".join(f"{c(DIM, f'{v}')} {k}" for k, v in sorted(counts.items()))
            print(f"\n  {c(GREEN, '✓')} Indexed {c(BOLD, str(sum(counts.values())))} files ({engine.indexed_count} chunks) in {elapsed:.1f}s  [{summary}]")

    if engine.indexed_count > 0:
        engine.save(index_dir)

    if engine.indexed_count == 0:
        print(c(RED, "  No supported files found."), file=sys.stderr)
        sys.exit(1)

    query = args.query
    fetch_k = args.top * 10 if args.type else args.top
    t0 = time.time()
    if args.chunks:
        results = engine.search_chunks(query, top_k=fetch_k)
    else:
        results = engine.search(query, top_k=fetch_k)
    elapsed = time.time() - t0

    if args.type:
        results = [r for r in results if r["chunk_type"] == args.type]
    results = results[:args.top]

    display_results(results, int(elapsed * 1000), engine.indexed_count)


def cmd_index_direct(args):
    directory = os.path.abspath(args.directory or ".")
    index_dir = get_index_dir(args.index_dir, directory)
    ignore = get_ignore(args)
    engine = SemfindEngine(ignore_patterns=ignore)

    if not args.reindex and engine.load(index_dir):
        counts = engine.file_type_counts
        print(f"  Loaded existing index ({c(BOLD, str(sum(counts.values())))} files, {engine.indexed_count} chunks)")

    print(c(DIM, f"  Scanning {directory}..."))

    t0 = time.time()
    engine.index_directory(
        directory,
        progress_callback=lambda cur, tot, name: print_index_progress(cur, tot, name, t0),
    )
    elapsed = time.time() - t0

    if engine.indexed_count > 0:
        engine.save(index_dir)
        counts = engine.file_type_counts
        summary = "  ".join(f"{c(DIM, str(v))} {k}" for k, v in sorted(counts.items()))
        print(f"\n  {c(GREEN, '✓')} Indexed {c(BOLD, str(sum(counts.values())))} files ({engine.indexed_count} chunks) in {elapsed:.1f}s")
        print(f"    {summary}")
        print(f"    {c(DIM, f'Saved to {index_dir}')}")
    else:
        print(f"\n  No supported files found in {directory}")


def cmd_stats_direct(args):
    directory = os.path.abspath(args.directory or ".")
    index_dir = get_index_dir(args.index_dir, directory)

    engine = SemfindEngine()
    if not engine.load(index_dir):
        print(c(RED, "  No index found.") + f" Run {c(BOLD, 'semfind index')} first.", file=sys.stderr)
        sys.exit(1)

    counts = engine.file_type_counts
    total_files = sum(counts.values())
    print(f"\n  {c(BOLD, 'semfind')} index: {c(DIM, index_dir)}")
    print(f"  {c(BOLD, str(total_files))} files, {c(BOLD, str(engine.indexed_count))} chunks\n")
    for ftype, count in sorted(counts.items()):
        icon = TYPE_ICONS.get(ftype, ftype)
        bar_len = int(count / total_files * 30) if total_files > 0 else 0
        bar = "█" * bar_len
        print(f"    [{icon}]  {count:>4}  {c(DIM, bar)}")
    print()


# ── Daemon management ────────────────────────────────────────────

def cmd_daemon(args):
    action = args.action

    if action == "start":
        from semfind_pkg.daemon import is_daemon_running, start_daemon
        if is_daemon_running():
            print(c(GREEN, "  Daemon already running."))
        elif start_daemon():
            print(c(GREEN, "  Daemon started."))
        else:
            print(c(RED, "  Failed to start daemon."), file=sys.stderr)
            sys.exit(1)

    elif action == "stop":
        from semfind_pkg.daemon import stop_daemon
        stop_daemon()
        print(c(DIM, "  Daemon stopped."))

    elif action == "status":
        from semfind_pkg.daemon import is_daemon_running, PID_PATH
        if is_daemon_running():
            pid = "?"
            if os.path.exists(PID_PATH):
                with open(PID_PATH) as f:
                    pid = f.read().strip()
            print(f"  {c(GREEN, 'Running')} (PID {pid})")
        else:
            print(f"  {c(DIM, 'Not running')}")


# ── Main ─────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        prog="semfind",
        description="Semantic search across every file type.",
    )
    parser.add_argument("--index-dir", help="Index storage directory")
    parser.add_argument("--ignore", action="append", help="Glob pattern to ignore (repeatable)")
    parser.add_argument("--no-default-ignore", action="store_true", help="Don't apply default ignore patterns")
    parser.add_argument("--reindex", action="store_true", help="Force full re-index")
    parser.add_argument("--no-daemon", action="store_true", help="Don't use the background daemon")

    sub = parser.add_subparsers(dest="command")

    search_p = sub.add_parser("search", help="Search indexed files")
    search_p.add_argument("query", help="Search query")
    search_p.add_argument("directory", nargs="?", help="Directory to search (default: .)")
    search_p.add_argument("-n", "--top", type=int, default=10, help="Number of results")
    search_p.add_argument("-t", "--type", choices=["text", "image", "pdf", "video", "audio"])
    search_p.add_argument("--chunks", action="store_true", help="Show chunks instead of per-file dedup")

    index_p = sub.add_parser("index", help="Index a directory")
    index_p.add_argument("directory", nargs="?", help="Directory to index (default: .)")

    stats_p = sub.add_parser("stats", help="Show index stats")
    stats_p.add_argument("directory", nargs="?")

    daemon_p = sub.add_parser("daemon", help="Manage background daemon")
    daemon_p.add_argument("action", choices=["start", "stop", "status"])

    # Detect shorthand: semfind "query" [dir]
    raw_args = sys.argv[1:]
    known_commands = {"search", "index", "stats", "daemon", "-h", "--help"}
    first_positional = None
    for a in raw_args:
        if not a.startswith("-"):
            first_positional = a
            break

    if first_positional and first_positional not in known_commands:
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
        search_p2.add_argument("--no-daemon", action="store_true")
        args = search_p2.parse_args(raw_args)
        args.command = "search"
    else:
        args = parser.parse_args()

    use_daemon = not getattr(args, "no_daemon", False)

    if args.command == "search":
        if use_daemon and try_daemon_search(args):
            return
        cmd_search_direct(args)
    elif args.command == "index":
        if use_daemon and try_daemon_index(args):
            return
        cmd_index_direct(args)
    elif args.command == "stats":
        if use_daemon and try_daemon_stats(args):
            return
        cmd_stats_direct(args)
    elif args.command == "daemon":
        cmd_daemon(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
