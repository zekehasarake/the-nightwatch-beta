r"""Lets another AI agent on this PC ask The Nightwatch something. Off until the user switches it on at the PC (page: "Other agents").
It only leaves a note in data\outside and reads the answer there: no network, no keys. What such a request may do is fenced in guard.py.
usage: connect.py --mcp                 an MCP server over stdio, for agents that speak MCP
       connect.py ask TEXT              send and wait for the answer
       connect.py send TEXT | answer ID | status
       connect.py --check"""
import json
import msvcrt
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard

BOX = os.path.join(guard.DATA, "outside")
LONG, WAITING, KEPT = 8000, 5, 50
OFF = "The connector is off. The user switches it on at the PC, on The Nightwatch's page under \"Other agents\"."


def on():
    try:
        with open(os.path.join(guard.DATA, "settings.json"), encoding="utf-8-sig") as f:
            return json.load(f).get("connector") is True
    except (OSError, ValueError):
        return False


def running():
    """The coordinator holds a lock on its file while it runs."""
    try:
        with open(os.path.join(guard.DATA, "coordinator.lock"), "r+") as f:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


def files(ending):
    try:
        return sorted(x for x in os.listdir(BOX) if x.endswith(ending))
    except OSError:
        return []


def put(name, text):
    os.makedirs(BOX, exist_ok=True)
    path = os.path.join(BOX, name)
    with open(path + ".new", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".new", path)


def send(text):
    text = str(text).strip()
    if not on():
        raise ValueError(OFF)
    if not running():
        raise ValueError("The Nightwatch is not running. The user has to open it.")
    if not text or len(text) > LONG:
        raise ValueError("Give 1 to %d characters." % LONG)
    if len(files(".ask")) >= WAITING:
        raise ValueError("%d requests are waiting already. Read their answers first." % WAITING)
    ident = str(time.time_ns())
    put(ident + ".ask", text)
    return ident


def answer(ident, wait=0):
    ident = str(ident)
    if not on():
        raise ValueError(OFF)
    if not re.fullmatch(r"\d{10,22}", ident):
        raise ValueError("That is no request number.")
    end = time.time() + wait
    while True:
        try:
            with open(os.path.join(BOX, ident + ".answer"), encoding="utf-8") as f:
                return f.read()
        except OSError:
            pass
        here = [x for x in ("ask", "now") if os.path.exists(os.path.join(BOX, ident + "." + x))]
        if not here:
            raise ValueError("There is no request with that number.")
        if time.time() >= end:
            return "Not answered yet: it is %s. Ask again with number %s." % ("being worked on" if "now" in here else "waiting its turn", ident)
        time.sleep(1)


def status():
    if not on():
        return OFF
    if not running():
        return "The Nightwatch is not running."
    return "Running, %s. Requests from agents waiting: %d." % ("paused" if os.path.exists(os.path.join(guard.DATA, "paused")) else "working on one now" if files(".now") else "ready", len(files(".ask")))


def take():
    """For the coordinator: the oldest request, once. (number, text) or None."""
    for name in files(".ask"):
        ident = name[:-4]
        os.replace(os.path.join(BOX, name), os.path.join(BOX, ident + ".now"))
        with open(os.path.join(BOX, ident + ".now"), encoding="utf-8") as f:
            return ident, f.read()[:LONG]


def done(ident, text):
    put(ident + ".answer", text)
    os.remove(os.path.join(BOX, ident + ".now"))
    for name in files(".answer")[:-KEPT]:
        os.remove(os.path.join(BOX, name))


def abandoned():
    """At the coordinator's start: what a quit cut off gets an answer, so nobody waits for ever."""
    for name in files(".now"):
        done(name[:-4], "Cut off: The Nightwatch was closed while working on it. Send it again.")


TEXT, NUMBER = {"type": "string"}, {"type": "string", "description": "the number that send gave back"}
TOOLS = [
    {"name": "send", "description": "Give The Nightwatch, the user's local assistant on this PC, a question or a task. It reads, writes text files in its own folder, and can look things up; it runs no code for you. It only reads the user's project. Returns a number; get the answer with read.",
     "inputSchema": {"type": "object", "properties": {"text": TEXT}, "required": ["text"]}},
    {"name": "read", "description": "The answer to a request. Waits up to 50 seconds; call again while it is not answered. A local model can take minutes.",
     "inputSchema": {"type": "object", "properties": {"number": NUMBER}, "required": ["number"]}},
    {"name": "status", "description": "Whether The Nightwatch is running and free.", "inputSchema": {"type": "object", "properties": {}}},
]


def reply(request):
    """The JSON-RPC answer to one MCP message, or None where none is due."""
    ident, method, p = request.get("id"), request.get("method"), request.get("params") or {}
    if ident is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": p.get("protocolVersion") or "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "nightwatch", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "ping":
        result = {}
    elif method == "tools/call":
        a, bad = p.get("arguments") or {}, False
        try:
            name = p.get("name")
            if name == "send":
                said = "Sent as number %s." % send(a["text"])
            elif name == "read":
                said = answer(a["number"], 50)
            elif name == "status":
                said = status()
            else:
                raise ValueError("There is no such tool.")
        except (ValueError, KeyError, OSError) as e:
            said, bad = str(e), True
        result = {"content": [{"type": "text", "text": said}], "isError": bad}
    else:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": "unknown method"}}
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def serve():
    for line in sys.stdin:
        try:
            out = reply(json.loads(line))
        except (ValueError, AttributeError):
            out = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not a JSON-RPC message"}}
        if out:
            print(json.dumps(out), flush=True)


def check():
    import tempfile
    global BOX
    with tempfile.TemporaryDirectory() as d:
        guard.DATA, BOX = d, os.path.join(d, "outside")
        call = lambda name, **a: reply({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": a}})["result"]
        assert call("send", text="x")["isError"] and call("status")["content"][0]["text"] == OFF  # off by itself
        with open(os.path.join(d, "settings.json"), "w") as f:
            json.dump({"connector": True}, f)
        assert call("send", text="x")["isError"] and "not running" in status()
        with open(os.path.join(d, "coordinator.lock"), "w") as lock:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            assert running() and "ready" in status() and call("send", text=" ")["isError"] and call("send", text="x" * (LONG + 1))["isError"]
            n = send("how late is it?")
            assert "waiting its turn" in answer(n) and take() == (n, "how late is it?") and take() is None and "being worked on" in answer(n)
            done(n, "late")
            assert answer(n) == "late" and call("read", number=n)["content"][0]["text"] == "late" and call("read", number="..\\x")["isError"] and call("read", number="1" * 19)["isError"]
            for i in range(WAITING):
                send(str(i))
            assert call("send", text="one more")["isError"]
            take()
            abandoned()
            assert not files(".now") and len(files(".answer")) == 2
        assert reply({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None and [t["name"] for t in reply({"id": 2, "method": "tools/list"})["result"]["tools"]] == ["send", "read", "status"]
        assert reply({"id": 3, "method": "nothing"})["error"]["code"] == -32601
    print("connect.py OK")


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    try:
        if args == ["--mcp"]:
            serve()
        elif args == ["--check"]:
            check()
        elif args == ["status"]:
            print(status())
        elif len(args) == 2 and args[0] == "send":
            print(send(args[1]))
        elif len(args) == 2 and args[0] == "answer":
            print(answer(args[1]))
        elif len(args) == 2 and args[0] == "ask":
            print(answer(send(args[1]), 600))
        else:
            sys.exit(__doc__)
    except ValueError as e:
        sys.exit(str(e))
