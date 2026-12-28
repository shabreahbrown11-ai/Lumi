"""The AI that ships inside the download: Qwen3.5 2B (Apache 2.0) run by llama.cpp (MIT).
It runs on this computer only. No key, no account, no cost, and it works offline."""
import atexit, json, os, secrets, socket, subprocess, sys, threading, time, urllib.request
from pathlib import Path

HOME = Path(os.environ.get("LUMI_AI_DIR", Path(__file__).resolve().parent / "ai"))
MODEL = HOME / "model.gguf"
_lock, _server = threading.Lock(), {}


def _binary():
    name = "llama-server.exe" if sys.platform == "win32" else "llama-server"
    return next(iter(sorted(HOME.rglob(name))), None) if HOME.is_dir() else None


def available():
    return MODEL.is_file() and _binary() is not None


def start(wait=180):
    """Starts the AI the first time it is needed and returns its address and private key."""
    with _lock:
        if _server and _server["process"].poll() is None:
            return _server["url"], _server["key"]
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        key, log = secrets.token_urlsafe(24), open(os.devnull, "w")
        exe = _binary()
        p = subprocess.Popen([str(exe), "-m", str(MODEL), "--host", "127.0.0.1", "--port", str(port), "-c", "16384", "-np", "2", "--jinja"],
                             cwd=exe.parent, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                             env={**os.environ, "LLAMA_API_KEY": key},
                             creationflags=0x08000000 if sys.platform == "win32" else 0)
        atexit.register(p.terminate)
        end = time.time() + wait
        while time.time() < end:
            if p.poll() is not None:
                raise RuntimeError("The built-in AI couldn't start on this computer.")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                    if r.status == 200:
                        _server.update(process=p, url=f"http://127.0.0.1:{port}/v1/chat/completions", key=key)
                        return _server["url"], key
            except OSError:
                time.sleep(.5)
        p.terminate()
        raise RuntimeError("The built-in AI took too long to start.")
