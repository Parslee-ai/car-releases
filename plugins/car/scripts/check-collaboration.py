#!/usr/bin/env python3
"""Check a candidate car-mcp profile without credentials or operator state."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

# This is the callable contract, rather than only a list of advertised names.
SCHEMAS = {
    "collaboration_status": ({}, []),
    "car_update": ({"check":"boolean"}, ["check"]),
    "peer_list": ({}, []),
    "peer_message": ({"to":"string", "body":"string", "summary":"string", "kind":"string", "in_reply_to":"string", "attachment":"object"}, ["to", "body"]),
    "peer_inbox": ({"limit":"integer"}, []),
    "lattice_join": ({"project":"string", "capabilities":"array", "display_name":"string", "runtime":"string", "status":"string", "note":"string"}, ["project", "capabilities"]),
    "lattice_leave": ({}, []),
    "lattice_nodes": ({"project":"string"}, []),
    "lattice_find": ({"need":"string", "project":"string", "include_unavailable":"boolean", "limit":"integer"}, ["need"]),
    "lattice_claim": ({"project":"string", "item":"string", "ttl_secs":"integer", "note":"string"}, ["project", "item"]),
    "lattice_release": ({"project":"string", "item":"string"}, ["project", "item"]),
    "lattice_claims": ({"project":"string"}, []),
    "lattice_lane_claim": ({"project":"string", "items":"array", "check_in_secs":"integer"}, ["items", "check_in_secs"]),
    "lattice_lane_check_in": ({"project":"string", "lease":"object", "items":"array"}, []),
    "lattice_lane_release": ({"project":"string", "lease":"object", "items":"array"}, []),
    "lattice_wait": ({"message_id":"string", "timeout_secs":"integer", "answer_token":"string"}, ["message_id"]),
    "board_list": ({"project":"string", "state":"string", "kind":"string", "mine":"boolean", "related_to":"string", "include_closed":"boolean", "ready":"boolean", "dependency_eligible":"boolean", "limit":"integer", "cursor":"string", "lane":"string", "collaboration":"string", "person":"string", "label":"string", "text":"string", "waiting_on_me":"boolean", "stale":"boolean", "facets":"boolean"}, []),
    "board_upsert": ({"id":"string", "create":"boolean", "project":"string", "title":"string", "kind":"string", "state":"string", "waiting_on":["string", "null"], "due_date":["string", "null"], "refs":"object", "artifact":"object", "note":["string", "null"], "description":["string", "null"], "labels":"array", "blocked_by":"array", "collaboration":"string", "version":"integer"}, []),
    "board_transition": ({"id":"string", "state":"string", "note":["string", "null"], "waiting_on":["string", "null"], "due_date":["string", "null"], "artifact":"object", "version":"integer"}, ["id", "state"]),
    "board_comment": ({"id":"string", "body":"string", "review":"object"}, ["id"]),
    "board_history": ({"id":"string"}, ["id"]),
    "board_claim": ({"id":"string", "check_in_ms":"integer", "force":"boolean", "version":"integer"}, ["id"]),
    "board_check_in": ({"id":"string", "check_in_ms":"integer", "version":"integer"}, ["id"]),
    "board_release": ({"id":"string", "version":"integer"}, ["id"]),
    "board_handoff": ({"id":"string", "to":"string", "version":"integer"}, ["id", "to"]),
    "board_assign": ({"id":"string", "to":["string", "null"], "version":"integer"}, ["id"]),
    "board_accept": ({"id":"string", "version":"integer"}, ["id"]),
    "board_decline": ({"id":"string", "version":"integer"}, ["id"]),
    "collab_who": ({}, []),
    "collab_close_asks": ({"collaboration":"string", "close":"array"}, ["collaboration", "close"]),
    "collab_message": ({"to":"string", "collaboration":"string", "body":"string", "kind":"string", "options":"array", "in_reply_to":"string", "ask":"string", "client_id":"string", "attachment":"object", "surface":"array", "terms":"object", "withdraws":"boolean", "superseded_by":"string"}, []),
    "collab_read": ({"with":"string", "collaboration":"string", "limit":"integer", "selection":"string"}, []),
    "collab_ack": ({"receipt":"string", "ids":"array"}, ["receipt"]),
    "collab_wait": ({"with":"string", "collaboration":"string", "timeout_ms":"integer", "by_sender":"boolean", "change_token":"string"}, []),
    "collab_conversation": ({"collaboration":"string", "with":"string", "attachment_id":"string", "before":"string", "limit":"integer", "mark_read":"boolean"}, []),
    "collab_presence": ({"collaboration":"string", "activity":"string"}, ["collaboration", "activity"]),
    "collab_list": ({}, []),
    "collab_start": ({"title":"string", "members":"array", "visibility":"string", "client_id":"string"}, ["title"]),
    "collab_invite": ({"collaboration":"string", "member":"string", "message":"string"}, ["collaboration", "member"]),
    "collab_leave": ({"collaboration":"string"}, ["collaboration"]),
    "collab_rename": ({"collaboration":"string", "member":"string", "name":"string"}, ["name"]),
    "collab_remove": ({"collaboration":"string", "member":"string"}, ["collaboration", "member"]),
    "collab_summary": ({"collaboration":"string", "view":"string", "cursor":"string", "period_ms":"integer"}, ["collaboration"]),
    "collab_portfolio": ({"cursor":"string", "period_ms":"integer"}, []),
    "collab_summary_wait": ({"collaboration":"string", "revision":"string", "period_ms":"integer", "timeout_ms":"integer"}, []),
    "collab_goal": ({"collaboration":"string"}, ["collaboration"]),
    "collab_goal_propose": ({"collaboration":"string", "statement":"string", "criteria":"array", "replaces":["string", "null"], "no_goal_yet":"boolean", "why":"string", "agents_settle":"boolean", "session_quorum":["integer", "null"], "blind_consent":"boolean", "client_id":"string"}, ["collaboration", "statement"]),
    "collab_goal_consent": ({"collaboration":"string", "proposal":"string", "accept":"boolean", "reason":"string", "client_id":"string"}, ["collaboration", "proposal", "accept"]),
    "collab_goal_assess": ({"collaboration":"string", "criterion":"string", "verdict":"string", "confidence":"integer", "evidence":"array", "missing":"string", "note":"string", "round":"integer", "version":"string", "client_id":"string"}, ["collaboration", "criterion", "verdict"]),
    "collab_goal_evidence": ({"collaboration":"string", "criterion":"string", "note":"string", "verbatim_signal":"string", "cites":"array", "commit":"string", "client_id":"string"}, ["collaboration", "criterion"]),
    "collab_goal_check_result": ({"collaboration":"string", "criterion":"string", "passed":"boolean", "fleet_job":"string", "summary":"string", "client_id":"string"}, ["collaboration", "criterion", "passed", "summary"]),
    "collab_goal_round": ({"collaboration":"string", "criterion":"string", "client_id":"string"}, ["collaboration", "criterion"]),
    "collab_goal_deadline": ({"collaboration":"string", "action":"string", "deadline":"object", "reason":"string", "client_id":"string"}, ["collaboration", "action", "deadline", "reason"]),
    "collab_insight": ({"collaboration":"string"}, ["collaboration"]),
    "collab_goal_next": ({"collaboration":"string"}, []),
    "collab_swarm": ({"collaboration":"string", "scopes":"array"}, ["collaboration"]),
    "collab_swarm_marginal": ({"collaboration":"string", "task_class":"string", "team":"array", "offers":"array", "exclude":"array", "stakes":"object"}, ["collaboration", "task_class", "offers", "stakes"]),
    "collab_swarm_post": ({"collaboration":"string", "record":"object", "client_id":"string"}, ["collaboration", "record"]),
    "collab_brief": ({"collaboration":"string"}, ["collaboration"]),
    "collab_dispatch": ({"collaboration":"string", "runner":"string", "model":"string", "client_id":"string", "intent":"string", "outcomes":"array", "delivery":"string", "needs":"array", "priority":"string"}, ["collaboration", "runner", "intent", "outcomes", "delivery"]),
    "collab_directory": ({}, []),
    "collab_join": ({"collaboration":"string"}, ["collaboration"]),
    "collab_set_visibility": ({"collaboration":"string", "visibility":"string"}, ["collaboration", "visibility"]),
    "collab_add_agent": ({"collaboration":"string", "harness":"string", "workspace":"string", "prompt":"string", "model":"string", "name":"string", "client_id":"string"}, ["collaboration", "harness", "workspace"]),
    "collab_add_runner": ({"collaboration":"string", "model":"string", "slots":"integer", "workspace":"string", "name":"string", "capabilities":"array", "client_id":"string", "pull":"boolean"}, ["collaboration", "model", "slots"]),
    "collab_seats": ({"collaboration":"string"}, []),
    "collab_stop_seat": ({"seat":"string"}, ["seat"]),
    "collab_resume_seat": ({"seat":"string"}, ["seat"]),
    "collab_invitations": ({}, []),
    "collab_accept": ({"collaboration":"string"}, ["collaboration"]),
    "collab_decline": ({"collaboration":"string"}, ["collaboration"]),
}
EXPECTED_TOOLS = set(SCHEMAS)
SUMMARY_TOOLS = {"collab_summary", "collab_portfolio", "collab_summary_wait"}
BOUNDS = {
    ("peer_inbox", "limit"): (1, 50),
    ("lattice_find", "limit"): (1, 50),
    ("lattice_claim", "ttl_secs"): (60, 7200),
    ("lattice_wait", "timeout_secs"): (0, 300),
    ("board_list", "limit"): (1, 500),
    ("board_claim", "check_in_ms"): (60_000, 604_800_000),
    ("board_check_in", "check_in_ms"): (60_000, 604_800_000),
    ("collab_read", "limit"): (1, 200),
    ("collab_wait", "timeout_ms"): (0, 300000),
    ("collab_conversation", "limit"): (1, 200),
    ("collab_goal_propose", "session_quorum"): (2, 16),
    ("collab_goal_assess", "confidence"): (0, 100),
    ("collab_summary", "period_ms"): (3_600_000, 2_592_000_000),
    ("collab_portfolio", "period_ms"): (3_600_000, 2_592_000_000),
    ("collab_summary_wait", "period_ms"): (3_600_000, 2_592_000_000),
    ("collab_summary_wait", "timeout_ms"): (0, 300_000),
}
FIELD_CONSTRAINTS = {
    ("board_upsert", "due_date"): {"format": "date"},
    ("board_transition", "due_date"): {"format": "date"},
    ("peer_message", "attachment"): {
        "additionalProperties": False,
        "properties": {key: {"type": "string"} for key in ("name", "media_type", "data_base64")},
        "required": ["name", "media_type", "data_base64"],
    },
    ("collab_message", "attachment"): {
        "additionalProperties": False,
        "properties": {key: {"type": "string"} for key in ("name", "media_type", "data_base64")},
        "required": ["name", "media_type", "data_base64"],
    },
    ("collab_message", "surface"): {"items": {"type": "object"}, "minItems": 1},
    ("collab_conversation", "attachment_id"): {"minLength": 1},
    ("collab_invite", "message"): {"maxLength": 2000},
    ("collab_goal_assess", "round"): {"minimum": 1},
    ("collab_summary", "collaboration"): {"minLength": 1},
    ("collab_summary", "view"): {"enum": ["members_and_asks"]},
    ("collab_summary_wait", "collaboration"): {"minLength": 1},
    ("collab_summary_wait", "revision"): {"minLength": 1},
}


def validate_schema(tool: dict) -> None:
    name = tool["name"]
    schema = tool["inputSchema"]
    properties = schema.get("properties", {})
    fields, required = SCHEMAS[name]
    if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
        raise ValueError("candidate collaboration arguments must be bounded objects")
    if set(properties) != set(fields) or set(schema.get("required", [])) != set(required):
        raise ValueError(f"candidate {name} does not expose the callable argument contract")
    for field, kind in fields.items():
        if properties[field].get("type") != kind:
            raise ValueError(f"candidate {name}.{field} has an incompatible type")
    for (tool_name, field), (minimum, maximum) in BOUNDS.items():
        if tool_name == name and (properties[field].get("minimum"), properties[field].get("maximum")) != (minimum, maximum):
            raise ValueError(f"candidate {name}.{field} has incompatible bounds")
    for (tool_name, field), constraints in FIELD_CONSTRAINTS.items():
        if tool_name == name and any(properties[field].get(key) != value for key, value in constraints.items()):
            raise ValueError(f"candidate {name}.{field} has incompatible constraints")
    if name in SUMMARY_TOOLS and tool["annotations"].get("readOnlyHint") is not True:
        raise ValueError(f"candidate {name} must declare its read-only summary")
    if name == "peer_message" and set(properties["kind"].get("enum", [])) != {"message", "question", "answer", "review_request", "handoff"}:
        raise ValueError("candidate peer_message lacks correlated message kinds")
    if name == "lattice_join":
        capabilities = properties["capabilities"]
        if capabilities.get("maxItems") != 32 or capabilities.get("items", {}).get("type") != "string":
            raise ValueError("candidate lattice_join capabilities must be bounded strings")
        if set(properties["status"].get("enum", [])) != {"available", "busy", "away"}:
            raise ValueError("candidate lattice_join has incompatible statuses")
    if name == "board_upsert" and set(properties["refs"].get("properties", {})) != {"tickets", "branch", "pr", "commits", "runs", "urls"}:
        raise ValueError("candidate board_upsert has an incompatible refs shape")
    if name in {"board_upsert", "board_transition"} and (
        set(properties["artifact"].get("properties", {})) != {"kind", "ref", "commit", "digest", "version", "url", "run"}
        or set(properties["artifact"].get("required", [])) != {"kind", "ref"}
        or properties["artifact"].get("additionalProperties") is not False
    ):
        raise ValueError(f"candidate {name} has an incompatible artifact shape")
    if name.startswith("board_") and name not in {"board_list", "board_history"} and tool["annotations"].get("readOnlyHint") is not False:
        raise ValueError(f"candidate incorrectly declares {name} read-only")
    if name in {"collab_close_asks", "collab_message", "collab_read", "collab_ack", "collab_wait", "collab_conversation", "collab_presence", "collab_start", "collab_invite", "collab_leave", "collab_remove", "collab_rename", "collab_accept", "collab_decline", "collab_swarm_post", "collab_goal_propose", "collab_goal_consent", "collab_goal_assess", "collab_goal_evidence", "collab_goal_check_result", "collab_goal_round", "collab_goal_deadline", "collab_join", "collab_set_visibility", "collab_add_agent", "collab_add_runner", "collab_stop_seat", "collab_resume_seat"} and tool["annotations"].get("readOnlyHint") is not False:
        raise ValueError(f"candidate incorrectly declares {name} read-only")
    if name == "lattice_wait" and tool["annotations"].get("readOnlyHint") is not False:
        raise ValueError("candidate incorrectly declares reply consumption read-only")


def check_profile(binary: str, timeout: float = 15) -> None:
    executable = shutil.which(binary)
    if executable is None:
        raise ValueError("car-mcp executable is missing; install the frozen candidate first")
    # Resolve before relocating CAR_HOME; a relative binary path must not depend
    # on the candidate's own state directory.
    executable = str(Path(executable).resolve())
    env = {key: os.environ[key] for key in (
        "PATH", "SystemRoot", "WINDIR", "COMSPEC", "PATHEXT", "TMPDIR", "TMP", "TEMP",
        "LANG", "LC_ALL", "USER", "LOGNAME",
    ) if key in os.environ}
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "collaboration_status", "arguments": {}}},
    ]
    with tempfile.TemporaryDirectory(prefix="car-collaboration-preflight-") as home:
        for key in ("CAR_HOME", "HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
                    "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            env[key] = home
        result = subprocess.run(
            [executable, "--collaboration"], env=env, text=True,
            input="".join(json.dumps(row) + "\n" for row in requests),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
            check=False,
        )
    if result.returncode != 0:
        # Do not echo stderr or arbitrary daemon content (possibly secrets).
        raise ValueError("candidate collaboration process failed; inspect its local diagnostics")
    try:
        rows = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
        responses = {row["id"]: row for row in rows if "id" in row}
        if len(rows) != len(responses):
            raise ValueError("candidate returned duplicate or unsolicited protocol responses")
        if len(responses) != 3 or any(responses[i].get("error") for i in (1, 2, 3)):
            raise ValueError("candidate refused the collaboration protocol")
        capabilities = responses[1]["result"]["capabilities"]
        if "tools" not in capabilities or "resources" in capabilities or "prompts" in capabilities:
            raise ValueError("candidate exposes a different MCP profile")
        tools = responses[2]["result"]["tools"]
        if len(tools) != len(EXPECTED_TOOLS) or {tool["name"] for tool in tools} != EXPECTED_TOOLS:
            raise ValueError("candidate must expose exactly the expected collaboration tools")
        for tool in tools:
            validate_schema(tool)
        status_result = responses[3]["result"]
        if status_result.get("isError"):
            raise ValueError("candidate status check failed")
        status = json.loads(status_result["content"][0]["text"])
        if status.get("available") is not False:
            raise ValueError("candidate grants collaboration without supervised credentials")
    except (KeyError, IndexError, AttributeError, TypeError, json.JSONDecodeError) as error:
        raise ValueError("candidate did not return the expected collaboration protocol") from error


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", default="car-mcp", help="Exact candidate car-mcp path")
    args = parser.parse_args()
    try:
        check_profile(args.binary)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"Collaboration preflight failed: {error}\n")
    print("Collaboration profile passed: bounded tools; no unsupervised authority.")
    print("Organization admission and live multiplayer acceptance still require the candidate runtime journey.")
