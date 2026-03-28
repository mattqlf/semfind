"""semfind daemon — keeps the engine warm in memory, serves queries over a Unix socket."""

import json
import os
import signal
import socket
import sys
import threading
import time
from pathlib import Path

SOCKET_DIR = os.path.expanduser("~/.semfind")
SOCKET_PATH = os.path.join(SOCKET_DIR, "daemon.sock")
PID_PATH = os.path.join(SOCKET_DIR, "daemon.pid")
IDLE_TIMEOUT = 600  # auto-shutdown after 10 minutes idle

DEFAULT_IGNORE = [
    # Python
    "venv", ".venv", "env", ".env", "__pycache__", "*.pyc", ".eggs", "*.egg-info",
    # Node
    "node_modules", ".npm", "bower_components",
    # Build artifacts / generated code
    "dist", "build", "_build", ".next", ".nuxt", "out", "target",
    "coverage", "__generated__", ".turbo",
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
    # Data files
    "*.npy", "*.npz", "*.pkl", "*.pickle", "*.h5", "*.hdf5",
    "*.parquet", "*.arrow", "*.feather",
    # Semfind's own index
    ".semfind",
]


class DaemonServer:
    def __init__(self):
        self.engines: dict[str, object] = {}  # index_dir -> (engine, ignore_patterns)
        self.last_activity = time.time()
        self.running = True

    def _load_project_ignore(self, directory: str) -> list[str]:
        """Load .semfindignore from the project directory."""
        ignore_file = os.path.join(directory, ".semfindignore")
        if not os.path.exists(ignore_file):
            return []
        patterns = []
        with open(ignore_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    patterns.append(line)
        return patterns

    def get_engine(self, index_dir: str, directory: str, ignore_patterns: list[str], reindex: bool = False):
        """Get or create an engine for a directory, loading from cache."""
        from semfind_pkg.cli import SemfindEngine

        # Apply default ignores + project-level .semfindignore
        if not ignore_patterns:
            ignore_patterns = list(DEFAULT_IGNORE)
        ignore_patterns.extend(self._load_project_ignore(directory))

        cache_key = index_dir

        if cache_key in self.engines and not reindex:
            engine, cached_ignore = self.engines[cache_key]
            engine.ignore_patterns = ignore_patterns
            return engine

        engine = SemfindEngine(ignore_patterns=ignore_patterns)
        if not reindex and engine.load(index_dir):
            engine.ignore_patterns = ignore_patterns
        self.engines[cache_key] = (engine, ignore_patterns)
        return engine

    def handle_request(self, data: dict, conn=None) -> dict:
        self.last_activity = time.time()
        cmd = data.get("cmd")

        try:
            if cmd == "ping":
                return {"status": "ok", "pid": os.getpid()}

            if cmd == "search":
                return self._handle_search(data, conn=conn)
            elif cmd == "index":
                return self._handle_index(data, conn=conn)
            elif cmd == "stats":
                return self._handle_stats(data)
            elif cmd == "shutdown":
                self.running = False
                return {"status": "ok", "message": "shutting down"}
            else:
                return {"status": "error", "message": f"unknown command: {cmd}"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def _send_progress(self, conn, current, total, name):
        if conn is None:
            return
        try:
            msg = json.dumps({"type": "progress", "current": current, "total": total, "name": name}) + "\n"
            conn.sendall(msg.encode())
        except Exception:
            pass

    def _handle_search(self, data: dict, conn=None) -> dict:
        from semfind_pkg.engine import _file_hash

        directory = data["directory"]
        index_dir = data["index_dir"]
        query = data["query"]
        top_k = data.get("top_k", 10)
        type_filter = data.get("type_filter")
        chunks_mode = data.get("chunks", False)
        ignore = data.get("ignore", [])
        reindex = data.get("reindex", False)

        engine = self.get_engine(index_dir, directory, ignore, reindex)

        # Check for new/changed files
        if not reindex:
            files = engine.discover_files(directory)
            new_count = sum(
                1 for p, _ in files
                if str(p) not in engine._file_hashes or engine._file_hashes[str(p)] != _file_hash(p)
            )
            needs_index = new_count > 0 or reindex
        else:
            needs_index = True
            new_count = 0

        if needs_index or reindex:
            engine.index_directory(
                directory,
                progress_callback=lambda c, t, n: self._send_progress(conn, c, t, n),
            )
            if engine.indexed_count > 0:
                engine.save(index_dir)

        if engine.indexed_count == 0:
            return {"status": "error", "message": "No supported files found."}

        # Search
        t0 = time.time()
        fetch_k = top_k * 10 if type_filter else top_k
        if chunks_mode:
            results = engine.search_chunks(query, top_k=fetch_k)
        else:
            results = engine.search(query, top_k=fetch_k)
        elapsed = time.time() - t0

        if type_filter:
            results = [r for r in results if r["chunk_type"] == type_filter]
        results = results[:top_k]

        return {
            "type": "result",
            "status": "ok",
            "results": results,
            "elapsed_ms": int(elapsed * 1000),
            "indexed_chunks": engine.indexed_count,
            "indexed_new": new_count if needs_index else 0,
        }

    def _handle_index(self, data: dict, conn=None) -> dict:
        directory = data["directory"]
        index_dir = data["index_dir"]
        ignore = data.get("ignore", [])
        reindex = data.get("reindex", False)

        engine = self.get_engine(index_dir, directory, ignore, reindex)

        t0 = time.time()
        engine.index_directory(
            directory,
            progress_callback=lambda c, t, n: self._send_progress(conn, c, t, n),
        )
        elapsed = time.time() - t0

        if engine.indexed_count > 0:
            engine.save(index_dir)

        return {
            "type": "result",
            "status": "ok",
            "indexed_chunks": engine.indexed_count,
            "file_type_counts": engine.file_type_counts,
            "elapsed_s": round(elapsed, 1),
        }

    def _handle_stats(self, data: dict) -> dict:
        index_dir = data["index_dir"]

        from semfind_pkg.cli import SemfindEngine
        engine = SemfindEngine()
        if not engine.load(index_dir):
            return {"status": "error", "message": "No index found."}

        return {
            "status": "ok",
            "index_dir": index_dir,
            "indexed_chunks": engine.indexed_count,
            "file_type_counts": engine.file_type_counts,
        }

    def run(self):
        os.makedirs(SOCKET_DIR, exist_ok=True)

        # Clean up stale socket
        if os.path.exists(SOCKET_PATH):
            os.unlink(SOCKET_PATH)

        # Write PID
        with open(PID_PATH, "w") as f:
            f.write(str(os.getpid()))

        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(SOCKET_PATH)
        server.listen(5)
        server.settimeout(5.0)  # check idle timeout every 5s

        signal.signal(signal.SIGTERM, lambda *_: setattr(self, "running", False))
        signal.signal(signal.SIGINT, lambda *_: setattr(self, "running", False))

        while self.running:
            # Auto-shutdown after idle timeout
            if time.time() - self.last_activity > IDLE_TIMEOUT:
                break

            try:
                conn, _ = server.accept()
            except socket.timeout:
                continue

            threading.Thread(target=self._handle_conn, args=(conn,), daemon=True).start()

        server.close()
        self._cleanup()

    def _handle_conn(self, conn: socket.socket):
        try:
            chunks = []
            while True:
                data = conn.recv(65536)
                if not data:
                    break
                chunks.append(data)
            raw = b"".join(chunks)
            request = json.loads(raw)

            # For index/search with indexing, stream progress
            if request.get("cmd") in ("index", "search"):
                response = self.handle_request(request, conn=conn)
            else:
                response = self.handle_request(request)
            conn.sendall(json.dumps(response).encode() + b"\n")
        except Exception as e:
            try:
                conn.sendall(json.dumps({"status": "error", "message": str(e)}).encode() + b"\n")
            except Exception:
                pass
        finally:
            conn.close()

    def _cleanup(self):
        if os.path.exists(SOCKET_PATH):
            os.unlink(SOCKET_PATH)
        if os.path.exists(PID_PATH):
            os.unlink(PID_PATH)


def send_request(request: dict, timeout: float = 30.0) -> dict:
    """Send a request to the daemon and return the response."""
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    sock.connect(SOCKET_PATH)
    sock.sendall(json.dumps(request).encode())
    sock.shutdown(socket.SHUT_WR)  # signal end of request

    chunks = []
    while True:
        data = sock.recv(65536)
        if not data:
            break
        chunks.append(data)
    sock.close()
    return json.loads(b"".join(chunks))


def is_daemon_running() -> bool:
    """Check if the daemon is running and responsive."""
    if not os.path.exists(SOCKET_PATH):
        return False
    try:
        resp = send_request({"cmd": "ping"}, timeout=2.0)
        return resp.get("status") == "ok"
    except Exception:
        # Stale socket — clean up
        if os.path.exists(SOCKET_PATH):
            os.unlink(SOCKET_PATH)
        return False


def start_daemon():
    """Start the daemon in a background process."""
    pid = os.fork()
    if pid > 0:
        # Parent — wait briefly for daemon to be ready
        for _ in range(20):
            time.sleep(0.1)
            if is_daemon_running():
                return True
        return False
    else:
        # Child — become daemon
        os.setsid()
        # Fork again to detach
        pid2 = os.fork()
        if pid2 > 0:
            os._exit(0)

        # Redirect stdio
        devnull = os.open(os.devnull, os.O_RDWR)
        os.dup2(devnull, 0)
        os.dup2(devnull, 1)
        os.dup2(devnull, 2)

        server = DaemonServer()
        server.run()
        os._exit(0)


def ensure_daemon() -> bool:
    """Ensure daemon is running, starting it if needed."""
    if is_daemon_running():
        return True
    return start_daemon()


def stop_daemon():
    """Stop the daemon."""
    if is_daemon_running():
        try:
            send_request({"cmd": "shutdown"}, timeout=2.0)
        except Exception:
            pass
    # Also kill by PID if needed
    if os.path.exists(PID_PATH):
        try:
            with open(PID_PATH) as f:
                pid = int(f.read().strip())
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, ValueError):
            pass
        os.unlink(PID_PATH)
    if os.path.exists(SOCKET_PATH):
        os.unlink(SOCKET_PATH)
