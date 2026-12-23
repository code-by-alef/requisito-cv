import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import threading
import webbrowser

import uvicorn

ROOT = Path(__file__).resolve().parent.parent


def configure_paths():
    config = ROOT / "local-settings.json"
    if config.is_file():
        settings = json.loads(config.read_text(encoding="utf-8-sig"))
        for key, setting in {
            "office": "REQUISITOCV_OFFICE", "ollama": "REQUISITOCV_OLLAMA", "models": "OLLAMA_MODELS",
        }.items():
            value = settings.get(key)
            if isinstance(value, str) and value:
                os.environ.setdefault(setting, str((ROOT / value).resolve()))


def start_local_model():
    try:
        with socket.create_connection(("127.0.0.1", 11434), timeout=0.5):
            return None
    except OSError:
        pass
    executable = os.environ.get("REQUISITOCV_OLLAMA") or shutil.which("ollama")
    if not executable and os.environ.get("LOCALAPPDATA"):
        installed = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Ollama" / "ollama.exe"
        if installed.is_file():
            executable = str(installed)
    if not executable:
        return None
    try:
        return subprocess.Popen([executable, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env={**os.environ, "OLLAMA_NO_CLOUD": "1",
                                    "OLLAMA_HOST": "127.0.0.1:11434", "OLLAMA_NUM_PARALLEL": "1"},
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    configure_paths()
    from .app import ASSETS, app

    if args.check:
        from fastapi.testclient import TestClient

        with TestClient(app, base_url="http://127.0.0.1") as client:
            assert client.get("/api/health").json() == {"service": "RequisitoCV"}
            assert "RequisitoCV" in client.get("/").text
            assert client.get("/assets/app.js").status_code == 200
        assert (ASSETS / "style.css").is_file()
        print("RequisitoCV: lançador e aplicação local verificados.")
        return

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", args.port))
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        print(f"RequisitoCV: {url} (Ctrl+C para encerrar)", flush=True)
        if not args.no_browser:
            browser = threading.Timer(0.65, webbrowser.open, args=(url,))
            browser.daemon = True
            browser.start()
        ollama = start_local_model()
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning"))
        try:
            server.run(sockets=[listener])
        finally:
            if ollama and ollama.poll() is None:
                ollama.terminate()
                try:
                    ollama.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    ollama.kill()
                    ollama.wait()


if __name__ == "__main__":
    main()
