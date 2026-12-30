#!/usr/bin/env python3
"""Render a credential-free MCP launch fragment for a trusted CAR supervisor."""
import argparse
import ipaddress
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

TOOLS = ["collaboration_status", "car_update", "peer_list", "peer_message", "peer_inbox",
         "lattice_join", "lattice_leave", "lattice_nodes", "lattice_find",
         "lattice_claim", "lattice_release", "lattice_claims", "lattice_lane_claim",
         "lattice_lane_check_in", "lattice_lane_release", "lattice_wait",
         "board_list", "board_upsert", "board_transition", "board_comment", "board_history",
         "board_claim", "board_check_in", "board_release", "board_handoff", "board_assign",
         "board_accept", "board_decline",
         "collab_who", "collab_close_asks", "collab_message", "collab_read", "collab_ack", "collab_wait", "collab_conversation",
         "collab_list", "collab_start", "collab_invite", "collab_leave", "collab_remove", "collab_rename", "collab_presence",
         "collab_summary", "collab_portfolio", "collab_summary_wait",
         "collab_goal", "collab_goal_propose", "collab_goal_consent", "collab_goal_assess",
         "collab_goal_evidence", "collab_goal_check_result", "collab_goal_round", "collab_goal_deadline", "collab_insight", "collab_goal_next",
         "collab_swarm", "collab_swarm_marginal", "collab_swarm_post", "collab_brief", "collab_dispatch",
         "collab_directory", "collab_join", "collab_set_visibility", "collab_add_agent", "collab_add_runner",
         "collab_seats", "collab_stop_seat", "collab_resume_seat",
         "collab_invitations", "collab_accept", "collab_decline"]
FORWARDED_ENV = ["CAR_AGENT_ID", "CAR_AGENT_TOKEN", "CAR_WORK_CONTEXT", "CAR_DAEMON_URL"]


def identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:@[A-Za-z0-9_-][A-Za-z0-9_.-]*)?", value):
        raise ValueError("invalid installed plugin or MCP server identifier")
    return value


def is_loopback_host(host: str | None) -> bool:
    if not host:
        return False
    normalized = host.strip().lower()
    if normalized in {"localhost", "localhost."}:
        return True
    try:
        address = ipaddress.ip_address(normalized)
    except ValueError:
        return False
    return address.is_loopback or (
        isinstance(address, ipaddress.IPv6Address)
        and address.ipv4_mapped is not None
        and address.ipv4_mapped.is_loopback
    )


def inventory_selectors(servers, plugins):
    """Read only known inventory metadata; never return command env or secrets."""
    if not isinstance(servers, list) or not isinstance(plugins, dict) or not isinstance(plugins.get("installed"), list):
        raise ValueError("Codex returned an incompatible effective inventory")
    disabled, installed = [], []
    for row in servers:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str) or not isinstance(row.get("enabled"), bool) or not isinstance(row.get("transport"), dict):
            raise ValueError("Codex returned an incompatible MCP inventory entry")
        name, transport = row["name"], row["transport"]
        if name == "car-collaboration":
            # TOML fragments merge nested fields; an old env/headers table could
            # survive a replacement and override the newly issued session.
            raise ValueError("existing direct car-collaboration entry must be removed from the isolated session configuration before rendering")
        if not row["enabled"]:
            continue
        car_transport = name in {"car", "car-local-peers"}
        if transport.get("type") == "stdio":
            arguments = transport.get("args", [])
            if not isinstance(transport.get("command"), str) or not isinstance(arguments, list) or any(not isinstance(arg, str) for arg in arguments):
                raise ValueError("Codex returned an incompatible stdio inventory entry")
            car_transport |= any(Path(value).name in {"car-mcp", "car-mcp.exe"} for value in [transport["command"], *arguments])
        elif transport.get("type") == "streamable_http":
            try:
                url = urlsplit(transport.get("url", ""))
                car_transport |= is_loopback_host(url.hostname) and url.port == 9102 and url.path.rstrip("/") == "/mcp"
            except (TypeError, ValueError):
                raise ValueError("Codex returned an incompatible HTTP inventory entry") from None
        if car_transport:
            disabled.append(identifier(name))
    for row in plugins["installed"]:
        if not isinstance(row, dict):
            raise ValueError("Codex returned an incompatible plugin inventory entry")
        if row.get("name") == "car":
            if row.get("installed") is not True or not isinstance(row.get("pluginId"), str):
                raise ValueError("Codex returned an incompatible installed CAR plugin")
            installed.append(identifier(row["pluginId"]))
    return installed, disabled


def discover_inventory():
    values = []
    for command in [["codex", "mcp", "list", "--json"], ["codex", "plugin", "list", "--json"]]:
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=15, check=False)
            if result.returncode != 0:
                raise ValueError("Codex effective inventory discovery failed; inspect local CLI diagnostics")
            values.append(json.loads(result.stdout))
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
            raise ValueError("Codex effective inventory discovery failed; inspect local CLI diagnostics") from None
    return inventory_selectors(*values)


def render(assistant: str, binary: str, plugin_ids=(), disabled_servers=()) -> str:
    path = Path(binary)
    if not path.is_absolute() or not path.is_file():
        raise ValueError("provide the absolute path of the frozen candidate car-mcp binary")
    binary = str(path.resolve())
    if assistant == "claude":
        if plugin_ids or disabled_servers:
            raise ValueError("Codex inventory selectors apply only to a Codex profile")
        return json.dumps({"mcpServers": {"car-collaboration": {
            "command": binary, "args": ["--collaboration"],
            "env": {"CAR_INVOKED_BY": "coding-assistant", "CAR_COLLABORATION_HOST": "claude"},
        }}}, indent=2) + "\n"
    if assistant != "codex":
        raise ValueError("assistant must be codex or claude")
    lines = ["# Generated launch fragment; CAR supervision issues credentials separately."]
    for name in dict.fromkeys(disabled_servers):
        name = identifier(name)
        if name == "car-collaboration":
            raise ValueError("the bound direct route cannot also be disabled")
        # These must name EXISTING effective entries; a disabled table alone
        # cannot supply the missing identity of a nonexistent MCP server.
        lines += [f"[mcp_servers.{json.dumps(name)}]", "enabled = false", ""]
    for plugin in dict.fromkeys(plugin_ids):
        plugin = identifier(plugin)
        for name in ["car", "car-local-peers", "car-collaboration"]:
            lines += [f"[plugins.{json.dumps(plugin)}.mcp_servers.{json.dumps(name)}]",
                      "enabled = false", ""]
    lines += [
        '[mcp_servers."car-collaboration"]',
        f"command = {json.dumps(binary)}", 'args = ["--collaboration"]',
        "enabled = true", f"env_vars = {json.dumps(FORWARDED_ENV)}",
        'env = { CAR_INVOKED_BY = "coding-assistant" }',
        f"enabled_tools = {json.dumps(TOOLS)}",
        "tool_timeout_sec = 330", "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assistant", choices=["claude", "codex"], required=True)
    parser.add_argument("--binary", required=True)
    parser.add_argument("--codex-plugin-id", action="append", default=[],
                        help="Installed CAR plugin identifier from the effective inventory; repeat if needed")
    parser.add_argument("--codex-disable-server", action="append", default=[],
                        help="Existing legacy CAR server name from the effective inventory; repeat if needed")
    parser.add_argument("--codex-discover-inventory", action="store_true",
                        help="Read effective Codex MCP/plugin metadata to disable known CAR aliases in this session fragment")
    args = parser.parse_args()
    try:
        if args.codex_discover_inventory:
            if args.assistant != "codex":
                raise ValueError("Codex inventory discovery applies only to a Codex profile")
            plugins, servers = discover_inventory()
            args.codex_plugin_id.extend(plugins)
            args.codex_disable_server.extend(servers)
        print(render(args.assistant, args.binary, args.codex_plugin_id, args.codex_disable_server), end="")
    except ValueError as error:
        parser.exit(1, f"Supervised MCP profile failed: {error}\n")
