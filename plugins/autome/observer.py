"""One-turn, opt-in event observer for the Windows Codex desktop app."""
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid


def ident(value):
    return str(uuid.UUID(str(value)))


def log_files(local, limit=20):
    paths = local.glob("Packages/OpenAI.Codex_*/LocalCache/Local/Codex/Logs/*/*/*/codex-desktop-*.log")
    return sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True)[:limit]


def events(paths, thread=None, turn=None):
    marker = b"[cumberbatch] cumberbatch_safety_decision "
    fields = re.compile(rb"sourceThreadId=([0-9a-f-]{36}) sourceTurnId=([0-9a-f-]{36}) suppressed=(true|false)(?:\s|$)")
    for path in paths:
        with path.open("rb") as stream:
            for line in stream:
                if marker not in line:
                    continue
                m = fields.match(line.partition(marker)[2])
                if not m:
                    continue
                a, b, flag = (x.decode('ascii') for x in m.groups())
                if thread and thread != a or turn and turn != b:
                    continue
                try:
                    stamp = dt.datetime.fromisoformat(line.split(b' ', 1)[0].decode('ascii').replace('Z', '+00:00'))
                    yield ident(a), ident(b), stamp.timestamp(), flag == 'true'
                except ValueError:
                    continue


def check(paths, target):
    if not paths:
        return "desktop-logs-unavailable"
    flags = [blocked for _, _, stamp, blocked in events(paths, target["thread"], target["turn"])
             if target["since"] <= stamp <= target["since"] + 600]
    if not flags:
        return "no-matching-event"
    return "suppressed" if any(flags) else "native-candidate"


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix("." + uuid.uuid4().hex)
    try:
        temp.write_text(json.dumps(data), encoding="utf8")
        retry_sharing(lambda: temp.replace(path))
    finally:
        temp.unlink(missing_ok=True)


def retry_sharing(operation):
    for attempt in range(5):
        try:
            return operation()
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(.025)


def run(action, local, thread, event=None):
    thread = ident(thread)
    folder = local / "AutoMe" / "v1"
    armed = folder / (thread + ".armed")
    target = folder / (thread + ".json")
    preview = folder / (thread + ".preview")
    if action in ("cancel", "arm", "watch"):
        armed.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
        preview.unlink(missing_ok=True)
        if action != "cancel":
            key = str(uuid.uuid4())
            save(armed, {"since": time.time(), "key": key})
            if action == "watch":
                subprocess.Popen([sys.executable,"-I","-B",str(Path(__file__).with_name("companion.py")),
                                  "--wait",thread,key],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
                return "watching-one-turn"
            return "armed-for-one-stop"
        return "cleared"
    if action == "stop":
        if not armed.exists() or event.get("hook_event_name") != "Stop" or event.get("agent_id"):
            return
        turn = ident(event["turn_id"])
        try:
            config = json.loads(armed.read_text())
            since = float(config["since"])
        except (KeyError, ValueError, TypeError):
            retry_sharing(lambda: armed.unlink(missing_ok=True))
            return
        if 0 <= time.time() - since <= 600:
            save(target, {"thread": thread, "turn": turn, "since": time.time() - 6, "key": config.get("key")})
            retry_sharing(lambda: armed.unlink(missing_ok=True))
        return
    try:
        if armed.exists():
            elapsed = time.time() - float(json.loads(armed.read_text())["since"])
            return "waiting-for-stop" if 0 <= elapsed <= 600 else "arm-expired"
        if not target.exists():
            return "not-armed"
        data = json.loads(target.read_text())
        if data["thread"] != thread or data["turn"] != ident(data["turn"]) or not math.isfinite(data["since"]):
            return "invalid-target"
    except (ValueError, TypeError, KeyError, OverflowError):
        return "invalid-target"
    state = check(log_files(local), data)
    if preview.exists() and data.get("key") and state != "suppressed":
        result = json.loads(preview.read_text())
        if result["key"] == data["key"] and result["turn"] == data["turn"]:
            if "error" in result:
                return "capture-timeout"
            if state == "native-candidate":
                return json.dumps({"source":"desktop OCR preview", "text":result["text"]})
    return state


if __name__ == "__main__":
    hook = len(sys.argv) == 1
    try:
        root = Path(os.environ["LOCALAPPDATA"])
        if hook:
            payload = json.load(sys.stdin.buffer)
            run("stop", root, payload["session_id"], payload)
        elif sys.argv[1:] in (["arm"], ["watch"], ["status"], ["cancel"]):
            print(run(sys.argv[1], root, os.environ["CODEX_THREAD_ID"]))
        else:
            raise SystemExit("Expected arm, watch, status or cancel")
    except (KeyError, ValueError, OSError, TypeError, AttributeError) as error:
        if not hook:
            raise SystemExit("AutoMe unavailable. Check the thread ID, state and log access. " + type(error).__name__)
    if hook:
        print("{}")
