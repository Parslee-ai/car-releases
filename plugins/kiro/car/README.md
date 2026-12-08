{% raw %}
# CAR for Kiro

Kiro has no plugin marketplace CAR can publish into, so CAR merges files. The
binary CAR recognises is `kiro-cli` ([Kiro CLI](https://kiro.dev/docs/cli/)).
The enrollment vendor is `kiro`.

Public setup files live in `plugins/kiro/car` of
[car-releases](https://github.com/Parslee-ai/car-releases). The
[public merge guide](https://car.parslee.ai/TOOL-INTEGRATIONS.md#kiro) preserves
existing MCP/hook settings. Native schema/discovery and skill placement are not
verified against a Kiro version; `skills/` contains reference files only.

The shipped setup files also live in `car-plugin/plugins/kiro/car`. On macOS, look
under `CarHost.app/Contents/Resources`. With the CLI or Windows installer,
look beside the `car` executable.

## What `car update` does

When `kiro-cli` is on PATH, `car update`, `car doctor --repair` and the first
`car` of a new release:

- merge the servers in `mcp.json` into the user-level
  `~/.kiro/settings/mcp.json`, which the Kiro IDE and Kiro CLI both read. Only
  entries named `car`, `car-collaboration` and `car-local-peers` (the names in
  the shipped `mcp.json`) are written. Every other server, and the layout of
  the file around them, is left as it was;
- write `hooks/car.json` to `~/.kiro/hooks/car.json`, the global hooks
  directory Kiro CLI loads. A hook of your own in that file is kept;
- record the names CAR wrote in `~/.car/doctor/kiro.json`.

On a new release they rewrite only those entries. Your choices stay:

- A CAR server you set `"disabled": true` on stays disabled. Its
  `autoApprove` and `disabledTools` are kept too. A CAR hook keeps its
  `enabled` value.
- A CAR server or hook you delete after CAR added it is not put back. Delete
  `hooks/car.json` to remove all of CAR's hooks. To get one back, copy it from
  the shipped files.
- Workspace `.kiro/` files are never written by `car update`.
- With `install_car_plugin = false` under `[assistants]` in CAR's
  `config.toml`, CAR adds nothing to a Kiro that has none of its entries. It
  still moves entries that are already there to the new release.

`car doctor` reports Kiro's state from `~/.kiro/settings/mcp.json`: "on" when
any of CAR's servers is there without `"disabled": true`, "turned off" when
every CAR server there is disabled, and "not installed" when none is.

## By hand

Merge `mcp.json` into `~/.kiro/settings/mcp.json` (every workspace) or
`.kiro/settings/mcp.json` (this workspace). The same shape is what
`kiro-cli mcp add` writes. A session enrolls when `car-collaboration` starts.
If no target file exists, copy `hooks/car.json` to `~/.kiro/hooks/car.json` or
`.kiro/hooks/car.json` (this workspace). Otherwise merge as described below.

## Hooks

The hook file is Kiro's v1 hook schema (`version`, `trigger`,
`action.command`). If the target exists, preserve other entries in its hooks
array and resolve conflicting names/version explicitly; never replace it wholesale.

Kiro's PreToolUse blocks when the command exits 2 and puts stderr in front of
the model. It does not read Claude's `permissionDecision`. The policy command
sets `CAR_HOOK_HOST=kiro`, and `car policy-check-hook` then writes the reason
to stderr and exits 2. An older `car` that ignores the variable prints Claude
JSON and exits 0, which Kiro allows. The command does not end in `; exit 0`,
or the exit 2 would never arrive.

`Stop` cannot block in the v1 trigger table, so this package does not install
a stop hold. Inbox JSON on `PostToolUse` reaches the model only when Kiro adds
that stdout to context. Until it does, unread mail still arrives as
`inbox_waiting` on the next collaboration tool call.

Mapped tools that policy can deny: `shell`, `execute_bash`, `fs_read`,
`fs_write`, `read`, `write`, `read_file`. Callers are the session. Kiro does
not document a per-call id CAR can use to tell a subagent from the session.

{% endraw %}
