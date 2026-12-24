"""One-shot Windows composer reader. No key presses, network, or model requests."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import observer


class Unavailable(Exception):
    pass


def visible_owner():
    # Match the Store desktop app, not an unrelated executable called ChatGPT.
    import ctypes as c
    from ctypes import wintypes as w
    user = c.WinDLL("user32")
    kernel = c.WinDLL("kernel32")
    kernel.OpenProcess.restype = w.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    user.IsWindowVisible.argtypes = user.IsIconic.argtypes = [w.HWND]
    user.GetWindowThreadProcessId.argtypes = [w.HWND,c.POINTER(w.DWORD)]
    user.GetClassNameW.argtypes = [w.HWND,w.LPWSTR,c.c_int]
    owners = []
    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(hwnd, unused):
        name = c.create_unicode_buffer(128)
        user.GetClassNameW(hwnd,name,128)
        if name.value != "Chrome_WidgetWin_1" or not user.IsWindowVisible(hwnd) or user.IsIconic(hwnd):
            return True
        pid = w.DWORD()
        user.GetWindowThreadProcessId(hwnd,c.byref(pid))
        handle = kernel.OpenProcess(0x1000,False,pid)
        if handle:
            try:
                path = c.create_unicode_buffer(32768)
                size = w.DWORD(len(path))
                if kernel.QueryFullProcessImageNameW(handle,0,path,c.byref(size)) and re.search(
                        r"\\WindowsApps\\OpenAI\.Codex_[^\\]+\\app\\ChatGPT\.exe$",path.value,re.I):
                    owners.append((pid.value,hwnd))
            finally:
                kernel.CloseHandle(handle)
        return True
    user.EnumWindows(visit,0)
    if len(owners) != 1:
        raise Unavailable("Open one visible Codex desktop window with the suggestion showing.")
    return owners[0]


def eligible(paths, now, target=None):
    # Route and prediction records must come from the same desktop session.
    route = None
    for path in paths:
        with path.open("rb") as stream:
            for line in stream:
                if b"[electron-message-handler] IAB_LIFECYCLE received browser sidebar owner sync " not in line:
                    continue
                stamp = dt.datetime.fromisoformat(line.split(b' ',1)[0].decode().replace('Z','+00:00')).timestamp()
                match = re.search(rb" ownerRoutePath=/local/([0-9a-f-]{36})(?:\s|$)",line)
                if route is None or route[0] <= stamp:
                    route = (stamp, observer.ident(match[1].decode()) if match else None)
    if not route or not route[1]:
        raise Unavailable("No local chat route confirmed. Reopen the chat.")
    if target and route[1] != target["thread"]:
        raise Unavailable("The desktop chat does not match the armed thread.")
    history = list(observer.events(paths))
    recent = [e for e in history if e[2] >= route[0] and 0 <= now-e[2] <= 600]
    if not recent:
        raise Unavailable("No recent native prediction for the open chat.")
    thread,turn,stamp,_ = max(recent,key=lambda row:row[2])
    if thread != route[1] or target and (turn != target["turn"] or stamp < target["since"]):
        raise Unavailable("Prediction belongs to a different turn.")
    if any(row[3] for row in history if row[:2] == (thread,turn)):
        raise Unavailable("Prediction suppressed.")
    return thread,turn,stamp,route[0]


def context(local, target):
    pid, hwnd = visible_owner()
    paths = [p for p in observer.log_files(local) if f"-{pid}-t0-" in p.name]
    if not paths:
        raise Unavailable("No desktop log for this window.")
    prefix = paths[0].name.split(f"-{pid}-t0-")[0]
    paths = [p for p in paths if p.name.startswith(prefix + "-")]
    return pid,hwnd,eligible(paths,time.time(),target)


def read_field(pid, hwnd):
    shell = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    args = [str(shell),"-NoProfile","-NonInteractive","-File",str(BASE/"capture.ps1"),
            "-Owner",str(pid),"-Window",str(hwnd)]
    proc = subprocess.run(args, capture_output=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.returncode:
        raise Unavailable("No readable empty composer. Check the draft, window and Windows OCR.")
    result = json.loads(proc.stdout.decode("utf-8-sig"))
    first = result["first"]
    if not isinstance(first,str) or not first.strip() or first != result["second"] or first.lower().strip(' .…') in (
            "work with codex","ask anything","ask a follow-up","ask for follow-up changes","message codex"):
        raise Unavailable("The two OCR passes could not confirm the suggestion.")
    return first


def preview(local, target=None):
    before = context(local,target)
    text = read_field(*before[:2])
    if context(local,target) != before:
        raise Unavailable("Chat or suggestion changed during capture.")
    return text


def wait_once(local, thread, key):
    folder = local/"AutoMe"/"v1"
    armed, target = folder/(thread+".armed"), folder/(thread+".json")
    result = folder/(thread+".preview")
    end = time.monotonic()+600
    while armed.exists() and time.monotonic()<end:
        try:
            if json.loads(armed.read_text()).get("key") != key:
                return
        except FileNotFoundError:
            break
        time.sleep(.4)
    # The Stop command replaces the armed marker with a target before returning.
    if not target.exists():
        return
    data = json.loads(target.read_text())
    if data.get("key") != key or data.get("thread") != thread:
        return
    end = time.monotonic()+75
    while time.monotonic()<end:
        try:
            if not target.exists() or json.loads(target.read_text()) != data:
                return
            value = preview(local,data)
        except (Unavailable,OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired):
            time.sleep(1.5)
            continue
        if target.exists() and json.loads(target.read_text()) == data:
            observer.save(result,{"key":key,"turn":data["turn"],"text":value})
            if not target.exists() or json.loads(target.read_text()) != data:
                if result.exists() and json.loads(result.read_text()).get("key")==key:
                    result.unlink(missing_ok=True)
        return
    if target.exists() and json.loads(target.read_text()) == data:
        observer.save(result,{"key":key,"turn":data["turn"],"error":"capture-timeout"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wait",nargs=2,metavar=("THREAD","KEY"))
    args = parser.parse_args()
    local = Path(os.environ["LOCALAPPDATA"])
    try:
        if args.wait:
            wait_once(local,*map(observer.ident,args.wait))
        else:
            print(preview(local))
    except Unavailable as exc:
        raise SystemExit(str(exc))
    except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired):
        raise SystemExit("Could not verify the desktop preview. No message was sent.")
