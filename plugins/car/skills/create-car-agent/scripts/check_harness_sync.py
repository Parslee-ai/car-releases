#!/usr/bin/env python3
"""Verify a scaffold consumes CAR's packaged agent loop instead of copying it.

Usage:
    python3 check_harness_sync.py --agent-dir ./my-agent --lang node

Exit 0 = the entry imports the installed package export and no legacy loop copy
exists. Exit 2 = the scaffold or installed dependency is not synchronized.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys

# This script prints ✓ / ✗. On Windows, Python encodes stdout with the ANSI code
# page (cp1252 here) rather than UTF-8, and neither glyph exists there — so every
# success path died with
#   UnicodeEncodeError: 'charmap' codec can't encode character '✓'
# and the script exited 1 instead of 0. The skill's own test suite then read that
# as a scaffold failure. Nothing about the check was wrong; it could not say so.
# (Python 3.15 makes UTF-8 mode the default and this becomes a no-op.)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


LEGACY_LOOPS = ("car-loop.mjs", "car_loop.py")
ENTRY = {"node": "agent.mjs", "python": "agent.py"}
IMPORT_DESCRIPTION = {
    "node": "import { main } from 'car-runtime/agent-loop'",
    "python": "from car_runtime.agent_loop import main",
}
PROBE = {
    "node": [
        "node",
        "--input-type=module",
        "--eval",
        (
            "const m = await import('car-runtime/agent-loop'); "
            "if (typeof m.main !== 'function' || typeof m.runAgent !== 'function') "
            "throw new Error('agent-loop export lacks main/runAgent');"
        ),
    ],
    "python": [
        sys.executable,
        "-c",
        (
            "from car_runtime.agent_loop import main, run_agent; "
            "assert callable(main) and callable(run_agent)"
        ),
    ],
}


def check_harness_sync(agent_dir: Path, lang: str) -> list[str]:
    """Return setup errors; an empty list means the packaged loop is usable."""
    errors: list[str] = []
    entry = agent_dir / ENTRY[lang]

    if not entry.is_file():
        return [f"entry file not found: {entry}"]

    copied = sorted(
        str(path)
        for name in LEGACY_LOOPS
        for path in agent_dir.rglob(name)
        if path.is_file()
    )
    if copied:
        errors.append(
            "copied agent loop found (delete it and use the package export): "
            + ", ".join(copied)
        )

    source = entry.read_text(encoding="utf-8")
    if lang == "node":
        has_packaged_import = (
            re.search(
                r"^\s*import\s*\{\s*main\s*\}\s*from\s*['\"]car-runtime/agent-loop['\"]\s*;?\s*$",
                source,
                re.MULTILINE,
            )
            is not None
        )
    else:
        try:
            tree = ast.parse(source, filename=str(entry))
        except SyntaxError:
            has_packaged_import = False
        else:
            has_packaged_import = any(
                isinstance(node, ast.ImportFrom)
                and node.module == "car_runtime.agent_loop"
                and any(alias.name == "main" for alias in node.names)
                for node in ast.walk(tree)
            )
    if not has_packaged_import:
        errors.append(
            f"{entry.name} does not import the packaged loop "
            f"({IMPORT_DESCRIPTION[lang]})"
        )

    if lang == "node":
        package_json = agent_dir / "package.json"
        if not package_json.is_file():
            errors.append(f"package file not found: {package_json}")
        else:
            try:
                package = json.loads(package_json.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                errors.append(f"cannot read {package_json}: {exc}")
            else:
                dependency = (package.get("dependencies") or {}).get("car-runtime")
                if not isinstance(dependency, str) or not dependency.strip():
                    errors.append(
                        "package.json must declare car-runtime in dependencies"
                    )

    if errors:
        return errors

    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        proc = subprocess.run(
            PROBE[lang],
            cwd=agent_dir,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"cannot probe packaged loop: {exc}"]

    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip() or f"exit {proc.returncode}"
        errors.append(
            f"installed dependency does not export "
            f"{'car-runtime/agent-loop' if lang == 'node' else 'car_runtime.agent_loop'}: {detail}"
        )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent-dir", required=True)
    parser.add_argument("--lang", required=True, choices=sorted(ENTRY))
    args = parser.parse_args()

    agent_dir = Path(args.agent_dir).expanduser().resolve()
    if not agent_dir.is_dir():
        print(f"✗ agent directory not found: {agent_dir}")
        return 2

    errors = check_harness_sync(agent_dir, args.lang)
    if errors:
        for error in errors:
            print(f"✗ {error}")
        return 2

    export = (
        "car-runtime/agent-loop" if args.lang == "node" else "car_runtime.agent_loop"
    )
    print(
        f"✓ harness synchronized: {ENTRY[args.lang]} imports installed {export}; no copied loop"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
