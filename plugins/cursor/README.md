{% raw %}
# CAR hooks for Cursor

Cursor's native hooks are not Claude's. This file is a Cursor `hooks.json`
(`version` 1, camelCase events). Do not point Cursor at `plugins/car`.

Retrieve this file from [car-releases](https://github.com/Parslee-ai/car-releases/tree/main/plugins/cursor).
Merge its hook entries into `.cursor/hooks.json` in a project or
`~/.cursor/hooks.json`, preserving existing entries in the same event arrays.
Only copy wholesale when no target exists. See the
[public merge guide](https://car.parslee.ai/TOOL-INTEGRATIONS.md#cursor).
Native schema acceptance/discovery remains unverified against a Cursor version.
Cursor also runs Claude hook files under its own names; those replies are a
different envelope. This file's `preToolUse` denial is
`{"permission":"deny","user_message","agent_message"}`. `sessionStart` context
is `additional_context`. `sessionStart` is fire-and-forget.

## What is not enrolled

CAR does not yet recognise a Cursor agent process. The docs name hook fields
(`conversation_id`, `cursor_version`, `tool_name`, `tool_input`) and do not
name the agent executable or a session-id variable on child processes. The
editor process `cursor` is not that agent. Until the executable is verified,
`car session-enroll` has no Cursor vendor, and `car peer-inbox-hook` has no
session to read, so unread mail is not held. The policy hook and the board
hook do not need a session: they run against the workspace and the daemon.

`stop` is not wired. Cursor's stop hook does not document a block decision,
so a Claude `decision: block` would not hold the turn.

{% endraw %}
