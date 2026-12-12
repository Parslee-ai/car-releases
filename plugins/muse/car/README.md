# CAR plugin for Muse

A native Muse plugin (`plugins/muse/car`, manifest
`.muse-plugin/plugin.json`): the `car-collaboration`, `car-team-admin` and
`car-work-board` skills, hooks that brief the session, enforce
`.car/policies/`, announce peer mail and goals, and leave collaborations on
exit, and the `car`, `car-collaboration` and `car-local-peers` MCP servers.

## Install

`car update` installs it from the `plugins/muse/car` folder that ships with
CAR and approves its hooks and MCP servers:

```sh
muse plugins install '<bundle>/plugins/muse/car' && muse plugins approve car
```

An install or update leaves every hook and MCP server waiting for review
until it is approved, so a fresh install does nothing until the approval
lands; `car update` approves what it installed, and every update re-approves
the new definitions. A capability you explicitly rejected stays rejected:
CAR never approves it back.

`car doctor` reports the plugin when it is missing, out of date, turned off,
or waiting for approval.

## Updates

`muse plugins update car` re-reads the directory the plugin was installed
from. `car update` runs that plus the approval when this CAR's shipped copy
differs from the installed one, and keeps a plugin you turned off turned off.

## Kept off, theirs, removed, opt out

- A plugin you turned off (`muse plugins disable car`) stays off; doctor
  notes it as a note.
- A `car` plugin installed from anywhere else is left as it is; doctor notes
  where it comes from.
- A plugin you removed after CAR installed it stays out; the install command
  above gets it back.
- `install_car_plugin = false` under `[assistants]` in CAR's config.toml
  keeps CAR from installing it.

## Hooks

| Event | Command | What it does |
|---|---|---|
| `SessionStart` | `car board-hook` | Briefs the session on the work board |
| `SessionStart` | `car collab-goal-hook` | Briefs the session on collaboration goals |
| `UserPromptSubmit` | `car peer-inbox-hook` | Records the prompt and announces waiting peer mail |
| `UserPromptSubmit` | `car board-hook` | Notes board changes since the last prompt |
| `UserPromptSubmit` | `car collab-goal-hook` | Refills the goal budget and notes goal work |
| `PreToolUse` | `car policy-check-hook` | Enforces `.car/policies/` before each tool call |
| `PostToolUse` | `car peer-inbox-hook` | Announces peer mail after each tool call |
| `Stop` | `car peer-inbox-hook` | Holds the turn while peer mail is unread |
| `Stop` | `car collab-goal-hook` | Holds the turn while goal work is open |
| `SessionEnd` | `car session-end-hook` | Leaves the session's collaborations |
| `PermissionRequest` | `car session-signal-hook` | Records that the session waits on its person |
| `StopFailure` | `car session-signal-hook` | Records that an API error ended the turn |

Every command ends with `; exit 0`, because the hook runs inside `sh -c` and
an old `car` without the subcommand would otherwise exit 2, which blocks the
turn on `PreToolUse` and `Stop`. There is no `peer-inbox-wait` hook: a Muse
hook cannot wake the session after it exits, so waiting would only stall the
turn.

There is no `Notification` hook: Muse's `Notification` fires while an approval
prompt waits and cannot add model context, so a mail announcement there would
reach nothing.

## Policy

`PreToolUse` runs on every tool call (native Muse hooks take no matcher) and
`policy-check-hook` decides from the tool name and its input. Policy covers
the `bash` and `powershell` shell tools (`tool_input.command`), the
`read_file`, `write_file` and `edit_file` file tools fully; `web_fetch` is
mapped to the web inspector, and `search` and `web_search` are not inspected,
like other assistants' grep and web tools that CAR has not mapped. Operator
`deny_tool` rules match the tool's own name (`bash`, `read_file`, …).

## Sessions

A plainly started `muse` session enrolls when the `car-collaboration` server
starts it; the server recognises its parent through the `muse` launcher and
the versioned `muse-bin-*` binary. Each Muse session id (`muse-session-*`)
enrolls separately: whether a resume keeps the id is unverified, so a resumed
session enrolls fresh and the abandoned-session sweep clears the old one.
Callers prove their session only; per-call vouchers are unverified.

The MCP servers resolve CAR's default state root and daemon. A tool-scoped
run marker (`CAR_TOOL_SCOPED_RUN`) cannot reach them: Muse plugin entries
take no environment, and hooks and servers run with a cleared one.

## Skills

This package includes the `car-collaboration`, `car-team-admin` and
`car-work-board` skills; the manifest declares all three so they load with
the plugin.
