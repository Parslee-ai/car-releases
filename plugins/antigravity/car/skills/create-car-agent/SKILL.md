{% raw %}
---
name: create-car-agent
description: >-
  Create, validate, and register a working AI agent that runs on the Common Agent
  Runtime (CAR). Use this whenever the user wants to "build a CAR agent", "make an
  agent on CAR", "create a car-runtime agent", "scaffold an agent", "spin up an
  agent that <does X>", or otherwise asks for an autonomous agent backed by the
  Common Agent Runtime — even if they don't say the word "CAR". It interviews for
  any missing details (language, name, goal, tools, trigger), states the intended
  behavior and the outcome scenarios for confirmation BEFORE building, scaffolds an
  agent that delegates all runtime concerns (inference, memory, verification, policy,
  the agent loop, lifecycle) to CAR, writes outcome scenarios, runs them, and
  self-heals until they pass, registers the agent so it appears in the CarHost.app
  dashboard/menubar, and prints a quickstart. Do NOT use this for editing the CAR
  runtime source itself, for non-CAR agent frameworks, or for one-off inference calls.
---

# Create a CAR Agent

Build a single, working agent on top of the **Common Agent Runtime (CAR)**. CAR's
thesis is *"models propose; the runtime validates and executes."* Your job with this
skill is to produce the **agent-specific parts only** — identity, domain tools, and
the goal — and let CAR own everything else. The agent you produce will be **validated
against outcome scenarios** and **registered so it shows in the CarHost.app
dashboard/menubar**.

Read `references/car-provides.md` first if you are unsure what counts as "agent logic"
versus "a CAR feature you must not re-implement." The one-line rule: **if CAR already
does it, call it — don't rebuild it.**

## The seven steps

Follow these in order. Steps 1–2 are a gate: **do not write any agent code until the
user has confirmed the intent and scenarios in Step 2.**

Throughout, `<skill>` means this skill's own directory (the folder containing this
`SKILL.md`). Expand it to an absolute path before running any `python3 <skill>/scripts/…`
command.

### Step 1 — Understand the request and fill the gaps

Before selecting tools, inspect CAR's generated capability index:

- Read https://car.parslee.ai/CAPABILITIES.md and use
  https://car.parslee.ai/capabilities.json as the machine-readable capability manifest.
- Against an installed CAR, run `car capabilities`; use
  `car capabilities --json` when machine-readable output is useful.
- Consult https://car.parslee.ai/CAR_AGENT_AUTHORING_GUIDE.md, especially
  **“Your First Single Agent (Node & Python)”** and
  **“Capability Catalog, Cheat Sheet & Next Steps.”**

List the capability groups relevant to the requested agent before deciding what
agent-specific code remains. Show the index and make a judgment; do not invent a
keyword-overlap warning or infer that a capability is absent because names differ.

Then extract what the user already told you and ask **only** for the slots that are
still missing or ambiguous. Use the `AskUserQuestion` tool for the choices; keep it
to one batch. The required slots:

| Slot | What to determine | Default if user is indifferent |
|------|-------------------|-------------------------------|
| **Goal** | One sentence: what the agent accomplishes per invocation. | (must be explicit — ask) |
| **Language** | `node` or `python` — which CAR binding to target. | ask; no default |
| **Agent name + id** | Display name + a filename-safe id (`[A-Za-z0-9-_.]`). | derive id from the goal |
| **Tools** | The 1–4 domain actions the agent needs (e.g. `read_file`, `http_get`, `send_email`). Each becomes a tool the model may call. | infer from the goal, confirm |
| **Trigger** | One-shot (`--task`), standing/interval, or manual-start from the dashboard. | one-shot + manual start |
| **Guardrails** | Any hard limits (paths it must not touch, domains to deny). Becomes a CAR **policy**, not a prompt rule. | none, but offer |
| **Model** | Leave to CAR's router unless the user names one. | router default |

Do not ask about memory, context assembly, verification, retries, or the loop — those
are CAR's, not the user's, decisions.

### Step 2 — State the intent and the scenarios, then STOP for confirmation

Before building, write back to the user, clearly:

1. **Believed intent** — 2–4 sentences restating what you will build, in plain
   language, including the language, the tools, the trigger, and any guardrail.
2. **Relevant CAR capability groups** — name the groups from the generated index
   that the build will consume rather than reimplement.
3. **Outcome scenarios** — the concrete tests the agent must pass, as a short list.
   Each scenario is a `{ goal, expected outcome }` pair phrased in terms a human can
   judge. Cover: the happy path, at least one edge/empty case, and one guardrail/refusal
   case if a guardrail exists. See `references/outcome-scenarios.md` for how these map
   onto CAR's `AgentOutcome` / `OutcomeStatus`.

Then ask the user to confirm or correct. **Wait for confirmation — do not call any
scaffolding or file-writing tool (Step 3 onward) until the user has replied.** This is the
cheapest place to catch a misunderstanding — a wrong intent here wastes the whole build.

### Step 3 — Scaffold the agent (agent parts only)

1. **Pick a working directory** for the new agent. Default to `./<agent-id>/` under the
   user's current working directory; ask only if that's clearly wrong. Never scaffold the
   agent inside the CAR repo's source tree, and never under `/tmp` or another scratch dir
   (the registration path needs a persistent absolute location).
2. **Ensure the runtime is available.** Run `python3 <skill>/scripts/ensure_daemon.py`
   (it calls `capabilities.list` through the installed `car_runtime` package at
   `CAR_DAEMON_URL` / `ws://127.0.0.1:9100/`). If the daemon is down, tell the
   user how to start it (`references/cli-and-daemon.md`) and pause — the agent cannot run
   inference, register, or be validated without it.
3. **Copy the small entry template** for the chosen language from
   `assets/templates/<lang>/` into the agent directory (`agent.mjs` plus
   `package.json` for Node; `agent.py` for Python).

   **Packaged loop dependency:**
   Node imports `main` from `car-runtime/agent-loop`; Python imports `main` from
   `car_runtime.agent_loop`. Never copy a loop file into the generated project.
4. **Fill in the agent file.** Replace the marked blocks:
   - `IDENTITY` — the system prompt: who the agent is, its authority, when to call
     `finish`. Keep it tight and behavioral.
   - `TOOLS` + `TOOL_SCHEMAS` — implement each domain tool. This is the **only real code
     you write.** Each tool is a small function `(params) -> result`. Keep side effects
     honest and minimal.
   - `POLICIES` — translate each guardrail into a declarative CAR policy
     (`deny_tool`, `deny_tool_param`, …). Do **not** enforce guardrails with prompt text.
   - For Node, also keep `package.json`; install the binding with `npm install`.
     For Python, install with `pip install car-runtime`. Both templates include a
     callable package-client example (`daemonCall` / `daemon_call` plus a generated
     typed wrapper); never add a WebSocket dependency or socket loop to the scaffold.

   Read `references/agent-loop.md` before editing so you understand the packaged
   loop's real binding API (`inferTrackedWithRequest`, `verifyProposal`,
   `executeProposal` / `submit_proposal`, the `tool_call → action` glue, and eight
   `OutcomeStatus` variants). The installed package implements all of it; the
   project declares only identity, tools, and policy. Upgrading `car-runtime`
   upgrades the loop without a harness-sync commit.

### Step 4 — Write the outcome scenarios as a file

Write `scenarios.json` in the agent directory using the schema in
`references/outcome-scenarios.md` (start from `assets/templates/scenarios.example.json`).
Each entry: `{ "id", "goal", "expect": { "status", ... } }`. These are the same
scenarios you confirmed in Step 2 — now machine-checkable. Cover happy path, an
edge/empty case, and any guardrail case.

### Step 5 — Validate and self-heal until green

First verify that the scaffold is synchronized to the installed, versioned loop
rather than a copied harness, then run the scenarios:

```bash
python3 <skill>/scripts/check_harness_sync.py --agent-dir <dir> --lang <node|python>
python3 <skill>/scripts/run_scenarios.py --agent-dir <dir> --lang <node|python>
```

The scenario runner performs the same harness-sync check before every run, then
invokes the agent once per scenario (`<agent> --task "<goal>" --json`). This means
the scenarios exercise the package export that the agent imports. It reads the
printed `AgentOutcome` and checks it against `expect`. For each failure:

1. Read the failing scenario's captured transcript/outcome the runner saved under
   `<dir>/.scenario-runs/`.
2. Diagnose: is it the **tool implementation** (wrong/empty output), the **identity**
   (model not calling `finish`, wrong tool choice), a **policy** firing when it
   shouldn't (or not firing when it should), or the **scenario expectation** itself
   being wrong? Fix the agent file (or, if genuinely wrong, the scenario — and tell the
   user you changed it and why).
3. Re-run. Repeat until every scenario passes or you've made **5 self-heal passes without
   reducing the number of failing scenarios** — at which point stop and report exactly what
   is still failing and your best hypothesis, rather than thrashing.

Do not register or hand off a red agent. Treat "all scenarios green" as the definition
of done for the build.

### Step 6 — Register the agent (dashboard/menubar visibility)

Once green, register it with the running daemon so it appears in CarHost.app's
**Dashboard → Agents** and **Settings → Agents** tabs:

```bash
python3 <skill>/scripts/car_register.py \
  --id <agent-id> --name "<Agent Name>" \
  --lang <node|python> --entry <abs-path-to-agent.mjs|agent.py> \
  --cwd <abs-agent-dir> \
  [--goal "<standing goal>"] [--interval-secs N] [--auto-start] \
  [--secret <ENV_NAME>]... [--work-context '<json>']
```

- `--secret NAME` (repeatable) declares an environment variable the daemon fills
  from CAR's secret store when it starts the agent. Only the name is sent. Upsert
  replaces the whole spec, so re-registering without `--secret` clears the secrets
  declared before.
- `--work-context '{"api_base": ..., "account_id": ..., "organization_id": ...}'`
  names the account or org the agent works for (`organization_id` is left out for a
  personal agent). The daemon checks it against the signed-in account or org. Read
  the values from `auth.organizations`, `auth.default_context.get` or
  `auth.resolve_context`. **It is fixed at the agent's first registration**: a later
  registration that omits it keeps it, and one that changes it (or adds one to an
  agent registered without it) is refused. An agent meant for an org's collaboration
  surface must be registered with it from the start, or re-created under a new id.

This calls the daemon's `agents.upsert` (the same method CarHost's Settings → Agents
form uses), which mints the per-agent token, validates the spec, and persists
`~/.car/agents/<id>/manifest.toml`. Read `references/lifecycle-and-menubar.md` for exactly what makes
an agent appear — the short version: **the agent's `~/.car/agents/<id>/manifest.toml` + a running
daemon is sufficient; it shows as `stopped` until started.** Use `--auto-start` only if
the user wants it to launch on daemon boot. The macOS **menu-bar tray itself does not
list agents** — direct the user to the Dashboard/Settings Agents tab.

Confirm registration by listing: `car ls` (or `car ls --json`).

**Starting, stopping, restarting, installing or uninstalling an agent needs the user.** `car start` / `stop` / `restart` / `install` / `uninstall` present CAR's host key only after a person at a terminal answers yes. Run from an agent's shell (Claude Code, Codex: no terminal) or with `--yes`, they never present it, so a CAR with a host key refuses them. Don't run them yourself: ask the user to use Start / Stop in CarHost → Agents, or to run the command in their own terminal and answer yes.

### Step 7 — Print the quickstart

Finish by giving the user a copy-pasteable quickstart, tailored to their agent. It must
include: how to run it once, how to start/stop/inspect it as a managed agent, where to
see it in CarHost, and how to tail its logs. Use this shape:

```markdown
## <Agent Name> — quickstart

Run once (ad-hoc):
  cd <agent-dir>
  <node agent.mjs | python agent.py> --task "<example goal>"

Manage as a supervised agent (shows in CarHost → Dashboard/Settings → Agents).
Start / stop / restart ask "with CAR's permission? [y/N]": run them in your own
terminal, or use Start / Stop in CarHost → Agents.
  car ls                      # list; confirm "<agent-id>" is present
  car start <agent-id>        # launch it
  car tail-log <agent-id> -n 50
  car stop <agent-id>
  car restart <agent-id>

See it in the UI:
  Open CarHost.app → Dashboard → Agents (or Settings → Agents). The menu-bar
  tray shows daemon status; the agent list lives in those windows.

Re-run the scenario suite anytime:
  python3 <skill>/scripts/run_scenarios.py --agent-dir <dir> --lang <lang>
```

## Hard rules

- **No overlap with CAR.** Never hand-roll inference HTTP calls, a memory/context
  store, a retry/verification layer, a DAG executor, or a process supervisor inside the
  agent. Each of those is a CAR feature — call it. `references/car-provides.md` is the
  contract.
- **Guardrails are policies, not prose.** A "don't read `/etc`" rule must be a
  `deny_tool_param` policy enforced in the runtime, because a prompt rule is advisory and
  a policy is enforced before the tool callback fires.
- **Verify before execute, every turn.** The harness already calls `verifyProposal`
  before `executeProposal`; do not bypass it.
- **The daemon is required (v0.8+).** The bindings are thin WebSocket clients to one
  `car-server`. Inference, registration, and validation all fail fast if it is down.
- **Don't register a failing agent.** Step 6 happens only after Step 5 is green.
- **Absolute, executable entry path for registration.** The supervisor rejects relative
  paths and anything under `/tmp`, `/private/tmp`, `/var/tmp`, `/dev/shm`. The register
  script uses the `interpreter` sugar (`node`/`python`) so you pass the script as an
  arg and let the daemon resolve the interpreter on `$PATH`.

## Reference map

Read these as needed — don't load them all up front.

| File | Read it when |
|------|--------------|
| https://car.parslee.ai/CAPABILITIES.md + https://car.parslee.ai/capabilities.json | Published human and machine-readable capability index; identify groups before designing tools. |
| https://car.parslee.ai/CAR_AGENT_AUTHORING_GUIDE.md | Public authoring context and deeper capability/API guidance. |
| `references/car-provides.md` | Deciding what is "agent logic" vs a CAR feature (the no-overlap contract). |
| `references/agent-loop.md` | Filling in the agent file — the real loop APIs, the `tool_call→action` glue, `OutcomeStatus`. |
| `references/outcome-scenarios.md` | Writing `scenarios.json` and grading outcomes. |
| `references/lifecycle-and-menubar.md` | Registering the agent and understanding CarHost visibility. |
| `references/cli-and-daemon.md` | Starting/health-checking the daemon and the `car` lifecycle verbs. |

| Asset / script | Purpose |
|----------------|---------|
| `assets/templates/node/` | Node declarative entry: `agent.mjs` imports `car-runtime/agent-loop`; `package.json` pins the package dependency. |
| `assets/templates/python/` | Python declarative entry: `agent.py` imports `car_runtime.agent_loop`. |
| `assets/templates/scenarios.example.json` | Starting point for `scenarios.json`. |
| `scripts/ensure_daemon.py` | Check the daemon through `car_runtime`'s generated `capabilities_list` wrapper. |
| `scripts/car_register.py` | Package `HostClient.agents_upsert` → make the agent visible in CarHost; `--secret` declares store-filled env vars, `--work-context` fixes the owning account/org. |
| `scripts/check_harness_sync.py` | Reject copied loops and prove the installed package exports the loop imported by the entry. |
| `scripts/run_scenarios.py` | Run the harness-sync check, then scenarios against the agent and report pass/fail. |

## Collaboration workflows

An agent registered with an organization work context (`--work-context`) asks a
person in that org by posting in a collaboration it is in with `collab.message`
(`ask` set to the person) and waiting for the answer with `collab.wait`. A board
`ask` from an org-bound agent does not reach the person; its refusal names this
route. For an approval from its owner it calls `host.request_approval`, which is
accepted only when the agent's owner is the operator of the CAR that supervises
it, and otherwise refused naming the same collaboration route.

For authorized peer coordination and bounded task/Git handoffs, read
`car-collaboration`. For membership, device trust, worker consent, or shared-skill
publication, read `car-team-admin`. These workflow skills do not grant runtime
authority; discover the deployed context and capability contracts before routing
organization work.

{% endraw %}
