#!/usr/bin/env python
"""Dev runner: `python dev.py` starts Postgres (Docker), the FastAPI backend,
and the Next.js frontend together. Ctrl+C stops the backend and frontend;
Postgres is left running (stop it with `docker compose down`).

The frontend binds to 0.0.0.0 so a phone on the same Wi-Fi can reach it --
watch the [frontend] logs for the "Network:" URL.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IS_WINDOWS = os.name == "nt"
# Backend's own virtualenv Python, so uvicorn + deps resolve from backend/.venv.
VENV_PY = ROOT / "backend" / ".venv" / ("Scripts" if IS_WINDOWS else "bin") / (
    "python.exe" if IS_WINDOWS else "python"
)
NPM = "npm.cmd" if IS_WINDOWS else "npm"  # bare "npm" won't launch via subprocess on Windows
DB_CONTAINER = "both-swiped-db"  # container_name in docker-compose.yml


def launch(label: str, args: list[str], cwd: Path) -> subprocess.Popen:
    """Start a child, tag its output [label], and put it in its own process
    group so we can kill the whole tree (reloader/npm spawn grandchildren)."""
    group = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if IS_WINDOWS
        else {"start_new_session": True}
    )
    proc = subprocess.Popen(
        args, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1, **group,
    )

    def pump() -> None:
        for line in proc.stdout:  # type: ignore[union-attr]
            sys.stdout.write(f"[{label}] {line}")
            sys.stdout.flush()

    threading.Thread(target=pump, daemon=True).start()
    return proc


def stop(proc: subprocess.Popen) -> None:
    """Terminate a child and its descendants."""
    if proc.poll() is not None:
        return
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def wait_for_db(timeout: int = 60) -> None:
    """Block until the Postgres container's healthcheck reports "healthy"."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        result = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Health.Status}}", DB_CONTAINER],
            capture_output=True, text=True,
        )
        if result.stdout.strip() == "healthy":
            return
        time.sleep(1)
    sys.exit(f"Postgres not ready after {timeout}s -- is Docker running?")


def main() -> int:
    if not VENV_PY.exists():
        sys.exit(f"Backend venv missing at {VENV_PY}. Create it and install requirements.txt first.")

    print("Starting Postgres ...")
    try:
        subprocess.run(["docker", "compose", "up", "-d", "db"], cwd=str(ROOT), check=True)
    except FileNotFoundError:
        sys.exit("`docker` not found -- is Docker Desktop installed and on PATH?")
    except subprocess.CalledProcessError:
        sys.exit("Couldn't start Postgres. Start Docker Desktop, wait for it to say "
                 "'Engine running', then run `python dev.py` again.")
    print("Waiting for Postgres ...")
    wait_for_db()

    procs = [
        launch("backend", [str(VENV_PY), "-m", "uvicorn", "app.main:app", "--reload"], ROOT / "backend"),
        launch("frontend", [NPM, "run", "dev", "--", "-H", "0.0.0.0"], ROOT / "frontend"),
    ]
    print("\nBackend  -> http://localhost:8000"
          "\nFrontend -> http://localhost:3000  (phone URL = the [frontend] 'Network:' line)"
          "\nCtrl+C to stop.\n")
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
        print("\nA server exited; stopping the rest ...")
    except KeyboardInterrupt:
        print("\nShutting down ...")
    finally:
        for p in procs:
            stop(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
