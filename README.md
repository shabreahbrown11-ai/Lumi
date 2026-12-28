# Lumi

Your own AI agent. Text it a job on Telegram, or type it in the window, and it does the work.

Early version. It works, but try it yourself before giving it to customers.

## What it does

| Say | What happens |
| --- | --- |
| "Write a welcome email for new clients and save it" | Writes it and saves the file |
| "Read this page and give me the main points" + a link | Opens the page and sums it up |
| "Every day at 8:00, give me three post ideas" | Does it daily and texts you |
| "Remind me to call the bank on 2026-12-30 at 3pm" | Texts you then |
| "Have the team plan a launch for my ebook" | Several agents work at once, one checks the result |
| "Remember that my program costs $800" | Keeps it for every later chat |

Also: `help`, `my jobs`, `cancel job 1`, `my memory`, `forget 1`, `new chat`.

**Skills:** put a text file such as `invoice.md` with your own instructions in the `skills` folder, then say "use my invoice skill."

Everything is kept in the `.lumi` folder in your home folder.

## Start it

From source, with Python 3.11 or later: `python3 lumi.py`. The downloads built by GitHub have Python and the free AI inside.

1. Click **Connect**.
2. **Telegram:** message @BotFather, send `/newbot`, paste the token, then send your bot the code shown.
3. **AI:** the built-in one is free but basic, and can't search the web. For real work, paste an OpenRouter key. It's pay per use, so set a spending limit there.

Lumi answers and runs scheduled jobs only while the computer it's on is awake. To keep it on all day, run it on a small Linux server:

    export LUMI_TELEGRAM="your bot token"
    export OPENROUTER_API_KEY="your key"
    python3 lumi.py --no-window

## What it won't do

These limits are in the code, not just in its instructions:

- It can't send, post, pay, sign in, delete your files or run programs.
- It opens only links you gave it, or that a search or open page showed. Never anything on your own network.
- Once a chat has web text in it, saving, remembering and scheduling need your yes. This stops a bad web page from giving it orders.
- It remembers something only when you ask it to.
- Only your own Telegram chat gets an answer.

It can still be wrong. Check anything before you send it to a client. Telegram bot messages aren't end-to-end encrypted, so don't text it passwords or client health details.

## Credits

Free AI: Qwen3.5 2B (Apache 2.0), run by llama.cpp (MIT).
