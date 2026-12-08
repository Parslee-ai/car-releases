{% raw %}
# CAR hooks for Gemini CLI

Gemini CLI has hooks and no CAR plugin. There is no `car gemini` launcher:
Gemini strips environment variables whose names contain `CREDENTIAL`, so the
launcher's credentials file would not reliably arrive. Enrollment is
`car session-enroll --vendor gemini`, which the collaboration server runs
when Gemini starts it.

## Install

The snippet already has an outer `hooks` key. Merge its event entries into
settings at that same level, preserving other entries in the same arrays; never
create `hooks.hooks` or replace existing settings. Retrieve it from
[car-releases](https://github.com/Parslee-ai/car-releases/tree/main/plugins/gemini).
The [public merge guide](https://car.parslee.ai/TOOL-INTEGRATIONS.md#gemini-cli)
includes a non-destructive helper. The documented MCP command below and native
schema/discovery are not verified against an installed Gemini version:


```bash
gemini mcp add car-collaboration car-mcp -- --collaboration
```

Check your installed `gemini mcp add --help` for its settings scope. Project
config is `.gemini/settings.json`; preserve existing MCP servers.

## What the hooks answer

`BeforeTool` denial is `{"decision":"deny","reason":"..."}` on stdout with
exit 0, which is the shape the Gemini CLI hooks reference reads. Silence
other than that JSON is the hook's job: the commands end in `; exit 0`, and
notes go to stderr.

`BeforeAgent` and `AfterTool` send `hookSpecificOutput.additionalContext`.
`SessionStart` uses matcher `startup` (an exact string, not a regex). There
is no idle wake: Gemini does not document `asyncRewake`.

Pi 0.99.0 or later documents built-in MCP setup; the inspected Pi 0.84.4
predates it. Newer-version native acceptance and CAR enrollment were not tested
here. CAR ships no Pi hook extension. See the
[versioned setup and limits](https://car.parslee.ai/TOOL-INTEGRATIONS.md#pi-built-in-mcp-requires-0990-or-later).

{% endraw %}
