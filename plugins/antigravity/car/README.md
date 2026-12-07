{% raw %}
# CAR for Antigravity

Native Antigravity plugin packaging CAR's durable graph memory, policy guard,
work-board briefings, and multi-session peer collaboration.

## What you get

- **MCP servers (`mcp_config.json`)**:
  - `car` (`car-mcp`, `CAR_INVOKED_BY=antigravity`) — memory, skills, static verification, policy check.
  - `car-collaboration` (`car-mcp --collaboration`, `CAR_INVOKED_BY=antigravity`) — shared work board (`board_*`), Lattice discovery (`lattice_*`), peer messaging (`peer_*`), and org collaborations (`collab_*`).
  - `car-local-peers` (`car-mcp --local-peers`) — loopback HTTP forwarder for personal local peers.
- **Lifecycle hooks (`hooks.json`)**:
  - `SessionStart`: `car board-hook` briefings from the shared work board.
  - `PreInvocation`: `car peer-inbox-hook` notifications for waiting peer messages and `car board-hook` branch updates.
  - `PreToolUse`: `car policy-check-hook` enforcing `.car/policies/*.toml` and credential-egress checks over `run_command`, file reads/edits, search tools, and web fetches.
  - `PostToolUse` & `Stop`: `car peer-inbox-hook` so unread peer messages surface before stopping.
  - **Idle wake**: Antigravity's `Stop` hooks run synchronously (no `asyncRewake`), so `hooks.json` does not wire `car peer-inbox-wait`. Instead, `car-mcp --collaboration` keeps `<CAR_HOME>/run/<session>.pending.wake` current and supports two CAR-native wake paths:
    - **Reactive background wait (works standalone today)**: run `car peer-inbox-wait --json` (or `--after-seq <last_seq>`) as a background command; it watches the single local wake file with zero daemon/network polling and exits 0 with a v1 JSON wake event when concerning mail arrives.
    - **Host wake bridge (for orchestrators like T3 Code)**: set `CAR_WAKE_BRIDGE` to a loopback HTTP URL (`http://127.0.0.1:<port>/...`) or Unix socket (`unix:///abs/path`), with optional `CAR_WAKE_BRIDGE_TOKEN` and `CAR_WAKE_CONTEXT`, or stream wakes via `car peer-inbox-wait --watch --pid <agy_pid>`.
  - No session-exit hook: Antigravity's hooks have no `SessionEnd` event (its `Stop` ends a turn, not the session), so an ended Antigravity session is not taken out of its CAR collaborations the way Claude Code and Codex sessions are (`car session-end-hook`).
- **Agents & Skills**:
  - `car` and `car-reason` subagents.
  - `car-do`, `car-recall`, `car-remember`, `car-capabilities`, `car-collaboration`, `car-fleet-build`, `car-team-admin`, `car-work-board`, `car-worktree`, and `create-car-agent`.

## Install

Requires `car` and `car-mcp` on `PATH` and the Antigravity CLI (`agy`).

With `agy` on `PATH`, `car update`, `car doctor --repair` and the first `car`
of a new release install this plugin from the `car-plugin` folder that ships
with CAR (beside `car`, or in `CarHost.app/Contents/Resources`), and move it to
each new release by running `agy plugin install` on that folder again. What
they leave as it is:

- A plugin you turned off (`agy plugin disable car`) stays off. Installing
  again keeps Antigravity's `enabled: false`, and `car doctor` lists it as a
  note, not a problem. `agy plugin enable car` turns it back on.
- A `car` plugin whose files match neither the plugin shipped with this CAR
  nor one CAR installed before is yours: `car doctor` reports it and CAR never
  replaces it. `agy plugin list --json` does not say where a plugin came from,
  so CAR compares the files. CAR records each copy it installed or found
  current in `~/.car/doctor/antigravity.json`.
- A plugin you uninstall after CAR installed it is not put back.
- With `install_car_plugin = false` under `[assistants]` in CAR's
  `config.toml`, CAR does not install the plugin. It still updates a copy CAR
  installed.

A plugin installed by hand from an earlier CAR release, before CAR kept that
record, reads as yours. Run the install command `car doctor` names once, and
CAR keeps it current from then on.

By hand, get this package with `git clone https://github.com/Parslee-ai/car-releases.git`
and run the commands from that public checkout. See the
[public setup guide](https://car.parslee.ai/TOOL-INTEGRATIONS.md) for prerequisites
and version/verification limits:

```bash
agy plugin install ./plugins/antigravity/car
```

Verify the installed plugin:

```bash
agy plugin list
agy plugin validate ./plugins/antigravity/car --strict
```

Alternatively, `agy plugin install ./plugins/car` imports the Claude Code plugin
bundle directly, though `PreInvocation` hooks are only active in the native
`plugins/antigravity/car` package.

{% endraw %}
