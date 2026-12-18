#!/usr/bin/env python3
"""Cross-platform launcher for Cognexa (Windows, macOS, Linux)."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HEALTH_URL = "http://127.0.0.1:8000/health"


def find_venv_python() -> str:
    candidates = [
        ROOT / ".venv" / "Scripts" / "python.exe",  # Windows
        ROOT / ".venv" / "bin" / "python",          # Linux / macOS
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return sys.executable


def find_npm() -> str:
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        sys.exit("Error: npm not found in PATH. Install Node.js 18+ first.")
    return npm


def wait_for_backend(timeout_s: int = 30) -> bool:
    for _ in range(timeout_s):
        try:
            with urllib.request.urlopen(HEALTH_URL, timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(1)
    return False


def main() -> None:
    py = find_venv_python()
    npm = find_npm()
    stop_event = threading.Event()
    procs: list[subprocess.Popen] = []

    def shutdown(*_: object) -> None:
        if stop_event.is_set():
            return
        stop_event.set()
        print("\n[cognexa] Shutting down...")
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()

    signal.signal(signal.SIGINT, shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, shutdown)

    def run_backend_loop() -> None:
        cmd = [py, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload"]
        while not stop_event.is_set():
            print("[backend] Starting Uvicorn on http://127.0.0.1:8000 ...")
            proc = subprocess.Popen(cmd, cwd=ROOT)
            procs.append(proc)
            proc.wait()
            if not stop_event.is_set():
                print("[backend] Exited unexpectedly — restarting in 2s...")
                time.sleep(2)

    backend_thread = threading.Thread(target=run_backend_loop, daemon=True)
    backend_thread.start()

    print("[check] Waiting for backend /health ...")
    if wait_for_backend():
        print("[check] Backend is healthy.")
    else:
        print("[check] Backend did not respond within 30s — starting frontend anyway.")

    frontend_cmd = [npm, "--prefix", "frontend", "run", "dev", "--", "--host", "0.0.0.0"]
    print("[frontend] Starting Vite on http://localhost:5173 ...")
    frontend = subprocess.Popen(frontend_cmd, cwd=ROOT)
    procs.append(frontend)

    try:
        frontend.wait()
    finally:
        shutdown()


if __name__ == "__main__":
    main()
