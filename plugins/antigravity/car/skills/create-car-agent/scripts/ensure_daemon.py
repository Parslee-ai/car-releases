#!/usr/bin/env python3
"""Check that the CAR daemon is reachable through the packaged Python client.

Usage:
    python3 ensure_daemon.py [--url ws://127.0.0.1:9100/]

Exit 0 = reachable. Exit 1 = down or not speaking the CAR protocol.
"""

from __future__ import annotations

import argparse
import os
import sys

try:
    from car_runtime import CarRuntime, DaemonRpcError
except ImportError as exc:
    raise SystemExit(
        "This script uses CAR's packaged daemon client.\n"
        "  pip install car-runtime"
    ) from exc

DEFAULT_URL = os.environ.get("CAR_DAEMON_URL", "ws://127.0.0.1:9100/")

# Windows encodes stdout with the ANSI code page (cp1252) when it is redirected,
# and the status glyphs below are not in it. Python 3.15's UTF-8 default makes
# these calls no-ops on new installations.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=DEFAULT_URL)
    args = ap.parse_args(argv)

    # CarRuntime reads this endpoint when its packaged daemon client connects.
    # Keep --url as a compatibility convenience without rebuilding transport.
    os.environ["CAR_DAEMON_URL"] = args.url
    try:
        # A typed generated wrapper proves both the CAR protocol and the package
        # client. CarRuntime owns auth discovery, handshake ordering and errors.
        CarRuntime().capabilities_list("{}")
    except DaemonRpcError as exc:
        # A structured daemon rejection still proves that car-server answered,
        # matching this check's historical reachability-only contract.
        code = getattr(exc, "code", "unknown")
        print(f"✓ CAR daemon is up at {args.url} (request rejected with code {code}).")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"✗ CAR daemon not reachable through the package at {args.url}: {exc}\n")
        print("Start it, then re-run:")
        print("  car daemon --port 9100            # foreground")
        print("  car daemon --port 9100 >/tmp/car-server.log 2>&1 &   # background")
        print("\nOn macOS, launching CarHost.app also starts the daemon.")
        print("If `car` is missing, install CAR. On Mac and Linux: https://github.com/Parslee-ai/car-releases/releases/latest")
        print("On Windows, install 0.83.0 for now: https://car.parslee.ai/DISTRIBUTION.html")
        print("Then check that car and car-server are on PATH; no source checkout is required.")
        return 1

    print(f"✓ CAR daemon is up at {args.url} (packaged client connected).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
