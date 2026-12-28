"""A small team of AI agents: one plans, up to five work at the same time, one checks and
combines. They write and think; they have no web access, no accounts and no way to send,
post, pay or click. Everything they make is saved as a draft for you to read first."""
import json, os, re, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

import builtin

URL = os.environ.get("LUMI_AI_URL", "https://openrouter.ai/api/v1/chat/completions")
MODEL = os.environ.get("LUMI_AI_MODEL", "anthropic/claude-haiku-5.5")
MAX_AGENTS = 5
KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
RULES = ("You are part of a small business team. You have no web access and cannot take actions outside this "
         "conversation. Never claim to have looked something up, contacted anyone, sent, posted or bought anything. "
         "Mark anything the owner must verify with [CHECK]. Never invent customers, reviews, results, licenses or "
         "statistics. Plain English.")


class TeamError(Exception):
    pass


def cloud():
    return bool(KEY)


def ask(system, user, max_tokens=1200, schema=None):
    """Uses the cloud AI when the owner has added a key, otherwise the free built-in one."""
    data = {"model": MODEL, "max_tokens": max_tokens, "messages": [
        {"role": "system", "content": RULES + "\n\n" + system}, {"role": "user", "content": user}]}
    if cloud():
        url, key, wait = URL, KEY, 120
    elif builtin.available():
        try:
            url, key = builtin.start()
        except (RuntimeError, OSError) as e:
            raise TeamError(str(e))
        wait = 900      # it runs on this computer's own processor, so it can be slow
        data.update(max_tokens=min(max_tokens, 500), chat_template_kwargs={"enable_thinking": False})
        if schema:
            data["response_format"] = {"type": "json_schema", "json_schema": {"name": "plan", "schema": schema}}
    else:
        raise TeamError("This copy has no AI in it. Add an AI key under Connect.")
    body = json.dumps(data).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=wait) as r:
            text = json.load(r)["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        raise TeamError({401: "The AI key was rejected.", 402: "The AI account is out of credit.",
                         429: "The AI service is busy. Try again in a minute."}.get(e.code, f"The AI service returned error {e.code}."))
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, TypeError, ValueError):
        raise TeamError("I couldn't get an answer from the AI service.")
    if not text or not text.strip():
        raise TeamError("The AI service sent back an empty answer.")
    return text.strip()


def plan(goal):
    most = MAX_AGENTS if cloud() else 3
    schema = {"type": "array", "minItems": 2, "maxItems": most, "items": {"type": "object", "required": ["agent", "job"],
              "properties": {"agent": {"type": "string"}, "job": {"type": "string"}}}}
    reply = ask(f"Split the goal into 2 to {most} separate jobs that can be done at the same time. Reply with only "
                'JSON: [{"agent": "short role name", "job": "one clear deliverable"}]', goal, 700, schema)
    m = re.search(r"\[.*\]", reply, re.S)
    try:
        jobs = [{"agent": str(j["agent"])[:40], "job": str(j["job"])[:500]} for j in json.loads(m[0])][:most]
    except (TypeError, KeyError, ValueError):
        raise TeamError("I couldn't turn that into a plan. Try saying the goal a different way.")
    if not jobs:
        raise TeamError("I couldn't turn that into a plan. Try saying the goal a different way.")
    return jobs


def run(goal, folder):
    jobs = plan(goal)

    def work(j):
        try:
            return ask(f"Your role: {j['agent']}. Do only your own job and give the finished work.",
                       f"Business goal: {goal}\n\nYour job: {j['job']}"), True
        except TeamError as e:
            return str(e), False

    with ThreadPoolExecutor(MAX_AGENTS) as pool:
        results = list(pool.map(work, jobs))
    if not any(ok for _, ok in results):
        raise TeamError(results[0][0])
    done = "\n\n".join(f"## {j['agent']}\nJob: {j['job']}\n\n{text if ok else 'NOT DONE: ' + text}"
                       for j, (text, ok) in zip(jobs, results))
    try:
        summary = ask("You are the manager. In under 200 words: what is ready, what conflicts or is missing, and the "
                      "owner's next three steps. Mention any job marked NOT DONE.", f"Goal: {goal}\n\n{done}", 500)
    except TeamError as e:
        summary = f"The work is below, but the manager's summary failed: {e}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{time.strftime('%Y-%m-%d-%H%M%S')}-{re.sub(r'[^a-z0-9]+', '-', goal.lower())[:40].strip('-') or 'team'}.md"
    path.write_text(f"# {goal}\n\n## Manager\n{summary}\n\n{done}\n", encoding="utf-8")
    failed = sum(not ok for _, ok in results)
    title = f"Your team finished {len(jobs) - failed} of {len(jobs)} jobs"
    return title, f"{summary}\n\n{done}\n\nSaved as a draft: {path}\nNothing was sent or posted."
