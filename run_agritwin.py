"""Start the local project API, reusing its API or selecting another local port."""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "deep-learning"


def select_python():
    """Use the project environment first, with local Python fallbacks for checkout runs."""
    candidates = [
        os.environ.get("DISASTERX_PYTHON"),
        str(BACKEND / "venv" / "Scripts" / "python.exe"),
        sys.executable,
        shutil.which("python"),
        shutil.which("py"),
    ]
    # Deduplicate candidates while preserving preference order.
    seen = set()
    for candidate in candidates:
        if not candidate:
            continue
        resolved = str(Path(candidate).resolve())
        if resolved in seen:
            continue
        seen.add(resolved)
        if Path(resolved).is_file():
            probe = subprocess.run(
                [resolved, "-c", "import fastapi, uvicorn"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=10, check=False,
            )
            if probe.returncode == 0:
                return resolved
    return None


def local_project_api_is_running(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.5) as response:
            data = json.loads(response.read().decode("utf-8"))
            return data.get("service") == "DisasterX AI API"
    except (OSError, ValueError, urllib.error.URLError):
        return False


def port_is_free(port):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def main():
    python = select_python()
    if not python:
        print("No Python runtime with FastAPI and Uvicorn is available.")
        print("Create deep-learning\\venv and install deep-learning\\requirements.txt,")
        print("or set DISASTERX_PYTHON to a compatible Python executable.")
        return 1

    port = next((p for p in range(8000, 8011) if local_project_api_is_running(p)), None)
    if port is not None:
        print(f"DisasterX AI is already running on port {port}; reusing it.")
    else:
        port = next((p for p in range(8000, 8011) if port_is_free(p)), None)
        if port is None:
            print("No free port found between 8000 and 8010.")
            return 1
        log = (ROOT / "disasterx-server.log").open("a", encoding="utf-8")
        print(f"Starting DisasterX AI API on port {port}...")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(
            [python, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(BACKEND), stdout=log, stderr=subprocess.STDOUT,
            creationflags=flags, close_fds=True,
        )
        for _ in range(30):
            if local_project_api_is_running(port):
                break
            time.sleep(1)
        else:
            print(f"DisasterX AI did not become ready. Check {ROOT / 'disasterx-server.log'}")
            return 1

    url = f"http://127.0.0.1:{port}"
    print(f"DisasterX AI is ready: {url}")
    webbrowser.open(url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
