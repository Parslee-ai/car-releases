{% raw %}
# CAR for Grok

Native Grok plugin for CAR's memory, policy gate, work board, and collaboration.

Grok reads hook replies differently from Claude Code. This package follows the
Grok Build hooks guide:

- `SessionStart` (matcher `new|load`) prints `{"systemMessage": ...}`. Grok
  shows that to the person. It is not added to the model prompt, so the model
  still calls `board_list` when the briefing is not in its context.
- `UserPromptSubmit` discards an allowing hook's stdout and
  `additionalContext`. This package does not install one.
- `PreToolUse`, `PostToolUse`, and `Stop` use Claude's `hookSpecificOutput`.
  A denial is `permissionDecision: deny` on stdout with exit 0. The commands
  end in `; exit 0` because Grok fails open on a hook that cannot start, and
  an older `car` that does not know the subcommand exits 2.
- `Notification` matcher `idle_prompt` prints a `systemMessage` about unread
  mail about a minute after the session goes idle. It does not start a turn.
- There is no `peer-inbox-wait`. Grok ignores `async` and `asyncRewake` and
  runs the handler in the foreground. A waiter on `Stop` would block the turn
  for the hook timeout.
- Callers are the session. Grok does not give CAR a per-call id that separates
  a subagent from the session, so subagents share the session identity.

## Install

With `car` and `car-mcp` on `PATH`, use the public marketplace:

```bash
grok plugin marketplace add Parslee-ai/car-releases
grok plugin install car --trust
```

The [public setup guide](https://car.parslee.ai/TOOL-INTEGRATIONS.md) covers
public-only local-directory installation and version/verification limits.
The marketplace index is `.grok-plugin/marketplace.json`. It points at
`plugins/grok/car`. A session started as `grok` enrolls when the collaboration
server starts (`car session-enroll --vendor grok`). `GROK_SESSION_ID` is set
on hook processes; it is not documented on the MCP server's environment, so
enrollment does not treat it as the conversation id.

## What the hooks do not do

Policy covers `run_terminal_command`, `write`, `search_replace`, `read_file`,
`web_fetch`, `open_page`, and `open_page_with_find`. `grep`, `list_dir`, and
`web_search` stay warn-only: a tool CAR has not mapped cannot be denied.
Worktree pool hooks stay on Claude Code. In Grok, use `car worktree acquire` directly
from the installed CAR CLI when you need a pooled checkout. This package includes
`car-collaboration`, `car-team-admin` and `car-work-board` skills, not a
`car-worktree` skill.

{% endraw %}
