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

| Tool | Distribution | Limits |
|---|---|---|
| Claude Code | Native marketplace and plugin | See the [Claude guide](https://car.parslee.ai/CLAUDE-CODE.md); requires 2.1.295 or newer for fail-closed collaboration startup. |
| Codex | Native marketplace; shared CAR skills/MCP plus Codex hooks | Requires a CLI exposing `codex plugin`; hooks may require trust in `/hooks`. |
| Antigravity | Native local-directory plugin | Requires `agy plugin`; no CAR auto-install is implied. |
| Grok | Native marketplace and plugin | Requires `grok plugin`; idle notifications do not start turns. |
| Muse | Native local-directory plugin | Requires `muse plugins`; hooks and MCP servers wait for approval after every update. |
| Kiro | MCP/hook configuration, reference skills | Native discovery/schema acceptance and skill placement are not verified. |
| Gemini CLI | Hooks configuration and MCP command | Native discovery/schema acceptance are not verified; no CAR-native extension. |
| Cursor | Native hooks configuration only | Native discovery/schema acceptance are not verified; no CAR session enrollment or stop hold. |
| Pi | Built-in stdio MCP setup documented for Pi 0.99.0 or later | Installed Pi 0.84.4 predates MCP support; newer-version native acceptance/enrollment not exercised. No CAR Pi hook extension. |

Version observations during preparation: Claude Code 2.1.334, Codex 0.174.0,
Antigravity 1.5.24 and Grok 1.0.70 expose the commands below. Command availability
alone is not successful installation. Kiro/Gemini were unavailable for native
checks. Configuration merge tests do not prove host loading, hook execution,
MCP registration or runtime compatibility. The installed Cursor host has not
been exercised for loading these hooks. Later/other versions may differ.

## Claude Code

```bash
claude plugin marketplace add Parslee-ai/car-releases
claude plugin install car@car
```

Start a new session. `/plugin` lists `car@car`; `/mcp` shows CAR's servers only
when runtime prerequisites are met. The [Claude guide](https://car.parslee.ai/CLAUDE-CODE.md)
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
Cursor session enrollment, no inbox stop hold and no stop hook. Actual host
loading of this configuration remains unverified.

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
