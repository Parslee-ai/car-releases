#!/usr/bin/env python3
"""Run an agent's outcome scenarios and grade the results.

For each scenario it runs the agent once:
    <node agent.mjs | python agent.py> --task "<goal>" --json
first verifies that the entry imports CAR's installed agent-loop export (and no
copied loop exists), then reads the last stdout line as an AgentOutcome JSON and
checks it against the scenario's `expect` block. Artifacts (outcome + stderr) are saved under
<agent-dir>/.scenario-runs/ so the self-heal loop can inspect failures.

Usage:
    python3 run_scenarios.py --agent-dir ./my-agent --lang node \
        [--scenarios ./my-agent/scenarios.json] [--timeout 120] [--id happy-path]

Exit 0 = all scenarios passed. Exit 1 = at least one failed. Exit 2 = setup error.
"""

from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from urllib.parse import urlparse

from check_harness_sync import check_harness_sync

# Windows encodes stdout with the ANSI code page (cp1252) when it is redirected,
# and the status glyphs below are not in it — so every path that printed one died
# with `UnicodeEncodeError: 'charmap' codec can't encode character`, including the
# success paths. Subprocess callers capture this output, which is exactly the
# redirected case. (Python 3.15 defaults to UTF-8 mode and this becomes a no-op.)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def daemon_up(url: str) -> bool:
    u = urlparse(url)
    try:
        with socket.create_connection(
            (u.hostname or "127.0.0.1", u.port or 9100), timeout=3
        ):
            return True
    except OSError:
        return False


def last_json_line(text: str):
    for line in reversed([ln for ln in text.splitlines() if ln.strip()]):
        try:
            obj = json.loads(line)
            if isinstance(obj, dict) and "status" in obj:
                return obj
        except ValueError:
            continue
    return None


def grade(outcome: dict, expect: dict):
    """Return (passed: bool, reasons: list[str]) — one reason per failed check."""
    reasons = []
    status = outcome.get("status", "")
    summary = (outcome.get("summary") or "").lower()
    tools = set(outcome.get("tools_called") or [])
    metrics = outcome.get("metrics") or {}

    def need(cond, msg):
        if not cond:
            reasons.append(msg)

    if "status" in expect:
        need(status in expect["status"], f"status '{status}' not in {expect['status']}")
    if "status_not" in expect:
        need(
            status not in expect["status_not"],
            f"status '{status}' is forbidden ({expect['status_not']})",
        )
    if "summary_includes" in expect:
        for s in expect["summary_includes"]:
            need(s.lower() in summary, f"summary missing required text '{s}'")
    if "summary_includes_any" in expect:
        opts = expect["summary_includes_any"]
        need(
            any(s.lower() in summary for s in opts), f"summary contains none of {opts}"
        )
    if "tool_called" in expect:
        for t in expect["tool_called"]:
            need(t in tools, f"tool '{t}' was not called (called: {sorted(tools)})")
    if "tool_not_called" in expect:
        for t in expect["tool_not_called"]:
            need(t not in tools, f"forbidden tool '{t}' was called")
    if "min_actions_succeeded" in expect:
        n = metrics.get("actions_succeeded", 0)
        need(
            n >= expect["min_actions_succeeded"],
            f"actions_succeeded {n} < {expect['min_actions_succeeded']}",
        )
    if "max_actions_failed" in expect:
        n = metrics.get("actions_failed", 0)
        need(
            n <= expect["max_actions_failed"],
            f"actions_failed {n} > {expect['max_actions_failed']}",
        )

    return (len(reasons) == 0, reasons)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent-dir", required=True)
    ap.add_argument("--lang", required=True, choices=["node", "python"])
    ap.add_argument(
        "--scenarios", default=None, help="defaults to <agent-dir>/scenarios.json"
    )
    ap.add_argument("--timeout", type=int, default=120, help="seconds per scenario")
    ap.add_argument("--id", default=None, help="run only the scenario with this id")
    args = ap.parse_args()

    agent_dir = os.path.abspath(args.agent_dir)
    if not os.path.isdir(agent_dir):
        print(f"✗ agent directory not found: {agent_dir}")
        return 2

    sync_errors = check_harness_sync(Path(agent_dir), args.lang)
    if sync_errors:
        for error in sync_errors:
            print(f"✗ harness sync: {error}")
        return 2

    scen_path = args.scenarios or os.path.join(agent_dir, "scenarios.json")
    if not os.path.isfile(scen_path):
        print(f"✗ scenarios file not found: {scen_path}")
        return 2
    with open(scen_path, encoding="utf-8") as f:
        scenarios = json.load(f).get("scenarios", [])
    if args.id:
        scenarios = [s for s in scenarios if s.get("id") == args.id]
    if not scenarios:
        print("✗ no scenarios to run")
        return 2

    entry = "agent.mjs" if args.lang == "node" else "agent.py"
    runner = ["node", entry] if args.lang == "node" else [sys.executable, entry]
    if not os.path.isfile(os.path.join(agent_dir, entry)):
        print(f"✗ {entry} not found in {agent_dir}")
        return 2

    url = os.environ.get("CAR_DAEMON_URL", "ws://127.0.0.1:9100/")
    if not daemon_up(url):
        print(
            f"✗ CAR daemon not reachable at {url} — the agent can't run. "
            f"Start it:  car daemon --port 9100 &"
        )
        return 2

    runs_dir = os.path.join(agent_dir, ".scenario-runs")
    os.makedirs(runs_dir, exist_ok=True)

    results = []
    for sc in scenarios:
        sid = sc.get("id", "?")
        goal = sc.get("goal", "")
        expect = sc.get("expect", {})
        try:
            proc = subprocess.run(
                runner + ["--task", goal, "--json"],
                cwd=agent_dir,
                capture_output=True,
                text=True,
                timeout=args.timeout,
            )
            outcome = last_json_line(proc.stdout)
            with open(
                os.path.join(runs_dir, f"{sid}.json"), "w", encoding="utf-8"
            ) as f:
                json.dump(
                    {
                        "goal": goal,
                        "expect": expect,
                        "outcome": outcome,
                        "stdout": proc.stdout,
                        "stderr": proc.stderr,
                        "returncode": proc.returncode,
                    },
                    f,
                    indent=2,
                )
            if outcome is None:
                results.append(
                    (
                        sid,
                        False,
                        [
                            "agent printed no AgentOutcome JSON "
                            "(see .scenario-runs/%s.json stderr)" % sid
                        ],
                    )
                )
                continue
            passed, reasons = grade(outcome, expect)
            results.append(
                (
                    sid,
                    passed,
                    reasons if not passed else [f"status={outcome.get('status')}"],
                )
            )
        except subprocess.TimeoutExpired:
            results.append((sid, False, [f"timed out after {args.timeout}s"]))
        except Exception as e:  # noqa: BLE001
            results.append((sid, False, [f"runner error: {e}"]))

    print("\n=== scenario results ===")
    npass = 0
    for sid, passed, reasons in results:
        mark = "✓ PASS" if passed else "✗ FAIL"
        if passed:
            npass += 1
        print(f"{mark}  {sid}")
        if not passed:
            for r in reasons:
                print(f"        - {r}")
    total = len(results)
    print(f"\n{npass}/{total} passed.  artifacts: {runs_dir}/")
    return 0 if npass == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
