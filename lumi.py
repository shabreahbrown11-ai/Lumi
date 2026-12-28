#!/usr/bin/env python3
"""Lumi: your own AI agent. Text it on Telegram or use the window.  Start: python3 lumi.py
On a server with no screen: python3 lumi.py --no-window  (see README.md)"""
import argparse, json, os, re, secrets, signal, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import phone, team
from agent import Agent

DATA = Path(os.environ.get("LUMI_HOME", Path.home() / ".lumi"))


class App:
    def __init__(self, data=DATA, **kw):
        data.mkdir(parents=True, exist_ok=True)
        os.chmod(data, 0o700)
        self.data, self.agent, self.phone, self.news = data, Agent(data, **kw), None, []
        self.connect()

    def settings(self):
        try:
            return json.loads((self.data / "settings.json").read_text())
        except (OSError, ValueError):
            return {}

    def save(self, **new):
        p = self.data / "settings.json"
        p.touch(mode=0o600)
        p.write_text(json.dumps({k: v for k, v in {**self.settings(), **new}.items() if v}))

    def connect(self):
        s = self.settings()
        team.KEY = s.get("ai_key") or os.environ.get("OPENROUTER_API_KEY", "").strip()
        if self.phone:
            self.phone.stopped, self.phone = True, None
        bot = s.get("telegram") or os.environ.get("LUMI_TELEGRAM", "").strip()
        if bot:
            self.phone = phone.Phone(bot, s.get("telegram_chat"), lambda chat: self.save(telegram_chat=chat), self.agent.ask).start()

    def status(self):
        p = self.phone
        return {"ai": "Smart cloud AI" if team.cloud() else "Free built-in AI" if team.builtin.available() else "No AI yet",
                "telegram": p.state if p else "Not connected", "code": p.code if p else None}

    def change(self, d):
        new = {k: str(d[k]).strip()[:300] for k in ("ai_key", "telegram") if k in d}
        if new.get("telegram") and not re.fullmatch(r"\d+:[\w-]{20,}", new["telegram"]):
            return {**self.status(), "error": "That doesn't look like a bot token. Copy the whole line BotFather gave you."}
        if "telegram" in new:
            new["telegram_chat"] = None
        if new:
            self.save(**new)
            self.connect()
        return self.status()

    def tell(self, r):
        """Scheduled results go to the phone, and to the window if it's open."""
        self.news = (self.news + [r])[-20:]
        if self.phone and self.phone.chat:
            for _ in range(3):
                try:
                    return self.phone.tell(r)
                except OSError:
                    time.sleep(5)

    def clock(self):
        while True:
            try:
                self.agent.run_due(self.tell)
            except Exception as e:                  # one bad job must not stop the rest
                print("Scheduled job problem:", type(e).__name__, file=sys.stderr)
            time.sleep(20)


def make_server(app, port, token):
    page = (HERE / "window.html").read_text(encoding="utf-8")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def send(self, code, body, kind="application/json"):
            data = body.encode()
            self.send_response(code)
            for k, v in {"Content-Type": kind + "; charset=utf-8", "Content-Length": str(len(data)),
                         "X-Frame-Options": "DENY", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def local(self):        # a website in the same browser must not be able to drive Lumi
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.local() or self.path != f"/{token}":
                return self.send(404, "{}")
            self.send(200, page, "text/html")

        def do_POST(self):
            if not self.local() or not secrets.compare_digest(self.headers.get("X-Lumi", "").encode(), token.encode()):
                return self.send(403, "{}")
            try:
                d = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 20_000)) or b"{}")
                if self.path == "/settings":
                    out = app.change(d)
                elif self.path == "/news":
                    out, app.news = app.news, []
                else:
                    out = app.agent.ask(str(d.get("text", "")))
            except Exception as e:
                out = {"title": "That didn't work", "body": f"{type(e).__name__}: {e}"}
            self.send(200, json.dumps(out))
    return ThreadingHTTPServer(("127.0.0.1", port), H)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--port", type=int, default=0)
    a.add_argument("--no-browser", action="store_true", help="don't open the window by itself")
    a.add_argument("--no-window", action="store_true", help="Telegram only, for a server")
    a = a.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))      # also stops the built-in AI
    app = App()
    threading.Thread(target=app.clock, daemon=True).start()
    try:
        if a.no_window:
            if not app.phone:
                sys.exit("Set LUMI_TELEGRAM to your bot token first. See README.md.")
            print(f"Lumi is running. Send this code to your bot: {app.phone.code}" if app.phone.code else "Lumi is running.", flush=True)
            while True:
                time.sleep(60)
        token = secrets.token_urlsafe(24)
        s = make_server(app, a.port, token)
        url = f"http://127.0.0.1:{s.server_port}/{token}"
        print(f"Lumi is open at {url}\nPress Ctrl+C to quit.", flush=True)
        if not a.no_browser:
            webbrowser.open(url)
        s.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
