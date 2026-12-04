#!/usr/bin/env python3
"""Register a scaffolded agent with the CAR daemon so it appears in CarHost.app.

Calls the daemon's `agents.upsert` (the same method CarHost's Settings → Agents
form uses). The daemon validates the spec, mints a per-agent token, and persists
`~/.car/agents/<id>/manifest.toml`. The agent then shows in CarHost → Dashboard/Settings →
Agents (the menu-bar tray itself does not list agents). It shows as `stopped`
until started; pass --auto-start to launch it on every daemon boot.

Uses the `interpreter` sugar ("node"/"python") so you pass the script path as an
arg and the daemon resolves the interpreter on $PATH — sidestepping the strict
absolute-path / no-scratch-dir validation on `command`.

Usage:
    python3 car_register.py --id weather-bot --name "Weather Bot" \
        --lang node --entry /abs/path/agent.mjs --cwd /abs/agent/dir \
        [--auto-start] [--restart on_failure|always|never] \
        [--goal "standing goal"] [--interval-secs 300] \
        [--secret NAME]... \
        [--work-context '{"api_base": "...", "account_id": "...", "organization_id": "..."}'] \
        [--url ws://127.0.0.1:9100/]

--secret NAME (repeatable) declares an environment variable the daemon fills from
CAR's secret store when it starts the agent; only the name is sent, never a value.
`agents.upsert` replaces the whole spec, so re-registering without --secret clears
the secrets declared before.

--work-context JSON names the account or organization the agent works for: an
object with `api_base` and `account_id`, plus `organization_id` for an org agent.
Read the values from the daemon's `auth.organizations` (every org each signed-in
login holds), `auth.default_context.get` (the default org) or
`auth.resolve_context`. The daemon checks the context against the signed-in
account or org. It is fixed at the agent's first registration: a later
registration that omits it keeps it, and one that names a different context (or
adds one to an agent registered without it) is refused with "agent work context is
immutable; create a new agent to change ownership". Register an org agent with it
from the start.
"""

from __future__ import annotations
import argparse
import json
import os
import re
import sys

try:
    from car_runtime import CarRuntime, DaemonRpcError, HostClient
except ImportError as exc:
    raise SystemExit(
        "This script uses CAR's packaged daemon client.\n"
        "  pip install car-runtime"
    ) from exc

DEFAULT_URL = os.environ.get("CAR_DAEMON_URL", "ws://127.0.0.1:9100/")

# Windows encodes stdout with the ANSI code page (cp1252) when it is redirected,
# and the status glyphs below are not in it — so every path that printed one died
# with `UnicodeEncodeError: 'charmap' codec can't encode character`, including the
# success paths. Subprocess callers capture this output, which is exactly the
# redirected case. (Python 3.15 defaults to UTF-8 mode and this becomes a no-op.)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
SCRATCH = ("/tmp/", "/private/tmp/", "/var/tmp/", "/dev/shm/")
# The daemon's limits (car-registry agent_env.rs): a declared secret is an
# environment-variable name of at most 128 characters, and at most 64 are declared.
SECRET_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
MAX_SECRET_NAME_LEN = 128
MAX_DECLARED_SECRETS = 64
WORK_CONTEXT_REQUIRED = ("api_base", "account_id")
WORK_CONTEXT_KEYS = WORK_CONTEXT_REQUIRED + ("organization_id",)


def secret_error(name: str) -> str | None:
    """Why the daemon would refuse `name` as a declared secret, or None."""
    if not name:
        return "a --secret name is empty"
    if len(name) > MAX_SECRET_NAME_LEN:
        return f"--secret `{name[:16]}...` is longer than {MAX_SECRET_NAME_LEN} characters"
    if "=" in name:
        return f"--secret `{name}` contains `=`; pass the variable name only, never its value"
    if not SECRET_NAME_RE.match(name):
        return (f"--secret `{name}` is not a valid environment variable name "
                "(letters, digits and underscore, not starting with a digit)")
    return None


def parse_work_context(text: str) -> tuple[dict | None, str | None]:
    """Parse --work-context into the `work_context` object `agents.upsert` takes."""
    try:
        context = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"--work-context is not JSON: {exc}"
    if not isinstance(context, dict):
        return None, "--work-context must be a JSON object"
    unknown = sorted(set(context) - set(WORK_CONTEXT_KEYS))
    if unknown:
        return None, (f"--work-context has unknown key(s) {', '.join(unknown)}; "
                      f"allowed: {', '.join(WORK_CONTEXT_KEYS)}")
    for key in WORK_CONTEXT_REQUIRED:
        if not isinstance(context.get(key), str) or not context[key]:
            return None, f"--work-context needs a non-empty string `{key}`"
    org = context.get("organization_id")
    if org is not None and (not isinstance(org, str) or not org):
        return None, "--work-context `organization_id`, when given, must be a non-empty string"
    return context, None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True, help="filename-safe agent id ([A-Za-z0-9-_.])")
    ap.add_argument("--name", required=True, help="display name shown in CarHost")
    ap.add_argument("--lang", required=True, choices=["node", "python"])
    ap.add_argument("--entry", required=True, help="absolute path to agent.mjs / agent.py")
    ap.add_argument("--cwd", required=True, help="absolute path to the agent directory")
    ap.add_argument("--auto-start", action="store_true", help="launch on daemon boot")
    ap.add_argument("--restart", default="on_failure", choices=["never", "on_failure", "always"])
    ap.add_argument("--goal", default=None, help="standing goal (sets CAR_STANDING_GOAL for --serve)")
    ap.add_argument("--interval-secs", type=int, default=0, help="run the standing goal every N seconds")
    ap.add_argument("--secret", action="append", default=[], metavar="NAME",
                    help="declare an env-var name the daemon fills from CAR's secret store "
                         "(repeatable; re-registering without it clears the declared secrets)")
    ap.add_argument("--work-context", default=None, metavar="JSON",
                    help='owning account/org, fixed at first registration: '
                         '{"api_base": ..., "account_id": ..., "organization_id"?: ...}')
    ap.add_argument("--url", default=DEFAULT_URL)
    args = ap.parse_args(argv)

    # Validate the way the supervisor will, so failures are local & legible.
    if not ID_RE.match(args.id) or args.id in (".", ".."):
        print(f"✗ id '{args.id}' must match [A-Za-z0-9._-] and not be '.'/'..'")
        return 2
    entry = os.path.abspath(args.entry)
    cwd = os.path.abspath(args.cwd)
    if not os.path.isfile(entry):
        print(f"✗ entry not found: {entry}")
        return 2
    if any(entry.startswith(p) or cwd.startswith(p) for p in SCRATCH):
        # The daemon validates only the resolved interpreter, not the entry/cwd,
        # so this would actually register — but scratch dirs are world-writable
        # and get reaped by the OS, which is bad for a persistent agent. Warn,
        # don't block.
        sys.stderr.write("⚠ the agent lives under a scratch dir (/tmp, /var/tmp, /dev/shm). "
                         "It will register, but prefer your home/project tree for a persistent agent.\n")

    if len(args.secret) > MAX_DECLARED_SECRETS:
        print(f"✗ {len(args.secret)} --secret names given; the limit is {MAX_DECLARED_SECRETS}")
        return 2
    for name in args.secret:
        problem = secret_error(name)
        if problem:
            print(f"✗ {problem}")
            return 2
    work_context = None
    if args.work_context is not None:
        work_context, problem = parse_work_context(args.work_context)
        if problem:
            print(f"✗ {problem}")
            return 2

    interpreter = "node" if args.lang == "node" else "python"
    env = {}
    if args.goal:
        env["CAR_STANDING_GOAL"] = args.goal
    if args.interval_secs:
        env["CAR_INTERVAL_SECS"] = str(args.interval_secs)

    # The spec IS the agents.upsert params (snake_case wire names), plus the
    # optional `interpreter` sugar. `command` is omitted — the daemon fills it.
    spec = {
        "id": args.id,
        "name": args.name,
        "interpreter": interpreter,
        "args": [entry, "--serve"],
        "cwd": cwd,
        "env": env,
        "restart": args.restart,
        "auto_start": bool(args.auto_start),
        "token": "",  # let the supervisor mint the per-agent token
    }
    if args.secret:
        spec["secrets"] = list(args.secret)
    if work_context is not None:
        spec["work_context"] = work_context

    # CarRuntime owns endpoint/token discovery and handshake ordering. HostClient
    # keeps this host-authority mutation off an ordinary agent credential.
    os.environ["CAR_DAEMON_URL"] = args.url
    try:
        runtime = CarRuntime()
        agent = json.loads(HostClient(runtime).agents_upsert(json.dumps(spec)))
    except DaemonRpcError as exc:
        print(f"✗ agents.upsert failed: {exc}")
        if getattr(exc, "code", None) == -32001:
            print("  The daemon requires auth. Set CAR_AUTH_TOKEN, or run via CarHost which "
                  "installs the per-launch token file this script reads automatically.")
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"✗ could not reach the daemon at {args.url}: {exc}")
        print("  Is car-server running? Try:  python3 ensure_daemon.py")
        return 1

    print(f"✓ Registered '{args.id}' as a supervised agent.")
    print(f"  status: {agent.get('status', 'stopped')}   auto_start: {spec['auto_start']}   restart: {spec['restart']}")
    if args.secret:
        print(f"  secrets:        {', '.join(args.secret)} (filled from CAR's secret store at start)")
    if work_context is not None:
        owner = work_context.get("organization_id") or "personal account"
        print(f"  work context:   {owner} @ {work_context['api_base']} (fixed for this agent id)")
    print("  Visible in CarHost → Dashboard → Agents (and Settings → Agents).")
    print("  Confirm:        car ls --json")
    print(f"  Start it:       CarHost → Agents → Start, or `car start {args.id}` in your own")
    print("                  terminal (it asks before using CAR's host key; an agent asks you to run it)")
    print(f"  Tail its log:   car tail-log {args.id} -n 50")
    print(json.dumps({"registered": agent}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
