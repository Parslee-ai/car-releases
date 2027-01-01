{% raw %}
# CAR integrations for coding tools

Get CAR's existing tool packages and configuration files from the public
[CAR releases repository](https://github.com/Parslee-ai/car-releases). No private
CAR repository access is needed. Use each tool's own format: Codex, Antigravity
and Grok packages are not plugins to install inside Claude Code.

## Prerequisites and support

Install your coding tool and Git separately. Install or update CAR from
[public release downloads](https://github.com/Parslee-ai/car-releases/releases/latest).
Both `car` and `car-mcp` must be on the PATH your coding tool inherits.
Plugin installation does not install CAR, start its daemon, sign in, or prove
runtime functionality. Collaboration needs a running compatible CAR and your
CAR account/organization sign-in. A coding tool may separately require its own
login; retrieving these public files does not require a private GitHub account.
Windows shell hooks require the shell environment supported by the host tool;
these setup instructions have not been verified on Windows.

<!-- BEGIN ASSISTANT_SUPPORT_TABLE -->
| Assistant | How it attaches | Collaboration & hooks | Idle wake | Status |
|---|---|---|---|---|
| Claude Code | Native marketplace plugin (claude plugin marketplace add Parslee-ai/car-releases && claude plugin install car@car) | Full collaboration MCP (board, collab room, goals, peer mail, lattice); PreToolUse policy gate plus board, goal, inbox, worktree, and seat hooks (SessionEnd: yes) | Woken via async Stop/SessionStart hook (asyncRewake + peer-inbox-wait); turn starts with the bare wake line | Verified — Verified with Claude Code 2.1.346 (live collaboration, policy hooks, SessionEnd, and asyncRewake). |
| Codex CLI | Native marketplace plugin (codex plugin marketplace add Parslee-ai/car-releases && codex plugin add car@car) plus codex.json hooks | Full collaboration MCP when launched via CAR or with plugin MCP enabled; PreToolUse policy check (shell\|apply_patch) plus SessionStart, UserPromptSubmit, PostToolUse, Stop, and SessionEnd (SessionEnd: yes) | Woken under car codex on macOS/Linux via experimental thread/queue/add app-server RPC; bare Codex, T3, or Windows car codex use hooks or the host wake bridge | Verified — Verified live car codex wake on codex-cli 0.177.1 (isolated daemon, experimental thread/queue/add) and manifest/hooks/codex.json (2026-12-13); bare Codex and Windows rely on hooks or host wake bridge. |
| Antigravity | Native local-directory plugin (agy plugin validate/install ./plugins/antigravity/car) | Full collaboration MCP plus SessionStart, PreInvocation, PostToolUse, and Stop hooks; PreToolUse policy check across run_command, file, edit, and search tools (SessionEnd: no) | No async idle wake hook or SessionEnd hook; inbox delivers on PreInvocation, or via the host wake bridge / car peer-inbox-wait --json | Verified — Validated with agy 1.5.30 (agy plugin validate --strict) and live PreInvocation inbox delivery (2026-12-13). |
| Grok | Native marketplace or local plugin (grok plugin install car --trust) | Full collaboration MCP with SessionStart, PostToolUse, Stop, Notification, and SessionEnd hooks; PreToolUse policy check plus SessionEnd deregistration (SessionEnd: yes) | No auto-wake (idle_prompt runs peer-inbox-hook banner only; prompt required), or via the host wake bridge / car peer-inbox-wait --json | Verified — Validated with grok 1.0.112 (grok plugin validate); Notification idle_prompt prints banner only (2026-12-13). |
| Muse | Native local-directory plugin (muse plugins install/approve ./plugins/muse/car) | Full collaboration MCP with 12 lifecycle hooks (SessionStart, prompt, tool, Stop, SessionEnd); PreToolUse policy check plus PermissionRequest and StopFailure signals (SessionEnd: yes) | No async idle wake hook; inbox arrives on UserPromptSubmit, PostToolUse, and Stop, or via the host wake bridge / car peer-inbox-wait --json | Verified — Validated with Muse Code 1.4.28 (muse plugins validate) and active live peer session (2026-12-13). |
| Kimi Code | Native local-directory plugin (/plugins install /absolute/path/car-public/plugins/kimi/car, then /reload) | Full collaboration MCP with SessionStart, UserPromptSubmit, PostToolUse, Stop, and SessionEnd hooks; PreToolUse policy check plus PermissionRequest and StopFailure signals (SessionEnd: yes) | No asynchronous idle waiter; inbox arrives on UserPromptSubmit, PostToolUse, and Stop | Partial — Validated with Kimi Code 2.10.1: native installation loaded 3 skills, 3 MCP servers, 12 hooks, and 3 commands with state ok; observed MCP startup and SessionStart, UserPromptSubmit, and StopFailure payloads using isolated recording stubs (2026-12-18). Model-driven tool, Stop, and SessionEnd flows remain unexercised. |
| Kiro | MCP and hook JSON snippets merged into Kiro settings and hooks directory | Full collaboration MCP servers load in kiro-cli; PostToolUse checks peer inbox; PreToolUse policy gate (exit 2 blocks); skills/ contains reference files only (SessionEnd: no) | No Stop, SessionEnd, or async wake hook; idle wake only when a host wires up the wake bridge or car peer-inbox-wait --json | Partial — Verified MCP server loading with kiro-cli 3.10.2 (kiro-cli mcp list, 2026-12-13); live hook firing not exercised. |
| T3 Code | Add `car-mcp --collaboration` as a stdio server in T3 Code MCP settings | Each directly hosted thread resumes its own seat using T3CODE_THREAD_ID; No verified T3 Code policy hooks (SessionEnd: no) | Requires a host wake bridge for idle notices | Partial — Observed T3 Code Beta 0.1.18 launching separate MCP processes with distinct thread IDs on macOS. Live seat recovery remains unverified. |
| Codex in ChatGPT app | Shares local Codex configuration when configured with car-mcp on this Mac | Can call configured CAR MCP tools without CAR-managed PTY wake injection; No CLI-style stop holds (SessionEnd: no) | Off by default. On macOS the CAR plugin can queue a fixed mail notice for the current saved Desktop thread with explicit opt-in. | Documented — Observed with a loaded thread on macOS and Codex CLI 0.177.1. Closed threads remain unverified. |
| Claude Desktop | Local stdio car-mcp (or daemon HTTP /mcp) configured in claude_desktop_config.json | Stateless CAR tools (memory, verify, simulate, skills, policy_check) only; --collaboration cannot self-enroll Claude.app; No plugin lifecycle hooks (SessionEnd: no) | No idle wake or CAR session identity | Documented — Checked in car-mcp-server and AssistantKind: Claude.app cannot self-enroll without an explicit agent identity (2026-12-13). |
| Cursor | Hooks-only snippet merged into .cursor/hooks.json (camelCase events, version 1); MCP servers edited into mcp.json (no mcp add command) | Sessions enroll as cursor-session-* through the collaboration server once configured; per-harness prefs and sync domain wired; preToolUse policy gate plus sessionStart, postToolUse, and beforeSubmitPrompt (SessionEnd: no) | No Stop hook, stop hold, or idle wake | Unverified — Config merge verified; Cursor binary was not installed on this Mac (2026-12-13). Runtime identity, enrollment, and prefs are docs-verified only (car#10335). |
| Copilot CLI | MCP server added with `copilot mcp add` (~/.copilot/mcp-config.json); no CAR plugin | Sessions enroll as copilot-session-* through the collaboration server once configured; per-harness prefs and sync domain wired; No verified hook surface; no policy gate (SessionEnd: no) | No idle wake | Documented — MCP config paths and add command verified against GitHub docs and Copilot CLI 1.0.x references (2026-12-13); no live run yet (car#10335). |
| Gemini CLI | Hook snippet merged into .gemini/settings.json plus manual MCP setup on newer Gemini CLIs | No native extension; locally inspected gemini 0.1.4 lacked the mcp subcommand; BeforeTool policy gate plus SessionStart, BeforeAgent, and AfterTool hooks (SessionEnd: no) | No launcher or async idle wake; idle wake only when a host wires up the wake bridge or car peer-inbox-wait --json | Partial — Checked gemini 0.1.4 on this Mac (gemini mcp --help prints root help; no mcp subcommand in 0.1.4, 2026-12-13). |
| Pi | Versioned stdio MCP config for Pi 0.99.0 or later | Documented stdio MCP setup for Pi 0.99.0+; Pi enrollment remains unproven; No CAR Pi hook extension (SessionEnd: no) | No idle wake; idle wake only when a host wires up the wake bridge or car peer-inbox-wait --json | Unverified — Tested Pi 0.84.4 predates MCP support; Pi 0.99.0+ acceptance and enrollment not exercised. |
| ChatGPT chat (non-Codex) | Not supported as a local coding-assistant collaboration seat | No local CAR hooks, no repo worktree binding, and no CAR session enrollment; No CAR local policy enforcement or hook lifecycle (SessionEnd: no) | No local idle wake | Unsupported — Ordinary browser and desktop ChatGPT chat sessions have no local hooks or CAR workspace enrollment. |
<!-- END ASSISTANT_SUPPORT_TABLE -->

Version observations checked on 2026-12-13: Claude Code 2.1.346, Antigravity
1.5.30 (`agy plugin validate --strict` plus live `PreInvocation` inbox notice),
Grok 1.0.112 (`grok plugin validate`; `Notification` `idle_prompt` prints a
banner without waking an idle turn), Muse Code 1.4.28 (`muse plugins validate`
and active peer session), `kiro-cli` 3.10.2 (`kiro-cli mcp list` shows `car`,
`car-collaboration`, and `car-local-peers` loaded under `kiro_default`), and
`gemini` 0.1.4 (`gemini mcp --help` prints root CLI help; no `mcp` subcommand
in `0.1.4`). Codex plugin files and `hooks/codex.json` are present and valid
in `plugins/car`, and `car codex` live wake was verified on `codex-cli` 0.177.1
(isolated daemon, experimental `thread/queue/add`). Command or config availability alone is not end-to-end
runtime acceptance: Cursor and Pi 0.99.0+ were not installed on this check
machine (installed Pi 0.84.4 predates MCP), and `kiro-cli` live hook firing
was not exercised. Later/other versions may differ.

## Claude Code

```bash
claude plugin marketplace add Parslee-ai/car-releases
claude plugin install car@car
```

Start a new session. `/plugin` lists `car@car`; `/mcp` shows CAR's servers only
when runtime prerequisites are met. The [Claude guide](https://car.parslee.ai/CLAUDE-CODE.html)
covers updates, removal and switching an existing local marketplace deliberately.

With mods enabled in Claude Code, run `/car-fleet-job <job-id>` to see the
recorded device, dispatch route and outcome for a build or test from its
originating CAR daemon. The pane identifies Cargo jobs and, on daemons that
support them, Python, Node.js, Go, .NET and Swift verification suites.
For Cargo tests the pane distinguishes a successful command from a confirmed
test pass. Older receipts may lack execution evidence. For pending work the pane shows the current attempt's supervision
and last available launch checkpoint. A change of worker process or a missing
supervisor leaves the result unconfirmed. **Refresh** reads the same receipt
again. The mod uses
`car fleet job-status`, so use a CAR release with that command.

## Codex

```bash
codex plugin marketplace add Parslee-ai/car-releases
codex plugin add car@car
codex plugin list
```

The Codex index is `.agents/plugins/marketplace.json`; it selects
`plugins/car/.codex-plugin/plugin.json`, `skills/`, `.mcp.json` and
`hooks/codex.json`. Start a new session and inspect `/hooks` before relying on
trusted lifecycle hooks. This is manual marketplace distribution, not a claim
that CAR is in OpenAI's public plugin directory or that that directory accepts
lifecycle hooks. Existing marketplace names may conflict: inspect your existing
`car` source before deliberately changing it; do not remove unrelated settings.

## Retrieve the other native packages and snippets

Clone into a new directory (do not clone over an existing checkout):

```bash
git clone https://github.com/Parslee-ai/car-releases.git car-public
cd car-public
```

The following paths are relative to this public checkout. To update a retained
checkout, use `git pull --ff-only`, review the changes, then repeat the native
install or configuration merge for your tool. Do not copy the whole repository
into a tool's configuration directory.

## Antigravity

From that public checkout:

```bash
agy plugin validate ./plugins/antigravity/car --strict
agy plugin install ./plugins/antigravity/car
agy plugin list
```

This installs the native `plugin.json`, `mcp_config.json`, `hooks.json`, two
agents and ten skills. `PreInvocation` is native to this package. There is no
session-exit hook and no asynchronous stop waiter. Installation does not prove
that MCP servers run or that a CAR session has enrolled.

## Grok

```bash
grok plugin marketplace add Parslee-ai/car-releases
grok plugin install car --trust
grok plugin list
```

Inspect the package before passing `--trust`: it approves CAR's hook commands.
The index `.grok-plugin/marketplace.json` selects `plugins/grok/car`. Alternatively,
from the public checkout, install its local package directly:

```bash
grok plugin validate ./plugins/grok/car
grok plugin install ./plugins/grok/car --trust
```

Grok receives three workflow skills, native hooks and MCP configuration, not
Claude's command/subagent set. It does not run CAR's asynchronous stop waiter;
subagents share their parent session identity.

## Muse

From that public checkout:

```bash
muse plugins validate ./plugins/muse/car
muse plugins install ./plugins/muse/car
muse plugins approve car
muse plugins list
```

This installs the native `.muse-plugin/plugin.json` manifest with three
workflow skills, twelve hooks and three MCP servers. Hooks and MCP servers
wait for review until approved, and every update returns changed definitions
to review: run `muse plugins approve car` again after updating. There is no
asynchronous stop waiter, and no per-call identity: sessions prove their
session only. Installation does not prove that MCP servers run or that a CAR
session has enrolled.

## Kimi Code

From that public checkout, enter this in Kimi Code (with its absolute path
substituted):

```text
/plugins install /absolute/path/car-public/plugins/kimi/car
/reload
/plugins info car
```

Kimi Code copies local installations to `$KIMI_CODE_HOME/plugins/managed/car/`
and loads the copied manifest, agents, commands, skills, hooks, and three MCP
servers. Reinstall the package and reload after pulling a new CAR release;
Kimi's plugin commands run inside its terminal UI, so `car update` does not
perform that reinstall. `PreToolUse` applies CAR policy through Kimi Code's
structured permission response. Inbox checks run at prompt submission, after
tools, and at turn completion; the package has no asynchronous idle waiter.
Kimi subagents share the parent session's CAR identity.

## Configuration-only tools: preserve existing settings

Never replace an entire existing settings file with a CAR snippet. Keep other
MCP servers, hook events, entries inside the same event arrays and other settings.
If a CAR server name already exists with different settings, resolve the conflict
explicitly rather than overwriting it. Keep JSON at its documented nesting level.

The helper below merges into a **new** `<target>.car-merged` file. It never writes
the existing target and refuses an existing output or a conflicting server/version.
Use Node.js with strict JSON files; JSON-with-comments settings need your editor's
JSONC merge instead. After inspecting the new file locally, use your editor to
apply it to the target. Keep a private backup; settings may contain credentials.
Do not share the merged file or paste its contents into an issue.

Set `MODE`, `SNIPPET` and `TARGET` from one tool section below, then run this
complete block. The `hooks` mode merges outer `hooks` at the same level, never
`hooks.hooks`. Identical hook entries are not added twice.

```bash
node - "$MODE" "$SNIPPET" "$TARGET" <<'JS'
// BEGIN CONFIG_MERGE
const fs = require('node:fs');
const [mode, snippet, target] = process.argv.slice(2);
if (!['mcp', 'hooks', 'kiro-hooks'].includes(mode) || !target) throw new Error('mode, snippet and target required');
const object = value => value && typeof value === 'object' && !Array.isArray(value);
const incoming = JSON.parse(fs.readFileSync(snippet, 'utf8'));
const current = fs.existsSync(target) ? JSON.parse(fs.readFileSync(target, 'utf8')) : {};
if (!object(current) || !object(incoming)) throw new Error('settings must be objects');
const key = mode === 'mcp' ? 'mcpServers' : 'hooks';
const kiro = mode === 'kiro-hooks';
const valid = kiro ? Array.isArray : object;
if (!valid(incoming[key]) || (current[key] !== undefined && !valid(current[key]))) {
  throw new Error('unexpected settings shape at ' + key);
}
const merged = { ...current, [key]: kiro ? [...(current[key] || [])] : { ...(current[key] || {}) } };
if (kiro) {
  for (const entry of incoming.hooks) {
    const previous = merged.hooks.find(old => old.name === entry.name);
    if (previous && JSON.stringify(previous) !== JSON.stringify(entry)) throw new Error('hook name conflict: ' + entry.name);
    if (!previous) merged.hooks.push(entry);
  }
}
for (const [name, value] of Object.entries(kiro ? {} : incoming[key])) {
  const previous = merged[key][name];
  if (mode === 'mcp') {
    if (previous !== undefined && JSON.stringify(previous) !== JSON.stringify(value)) {
      throw new Error('existing MCP server conflicts: ' + name);
    }
    merged[key][name] = value;
  } else {
    if (!Array.isArray(value) || (previous !== undefined && !Array.isArray(previous))) {
      throw new Error('hook event must hold an array: ' + name);
    }
    const entries = [...(previous || [])];
    for (const entry of value) {
      if (!entries.some(old => JSON.stringify(old) === JSON.stringify(entry))) entries.push(entry);
    }
    merged[key][name] = entries;
  }
}
if (incoming.version !== undefined) {
  if (current.version !== undefined && current.version !== incoming.version) throw new Error('version conflict');
  merged.version = incoming.version;
}
fs.mkdirSync(require('node:path').dirname(target), { recursive: true });
fs.writeFileSync(target + '.car-merged', JSON.stringify(merged, null, 2) + '\n', { flag: 'wx', mode: 0o600 });
console.log('Wrote a review candidate; original settings unchanged.');
// END CONFIG_MERGE
JS
```

Target paths below are project-scoped. Run from the project where you want CAR;
replace `/absolute/path/car-public` with your public checkout path.

### Kiro

MCP merge (the helper preserves other entries within `mcpServers`):

```bash
MODE=mcp
SNIPPET=/absolute/path/car-public/plugins/kiro/car/mcp.json
TARGET=.kiro/settings/mcp.json
```

For hooks, use the same helper with these values. It preserves the existing
`hooks` array and refuses a conflicting hook name or version:

```bash
MODE=kiro-hooks
SNIPPET=/absolute/path/car-public/plugins/kiro/car/hooks/car.json
TARGET=.kiro/hooks/car.json
```

Review/apply the result with `version: "v1"`. Kiro skills under `plugins/kiro/car/skills/` are **reference files**, not a proven
native skills install. This package's placement/schema/host acceptance has not
been verified against a Kiro version. Kiro's policy denial requires exit 2;
there is no CAR stop hold.

### Gemini CLI

The source `car-hooks.json` already contains the outer `hooks` object. Merge it
at settings root, not inside `settings.hooks`:

```bash
MODE=hooks
SNIPPET=/absolute/path/car-public/plugins/gemini/car-hooks.json
TARGET=.gemini/settings.json
```

After reviewing/applying the candidate, the existing documented MCP setup is:

```bash
gemini mcp add car-collaboration car-mcp -- --collaboration
```

That command and its settings scope are **not verified against an installed
Gemini CLI version** here. Check your version's `gemini mcp add --help` and select
its intended project/user scope; preserve existing MCP servers. There is no CAR
Gemini launcher or async idle wake. No native schema/discovery acceptance is claimed.

### Cursor

```bash
MODE=hooks
SNIPPET=/absolute/path/car-public/plugins/cursor/hooks.json
TARGET=.cursor/hooks.json
```

Review/apply the candidate with `version: 1` and camelCase events. Do not point
Cursor at `plugins/car`. Support is hooks-only: policy/board integration, no CAR
Cursor session enrollment, no inbox stop hold and no stop hook. CAR's
`AssistantKind` registry does not enroll Cursor sessions automatically, so
adding `car-mcp --collaboration` without an explicit `CAR_AGENT_ID` will fail
startup self-enrollment. Use plain `car-mcp` if you want stateless CAR tools in
Cursor. Actual host loading of this hooks configuration remains unverified.

## Host apps without full CAR collaboration

### Codex in the ChatGPT desktop app

Desktop ChatGPT sessions using Codex share your local Codex MCP configuration
when pointed at `car-mcp`, so configured CAR MCP tools can be called from that
UI. Desktop has no CLI-style stop hold.

### Codex Desktop opt-in

On macOS, the CAR plugin can notify the current saved Desktop thread when
CAR decides it has new mail. This can start a model turn and consume quota.
It is off by default. Ask that thread to enable CAR Desktop wake. To turn it
off, ask the same thread to stop the listener. The opt-in lasts for this
enrollment, with no login item or global config change.

From inside the target chat, call `collaboration_status` in the current
turn and use its own `agent_id`. From the installed plugin root, run
`python3 -I -B scripts/codex-desktop-wake.py start --session <agent_id>`
as a background process with its standard streams detached. Use the same
script with `status` or `stop` instead of `start --session <agent_id>`.
It needs Python 3.9+, CAR and Codex on PATH, the original CODEX_THREAD_ID
and local Desktop rollout. It declines to start without a recognized status
exchange in that rollout. Never supply another thread's ID. Duplicate
listeners for the same thread or enrollment are refused.

The listener consumes `car peer-inbox-wait --watch` for that enrollment.
It skips existing events at startup and waits for a completed turn before
using `codex queue` with the thread UUID and a fixed mail notice. It does
not forward mail text, select a thread by folder or PID, or use `--resume`.
A queued notice can wait for the Desktop host to pick it up. A queue receipt
alone does not establish that a turn started. Automatic delivery to closed
or unloaded threads is unverified. Check status and opt in again after a
Desktop restart, changed enrollment or failed listener.

### Claude Desktop

Claude Desktop (`Claude.app`) can attach plain `car-mcp` over stdio (or CAR's
HTTP `/mcp` endpoint) for stateless CAR tools (`memory_*`, `verify`,
`simulate`, `equivalent`, `optimize`, `skill_*`, `policy_check`). However,
`car-mcp --collaboration` without `CAR_AGENT_ID` attempts `self_enroll()`, and
`AssistantKind` does not include Claude Desktop, so `--collaboration` fails
self-enrollment there. Claude Desktop also has no CAR plugin lifecycle hooks or
idle wake.

### ChatGPT chat (non-Codex)

Ordinary browser or desktop ChatGPT chat sessions are **not supported** as a
local coding-assistant collaboration seat: they have no local CAR hooks, no repo
worktree binding, and no CAR session enrollment.

## Pi: built-in MCP requires 0.99.0 or later

Pi 0.99.0 documents a built-in stdio MCP client in its
[versioned MCP guide](https://github.com/earendil-works/pi/blob/v0.99.0/packages/coding-agent/docs/mcp.md).
No separate MCP bridge is required for that documented built-in route. Older Pi
versions without that client cannot use these commands; this guide does not
provide a bridge for them. The locally inspected Pi is 0.84.4 and lacks `pi mcp`,
so acceptance on Pi 0.99.0 or later has **not** been exercised here. Documentation
support is not an observed successful CAR installation or enrollment.

On a separately installed Pi 0.99.0 or later, the documented user-scoped setup is:

```bash
pi mcp add car-collaboration -- car-mcp --collaboration
```

This writes `~/.pi/agent/mcp.json`. Add `-l` to write the project's
`.pi/mcp.json`, which Pi reads only after the project is trusted. Preserve other
MCP servers and resolve conflicting `car-collaboration` entries explicitly. A
settings entry using the documented stdio shape is:

```json
{
  "mcpServers": {
    "car-collaboration": {
      "command": "car-mcp",
      "args": ["--collaboration"],
      "env": {"CAR_INVOKED_BY": "pi"}
    }
  }
}
```

Pi's guide documents `/reload` or a new session to activate changed settings.
It also documents `pi mcp list` as a connection check: it starts enabled servers,
so it is not merely an offline configuration validator. Neither activation nor
that connection check was performed here. MCP tools use `codemode` exposure by
default; the versioned guide describes `direct` exposure when appropriate.
CAR ships no Pi hook extension. Native acceptance, CAR runtime execution and
Pi enrollment remain unproven; only the versioned setup contract is documented.

## Updates and reporting problems

Native packages and snippets refresh through CAR's normal release documentation
publisher from an explicit reviewed file inventory. Retrieving these public
files does not itself change host settings. CAR runtime releases may separately
reconcile supported assistant configuration, including the Kiro updater described
in [its package guide](https://github.com/Parslee-ai/car-releases/blob/main/plugins/kiro/car/README.md).
For manual setup, repeat a reviewed merge after updates and keep unrelated settings. Uninstall through the host's plugin manager, or remove only the CAR
entries you added for configuration-only tools. Report the tool version, command,
and error in the [public tracker](https://github.com/Parslee-ai/car-releases/issues),
without credentials or personal configuration.

{% endraw %}
