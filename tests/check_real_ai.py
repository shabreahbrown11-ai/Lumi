"""Uses the real built-in AI, with no key, for one saved file and one scheduled job."""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8")
import team
from agent import Agent
team.KEY = ""
a = Agent(Path(tempfile.mkdtemp()))
for text in ("Write a two-line thank you note for new clients and save it as thanks.md", "Every day at 8:00, give me three post ideas for my cookbook"):
    print("---", text, "\n", a.ask(text), flush=True)
assert list(a.files.iterdir()) and a.load("jobs"), "the AI did not finish the jobs"
