#!/usr/bin/env python3
"""Explicit, per-enrollment Codex Desktop wake relay for the CAR plugin."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import subprocess
import time
import uuid

NOTICE = "CAR: mail is waiting for this session."
SESSION = re.compile(r"codex-session-[0-9a-f]{12}")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def identity(path):
    info = path.lstat()
    require(path.is_file() and not path.is_symlink() and info.st_uid == os.getuid(),
            "Expected an owned regular file")
    return info.st_dev, info.st_ino


def rollout(home, thread):
    require(str(uuid.UUID(thread)) == thread, "Missing canonical CODEX_THREAD_ID")
    paths = list((home / "sessions").glob(f"*/*/*/rollout-*-{thread}.jsonl"))
    require(len(paths) == 1, "Expected exactly one saved Desktop thread")
    path = paths[0]
    require(path.resolve().is_relative_to(home.resolve()), "Rollout outside Codex home")
    identity(path)
    with path.open("rb") as stream:
        first = json.loads(stream.readline())
    meta = first["payload"]
    require(first["type"] == "session_meta" and meta["id"] == thread
            and meta.get("originator") == "Codex Desktop", "Wrong Desktop thread")
    return path


class Turns:
    """Follow only the opted-in rollout. Unknown or cancelled turns stay closed."""

    def __init__(self, path):
        self.path = path
        self.file_id = identity(path)
        self.offset = 0
        self.turn = None
        self.idle = False
        self.status_calls = set()
        self.sessions = set()
        self.queued = False
        self.cancelled = False

    def update(self):
        require(identity(self.path) == self.file_id and self.path.stat().st_size >= self.offset,
                "Rollout replaced or truncated")
        with self.path.open("rb") as stream:
            stream.seek(self.offset)
            while True:
                line = stream.readline()
                if not line:
                    return self.idle and not self.queued
                if not line.endswith(b"\n"):
                    return False
                self.offset = stream.tell()
                row = json.loads(line)
                data = row.get("payload", {})
                if not isinstance(data, dict):
                    continue
                if row.get("type") == "event_msg":
                    if data.get("type") == "task_started":
                        self.turn = data["turn_id"]
                        self.cancelled = False
                        self.idle = self.queued = False
                        self.status_calls.clear()
                        self.sessions.clear()
                    elif data.get("type") in ("task_complete", "turn_aborted"):
                        self.cancelled = data["type"] == "turn_aborted"
                        self.idle = bool(self.turn and self.turn == data.get("turn_id")
                                         and data["type"] == "task_complete")
                elif row.get("type") == "response_item":
                    self.observe_status(data)

    def observe_status(self, data):
        # Require a matching tool exchange, never a mention in a chat message.
        call = data.get("call_id")
        if data.get("type") == "custom_tool_call" and call:
            if "collaboration_status" in data.get("input", ""):
                self.status_calls.add(call)
        if data.get("type") != "custom_tool_call_output" or call not in self.status_calls:
            return
        self.status_calls.remove(call)
        for item in data.get("output") or []:
            if not isinstance(item, dict):
                continue
            try:
                status = json.loads(item.get("text", ""))
            except (ValueError, TypeError):
                continue
            if (isinstance(status, dict) and status.get("available") is True
                    and "work_context" in status and "bridge" in status):
                self.sessions.add(status.get("agent_id"))


def validate_event(event, session, seq):
    require(event.get("version") == 1 and event.get("vendor") == "codex"
            and event.get("session_id") == session and type(event.get("seq")) is int,
            "Unexpected CAR wake source")
    return max(seq, event["seq"])


def lock(path):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        raise
    return fd


def serve(run, thread, session, turns, car, codex, log):
    prefix = run / session
    seat = prefix.with_suffix(".agent.json")
    owner = prefix.with_suffix(".pid")
    wake = prefix.with_suffix(".pending.wake")
    stop = run / f"desktop-{thread}.stop"
    bound = identity(seat), identity(owner)
    pid = int(owner.read_text())
    require(pid > 1, "Missing session owner")
    os.kill(pid, 0)
    require(not prefix.with_suffix(".pending.bridge").exists(), "Another bridge owns delivery")
    seq = read(wake)["seq"] if wake.exists() else 0
    args = [car, "peer-inbox-wait", "--watch", "--session", session, "--after-seq", str(seq)]
    reader = subprocess.Popen(args, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, bufsize=0)
    try:
        with selectors.DefaultSelector() as poll:
            poll.register(reader.stdout, selectors.EVENT_READ)
            log("listening", seq)
            pending = False
            while not stop.exists():
                os.kill(pid, 0)
                require(bound == (identity(seat), identity(owner)), "Enrollment changed")
                require(not prefix.with_suffix(".pending.bridge").exists(), "Bridge took ownership")
                if poll.select(0.5 if pending else 2):
                    line = reader.stdout.readline(32768)
                    require(line and line.endswith(b"\n"), "Wake stream ended")
                    new = validate_event(json.loads(line), session, seq)
                    if new > seq:
                        pending = True
                        seq = new
                        log("received", seq)
                if not pending:
                    continue
                ready = turns.update()
                require(not turns.sessions or turns.sessions == {session}, "Session changed")
                if turns.cancelled:
                    log("cancelled", seq)
                    pending = False
                if not ready:
                    continue
                latest = read(wake)
                if latest["seq"] != seq:
                    continue
                pending = False
                if not latest.get("announced") or latest.get("bridge_delivered_seq", 0) >= seq:
                    log("cleared", seq)
                    continue
                if stop.exists() or not turns.update():
                    pending = True
                    continue
                # No event text, sender, title or message body can become a prompt.
                # Never resume unloaded threads or retry an ambiguous enqueue.
                turns.queued = True
                result = subprocess.run([codex, "queue", "--thread", thread, "--message", NOTICE],
                                        stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
                require(result.returncode == 0 and thread.encode() in result.stdout,
                        "Unconfirmed enqueue")
                log("queued", seq)
    finally:
        reader.stdout.close()
        reader.terminate()
        try:
            reader.wait(timeout=3)
        except subprocess.TimeoutExpired:
            reader.kill()
            reader.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop", "status"])
    parser.add_argument("--session")
    opt = parser.parse_args()
    os.umask(0o077)
    thread = os.environ.get("CODEX_THREAD_ID", "")
    home = Path(os.getenv("CODEX_HOME", Path.home() / ".codex")).resolve()
    run = Path(os.getenv("CAR_HOME", Path.home() / ".car")).resolve() / "run"
    require(run.stat().st_uid == os.getuid() and not run.stat().st_mode & 0o022,
            "Expected a private CAR run directory")
    path = rollout(home, thread)
    base = run / f"desktop-{thread}"
    if opt.action == "stop":
        base.with_suffix(".stop").touch()
        return
    try:
        thread_fd = lock(base.with_suffix(".lock"))
    except BlockingIOError:
        require(opt.action == "status", "Thread already listening")
        print("active")
    else:
        if opt.action == "status":
            print("inactive")
    if opt.action == "status":
        if base.with_suffix(".json").exists():
            print(base.with_suffix(".json").read_text())
        return
    require(os.getenv("CAR_WAKE", "1").strip() != "0" and not os.getenv("CAR_WAKE_BRIDGE")
            and not os.getenv("CAR_WAKE_SOCKET"), "Wake disabled or another bridge configured")
    session = opt.session or ""
    require(SESSION.fullmatch(session), "Pass this session's collaboration_status agent_id")
    session_fd = lock(run / f"desktop-{session}.lock")
    turns = Turns(path)
    turns.update()
    require(turns.turn and not turns.idle and not turns.cancelled and turns.sessions == {session},
            "Run collaboration_status in this Desktop turn before starting")
    car, codex = shutil.which("car"), shutil.which("codex")
    require(car and codex, "CAR and Codex must be on PATH")

    def log(state, seq=None):
        tmp = base.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(state=state, seq=seq, thread=thread, session=session,
                                       at_ms=int(time.time() * 1000))))
        tmp.replace(base.with_suffix(".json"))

    base.with_suffix(".stop").unlink(missing_ok=True)
    try:
        serve(run, thread, session, turns, car, codex, log)
    except Exception as exc:
        log("failed: " + type(exc).__name__)
        raise
    else:
        log("stopped")
    finally:
        os.close(session_fd)
        os.close(thread_fd)


if __name__ == "__main__":
    main()
