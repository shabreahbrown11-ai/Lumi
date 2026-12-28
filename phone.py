"""Text Lumi from your phone through your own Telegram bot.

The bot belongs to the owner, made with Telegram's @BotFather. This computer asks Telegram
for new messages, so nothing on it is opened to the internet. Only the one chat that sent the
pairing code shown in the window is answered; everyone else is ignored."""
import json, secrets, threading, time, urllib.error, urllib.request

API = "https://api.telegram.org"


class Phone:
    def __init__(self, token, chat, on_pair, answer, api=API):
        self.token, self.chat, self.on_pair, self.answer, self.api = token, chat, on_pair, answer, api
        self.code = None if chat else f"{secrets.randbelow(10**6):06d}"
        self.tries, self.state, self.stopped, self.offset = 0, "Connecting", False, 0

    def call(self, method, wait=15, **data):
        req = urllib.request.Request(f"{self.api}/bot{self.token}/{method}", json.dumps(data).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=wait) as r:
            return json.load(r)["result"]

    def send(self, text):
        for i in range(0, min(len(text), 12000), 4000):
            self.call("sendMessage", chat_id=self.chat, text=text[i:i + 4000])

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()
        return self

    def loop(self):
        while not self.stopped:
            try:
                for u in self.call("getUpdates", wait=40, offset=self.offset, timeout=25, allowed_updates=["message"]):
                    self.offset = u["update_id"] + 1
                    self.message(u.get("message") or {})
                self.state = "Connected" if self.chat else "Waiting for your code"
            except urllib.error.HTTPError as e:
                if e.code in (401, 404):
                    self.state = "Telegram didn't accept that bot token"
                    return
                self.state = "Telegram is busy, retrying"
                time.sleep(5)
            except Exception:       # never let one bad message or a dropped connection end the loop
                self.state = "Can't reach Telegram, retrying"
                time.sleep(5)

    def message(self, m):
        chat, text = m.get("chat", {}), str(m.get("text", "")).strip()
        if chat.get("type") != "private" or not text:
            return
        if not self.chat:
            if self.tries < 10 and secrets.compare_digest(text.encode(), (self.code or "").encode()):
                self.chat, self.code = chat["id"], None
                self.on_pair(self.chat)
                self.send("Hi, I'm Lumi. You're connected. Text me any job, or say help.")
            else:
                self.tries += 1
            return
        if chat.get("id") != self.chat:
            return
        # Old messages that piled up while the computer was off are not acted on.
        if time.time() - m.get("date", 0) > 600:
            self.send("My computer was off when you sent that. Send it again if you still want it.")
            return
        self.call("sendChatAction", chat_id=self.chat, action="typing")
        r = self.answer(text)
        self.tell(r)

    def tell(self, r):
        """Plain text, with what was actually done listed by the program, not by the AI."""
        done = "\n".join("✓ " + d if "failed" not in d else "✗ " + d for d in r.get("done", []))
        title = "" if r["title"] == "Lumi" else r["title"]
        self.send("\n\n".join(x for x in (title, r["body"], done, r.get("ask")) if x))
