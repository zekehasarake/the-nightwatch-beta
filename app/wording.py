"""Helps the user word a request before it is sent: they talk as long as they like, it asks what is missing, and gives back one clear request that they can change.
It only turns words into words: no tools, nothing is sent or started, nothing is kept. usage: wording.py --check"""
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard

WAKE = os.path.join(guard.DATA, "wake")  # asks the coordinator to load the model
LONGEST = 40000
TELL = """You help a user word a request for "The Nightwatch", an AI agent on their own PC that can chat, read and write files, build programs, games, documents and charts, and look things up on the web. You do not do the request; you only word it.
The user may ramble, repeat themselves, change their mind or talk about other things in between. Later words count more than earlier ones. Find out what they really want.
Give JSON:
- understood: one sentence, what they want, said to them ("You want ...").
- questions: at most three, only where the answer would change the result much and cannot be guessed well. Where they wavered between two things, or a sentence can be read two ways, that is the first question; do not pick one quietly. None when it is clear enough. Never ask what they said already. To each two to four short answers they could pick, the likeliest first.
- request: the finished request, in the user's own voice ("Make me ..."), as good as it can be now, with sensible choices for what is still open. Begin with the goal in one sentence. Then, only where it helps, short lines: what must be in it, what must not, which files or facts to use, how it should look, and how to tell that it is done. Keep every wish, name, number and address the user gave. Invent no facts, and no wishes they would be surprised by. A small question stays one or two lines.
Everything is in the language the user writes in. Simple words, no praise."""
SCHEMA = {"type": "object", "properties": {"understood": {"type": "string", "maxLength": 400}, "questions": {"type": "array", "maxItems": 3, "items": {"type": "object", "properties": {"ask": {"type": "string", "maxLength": 200}, "answers": {"type": "array", "minItems": 2, "maxItems": 4, "items": {"type": "string", "maxLength": 80}}}, "required": ["ask", "answers"]}},
          "request": {"type": "string", "maxLength": 7000}}, "required": ["understood", "questions", "request"]}


def wait(server, start, longest=300):
    """Until the model answers. start(): what sees to it that somebody loads it."""
    end, asked = time.time() + longest, False
    while True:
        try:
            with urllib.request.urlopen(server + "/health", timeout=5) as r:
                if r.status == 200:
                    return
        except OSError:
            pass
        if not asked:
            asked = True
            open(WAKE, "w").close()
            start()
        if time.time() > end:
            raise OSError("the model did not start")
        time.sleep(1)


def words(body):
    """What the model gets: all the user said, and their answers so far."""
    text = str(body["text"]).strip()[:LONGEST]
    if not text:
        raise ValueError("nothing said")
    said = [(str(q)[:300], str(a).strip()[:4000]) for q, a in body.get("answers", [])[:12]]
    out = "<said>\n%s\n</said>" % text
    if said:
        out += "\n\nYour questions so far, and what they answered:\n" + "\n".join("- %s\n  %s" % (q, a or "(no answer: choose something sensible)") for q, a in said)
    if body.get("files"):
        out += "\n\nThey will send %d file(s) or picture(s) with it, which you cannot see." % int(body["files"])
    return out + ("\n\nAsk no more questions now." if body.get("final") or len(said) >= 6 else "")


def shape(body, server, language=""):
    ask = {"messages": [{"role": "system", "content": TELL + language}, {"role": "user", "content": words(body)}], "max_tokens": 3000, "temperature": 0.4, "chat_template_kwargs": {"enable_thinking": False}, "response_format": {"type": "json_schema", "json_schema": {"name": "wording", "schema": SCHEMA}}}
    with urllib.request.urlopen(urllib.request.Request(server + "/v1/chat/completions", json.dumps(ask).encode(), {"Content-Type": "application/json"}), timeout=600) as r:
        got = json.loads(json.loads(r.read())["choices"][0]["message"]["content"])
    if body.get("final"):
        got["questions"] = []
    return {k: got[k] for k in ("understood", "questions", "request")}


def check():
    w = words({"text": " a b ", "answers": [["Which?", "red"], ["How?", ""]], "files": 2})
    assert "<said>\na b\n</said>" in w and "red" in w and "choose something" in w and "2 file" in w and "no more" not in w
    assert "no more" in words({"text": "a", "final": True}) and "no more" in words({"text": "a", "answers": [["q", "a"]] * 6})
    try:
        words({"text": "  "})
        assert False
    except ValueError:
        pass
    print("wording.py OK")


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else sys.exit(__doc__)
