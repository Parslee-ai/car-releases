# Lifecycle & CarHost menubar visibility — verified mechanism

This is how a finished agent becomes a **supervised, dashboard-visible** agent. Every
fact here is verified against CAR source (`car-rs/crates/car-registry/src/supervisor.rs`,
`car-rs/crates/car-server-core/src/handler.rs`, `apps/host-macos/Sources/CarHost/`).

## The one-paragraph truth

To make an agent appear in CarHost.app you write one `AgentSpec` entry into
`~/.car/agents/<id>/manifest.toml`. The supported way is the daemon's **`agents.upsert`** JSON-RPC
method (the same call CarHost's *Settings → Agents* form makes), which validates the
spec, mints a per-agent token, and persists the manifest. **The car-server daemon must
be running** — it owns the manifest and is the only lister. CarHost renders the agent in
its **Dashboard → Agents** and **Settings → Agents** tabs by calling **`agents.list`**.
The macOS **menu-bar tray itself does NOT enumerate agents** — it shows daemon status,
approvals, and links to those windows. An agent appears as soon as it's in the manifest,
regardless of run state (it shows `status: "stopped"` until started).

`scripts/car_register.py` does the `agents.upsert` for you. You normally don't hand-edit
`manifest.toml` (`agents.json` is a legacy file, rewritten only on installs that already have it) — and a hand edit only takes effect on the next daemon restart anyway.

## The `AgentSpec` (persisted as `~/.car/agents/<id>/manifest.toml`)

Wire names are **snake_case**. `supervisor.rs:139-203`:

| JSON key | Type | Required | Default | Notes |
|----------|------|----------|---------|-------|
| `id` | string | yes | — | filename-safe `[A-Za-z0-9-_.]`, not `.`/`..`. Log-file prefix + manifest key. |
| `name` | string | yes | — | UI label shown in CarHost. |
| `command` | string | yes* | — | **absolute path** to an executable; strict validation (below). *Omit if using `interpreter`. |
| `args` | string[] | no | `[]` | e.g. the path to your `agent.mjs` plus `--task`/`--serve`. |
| `cwd` | string | no | parent cwd | the agent directory. |
| `env` | object | no | `{}` | merged over parent env. |
| `restart` | enum | no | `"on_failure"` | `"never"` \| `"on_failure"` \| `"always"`. |
| `max_restarts` | u32 | no | `10` | |
| `backoff_secs` | u64 | no | `5` | |
| `auto_start` | bool | no | `false` | only `start_all()` honors it, at daemon boot. |
| `token` | string | no | minted | leave empty → supervisor mints a per-agent `CAR_AGENT_TOKEN`. |
| `secrets` | string[] | no | `[]` | env-var names the daemon fills from CAR's secret store at start; names only, at most 64, each ≤128 chars with no `=`. `car_register.py --secret NAME`. |
| `work_context` | object | no | none | `{api_base, account_id, organization_id?}`: the account or org the agent works for. Fixed at first registration. `car_register.py --work-context JSON`. |

Plus an optional **`interpreter`** sugar field on `agents.upsert` (`"node"` / `"python"`):
the daemon resolves it on `$PATH` once and writes the absolute path into `command`. Use
this so you don't hard-code a Node/Python path that moves across nvm/Homebrew — pass your
script as the first `args` entry. `car_register.py` uses this path.

#### `secrets` and `work_context`

`agents.upsert` replaces the whole spec, so **re-registering without `--secret` clears
the secrets declared before**: pass every `--secret` again on each registration.

`work_context` is different: **it is fixed when the agent is first registered.** A
later upsert that omits it keeps the stored context; one that names a different
context, or adds one to an agent first registered without it, is refused with
`agent work context is immutable; create a new agent to change ownership`. So an
agent that should work in an organization (and join its collaboration surface) must
be registered with `--work-context` the first time. The daemon checks the context
against the signed-in account, or the org's access, at upsert. Get the values from
the daemon: `auth.organizations` lists every `(api_base, account_id,
organization_id)` each signed-in login holds, `auth.default_context.get` returns the
default org, and `auth.resolve_context` resolves the context a directory would use.
Copy the `context` object as is.

## Command validation (rejected at upsert time — `validate_command`)

1. Non-empty. 2. **Absolute** (no `$PATH` lookup for `command`). 3. No `..` segments.
4. **Not** under `/tmp`, `/private/tmp`, `/var/tmp`, `/dev/shm`. 5. File must exist and
be a regular file. 6. Execute bit set (POSIX). — So: never scaffold the agent under a
scratch dir, and let `interpreter` resolve `node`/`python` for you.

## The `agents.*` namespace (handler.rs:584-600)

| Method | Params | Returns |
|--------|--------|---------|
| `agents.list` | `{}` | `[ManagedAgent]` (id, name, command, args, cwd, status, pid, restart, auto_start, …) |
| `agents.upsert` | `AgentSpec` (+ optional `interpreter`) | `ManagedAgent` |
| `agents.install` | `AgentManifest` | `{report, agent?}` |
| `agents.remove` | `{id}` | `{removed}` |
| `agents.start` / `agents.stop` `{id, signal?}` / `agents.restart` | `{id}` | `ManagedAgent` |
| `agents.tail_log` | `{id, n?}` (default 100) | `{lines}` |
| `agents.health` | `{}` | `[{id, ok, reason?}]` |

CLI equivalents are **top-level** (no `car agents` subcommand): `car ls` (alias
`car agents`), `car start <id>`, `car stop <id>`, `car restart <id>`,
`car tail-log <id> -n N`, `car inspect <id>`, `car install <dir>`, `car uninstall <id>`.
All accept `--url` (default `$CAR_DAEMON_URL`, else `ws://127.0.0.1:9100`).

**Starting, stopping, restarting, installing or uninstalling an agent needs the user.** `car start` / `stop` / `restart` / `install` / `uninstall` present CAR's host key only after a person at a terminal answers yes. Run from an agent's shell (Claude Code, Codex: no terminal) or with `--yes`, they never present it, so a CAR with a host key refuses them. Don't run them yourself: ask the user to use Start / Stop in CarHost → Agents, or to run the command in their own terminal and answer yes.

## What makes the agent APPEAR (checklist)

1. An `AgentSpec` for it exists in `~/.car/agents/<id>/manifest.toml` (you ran `agents.upsert` via
   `car_register.py`, or `car install`).
2. The **daemon is running** and reachable at the WS URL CarHost uses
   (`ws://127.0.0.1:9100/` by default).
3. That's it — it shows immediately as `stopped`. Running/`auto_start` is **not**
   required for visibility; it only changes the `status`/`pid` columns. CarHost
   live-refreshes on `host.event` (`agent.registered` / `agent.status_changed`).

## Auto-start on boot

`Supervisor::start_all()` (car-server boot, `car-server/src/main.rs:282-344`) spawns
every spec with `auto_start: true` that isn't already running. Default is `false`, so by
default the agent is registered-but-idle until someone runs `car start <id>` or clicks
Start in CarHost. Pass `--auto-start` to `car_register.py` only if the user wants it up
on every daemon boot.

## Gotchas

- **Single-owner manifest lock** (#44): only one car-server may *write* the manifest. A
  second daemon is observe-only. If `agents.upsert` is refused, another daemon owns it.
- **Hand edits need a restart**; `agents.upsert` is live. Always register via the script.
- **`car install` takes an `AgentManifest` (a bundle dir), not a bare `AgentSpec`.** For
  this skill's scaffolded agents, `agents.upsert` (via `car_register.py`) is the path;
  `car install` is for the portable contributed-agent bundle flow.
- **The child gets `CAR_AGENT_ID`, `CAR_AGENT_TOKEN`, `CAR_DAEMON_URL`,
  `CAR_AUTH_TOKEN`** in its env when supervised, except `CAR_AUTH_TOKEN` (the daemon-wide token) is
  withheld from agents with a `method_allowlist` or work context and from every agent on Linux. The harness reads `CAR_DAEMON_URL` so a
  supervised run targets the right daemon automatically.
