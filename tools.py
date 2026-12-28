"""What Lumi can do. Each tool is small, and the limits are enforced here in code, not by
asking the AI nicely:
  * files live only in Lumi's own folder
  * pages are opened only if the address came from you, a search result, or a page already open
  * nothing on this computer or your home network can be opened as a page
  * after Lumi reads anything from the web, saving, remembering and scheduling need your yes
  * there is no tool that sends, posts, pays, deletes your files, or runs programs"""
import datetime as dt, html, http.client, ipaddress, json, re, socket, ssl
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

NEEDS_YES_AFTER_WEB = {"remember", "save_file", "schedule"}


def spec(name, about, /, **props):
    need = [k for k, v in props.items() if not v.endswith("?")]
    return {"type": "function", "function": {"name": name, "description": about, "parameters": {
        "type": "object", "required": need, "properties": {k: {"type": "string", "description": v.rstrip("?")} for k, v in props.items()}}}}


SPECS = [
    spec("read_page", "Open a public web page and return its text.", url="full https address"),
    spec("remember", "Save a lasting fact about the owner or their business.", fact="one short sentence"),
    spec("save_file", "Save a document in Lumi's folder.", name="file name like plan.md", text="the whole document"),
    spec("read_file", "Read a document from Lumi's folder.", name="file name"),
    spec("list_files", "List the documents in Lumi's folder."),
    spec("schedule", "Do a job later. Use for reminders and daily jobs.", job="what to do, in full", time="24-hour time HH:MM",
         date="YYYY-MM-DD for one time only, or the word daily"),
    spec("team", "Give a big writing or planning goal to several agents at once.", goal="the goal with every detail they need"),
    spec("use_skill", "Load the instructions for one of the owner's skills.", name="skill name"),
]
SEARCH = spec("web_search", "Search the web for current information.", query="search words")


class ToolError(Exception):
    pass


# --- files -----------------------------------------------------------------------------
def inside(folder, name):
    name = str(name).strip()
    if not re.fullmatch(r"[\w][\w .()-]{0,80}", name) or ".." in name:
        raise ToolError("Use a simple file name such as plan.md.")
    p = folder / (name if "." in name else name + ".md")
    if p.is_symlink():
        raise ToolError("That file can't be opened.")
    return p


def save_file(folder, name, text):
    p = inside(folder, name)
    if len(text) > 200_000:
        raise ToolError("That document is too long.")
    n, first = 2, p
    while p.exists():                        # never overwrite what the owner already has
        p = first.with_name(f"{first.stem}-{n}{first.suffix}")
        n += 1
    p.write_text(text, encoding="utf-8")
    return f"Saved as {p.name}"


# --- web -------------------------------------------------------------------------------
class Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "head"}

    def __init__(self, base):
        super().__init__()
        self.base, self.out, self.links, self.skip = base, [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in {"p", "br", "li", "h1", "h2", "h3", "tr", "div"}:
            self.out.append("\n")
        if tag == "a" and not self.skip:
            link = urljoin(self.base, dict(attrs).get("href") or "")
            if link.startswith(("http://", "https://")):
                self.links.append(link)

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.out.append(data.strip() + " ")


def public_address(host, port):
    """Looks the site up once and returns an address to connect to, so it can't change to a
    private one between the check and the visit."""
    try:
        found = {i[4][0] for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except OSError:
        raise ToolError("I couldn't find that site.")
    if not found or any(not ipaddress.ip_address(a.split("%")[0]).is_global for a in found):
        raise ToolError("That address is private, so I won't open it.")
    return sorted(found, key=lambda a: ":" in a)[0]


def fetch(url, hops=4):
    for _ in range(hops):
        u = urlsplit(url)
        if u.scheme not in {"http", "https"} or not u.hostname or u.username or u.port not in {None, 80, 443}:
            raise ToolError("I can only open ordinary web addresses.")
        port = 443 if u.scheme == "https" else 80
        address = public_address(u.hostname, port)
        c = http.client.HTTPConnection(u.hostname, port, timeout=20)
        try:
            c.sock = socket.create_connection((address, port), timeout=20)
            if port == 443:
                c.sock = ssl.create_default_context().wrap_socket(c.sock, server_hostname=u.hostname)
            c.request("GET", (u.path or "/") + (f"?{u.query}" if u.query else ""), headers={"User-Agent": "Lumi/0.1", "Accept": "text/html,text/plain"})
            r = c.getresponse()
            if r.status in {301, 302, 303, 307, 308} and r.getheader("Location"):
                url = urljoin(url, r.getheader("Location"))
                continue
            if r.status != 200:
                raise ToolError(f"The site answered with error {r.status}.")
            kind = r.getheader("Content-Type", "")
            if not kind.startswith(("text/", "application/json", "application/xhtml")):
                raise ToolError("That isn't a page I can read.")
            raw = r.read(2_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
            return url, kind, raw
        except (OSError, http.client.HTTPException, LookupError):
            raise ToolError("I couldn't open that page.")
        finally:
            c.close()
    raise ToolError("That page kept redirecting.")


def read_page(url):
    final, kind, raw = fetch(url)
    if "html" not in kind:
        return raw[:12000], []
    t = Text(final)
    t.feed(raw)
    text = re.sub(r"\n\s*\n+", "\n", html.unescape("".join(t.out))).strip()
    links = list(dict.fromkeys(t.links))[:40]
    return text[:12000] + "\n\nLinks:\n" + "\n".join(links), links


# --- schedule --------------------------------------------------------------------------
def make_job(job, time, date, now):
    try:
        t = dt.datetime.strptime(time.strip(), "%H:%M").time()
        day = None if date.strip().lower() == "daily" else dt.date.fromisoformat(date.strip())
    except ValueError:
        raise ToolError("Give the time as HH:MM, and the date as YYYY-MM-DD or daily.")
    if not job.strip():
        raise ToolError("Say what the job is.")
    if day and dt.datetime.combine(day, t) <= now:
        raise ToolError(f"That time has passed. It is now {now:%Y-%m-%d %H:%M}.")
    # A daily job whose time already went by today starts tomorrow.
    last = now.date().isoformat() if not day and t <= now.time() else ""
    return {"job": job.strip()[:1000], "time": f"{t:%H:%M}", "date": day.isoformat() if day else "daily", "last": last}


def due(job, now):
    if job["date"] == "daily":
        return job["last"] != now.date().isoformat() and f"{now:%H:%M}" >= job["time"]
    return f"{now:%Y-%m-%d %H:%M}" >= f"{job['date']} {job['time']}"
