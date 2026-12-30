# Daemon & CLI essentials

CAR is **daemon-first since v0.8**: the Node/Python bindings are thin WebSocket clients
to a single `car-server` process. Inference, memory, proposal execution, and agent
registration all go through it. If it's down, those calls fail fast (car #146) rather
than silently no-op'ing. So: **start the daemon before building or running an agent.**

## Start / check the daemon

```bash
# Start it (foreground). `car daemon` execs the car-server binary.
car daemon --port 9100
#   -> equivalent to: car-server --port 9100
#   default WS endpoint: ws://127.0.0.1:9100/

# Start it in the background for a build session:
car daemon --port 9100 >/tmp/car-server.log 2>&1 &

# Check that the released binaries are on PATH:
car --version
car-server --help
```

If either binary is missing, install or update CAR from the public
[release downloads](https://github.com/Parslee-ai/car-releases/releases/latest).
The [installation guide](https://car.parslee.ai/README.md) covers each platform;
no private source checkout or Rust build is required. CAR for
Windows is [paused](https://car.parslee.ai/DISTRIBUTION.html) while we check a
security alert on 0.84.0, so please don't install it there for now.

On macOS, **CarHost.app supervises `car-server` itself** and passes it a per-launch
auth token. If the user runs CarHost, the daemon is already up — don't start a second one
(the manifest is single-owner). `scripts/ensure_daemon.py` checks reachability first and
tells you which case you're in.

### Reachability check

The skill's `scripts/ensure_daemon.py` calls the generated `capabilities_list`
wrapper from the installed `car_runtime` package at `CAR_DAEMON_URL` (default
`ws://127.0.0.1:9100/`) and confirms a live server. It does not implement its own
WebSocket client. Use it at the start of Step 3 and again before Step 5/6. Override
the endpoint with `CAR_DAEMON_URL` if the user runs on a non-default port.

## The `car` CLI surface (what an agent author touches)

Lifecycle (top-level — there is **no** `car agents` subcommand):

| Command | Does |
|---------|------|
| `car ls` (alias `car agents`) | list supervised agents (`--json` for parsing) |
| `car inspect <id>` | manifest + live status of one agent |
| `car start <id>` / `car stop <id>` / `car restart <id>` | lifecycle control |
| `car tail-log <id> -n 50` (alias `car logs`) | tail an agent's log |
| `car install <dir>` | install a contributed-agent **bundle** (manifest dir) |
| `car uninstall <id>` | remove + reap |

Each takes `--url <ws-url>` (default `$CAR_DAEMON_URL`, else `ws://127.0.0.1:9100`).

**Starting, stopping, restarting, installing or uninstalling an agent needs the user.** `car start` / `stop` / `restart` / `install` / `uninstall` present CAR's host key only after a person at a terminal answers yes. Run from an agent's shell (Claude Code, Codex: no terminal) or with `--yes`, they never present it, so a CAR with a host key refuses them. Don't run them yourself: ask the user to use Start / Stop in CarHost → Agents, or to run the command in their own terminal and answer yes.

Other useful verbs (not needed to build a basic agent, but good to know):

| Command | Does |
|---------|------|
| `car info` | runtime info |
| `car infer "<prompt>" [--model M] [--max-tokens N] [--thinking off\|on\|auto]` | one-shot local/cloud generation (note: it's `car infer`, **not** `car generate`) |
| `car models <list\|pull\|remove\|serve>` | manage local inference models; `car models serve` runs an OpenAI-compatible endpoint |
| `car models recommend` / `car setup` | detect hardware, recommend + install a model |
| `car verify <proposal.json>` / `car simulate` / `car optimize` / `car replay <journal.jsonl>` | inspect proposals + event journals |
| `car init` | scaffold a `.car/` project dir (team-shared knowledge/policies/config) |
| `car auth <login\|logout\|status>` | Parslee OAuth2 PKCE for managed inference + keychain keys |

## Env vars the harness/agent honor

| Var | Meaning |
|-----|---------|
| `CAR_DAEMON_URL` | WS endpoint the bindings connect to. Default `ws://127.0.0.1:9100/`. A supervised child gets this set for it. |
| `CAR_AGENT_ID` / `CAR_AGENT_TOKEN` | injected by the supervisor into a managed agent's env; the harness uses them to authenticate the session so the agent shows `attached: true`. |
| `CAR_AUTH_TOKEN` | daemon auth token (CarHost mints one per launch on macOS). |

## The minimal happy path for this skill

```bash
# 1. daemon up
car daemon --port 9100 >/tmp/car-server.log 2>&1 &
python3 <skill>/scripts/ensure_daemon.py        # confirm reachable

# 2. build + fill the agent (Step 3) …

# 3. validate (Step 5)
python3 <skill>/scripts/run_scenarios.py --agent-dir ./my-agent --lang node

# 4. register for the dashboard (Step 6)
python3 <skill>/scripts/car_register.py --id my-agent --name "My Agent" \
  --lang node --entry "$(pwd)/my-agent/agent.mjs" --cwd "$(pwd)/my-agent"

# 5. confirm, then the user starts it (CarHost → Agents → Start, or this in
#    their own terminal, answering yes)
car ls --json
car start my-agent
```
