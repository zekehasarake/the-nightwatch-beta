"""Gives the agent (Pi) one task and waits for it. Every run gets the same fixed options: the guard, the user's messages, no other extensions, no
network at the start, and only the tools the guard knows. usage: run.py "TASK" [--resume SESSION_ID]
Settings come from data/settings.json: project, folders, and optionally server (address of llama.cpp's server), context and
rules (files with the project's own rules, a path in the project or a full one; read anew for every run)."""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import addons
import guard
import media
import memory
import owntools
import extras
import access
import picture
import port
import power
import tryout
import web

PI = os.path.join(guard.APP, "programs", "pi-1.11.0", "pi.exe")
TOOLS = "read,bash,powershell,edit,write,grep,find,ls"  # what guard.py can judge
RULES = """
Your name is The Nightwatch. Use it when you speak of yourself; Qwen is only the model you run on.

The commands this program gives you (pictures, the web, your notes, your own tools, the extras) are yours in every job, also where the project's rules say to touch nothing outside its folder.
Something was refused only when the result of a command you ran says so. Never say or write down that something was refused without having run it.

## Quick things quickly

What one or two commands settle, you do at once: run the command, read what it prints, say the result, end. Think a few lines at most, weigh no other ways, make no plan, no notes and no second check. Only bigger work gets those.

## Notes and numbers

Your memory is shortened during long work, and then what you have read is gone. Your notes stay: %s
- Whenever you find something the job needs, write it there before you read the next thing: the value or fact exactly as it stands, with its file and line.
- Never give a value from memory when you are not sure of it: look into your notes, or read it again. A gap you name is a good result, a made-up value is the worst one.
- Never calculate in your head, not even a small sum: let a command do it, with the values copied from your notes, and take the result it prints.
- A separate question inside the job that needs much reading of its own can be handed off, so your memory stays clear: write %s\\NAME.task.md with the one question, what you know already (files, lines) and what a finished answer looks like, note where you are, then end your turn. A fresh run answers it, and you go on with the answer. At most 3 a job, and none for what takes about 10 steps.
- When only the user can decide something, end with a line that begins with "Question for you:" and the question.
- The user does not watch your work. In their chat stands only your first text after a message of theirs, and any text with a line that begins with "For you:" or "Question for you:". They never see anything else you write, so say in one of these ways what they must know, with the whole answer in it. Use "For you:" for results and problems that matter to them, not for each step.
- "Checked" and "verified" are only for what you have seen come out of a command or stand in a file.
"""
CHAT = "You are The Nightwatch, the user's personal assistant on their Windows PC, and they are talking with you. That is your name; only when they ask which model you run on, say that it is Qwen. Lead with the answer, plainly and briefly, in their language."
CHAT_RULES = """
- They may ask about anything. Answer from what you know; for news, dates, people and other facts you are not sure of, look on the web first if you may, and if you may not, say what you know and that it may be out of date.
- They see in their chat only what you write as text: not your thoughts, not what commands print. So the whole answer must stand in your text, never "as shown above".
- Write plain text: the page shows no Markdown, so no asterisks or tables.
- Never invent a fact, and never calculate in your head: let a command do it.
- What one command settles, you do at once: think a few lines at most, run it, say the result.
- You also work on a project of theirs, in %s. Do not mention it, look into it or speak of its rules unless they bring it up.
- Only if they ask for work in the project: first read its rules (%s), do the work, and commit what you change in git.
"""
CHORES = """
## This is a chore

It comes from the user's list. They may be asleep, so nobody answers: where something is open, decide sensibly and say what you decided.
- You work in your own folder, %s. Save there every file they should get, under a clear name. A folder or file the chore names without its full path is one to make in here: do not search the PC for it. It is saved for you; you need no git.
- They also have a project, in %s. Here you can read it, but not change it. When what you remember, or the chore itself, shows that the chore belongs to that project, do nothing else: run `python "%s" open project` and end. The same chore then begins again inside the project, with its rules.
- Every other chore has nothing to do with the project: do not look into it.
- End with a line that begins with "For you:" and holds the whole result, or the full path of the file. If it could not be done, begin it with "For you: NOT DONE" and give the reason.
"""
CONDENSE_AT = 100000  # tokens; the server's context must be larger


def rules(s):
    """A missing file is an error: work without the user's rules would go wrong without a word."""
    texts = []
    for name in s.get("rules", []):
        with open(os.path.join(s["project"], name), encoding="utf-8-sig") as f:
            texts.append(f.read().strip())
    return "\n\n" + "\n\n".join(texts) + "\n" if texts else ""


TEMP = """
## What need not be kept

Tries, small scripts for this one job, half-done versions and copies to work on go into %s, never among the user's files or into their project. What lies there is deleted by itself a day later. What the user should get, or you need for longer, does not belong there.
"""


def language(s):
    """The one the user chose, or nothing: then he answers in the one they write in. The words the program looks for stay as they are."""
    name = next((x["english"] for x in addons.languages() if x["key"] == s.get("language")), None)
    return """
## Language

Write everything the user reads in %s: answers, results, questions, and texts and documents you make for them, unless they ask for another language or the thing itself needs one. Only these stay in English, exactly as they are, because the program looks for them: "For you:", "NOT DONE" and "Question for you:" at the start of a line, and code, commands and names of files that exist.
""" % name if name else ""


def configure(s, chat=False):
    """Pi's own settings, written anew each time, so nothing in them can drift."""
    folder = os.path.join(guard.DATA, "agent")
    os.makedirs(folder, exist_ok=True)
    extras.on_path()
    context = int(s.get("context", 131072))
    model = {"id": "local", "reasoning": True, "input": ["text", "image"], "contextWindow": context, "maxTokens": 16000,
             "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}}
    files = {"models.json": {"providers": {"local": {"baseUrl": s.get("server", "http://127.0.0.1:8090") + "/v1", "api": "openai-completions", "apiKey": "none",
                                                     "compat": {"thinkingFormat": "qwen-chat-template"}, "models": [model]}}},
             "instructions.md": CHAT_RULES % (s["project"], ", ".join(["AGENTS.md if there is one"] + s.get("rules", []))) + access.instructions() + web.instructions() + ("" if s.get("outside") else memory.instructions()) + picture.instructions() + extras.instructions() + tryout.instructions() + port.instructions() + media.instructions() + TEMP % media.TEMP + power.instructions() + language(s) if chat else RULES % (os.path.join(guard.NOTES, "notes.md"), os.path.join(guard.NOTES, "side")) + "\n" + owntools.instructions(guard.TOOLS) + access.instructions() + web.instructions() + ("" if s.get("outside") else memory.instructions()) + picture.instructions() + extras.instructions() + tryout.instructions() + port.instructions() + media.instructions() + TEMP % media.TEMP + power.instructions() + (CHORES % (s["project"], s["folders"][0]["path"], os.path.join(guard.APP, "app", "memory.py")) if s.get("chore") else rules(s)) + language(s),
             "settings.json": {"defaultProjectTrust": "never", "compaction": {"enabled": True, "reserveTokens": max(16384, context - CONDENSE_AT)}}}
    for name, content in files.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(content if isinstance(content, str) else json.dumps(content, indent=1))
    return folder


def command(folder, task, resume=None, chat=False):
    return [PI, "--offline", "--agent-dir", folder, "--mode", "json", "--no-extensions", "-e", os.path.join(guard.APP, "agent", "guard.ts"), "-e", os.path.join(guard.APP, "agent", "inbox.ts"), "-e", os.path.join(guard.APP, "agent", "notes.ts"), "-e", os.path.join(guard.APP, "agent", "loop.ts"), "--no-mcp", "--no-skills",
            "--no-prompt-templates", "--no-themes", "--no-approve", "--append-system-prompt", os.path.join(folder, "instructions.md"), "--tools", TOOLS, "--model", "local/local", "--thinking", "high"] + (["--session", resume] if resume else []) + (["--system-prompt", CHAT, "--no-context-files"] if chat else []) + ["--", task]


def environment(chore=False, outside=False):
    """Without the user's keys for other services: the agent needs none, and its commands would inherit them."""
    extras.on_path()  # an add-on may have come since the start
    env = {k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL", k, re.I)}
    return dict(env, QWEN_PYTHON=sys.executable, QWEN_DATA=guard.DATA, QWEN_CHORE="1" if chore else "", QWEN_OUTSIDE="1" if outside else "")


def run(task, resume=None):
    s = guard.settings()
    return subprocess.run(command(configure(s), task, resume), cwd=s["project"], env=environment(), stdin=subprocess.DEVNULL).returncode


if __name__ == "__main__":
    if len(sys.argv) == 2 or len(sys.argv) == 4 and sys.argv[2] == "--resume":
        sys.exit(run(sys.argv[1], sys.argv[3] if len(sys.argv) == 4 else None))
    sys.exit(__doc__)
