{% raw %}
# CAR CLI reference

> **Generated file — do not hand-edit below the task map.** Produced by
> `scripts/gen-cli-docs.sh` from `car --help` / `car help <command>` on car
> 0.86.0 (2027-01-01). Every subcommand the installed binary reports is
> below; a new subcommand cannot ship without appearing here the next time
> this script runs. To regenerate: `bash scripts/gen-cli-docs.sh`.
>
> 115 top-level commands, 383 nested subcommands
> (one level deep) — counted from the live binary at generation time, not
> typed by hand.

## Finding your way around

`car` is one binary with 115 subcommands spanning several different jobs:
running the built-in agent, coding, local model management, OS integrations,
and installing other people's agents on your machine. This map groups the
commands people actually reach for; the full alphabetical reference with every
flag follows below.

A release-lab build appends its compile-time identity to version output, for
example `car 0.57.0 (build 20261008-7fdc72e)`. The `car-server`,
`car-host`, and `car-mcp` binaries report the same ID. Ordinary builds
without `CAR_BUILD_ID` keep the shorter `name version` form.

### Run an agent

- [`car do`](#car-do) — the general-purpose CAR Assistant. No goal opens an
  interactive REPL; with a goal it runs once and prints the result. Ships
  wired with files, a real shell, web access, and durable memory; runs
  sandbox-first (a hardened Docker container) unless you pass `--local`.
- [`car board`](#car-board) — fullscreen supervision board for coder
  sessions: attach to a run's history, confirm its outcome contract, answer
  its questions, approve its diff.
- [`car agent`](#car-agent) — build and run in-daemon agents from
  plain-language descriptions; nothing extra to install.
- [`car build`](#car-build) — build a runnable workflow from a
  natural-language goal.

### Code

Run `car code` in a repository to open a conversation. Ask questions or describe
a change, then use `/build` to draft an editable task and review its checks.
`/help` shows controls, `/sessions` opens coding session history (`d` returns
to the conversation), and `/quit` exits. Running tasks survive closing the
terminal. Resume a saved discussion with `car code --resume <discussion-id>`
from the same repository; the exit summary prints its id. An explicit
task or execution flags such as `--engine` select the single-task flow.
Delivered revisions remain available as the base for follow-up conversation tasks.

- [`car code`](#car-code) — built-in coding agent: state an intent, confirm
  the verifiable outcome contract, and CAR delivers it in an isolated git
  worktree (natively or via an installed frontier CLI). Apply reviewed results
  to your checkout, preserving HEAD and the staged index, or explicitly request
  `--delivery branch` to publish a result branch.
- [`car code-task`](#car-code-task) — run a coder session headlessly and in
  this process, driving to a green outcome contract and delivering a PR.
- [`car coder-ab`](#car-coder-ab) — A/B-test CAR's coder against an external
  agent (Codex / Claude Code) over a corpus, and grow that corpus from git
  history.

### Models and media

- [`car setup`](#car-setup) — detect hardware, recommend, and install the
  right model for this machine. Interactive walkthrough with no flags.
- [`car models`](#car-models) — manage local inference models: list, pull,
  remove, benchmark, route, and more (see the subcommand table below).
- [`car infer`](#car-infer) — run text generation with a local model.
- [`car image`](#car-image) / [`car video`](#car-video) — generate an
  image or video with a local MLX model.
- [`car speech`](#car-speech) — manage the CAR speech runtime, health
  checks, and smoke tests.
- [`car embed`](#car-embed) — generate embeddings for text.
- [`car reason`](#car-reason) — reason about code: diagnose, suggest fixes,
  explain.

### Memory and skills

- [`car skills`](#car-skills) — manage learned skills (SkillRL-inspired).
- [`car dream`](#car-dream) — run memory consolidation ("dream") — prune,
  GC, embed, evolve.
- [`car eval`](#car-eval) — evaluate agent improvement from stored
  trajectories.

### Auth and accounts

- [`car auth`](#car-auth) — Parslee account authentication for CAR
  cloud-backed features (`login`, `status`, `logout`, `orgs`,
  `switch-org`, `accounts`, `switch-account`).
- [`car parslee`](#car-parslee) — Parslee platform capabilities for the
  signed-in account (requires `car auth login`).
- [`car keys`](#car-keys) — store cloud-provider API keys in the OS
  keychain, so a native-app user never sets an environment variable.
- [`car secrets`](#car-secrets) — OS-native secret store (Keychain /
  Credential Manager / Secret Service); aliased `secret`.
- [`car keychain`](#car-keychain) — OS keychain integration.
- [`car identity`](#car-identity) — show or change the name your assistant
  answers to, in conversation, in the host apps, and as its voice wake word.

### Install and supervise contributed agents

- [`car install`](#car-install) — install a contributed agent, from a local
  directory or a registry reference.
- [`car ls`](#car-ls) — list every installed contributed agent (long alias
  `agents`).
- [`car inspect`](#car-inspect) — inspect a single installed agent: on-disk
  manifest plus the supervisor's current status.
- [`car start`](#car-start) / [`car stop`](#car-stop) /
  [`car restart`](#car-restart) — control a supervised, installed agent.
- [`car tail-log`](#car-tail-log) — tail an installed agent's captured
  stdout/stderr (long alias `logs`).
- [`car uninstall`](#car-uninstall) — uninstall a contributed agent
  (idempotent).
- [`car registry`](#car-registry) — registry tooling: `digest` a manifest,
  `validate` a registry directory, or print the canonical `schema`.
- [`car publish`](#car-publish) — publish a contributed agent to the
  registry (signs, stages, opens a PR).

### OS integrations

`car` reaches into the OS for accounts, calendar, contacts, mail, messages,
notes, reminders, photos, bookmarks, files, wearable health data, and browser
bookmarks, plus the permission preflight that gates them and voiceprint
enrollment. Most of these are cross-platform (TCC on macOS, WAM/Credential
Manager on Windows, GOA/xdg-desktop-portal on Linux, per the command's own
`--help`); `car notes`, `car reminders`, and `car photos` are macOS-only —
each says so in its own description below:
[`car accounts`](#car-accounts), [`car cal`](#car-cal),
[`car contacts`](#car-contacts), [`car mail`](#car-mail),
[`car messages`](#car-messages), [`car notes`](#car-notes),
[`car reminders`](#car-reminders), [`car photos`](#car-photos),
[`car bookmarks`](#car-bookmarks), [`car files`](#car-files),
[`car health`](#car-health), [`car permissions`](#car-permissions),
[`car voice`](#car-voice).

### Diagnose an install

- [`car doctor`](#car-doctor) — diagnose (and optionally repair) a CAR
  install: corrupt model weights, unparseable `~/.car` state files, version
  skew, leftover files from a previous install. Runs against the local
  filesystem only — no daemon required.
- [`car update`](#car-update) — update the locally-installed `car` CLI and
  its sibling `car-server` daemon to the latest release (or a pinned
  version), in place, reconciling drift between update channels.
- [`car purge`](#car-purge) — remove this install's own state under
  `~/.car` and reap OS-level schedules CAR installed, for a clean slate
  before reinstalling.
- [`car onboard`](#car-onboard) — onboarding readiness: what's set up and
  what's still pending (headless equivalent of the CarHost setup wizard).
- [`car approvals`](#car-approvals) — the default posture for what agents
  may do without asking (CLI counterpart to CarHost's Approvals settings).
- [`car info`](#car-info) — show runtime info.

### Runtime internals

Lower-level commands mostly useful when embedding CAR or debugging the
runtime itself: [`car daemon`](#car-daemon) (start the daemon server),
[`car verify`](#car-verify) / [`car simulate`](#car-simulate) /
[`car optimize`](#car-optimize) (static proposal verification — see
[SPEC.md](./SPEC.md)), [`car replay`](#car-replay) (replay an event journal
and show reconstructed state), [`car policy-check-hook`](#car-policy-check-hook)
(evaluate a host's proposed tool call against `.car/policies/` for that
host's hook decision envelope), [`car ui`](#car-ui) (open the browser
dashboard served by the daemon), [`car project`](#car-project) (manage
CAR-managed, git-backed workspaces), [`car init`](#car-init) (initialize a
`.car/` project directory), [`car browse`](#car-browse) (browser
automation through the runtime), [`car schedule`](#car-schedule) (schedule
commands on a cadence via launchd / cron / schtasks).

---

## All commands

| Command | Description |
|---|---|
| [`car collab`](#car-collab) | Manage collaborations and close your own asks |
| [`car swarm`](#car-swarm) | Read and post to a collaboration's championship swarm: your participant view, your onboarding packet, one record, or (for a person) the observer view |
| [`car beads`](#car-beads) | Git-backed work beads across enrolled repositories |
| [`car info`](#car-info) | Show runtime and live machine state |
| [`car conversation`](#car-conversation) | Inspect the owner's current question, waiting asks, and answer attributions |
| [`car capabilities`](#car-capabilities) | Print the deterministic CAR capability manifest |
| [`car ui`](#car-ui) | Sign a browser in to the daemon's dashboard with a one-time link |
| [`car evaluate-contract`](#car-evaluate-contract) | Evaluate a pinned outcome contract without a model, coding loop, or delivery |
| [`car verify`](#car-verify) | Statically verify a proposal |
| [`car simulate`](#car-simulate) | Simulate a proposal's state effects without executing |
| [`car optimize`](#car-optimize) | Optimize a proposal (remove phantom dependencies) |
| [`car replay`](#car-replay) | Replay an event journal and show reconstructed state |
| [`car run-cancel`](#car-run-cancel) | Cancel one active CAR run and print its deterministic durable receipt |
| [`car tools`](#car-tools) | Invoke CAR's built-in runtime tools directly, in-process and without a daemon |
| [`car code-task`](#car-code-task) | Run a coder session headlessly and IN THIS PROCESS: derive or accept an outcome contract, work in a git worktree until the runtime's own re-run of that contract is green, then deliver the result as a pull request |
| [`car coder-ab`](#car-coder-ab) | A/B-test CAR's coder against an external agent (Codex / Claude Code) over a corpus, and grow that corpus from git history — the productionized dogfooding loop (docs/proposals/coder-ab-dogfood.md) |
| [`car coder`](#car-coder) | Manage CarCoder repository trust and inspect retained native sessions |
| [`car coder-overlays`](#car-coder-overlays) | Show the approved harness overlays — system-prompt and tool-description text applied through `evolution.run` — that every native coder session starts with, or clear them. Nothing removes an applied overlay on its own; `--clear` is how one is taken out of force. Reads the local coder state directory; no daemon needed |
| [`car keys`](#car-keys) | Store cloud-provider API keys in CAR's secret store, so a native-app user never sets an environment variable (docs/proposals/native-secrets-no-env.md). Runtime reads process env first, then the secret store |
| [`car sync`](#car-sync) | Multi-device sync through Parslee |
| [`car heal`](#car-heal) | See and run the daemon's heal: it watches CAR for defects, repairs them in CAR's source, merges the fix within a daily budget, and checks the defect is gone on the build that contains it |
| [`car audit`](#car-audit) | Export the owner's record of what each agent did and who approved it |
| [`car backup`](#car-backup) | Create, verify, and restore encrypted backups of CAR state |
| [`car scout`](#car-scout) | The owner's cross-collaboration scouts: what they watch, what they opened, and how often you were glad they did |
| [`car ledger`](#car-ledger) | Review and grade the owner's decision ledger |
| [`car lifecycle`](#car-lifecycle) | Manage lifecycle units and inspect live or cached hosts |
| [`car notify`](#car-notify) | Show a notification on this computer, with a local page to open on click |
| [`car needs`](#car-needs) | Ask a question that waits for an answer: open, show and list needs |
| [`car paid-inference`](#car-paid-inference) | Whether `car do` may use paid Parslee inference without asking a person first, when no local model, free route or subscription can run a task |
| [`car daemon`](#car-daemon) | Start CAR's background service. On a Mac with the CAR app installed, this opens the app if CAR isn't running, waits until CAR is ready, then exits. Without the app, or with `--port`, `CAR_HOME` or a `CAR_DAEMON_URL` of your own, it runs `car-server` here until you stop it |
| [`car concierge`](#car-concierge) | Your local models' concierge: what each model is doing, what it would change and what it did on its own. Without a subcommand, prints the facts (no model involved) |
| [`car models`](#car-models) | Manage local inference models |
| [`car setup`](#car-setup) | Set up the right model for this machine — detect hardware, recommend, and install. Run with no flags for an interactive walkthrough |
| [`car speech`](#car-speech) | Manage CAR speech runtime, health checks, and smoke tests |
| [`car infer`](#car-infer) | Run text generation through the inference router |
| [`car image`](#car-image) | Generate an image with a local MLX model |
| [`car spatial`](#car-spatial) | Discover spatial models and reconstruct 3D assets locally |
| [`car video`](#car-video) | Generate a video with a local MLX model |
| [`car embed`](#car-embed) | Generate embeddings for text |
| [`car skills`](#car-skills) | Manage learned skills (SkillRL-inspired) |
| [`car statusline`](#car-statusline) | One line for the harness status bar: CAR plus ready board items and asks waiting on you. Prints nothing without a daemon, and always exits 0 |
| [`car reason`](#car-reason) | Reason about code: diagnose, suggest fixes, explain |
| [`car eval`](#car-eval) | Evaluate agent improvement from stored trajectories |
| [`car identity`](#car-identity) | Show or change the name your assistant answers to — in conversation, in the host apps, and as its voice wake word |
| [`car init`](#car-init) | Initialize a .car/ project directory for team-shared configuration |
| [`car doctor`](#car-doctor) | Diagnose (and optionally repair) a CAR install: corrupt model weights, unparseable `~/.car` state files, version skew, and leftover files from a previous install. Runs entirely against the local filesystem — no daemon required, so it works even when `car-server` won't start |
| [`car feedback`](#car-feedback) | Report a problem to Parslee. Captures a redacted diagnostic bundle (your description, health and model counts, OS, and a version stamp) into the local outbox at `~/.car/feedback-outbox` — nothing is uploaded by this command; CAR tries to send a report saved while signed in to Parslee in the background, and `car feedback --list` shows whether it went. One saved signed out stays on this computer for `--export`. Works with the daemon down, like `car doctor`. macOS and Windows; Linux needs its own leak-path audit first |
| [`car update`](#car-update) | Update the locally-installed `car` CLI and its sibling `car-server` daemon to the latest release (or `--version <X.Y.Z>`), in place — or ask a running CarHost to check its configured feed when bundled. CarHost follows the selected channel and cannot pin a version. Supervised agents use Agent Permissions for car_update. Codex sessions can use the car_update collaboration tool. macOS may require a password. Reconciles the drift that otherwise builds up when one channel updates and another doesn't (e.g. CarHost.app auto-updates its bundled daemon via Sparkle but leaves the `/usr/local/bin/car` CLI behind). The npm/PyPI `car-runtime` client packages are separate — this command never touches them; `car doctor` reports which of your agents have drifted, and prints the exact command per environment. Both remedies pin: `npm install car-runtime@<version>` (`npm update` CANNOT cross a 0.x minor — npm reads `^0.41.0` as `>=0.41.0 <0.42.0`, so it is a no-op) and `<venv>/bin/python -m pip install -U car-runtime==<version>` (a bare `-U` can be silently defeated by the consumer's own pin, and the wrong interpreter installs into an environment that does not hold the stale wheel). On macOS it also creates the `car-mcp` link beside a `car` that links into CarHost.app (or replaces a dangling / wrong-bundle one): Sparkle never re-runs the package postinstall, so an install that predates `car-mcp` lacks it. It also re-pins the CAR plugin in Claude Code and Codex to the release now installed, when that plugin's marketplace already follows Parslee-ai/car (or points at a folder that no longer exists); a marketplace on your own checkout or fork is reported, never replaced. Exits with an error when an agent's `car-runtime` could not be updated. When `car` came with the CAR app, exit status 0 means the app was asked and answered, not that an update is installed: finish it in the CAR window |
| [`car purge`](#car-purge) | Remove this CAR install's own state under `~/.car` (config, logs, managed models, binaries) and reap any OS-level schedules CAR installed — for a clean slate before a reinstall. On macOS this also clears CarHost.app's user-level state and resets its privacy (TCC) permissions, so a reinstall really does re-run permission onboarding. NEVER touches the shared HuggingFace model cache (other tools use it); managed models are symlinks into it, so only the links are removed, not the multi-GB blobs. (To uninstall a single contributed agent instead, use `car uninstall <id>`.) |
| [`car code`](#car-code) | Open a coding conversation in your repository. Ask questions, plan a change, or describe work to implement; review the checks and edits, then keep iterating in the same conversation |
| [`car board`](#car-board) | Fullscreen supervision board for coder sessions — one screen for every run on this host, whoever started it (`car code`, CarHost, milo, another board). Attach to a run's full history, confirm its outcome contract, answer its questions, approve its diff, or scope work in a repo-grounded discussion first. It shows and acts on every run, authenticating with CAR's local host key; a board launched by an agent cannot. Closing the board never stops a run |
| [`car do`](#car-do) | CAR Assistant: a general-purpose agent that works out of the box |
| [`car policy-check-hook`](#car-policy-check-hook) | Evaluate a host's proposed tool call against `.car/policies/` and answer on stdout with that host's hook decision envelope |
| [`car peer-inbox-hook`](#car-peer-inbox-hook) | Tell a running Claude Code session that colleagues' messages wait for it. Wired by the CAR plugin as a Claude Code hook (after a prompt or a tool call, and before stopping); reads the count `car claude`'s collaboration server keeps. Prints nothing outside a `car claude` session, and always exits 0 |
| [`car peer-inbox-wait`](#car-peer-inbox-wait) | Wait for idle wake decisions on an enrolled session's `<pending>.wake` record |
| [`car board-hook`](#car-board-hook) | Brief a coding-assistant session from the shared work board. Wired by the CAR plugin as a Claude Code hook: at session start it adds the briefing (at most 30 lines), and on each prompt a line when items on the current branch changed. Prints nothing without a daemon, and always exits 0 |
| [`car collab-goal-hook`](#car-collab-goal-hook) | Keep a coding-assistant session working on its collaborations' goals. Wired by the CAR plugin as a Claude Code and Codex hook: before a stop, while a goal is not achieved and something there waits on this session, it holds the stop with what to do (`collab.goal.next`), and holds again only when that work differs from the last list it held on or the empty list it last saw, however many prompts arrive, and at most a few times between prompts; at session start and on each prompt it adds a line saying what waits. At session start it also adds one line for each chartered championship swarm the session takes part in: counts from its onboarding packet and a pointer at `collab_swarm`. Prints nothing outside an enrolled session or without a daemon, and always exits 0 |
| [`car session-end-hook`](#car-session-end-hook) | Take a coding-assistant session out of every CAR collaboration it is a member of when it ends. Wired by the CAR plugin as the Claude Code and Codex `SessionEnd` hook: it leaves each collaboration as that session only, so its person and their other sessions stay members. Claude Code's `/clear` and `/resume` keep the session running and leave nothing. Acts only for the session enrolled under the assistant that fired the hook, prints nothing, gives up after a few seconds, and always exits 0 |
| [`car session-signal-hook`](#car-session-signal-hook) | Record that a coding-assistant session is waiting on its person: a permission prompt or a question. Wired by the CAR plugin as Claude Code's `PermissionRequest` and `Notification` hooks and `PreToolUse` for `AskUserQuestion`, so CarHost can show the session as waiting on you. Records a tool name at most, prints nothing, decides nothing, and always exits 0 |
| [`car session-permission-hook`](#car-session-permission-hook) | Let the person answer a coding session's permission prompt from CarHost or their phone. Wired by the CAR plugin as its own Claude Code `PermissionRequest` hook group: the prompt stays answerable at the keyboard, and after a pause CAR raises it as an approval. Prints the person's decision when they answer through CAR, and nothing otherwise |
| [`car subagent-seat-hook`](#car-subagent-seat-hook) | Give each subagent of a coding-assistant session its own CAR identity. Wired by the CAR plugin as a Claude Code hook: before a collaboration tool call it records, under the call's id, who is making it (the session or one of its subagents), which tool and which arguments, and the collaboration server serves the call only on that record; a call it did not vouch for is refused there. When a subagent stops it removes that subagent's identity. Prints nothing on stdout. Exits 2, which blocks the call, when it cannot read the event it was handed; otherwise exits 0 |
| [`car delegate-hook`](#car-delegate-hook) | Keep a delegated-work record for each Claude Code subagent. Wired by the CAR plugin as Claude Code's `SubagentStart` and `SubagentStop` hooks: a start records the subagent as running under its session, a stop records it done with its last message. CarHost and `machine.sessions` show the record under the session. Prints nothing and always exits 0 |
| [`car worktree`](#car-worktree) | Lease a warm git worktree from this repo's pool instead of creating one per task (acquire, release, status, reclaim, remove, clean, and `hook` for the CAR Claude Code plugin). Off until the repo commits .car/worktree-pool.toml with `enabled = true` |
| [`car acp`](#car-acp) | Drive Agent Client Protocol agents (Grok, Kiro, any ACP registry agent) with CAR deciding their permission requests |
| [`car project`](#car-project) | Manage CAR-managed projects (a named, git-backed workspace CAR creates for you — no repo to pick) |
| [`car parslee`](#car-parslee) | Parslee platform capabilities for the signed-in account (requires `car auth login`) |
| [`car org`](#car-org) | Organization administration: create an organization, manage settings, members, roles, and invitations through CAR |
| [`car agent`](#car-agent) | Build and run in-daemon agents from plain-language descriptions. An agent runs inside CAR — nothing to install |
| [`car build`](#car-build) | Build a runnable workflow from a natural-language goal |
| [`car dream`](#car-dream) | Run memory consolidation ("dream") — prune, GC, embed, evolve |
| [`car browse`](#car-browse) | Browser automation — drive Chromium through the CAR runtime |
| [`car secrets`](#car-secrets) | OS-native secret store — Keychain / Credential Manager / Secret Service. Aliased as `secret` (singular) for backward compatibility |
| [`car auth`](#car-auth) | Parslee account authentication for CAR cloud-backed features |
| [`car permissions`](#car-permissions) | OS permission preflight — TCC / Windows Privacy / xdg-desktop-portal |
| [`car voice`](#car-voice) | Voiceprint enrollment — teach CAR your voice so it knows who's speaking (the owner drives commands; other voices are context). Proxies the daemon's `voice.*` surface |
| [`car onboard`](#car-onboard) | Onboarding readiness — what's set up and what's still pending (the headless equivalent of the CarHost setup wizard) |
| [`car approvals`](#car-approvals) | Agent approval policy — the default posture for what agents may do without asking. Proxies the daemon's `agent_permissions.*` surface (the CLI counterpart to the CarHost "Approvals" settings / onboarding step) |
| [`car lattice`](#car-lattice) | The CAR Lattice: agents, coding sessions, and people on this daemon that find each other by capability. Register yourself as a human node, see what is being asked of you, and answer it. Uses the local host credential, so it acts as this machine's operator |
| [`car accounts`](#car-accounts) | OS-native account discovery — Internet Accounts / WAM / GOA |
| [`car cal`](#car-cal) | OS-native Calendar integration |
| [`car contacts`](#car-contacts) | OS-native Contacts integration |
| [`car mail`](#car-mail) | OS-native Mail integration |
| [`car messages`](#car-messages) | OS-native Messages integration |
| [`car notes`](#car-notes) | macOS Notes integration |
| [`car reminders`](#car-reminders) | macOS Reminders integration |
| [`car photos`](#car-photos) | macOS Photos integration |
| [`car bookmarks`](#car-bookmarks) | Browser bookmark integration |
| [`car files`](#car-files) | Account-backed file locations |
| [`car keychain`](#car-keychain) | OS keychain integration |
| [`car health`](#car-health) | Wearable / activity data (HealthKit + Fitbit/Garmin/Oura/etc.) |
| [`car install`](#car-install) | Install a contributed agent — from a local directory OR a registry reference (Parslee-ai/car#182 phases 4 + 5) |
| [`car ls`](#car-ls) | List every installed contributed agent (Parslee-ai/car#182 phase 4). Calls the daemon's `agents.list` and renders the result. Long alias: `agents` |
| [`car spend`](#car-spend) | Spend on model calls made through CAR. `car spend <agent>` prints one agent's spend this hour, today and this month beside its declared caps, when it is at budget and until when, and its cap history (the daemon's `spend.status`); inside a supervised agent's environment (`CAR_AGENT_ID` / `CAR_AGENT_TOKEN` set) the agent may be left out and the agent's own is printed. `car spend --all` prints every principal's spend today, over the last 7 days and this month (the daemon's `spend.costs`): agents, workers, labels, the operator and CAR's own background work. Only calls routed through CAR are counted |
| [`car inspect`](#car-inspect) | Inspect a single installed agent (Parslee-ai/car#182 phase 4). Shows the on-disk manifest plus the supervisor's current status. Resolves unqualified names to the highest installed semver per the contributed-agents proposal |
| [`car start`](#car-start) | Start an installed contributed agent |
| [`car stop`](#car-stop) | Stop an installed contributed agent |
| [`car restart`](#car-restart) | Restart an installed contributed agent |
| [`car tail-log`](#car-tail-log) | Tail the most recent stdout/stderr lines captured from a supervised agent (Parslee-ai/car#231 §5.2). Calls the daemon's `agents.tail_log`. Closes the DX gap where the daemon captured logs to `~/.car/logs/` (`%USERPROFILE%\.car\logs\` on Windows) but offered no CLI surface to read them. Long alias: `logs` |
| [`car uninstall`](#car-uninstall) | Uninstall a contributed agent (Parslee-ai/car#182 phase 4). Stops the running child if any, removes the manifest from `~/.car/agents/<id>/`, and reaps the legacy `agents.json` entry. Idempotent. Exits with an error when the agent is gone but some of what it left could not be removed |
| [`car telemetry`](#car-telemetry) | Execution-data collection: see what is collected and what would be sent, turn it off or on, delete or export it, and rate runs |
| [`car job`](#car-job) | Start a command that keeps running after this shell ends, and read, wait for, follow, cancel or purge it from any later shell (macOS and Linux) |
| [`car schedule`](#car-schedule) | Schedule commands to run on a cadence (launchd / cron / schtasks) |
| [`car connectors`](#car-connectors) | Register local MCP servers as connectors and enable their tools |
| [`car registry`](#car-registry) | Registry tooling for the contributed-agents registry (Parslee-ai/car#182 phase 5): `digest` a manifest, or `validate` a registry directory (the CI gate run by Parslee-ai/car-agent-registry) |
| [`car fleet`](#car-fleet) | What every CAR instance you can reach can do — agents, capabilities and models across the fleet — and whether this machine takes coding subtasks farmed out by peers (`car fleet enroll`). Needs a running daemon |
| [`car harness`](#car-harness) | Per-harness preferences: what CAR may do inside each coding assistant. Reads come from this machine's config; `set` goes through the daemon so your other machines converge on the same values over sync |
| [`car machine`](#car-machine) | What coding sessions left on this machine: Docker containers, volumes, images, build cache and builders, the Docker VM's host memory, and orphaned processes, each attributed to the session that made it or marked unattributed. Needs a running daemon (`car doctor` shows a summary without one) |
| [`car mp`](#car-mp) | Multiplayer development: a work item moves Build → Improve → Polish through different developers before it merges, each stage a coder session on its owner's machine with the engine they choose. Needs a running daemon and a shared git remote |
| [`car sessions`](#car-sessions) | Claude Code and Codex sessions on this machine: `status` lists their age, idle time, context, compactions and spend; `settings` shows the sessions.toml limits and launch options that apply to one; `relaunch` starts a dead session again from its saved launch spec. `delete` removes a saved CAR session or chat |
| [`car work`](#car-work) | The history of one piece of work across sessions, assistants and heal attempts: `show <ref>` prints its card (wall clock, agent execution, time waiting on you, agents, machines, timeline, verified), `list` the work sessions were linked to recently. Reads transcripts into the work-pattern store and the forge with gh or az; writes only the store |
| [`car report`](#car-report) | The daily operating report: `day` prints one day's coverage, agent execution, concurrency, human attention, verified and blocked work, overnight progress and cost per landed change, then what deserves attention today with its evidence, and scores yesterday's recommendations. Reads transcripts into the work-pattern store and the board through the running daemon; writes the store and today's recommendations, nothing else |
| [`car claude`](#car-claude) | Start Claude Code as a CAR-supervised collaboration session. Enrolls a per-session agent bound to the work context `car auth resolve` names for this directory, hands its identity to the CAR plugin's collaboration tools, runs `claude` in this terminal, and removes the agent when it exits. Arguments after `--` go to `claude`. Needs a running daemon. Launch options and the reset point come from sessions.toml (`car sessions settings --explain`); with none set, the `claude` command line is unchanged |
| [`car codex`](#car-codex) | Start Codex CLI as a CAR-supervised collaboration session in this directory. Enrols a session agent, installs session-only collaboration and policy hooks, injects the daemon brief, and removes the agent on exit. Needs a running daemon. Arguments after `--` go to `codex`. The reset point comes from sessions.toml; with none set, the `codex` command line is unchanged |
| [`car publish`](#car-publish) | Publish a contributed agent to the registry (Parslee-ai/car#182 phase 5). Reads a local agent's `manifest.toml`, signs it for `--audience public` (ed25519 key at `$CAR_PUBLISH_KEY_PATH`), stages it at the versioned `agents/<namespace>/<name>/<version>/` path, updates `index.json` + the README catalog, re-runs the EXACT `car registry validate` CI gate locally, and opens a PR against the registry repo. Aborts (no PR) on a missing signing key or a validation failure |
| [`car help`](#car-help) | Print this message or the help of the given subcommand(s) |

---

## Command reference

Full `--help` output for every command, generated directly from the binary.

### car collab

```text
```

#### car collab end

```text
End a collaboration you created, notifying and detaching its agents

Usage: car collab end [OPTIONS] <COLLABORATION>

Arguments:
  <COLLABORATION>

Options:
      --org <ORG>
  -h, --help       Print help
```

#### car collab close-asks

```text
Resolve or withdraw your own asks, returning one send receipt per entry

Usage: car collab close-asks <--resolved <RESOLVED>...|--withdrawn <WITHDRAWN>...> <COLLABORATION>

Arguments:
  <COLLABORATION>

Options:
      --resolved <RESOLVED>...
      --withdrawn <WITHDRAWN>...
  -h, --help                      Print help
```

#### car collab review-asks

```text
Inspect local personal room questions or preview evidence-backed reviews. Never replies

Usage: car collab review-asks [OPTIONS] --org <ORG> --account <ACCOUNT>

Options:
      --org <ORG>
      --account <ACCOUNT>
      --changes <CHANGES>
      --apply              Persist the reviewed changes on this device
  -h, --help               Print help
```

#### car collab pr-asks

```text
List your own asks whose typed terms cite a pull request, and whether each has settled. It reads
only: it posts nothing and closes nothing

Usage: car collab pr-asks <PR>

Arguments:
  <PR>  The pull request: owner/repo#N or a GitHub pull URL

Options:
  -h, --help  Print help
```

#### car collab start

```text
Start a collaboration; --visibility open lists it in your organization's directory

Usage: car collab start [OPTIONS] <TITLE>

Arguments:
  <TITLE>

Options:
      --member <MEMBERS>         A name from collab who to invite; repeat for more
      --purpose <PURPOSE>        What the room is for, up to 2000 characters; an open room is listed
      with it
      --visibility <VISIBILITY>  [default: invite_only] [possible values: open, invite_only]
      --org <ORG>
      --client-id <CLIENT_ID>    Send the same id again when you didn't see the answer; it never
      starts a second room
      --json
  -h, --help                     Print help
```

#### car collab post

```text
Post a message into a collaboration's shared thread

Usage: car collab post [OPTIONS] <COLLABORATION> <BODY>

Arguments:
  <COLLABORATION>
  <BODY>

Options:
      --org <ORG>
      --client-id <CLIENT_ID>  Send the same id again when you didn't see the answer; it never posts
      twice
      --json
  -h, --help                   Print help
```

#### car collab conversation

```text
Show recent room posts without marking them read

Usage: car collab conversation [OPTIONS] <COLLABORATION>

Arguments:
  <COLLABORATION>

Options:
      --org <ORG>
      --limit <LIMIT>
      --before <BEFORE>  The next cursor from the previous page
      --json
  -h, --help             Print help
```

#### car collab who

```text
List people, agents and sessions you can invite by name

Usage: car collab who [OPTIONS]

Options:
      --org <ORG>
      --json
  -h, --help       Print help
```

#### car collab directory

```text
List the rooms open to your organization, and whether you are in each

Usage: car collab directory [OPTIONS]

Options:
      --org <ORG>
      --json
  -h, --help       Print help
```

#### car collab join

```text
Join a room open to your organization; a member's CAR admits you with its full history

Usage: car collab join [OPTIONS] <COLLABORATION>

Arguments:
  <COLLABORATION>

Options:
      --org <ORG>
      --wait <WAIT>  Wait this many seconds for a member device to admit you
      --json
  -h, --help         Print help
```

#### car collab visibility

```text
Open a room you started to your organization, or make it invite-only

Usage: car collab visibility [OPTIONS] <COLLABORATION> <VISIBILITY>

Arguments:
  <COLLABORATION>
  <VISIBILITY>     [possible values: open, invite_only]

Options:
      --org <ORG>
      --json
  -h, --help       Print help
```

#### car collab add-agent

```text
Add a live coding agent (Codex, Claude Code, ...) to a room as your teammate

Usage: car collab add-agent [OPTIONS] --org <ORG> --room <ROOM> --harness <HARNESS> --workspace
<WORKSPACE>

Options:
      --org <ORG>
      --room <ROOM>
      --harness <HARNESS>      codex, claude-code, gemini, grok, kiro, antigravity or car
      --workspace <WORKSPACE>
      --prompt <PROMPT>        What you want the agent to do first
      --model <MODEL>
      --name <NAME>
      --client-id <CLIENT_ID>  Send the same id again when you didn't see the answer; it never
      starts a second one
      --json
  -h, --help                   Print help
```

#### car collab add-runner

```text
Add a Task Runner that runs up to N contract-backed tasks with car do, then retires

Usage: car collab add-runner [OPTIONS] --org <ORG> --room <ROOM> --model <MODEL> --slots <SLOTS>

Options:
      --org <ORG>
      --room <ROOM>
      --model <MODEL>              A car do route or subscription:codex:MODEL or
      subscription:claude-code:MODEL
      --slots <SLOTS>              How many tasks it runs before it retires
      --workspace <WORKSPACE>      A folder it works in; leave it out for a runner that delivers
      only artifacts and replies
      --capability <CAPABILITIES>
      --pull                       Also take tasks you queue in the room with dispatch --runner next
      --name <NAME>
      --client-id <CLIENT_ID>      Send the same id again when you didn't see the answer; it never
      starts a second one
      --json
  -h, --help                       Print help
```

#### car collab dispatch

```text
Dispatch a task to a Task Runner: intent, verifiable outcomes and a delivery format

Usage: car collab dispatch [OPTIONS] --runner <RUNNER> --intent <INTENT> --delivery <DELIVERY>
<COLLABORATION>

Arguments:
  <COLLABORATION>

Options:
      --runner <RUNNER>        Runner id, auto to compare local subscription runners in this room,
      or next to queue it for your next free runner
      --model <MODEL>          Require this exact runner model
      --client-id <CLIENT_ID>  Stable UUID for this task, including retries
      --intent <INTENT>
      --outcome <OUTCOMES>     DESCRIPTION=SHELL CHECK, repeatable
      --delivery <DELIVERY>
      --needs <NEEDS>          With --runner next: a capability the runner must declare, repeatable
      --priority <PRIORITY>    [possible values: normal, blocking]
      --org <ORG>
  -h, --help                   Print help
```

#### car collab brief

```text
Print a room's onboarding brief: its runners and the rules for sharing them

Usage: car collab brief [OPTIONS] <COLLABORATION>

Arguments:
  <COLLABORATION>

Options:
      --org <ORG>
      --json
  -h, --help       Print help
```

#### car collab seats

```text
List the room agents and Task Runners this computer started

Usage: car collab seats [OPTIONS]

Options:
      --room <ROOM>
  -h, --help         Print help
```

#### car collab stop-seat

```text
Stop a room agent or Task Runner this computer started; its seat stays

Usage: car collab stop-seat [OPTIONS] <SEAT>

Arguments:
  <SEAT>

Options:
      --json
  -h, --help  Print help
```

#### car collab resume-seat

```text
Start a stopped room agent or Task Runner again in the same seat

Usage: car collab resume-seat [OPTIONS] <SEAT>

Arguments:
  <SEAT>

Options:
      --json
  -h, --help  Print help
```

### car swarm

```text
Read and post to a collaboration's championship swarm: your participant view, your onboarding
packet, one record, or (for a person) the observer view

Usage: car swarm <COMMAND>

Commands:
  view     Show your participant view of a collaboration's swarm: mission, goals, artifacts, cases,
  lessons, gaps and signals
  onboard  Show your onboarding packet: mission, required reading, goals, lessons, artifacts, open
  challenges and what changed while you were away
  post     Post one swarm record, tagged by `kind`; the daemon checks it and folds it against your
  view before posting
  observe  Show the observer projection: work measures, failure-mode signals, recurrence,
  recruitment and capability. For a person in their own terminal only
  export   Write a collaboration's swarm history as an evaluation episode for car-swarm-eval: the
  constitution and every opened record in a time window. For a person in their own terminal only
  help     Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car swarm view

```text
Show your participant view of a collaboration's swarm: mission, goals, artifacts, cases, lessons,
gaps and signals

Usage: car swarm view [OPTIONS] <COLLABORATION>

Arguments:
  <COLLABORATION>  The collaboration's handle, as collab list shows it

Options:
      --org <ORG>  The organization the collaboration belongs to
      --json       Print the daemon's reply as JSON
  -h, --help       Print help
```

#### car swarm onboard

```text
Show your onboarding packet: mission, required reading, goals, lessons, artifacts, open challenges
and what changed while you were away

Usage: car swarm onboard [OPTIONS] <COLLABORATION>

Arguments:
  <COLLABORATION>  The collaboration's handle, as collab list shows it

Options:
      --scope <SCOPE>  A work scope you are joining for; ranks the lessons shown. Repeat for several
      --org <ORG>      The organization the collaboration belongs to
      --json           Print the daemon's reply as JSON
  -h, --help           Print help
```

#### car swarm post

```text
Post one swarm record, tagged by `kind`; the daemon checks it and folds it against your view before
posting

Usage: car swarm post [OPTIONS] <--json <RECORD>|--file <PATH>> <COLLABORATION>

Arguments:
  <COLLABORATION>  The collaboration's handle, as collab list shows it

Options:
      --json <RECORD>  The record as a JSON object
      --file <PATH>    A file holding the record as a JSON object; - reads standard input
      --org <ORG>      The organization the collaboration belongs to
  -h, --help           Print help

To decide an escalated case: --json
'{"kind":"respond","challenge":"<case>","response":"<why>","ruling":"uphold"}' (or "dismiss")
```

#### car swarm observe

```text
Show the observer projection: work measures, failure-mode signals, recurrence, recruitment and
capability. For a person in their own terminal only

Usage: car swarm observe [OPTIONS] <COLLABORATION>

Arguments:
  <COLLABORATION>  The collaboration's handle, as collab list shows it

Options:
      --org <ORG>  The organization the collaboration belongs to
      --json       Print the daemon's reply as JSON
  -h, --help       Print help
```

#### car swarm export

```text
Write a collaboration's swarm history as an evaluation episode for car-swarm-eval: the constitution
and every opened record in a time window. For a person in their own terminal only

Usage: car swarm export [OPTIONS] --out <PATH> <COLLABORATION>

Arguments:
  <COLLABORATION>  The collaboration's handle, as collab list shows it

Options:
      --out <PATH>     Where to write the episode JSON
      --since-ms <MS>  Only records ordered at or after this time, in milliseconds since the epoch
      --until-ms <MS>  Only records ordered at or before this time; also the episode's end. Defaults
      to now
      --org <ORG>      The organization the collaboration belongs to
  -h, --help           Print help
```

### car beads

```text
Git-backed work beads across enrolled repositories

Usage: car beads <COMMAND>

Commands:
  index         Enroll repositories and designate the root agent
  enrollment    Show the currently enrolled repositories and root agent
  enroll        Add one repository without replacing other enrolled repositories or root agent
  unenroll      Remove one enrolled repository without changing other repositories or root agent
  rebuild       Replace the derived index by reading every enrolled repository
  list          List indexed work, with optional filters
  get           Show a bead and its source file
  create-root   Create a root citing a project ISA claim
  create-child  Create a child in a factory's owned subtree
  accept        Take ownership, declaring the required touch cadence in milliseconds
  touch         Record a touch by the current owner
  handoff       Transfer the same root, keeping its requester and id
  bind-factory  Bind a factory to project-scoped ISA claims (host authority)
  stale         List owned work whose declared touch cadence was missed
  events        Read refusal events for ledger consumers
  help          Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car beads index

```text
Enroll repositories and designate the root agent

Usage: car beads index --repos <REPOS> --root-agent <ROOT_AGENT>

Options:
      --repos <REPOS>            JSON array of {project,path} repository roots
      --root-agent <ROOT_AGENT>
  -h, --help                     Print help
```

#### car beads enrollment

```text
Show the currently enrolled repositories and root agent

Usage: car beads enrollment

Options:
  -h, --help  Print help
```

#### car beads enroll

```text
Add one repository without replacing other enrolled repositories or root agent

Usage: car beads enroll [OPTIONS] --project <PROJECT> --path <PATH>

Options:
      --project <PROJECT>
      --path <PATH>
      --root-agent <ROOT_AGENT>
  -h, --help                     Print help
```

#### car beads unenroll

```text
Remove one enrolled repository without changing other repositories or root agent

Usage: car beads unenroll <PROJECT>

Arguments:
  <PROJECT>

Options:
  -h, --help  Print help
```

#### car beads rebuild

```text
Replace the derived index by reading every enrolled repository

Usage: car beads rebuild [OPTIONS]

Options:
      --offline                    Rebuild in this process, with no daemon running, from this CAR
      home's local journal (a scratch `CAR_HOME`, say)
      --journal-dir <JOURNAL_DIR>  The daemon's `--journal-dir`, if it was given one. Default: `<CAR
      home>/journals`
  -h, --help                       Print help
```

#### car beads list

```text
List indexed work, with optional filters

Usage: car beads list [OPTIONS]

Options:
      --project <PROJECT>
      --owner <OWNER>
      --roots-only
  -h, --help               Print help
```

#### car beads get

```text
Show a bead and its source file

Usage: car beads get <ID>

Arguments:
  <ID>

Options:
  -h, --help  Print help
```

#### car beads create-root

```text
Create a root citing a project ISA claim

Usage: car beads create-root [OPTIONS] --project <PROJECT> --id <ID> --title <TITLE> --claim <CLAIM>

Options:
      --project <PROJECT>
      --id <ID>
      --title <TITLE>
      --claim <CLAIM>
      --operations
  -h, --help               Print help
```

#### car beads create-child

```text
Create a child in a factory's owned subtree

Usage: car beads create-child --project <PROJECT> --id <ID> --title <TITLE> --claim <CLAIM> --parent
<PARENT>

Options:
      --project <PROJECT>
      --id <ID>
      --title <TITLE>
      --claim <CLAIM>
      --parent <PARENT>
  -h, --help               Print help
```

#### car beads accept

```text
Take ownership, declaring the required touch cadence in milliseconds

Usage: car beads accept --touch-cadence-ms <TOUCH_CADENCE_MS> <ID>

Arguments:
  <ID>

Options:
      --touch-cadence-ms <TOUCH_CADENCE_MS>
  -h, --help                                 Print help
```

#### car beads touch

```text
Record a touch by the current owner

Usage: car beads touch <ID>

Arguments:
  <ID>

Options:
  -h, --help  Print help
```

#### car beads handoff

```text
Transfer the same root, keeping its requester and id

Usage: car beads handoff --owner <OWNER> --touch-cadence-ms <TOUCH_CADENCE_MS> <ID>

Arguments:
  <ID>

Options:
      --owner <OWNER>
      --touch-cadence-ms <TOUCH_CADENCE_MS>
  -h, --help                                 Print help
```

#### car beads bind-factory

```text
Bind a factory to project-scoped ISA claims (host authority)

Usage: car beads bind-factory --factory <FACTORY> --claims <CLAIMS>

Options:
      --factory <FACTORY>
      --claims <CLAIMS>    JSON array of {project,claim}
  -h, --help               Print help
```

#### car beads stale

```text
List owned work whose declared touch cadence was missed

Usage: car beads stale

Options:
  -h, --help  Print help
```

#### car beads events

```text
Read refusal events for ledger consumers

Usage: car beads events

Options:
  -h, --help  Print help
```

### car info

```text
Show runtime and live machine state

Usage: car info [OPTIONS]

Options:
      --json  Emit machine-readable JSON
  -h, --help  Print help
```

### car conversation

```text
Inspect the owner's current question, waiting asks, and answer attributions

Usage: car conversation [OPTIONS]

Options:
      --withdraw-notice <WITHDRAW_NOTICE>
          Withdraw a held notice before a delivery has been reserved
      --raised-at-ms <RAISED_AT_MS>
          Match the exact original time of the held notice
      --json
          Emit the full floor or withdrawal receipt as JSON
  -h, --help
          Print help
```

### car capabilities

```text
Print the deterministic CAR capability manifest

Usage: car capabilities [OPTIONS]

Options:
      --json         Emit machine-readable JSON
      --md           Emit generated Markdown (the default)
      --role <ROLE>  Print exactly the daemon method names assigned to this caller role [possible
      values: agent, owner, operator, operator_only, host]
  -h, --help         Print help
```

### car ui

```text
Sign a browser in to the daemon's dashboard with a one-time link

Asks the running daemon `CAR_DAEMON_URL` names (on `--port` when given) for a link to its own
dashboard and prints it, `http://<daemon host>:<dashboard port>/#login=<code>`; with no daemon
answering it mints nothing. On macOS and Windows it also opens the link in the browser; on Linux it
only prints it, because a browser opener would carry the code in its command line, which every user
on the machine can read. The link works once, within 10 minutes. Through an ssh tunnel, change the
port in the link to the tunnel's local port.

Usage: car ui [OPTIONS]

Options:
  -p, --port <PORT>
          Daemon WS port; the daemon reports its own dashboard address. Replaces only the port: the
          host and scheme stay those of `CAR_DAEMON_URL`, else ws://127.0.0.1, and the port defaults
          to `CAR_DAEMON_URL`'s, else 9100

      --sign-out
          Sign every browser out of the dashboard instead

  -h, --help
          Print help (see a summary with '-h')
```

### car evaluate-contract

```text
Evaluate a pinned outcome contract without a model, coding loop, or delivery

Usage: car evaluate-contract [OPTIONS] --repo <REPO> --contract-file <CONTRACT_FILE>
--expected-commit <EXPECTED_COMMIT> --expected-contract-sha256 <EXPECTED_CONTRACT_SHA256>
--evidence-dir <EVIDENCE_DIR> --max-check-timeout-secs <MAX_CHECK_TIMEOUT_SECS>

Options:
      --repo <REPO>
          Clean repository whose checks run. Ignored and untracked inputs are refused
      --contract-file <CONTRACT_FILE>
          Operator-supplied OutcomeContract JSON (raw bytes are pinned)
      --expected-commit <EXPECTED_COMMIT>
          Exact full Git commit object ID, not a movable ref
      --expected-contract-sha256 <EXPECTED_CONTRACT_SHA256>
          SHA-256 of the exact contract-file bytes
      --evidence-dir <EVIDENCE_DIR>
          New directory outside the repository; must not already exist
      --max-check-timeout-secs <MAX_CHECK_TIMEOUT_SECS>
          Positive wall-clock ceiling for each check
      --container-runtime <CONTAINER_RUNTIME>
          Trusted absolute OCI runtime executable. Requires an exact cached image
      --container-image <CONTAINER_IMAGE>
          Exact cached Linux image ID (sha256:...), selected by the verifier host
  -h, --help
          Print help
```

### car verify

```text
Statically verify a proposal

Usage: car verify [OPTIONS] <PROPOSAL>

Arguments:
  <PROPOSAL>  Path to proposal JSON file

Options:
      --state <STATE>  Path to initial state JSON file
      --tools <TOOLS>  Comma-separated tool names
  -h, --help           Print help
```

### car simulate

```text
Simulate a proposal's state effects without executing

Usage: car simulate [OPTIONS] <PROPOSAL>

Arguments:
  <PROPOSAL>  Path to proposal JSON file

Options:
      --state <STATE>  Path to initial state JSON file
  -h, --help           Print help
```

### car optimize

```text
Optimize a proposal (remove phantom dependencies)

Usage: car optimize <PROPOSAL>

Arguments:
  <PROPOSAL>  Path to proposal JSON file

Options:
  -h, --help  Print help
```

### car replay

```text
Replay an event journal and show reconstructed state

Usage: car replay <JOURNAL>

Arguments:
  <JOURNAL>  Path to JSONL journal file

Options:
  -h, --help  Print help
```

### car run-cancel

```text
Cancel one active CAR run and print its deterministic durable receipt

Usage: car run-cancel [OPTIONS] --run-id <RUN_ID> --idempotency-key <IDEMPOTENCY_KEY> --reason
<REASON>

Options:
      --run-id <RUN_ID>

      --idempotency-key <IDEMPOTENCY_KEY>

      --reason <REASON>

      --url <URL>
          WebSocket URL of the running car-server daemon. Defaults to `CAR_DAEMON_URL`, else the
          stable daemon at ws://127.0.0.1:9100
      --json

  -h, --help
          Print help
```

### car tools

```text
Invoke CAR's built-in runtime tools directly, in-process and without a daemon

Usage: car tools <COMMAND>

Commands:
  call  Invoke one CAR built-in tool in this process; no daemon is contacted
  help  Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car tools call

```text
Invoke one CAR built-in tool in this process; no daemon is contacted

Usage: car tools call [OPTIONS] <TOOL>

Arguments:
  <TOOL>  Built-in tool name (for example: calculate, read_file, or grep_files)

Options:
      --params-file <PATH>  Read the tool's JSON parameter object from this file
      --params <JSON>       Supply the tool's JSON parameter object inline
  -h, --help                Print help
```

### car code-task

```text
Run a coder session headlessly and IN THIS PROCESS: derive or accept an outcome contract, work in a
git worktree until the runtime's own re-run of that contract is green, then deliver the result as a
pull request.

No daemon is contacted and none needs to be running — this drives `car_server_core::coder` as a
library. `car code` is the interactive twin, and it does go through the daemon.

Usage: car code-task [OPTIONS] --repo <REPO>

Options:
      --repo <REPO>
          Repository to work in (must be a git repo)

      --intent-file <INTENT_FILE>
          File whose contents are the intent. Exactly one of --intent-file/--intent

      --intent <INTENT>
          Inline intent. Exactly one of --intent-file/--intent

      --contract-file <CONTRACT_FILE>
          JSON `OutcomeContract`. When present, contract derivation does not run

      --target-branch <TARGET_BRANCH>
          Stable delivery branch. Required for `--deliver pr`

      --pr-base <PR_BASE>
          PR base branch. Defaults to the repo's default branch

      --body-prefix <BODY_PREFIX>
          Trusted caller-supplied text placed at the start of the pull-request body

      --draft
          Open the pull request as a draft

      --deliver <DELIVER>
          pr | branch | none. Defaults to `pr` when --target-branch is given, else `branch`

          Possible values:
          - pr:     Push the delivery branch and reconcile exactly one pull request for it
          - branch: Create a local `car/coder/<id>` branch in the repo and stop there
          - none:   Verify only. Nothing leaves the worktree

      --model <MODEL>
          Pin the inference model for this session

      --auditor-model <AUDITOR_MODEL>
          Pin the independent audit model for this session

      --max-iterations <MAX_ITERATIONS>
          Set the iteration cap. Zero or an unset configuration gives the native loop 30 rounds.
          Exhaustion ends the run with `budget_exhausted`

      --browser
          Expose the assistant's browser tools for this run. Off by default; calls remain
          policy-gated and appear in the JSONL event stream

      --max-session-wall-secs <MAX_SESSION_WALL_SECS>
          Set an explicit operator session wall-clock cap. The default is unbounded; 0 is unbounded.
          A capped run ends `budget_exhausted`, naming elapsed time and cap

      --max-check-timeout-secs <MAX_CHECK_TIMEOUT_SECS>
          Set an explicit operator cap for one contract check. The default is unbounded. A check
          that reaches the cap is killed and judged red; the model's own `shell` tool keeps its
          separate ceiling regardless

      --silence-window-secs <SILENCE_WINDOW_SECS>
          Stop the run when nothing makes progress for this many seconds (default 900; 0 disables;
          values 1-29 are raised to the 30 s floor). This is the only time-based stop: a check that
          prints nothing for this long is killed and judged red, and a session silent this long ends
          `failed` with `failure_kind: "stalled"`, naming what it was waiting on

      --workspace-dir <WORKSPACE_DIR>
          Explicit workspace location. Reused when it is already a valid worktree

      --keep-workspace
          Keep the workspace on any non-zero exit (and on a green `--deliver none` run, where the
          worktree is the only copy), for the next round to reuse. Native no-progress and iteration
          stops retain unfinished edits automatically

      --transcript <TRANSCRIPT>
          Also mirror the JSONL event stream to this file

      --json
          Emit the JSONL event stream on stdout, one compact object per line

      --local-only
          Run on local models only: every remote dispatch is refused, routing and the auditor choose
          among on-device models, and nothing is spent. For a caller nobody is watching

      --accept-partial-protection
          Start even though part of what a contract check runs could not be resolved, so the builder
          could edit it. Without this flag such a run does not start. Only a person should pass it

  -h, --help
          Print help (see a summary with '-h')
```

### car coder-ab

```text
A/B-test CAR's coder against an external agent (Codex / Claude Code) over a corpus, and grow that
corpus from git history — the productionized dogfooding loop (docs/proposals/coder-ab-dogfood.md)

Usage: car coder-ab <COMMAND>

Commands:
  run           Run the paired A/B over a corpus manifest, verify each arm against the task's own
  contract, and write a JSON report. Exits non-zero when CAR is significantly *behind* the external
  arm (McNemar), so it doubles as a CI regression gate. Needs a running daemon (`car code` routes to
  it)
  rescore       Re-score one delivered attempt without starting a coding session
  ledger        Inspect or validate the append-only replay-attempt ledger
  distill       Contrast CAR's trajectories with the reference arm's (Codex / Claude Code) over a
  finished A/B report, and name candidate behaviors CAR is missing — each with its invariant and the
  cheapest CAR mechanism to try. Reads the arm journals the report points at; no inference, no
  network
  judge-replay  Ask a generative model and Jev (TypeSafe's System One model, through Parslee) the
  same code-review judgment over test-labeled diffs, offline. Build candidates first with
  bench/coder-ab/judge-replay/build_candidates.py; score the output with analyze.py beside it. See
  docs/proposals/system-one-decisions.md
  judge-select  Show a generative model and Jev (through Parslee) a set of candidate diffs for one
  task and ask which to merge, offline. Build sets with bench/coder-ab/judge-replay/build_sets.py;
  score with analyze_sets.py. See docs/proposals/system-one-decisions.md, Experiment 2
  extract       Grow the corpus from a git repo's history: for each recent commit that fixes code
  AND touches a test, materialize the pre-fix (failing) state as a task (parent's source + the
  commit's test), keep only tasks whose test actually fails at that state, and append them to a
  corpus. Best-effort candidate generation for human review
  help          Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car coder-ab run

```text
Run the paired A/B over a corpus manifest, verify each arm against the task's own contract, and
write a JSON report. Exits non-zero when CAR is significantly *behind* the external arm (McNemar),
so it doubles as a CI regression gate. Needs a running daemon (`car code` routes to it)

Usage: car coder-ab run [OPTIONS] --corpus <CORPUS>

Options:
      --corpus <CORPUS>
          Corpus manifest (JSONL of tasks; see bench/coder-ab/README.md)
      --external <EXTERNAL>
          External comparison engine (antigravity | codex | claude-code | gemini). Omit to run
          native-only
      --model <MODEL>
          Pin CAR's arm to a backbone, as a CAR model id (e.g. parslee/reasoning). Backbone choice
          is ~3x the harness spread, so an unpinned run measures the model, not the runtime. NOT
          forwarded to an external arm — a CAR id means nothing to another CLI; use --external-model
          for that arm
      --external-model <EXTERNAL_MODEL>
          Pin the external arm's backbone, in THAT CLI's own id namespace (e.g. gpt-5.5 for `codex
          -m`). Omit and the CLI uses its own configured default — the report then says UNPINNED,
          since the backbone is unverified. For a fair same-backbone A/B pass both flags naming the
          same model (--model parslee/reasoning --external-model gpt-5.5); to measure the cross-tier
          diagonal name different tiers (--model openai/gpt-5.4 --external-model gpt-5.5). Differing
          pins are reported as DIFFERENT PINS and are NOT a harness delta
      --iters <ITERS>
          Native arm's repair-iteration cap per task. Defaults to the coder's unbounded shipping
          default (`0`), so the A/B measures the coder users actually get. A positive value is an
          explicit experiment cap; a run whose losses all end at `iteration N/N` is measuring that
          cap, not the harness. The external arm is not capped by this — it gets its CLI's own
          configuration (the coder passes no turn cap) [default: 0]
      --out-dir <OUT_DIR>
          Directory for the timestamped JSON report [default: bench/results/coder-ab]
      --timeout-secs <TIMEOUT_SECS>
          Optional per-task wall bound (seconds) for the NATIVE arm; when it fires the attempt is a
          scored timeout loss and the daemon session is cancelled with the reason `harness wall
          bound <N>s reached`. Unset by default: the coder's own silence watchdog and no-progress
          stop end a stuck session, and a fixed wall only measures the wall
      --external-timeout-secs <EXTERNAL_TIMEOUT_SECS>
          Optional per-task wall bound (seconds) for the EXTERNAL arm (Codex/Claude Code). Unset by
          default, like `--timeout-secs`: a timeout is a scored loss, so any wall turns a slow
          reference into a CAR win (Claude Code on claude-sonnet-5 needed 338s for a flask task it
          then passed, and a former 300s default scored it as a loss)
      --allow-external-web
          Let the external arm keep its CLI's own web access. Off by default: the external arm runs
          with `car code --isolate-external-network` (no web search or fetch, browser, app
          connectors or MCP servers; shell without network), because on a corpus mined from a
          project's history a reference that can reach the web can read the upstream fix
      --external-api-key-credential
          Let the external arm authenticate with a provider API key from the environment (`car code
          --external-api-key-credential`). Off by default: the arm uses its CLI's own login
      --limit <LIMIT>
          Run at most this many not-yet-scored tasks, then stop (the rest resume on the next run).
          Omit to run all remaining. `--limit 1` runs one task so you can inspect it and fix what it
          surfaces before continuing
      --fresh
          Ignore any existing checkpoint for this corpus and re-score from scratch
      --external-clone <EXTERNAL_CLONE>
          Declare an external clone a corpus row may point into, as key=path (repeatable). Layered
          over the corpus's `external-clones.toml`; a row names a clone only by its key in
          `provenance.external_clone`, never by path, and a clone that holds the bench tree is
          refused
      --report-issues
          File each durable-fix proposal that clears the reporting bar as an issue on --report-repo,
          skipping signatures already open there. Off by default: a measurement run must not open
          issues on a shared tracker as a side effect
      --report-repo <REPORT_REPO>
          Where --report-issues files. The releases repo by default, not the source repo — filing a
          defect report needs no source checkout [default: Parslee-ai/car-releases]
      --fix-ref <FIX_REF>
          Name the CarCoder fix made since this corpus's previous attempt. Cite the ledger entry it
          answers in that PR's body
      --recurrence-of <ATTEMPT>
          Record that this run answers an earlier attempt of the same task
  -h, --help
          Print help
```

#### car coder-ab rescore

```text
Re-score one delivered attempt without starting a coding session

Usage: car coder-ab rescore [OPTIONS] --attempt <ATTEMPT> --corpus <CORPUS>

Options:
      --attempt <ATTEMPT>  Existing `<ledger-dir>/artifacts/ledgers/<ledger
      stem>/<task-id>/<attempt>` (or legacy `<ledger-dir>/artifacts/<task-id>/<attempt>`) directory
      --corpus <CORPUS>    Corpus manifest containing the task named by the source ledger row
      --ledger <LEDGER>    Owning ledger. Omit to discover it from the attempt artifact layout
  -h, --help               Print help
```

#### car coder-ab ledger

```text
Inspect or validate the append-only replay-attempt ledger

Usage: car coder-ab ledger <COMMAND>

Commands:
  render  Render the append-only replay ledger as Markdown. Writes beside the ledger unless --stdout
  is supplied
  check   Check that every evidence path named by the ledger still exists
  help    Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car coder-ab distill

```text
Contrast CAR's trajectories with the reference arm's (Codex / Claude Code) over a finished A/B
report, and name candidate behaviors CAR is missing — each with its invariant and the cheapest CAR
mechanism to try. Reads the arm journals the report points at; no inference, no network

Usage: car coder-ab distill [OPTIONS] --report <REPORT>

Options:
      --report <REPORT>        A report written by `car coder-ab run` (bench/results/coder-ab/…json)
      --min-cells <MIN_CELLS>  Cells a behavior must separate the arms in before it is a candidate
      [default: 2]
      --out-dir <OUT_DIR>      Where to write `<report>.distill.{md,json}` (default: beside the
      report)
  -h, --help                   Print help
```

#### car coder-ab judge-replay

```text
Ask a generative model and Jev (TypeSafe's System One model, through Parslee) the same code-review
judgment over test-labeled diffs, offline. Build candidates first with
bench/coder-ab/judge-replay/build_candidates.py; score the output with analyze.py beside it. See
docs/proposals/system-one-decisions.md

Usage: car coder-ab judge-replay [OPTIONS] --candidates <CANDIDATES> --out <OUT> --llm-model
<LLM_MODELS>

Options:
      --candidates <CANDIDATES>
          Candidates JSONL written by build_candidates.py
      --out <OUT>
          Results JSONL; appended to, and a rerun resumes where it stopped
      --experiment <EXPERIMENTS>
          Experiments to run: 1a (capability probe), 1b (heal-review question) [default: 1a 1b]
      --llm-model <LLM_MODELS>
          Generative judge; repeat for several. The heal panel has no default
      --jev-model <JEV_MODEL>
          Jev model; pinned so a result can be reproduced [default: jev-1.13.0]
      --requests-per-minute <REQUESTS_PER_MINUTE>
          Jev request pace. Parslee allows 60/minute per org, shared with everything else the org
          runs [default: 40]
      --limit <LIMIT>
          Only the first N candidates (a diagnostic slice)
      --perturb
          Also ask each question under context that should not change the answer, plus an identical
          repeat that measures each judge's own noise
      --shard <SHARD>
          Run one slice of the candidates, as `index/count` (e.g. `0/4`); give each shard its own
          --out and a share of --requests-per-minute
      --seen <SEEN>
          Earlier results file whose answers count as done; repeatable
  -h, --help
          Print help
```

#### car coder-ab judge-select

```text
Show a generative model and Jev (through Parslee) a set of candidate diffs for one task and ask
which to merge, offline. Build sets with bench/coder-ab/judge-replay/build_sets.py; score with
analyze_sets.py. See docs/proposals/system-one-decisions.md, Experiment 2

Usage: car coder-ab judge-select [OPTIONS] --sets <SETS> --out <OUT> --llm-model <LLM_MODELS>

Options:
      --sets <SETS>
          Sets JSONL written by build_sets.py
      --out <OUT>
          Results JSONL; appended to, and a rerun resumes where it stopped
      --llm-model <LLM_MODELS>
          Generative judge; repeat for several
      --jev-model <JEV_MODEL>
          Jev model; pinned so a result can be reproduced [default: jev-1.13.0]
      --requests-per-minute <REQUESTS_PER_MINUTE>
          Jev request pace; Parslee allows 60/minute per org [default: 40]
      --limit <LIMIT>
          Only the first N sets (a diagnostic slice)
  -h, --help
          Print help
```

#### car coder-ab extract

```text
Grow the corpus from a git repo's history: for each recent commit that fixes code AND touches a
test, materialize the pre-fix (failing) state as a task (parent's source + the commit's test), keep
only tasks whose test actually fails at that state, and append them to a corpus. Best-effort
candidate generation for human review

Usage: car coder-ab extract [OPTIONS] --out <OUT>

Options:
      --repo <REPO>
          Repo to mine (default: current dir)

          [default: .]

      --out <OUT>
          Corpus directory to write (`manifest.jsonl` + `tasks/<id>/`)

      --test-cmd <TEST_CMD>
          Command that verifies a task (the contract check), run in each task dir. `pytest -q`
          rather than `python3 -m pytest -q`: `python3` does not exist on a standard Windows
          python.org install, and `python` is often absent on macOS/Linux — pytest's console script
          is the portable spelling

          [default: "pytest -q"]

      --path <PATH>
          Only mine commits touching paths under this prefix

      --max <MAX>
          Limit to this many recent commits scanned

          [default: 50]

      --max-files <MAX_FILES>
          Skip a commit whose changed-file count exceeds this (keep tasks small)

          [default: 6]

      --full-tree
          Materialize the FULL pre-fix source tree into each task (not just the changed files), so a
          package-structured repo's sibling imports resolve and the test fails on the real bug — not
          a `ModuleNotFoundError`. Recommended for any repo whose modules import each other

      --subject-filter <SUBJECT_FILTER>
          Keep only commits whose subject contains this substring (e.g. `fix(`).

          On a Rust repo this is close to required: a `feat` commit's test imports a symbol the
          commit itself adds, so it cannot compile at the pre-fix parent. Such tasks are rejected
          anyway, but only after a full tree materialize + build, which costs 30-200s each.

  -h, --help
          Print help (see a summary with '-h')
```

### car coder

```text
Manage CarCoder repository trust and inspect retained native sessions

Usage: car coder <COMMAND>

Commands:
  trust             Manage repositories allowed to use the macOS login keychain
  session-receipts  Print a task's retained native session receipts as JSON
  help              Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car coder trust

```text
Manage repositories allowed to use the macOS login keychain

Usage: car coder trust <COMMAND>

Commands:
  add     Add one trusted repository, replay root, replay-only GitHub owner, or replay-only
  repository
  remove  Remove one trust entry of any kind
  list    List every trust entry and the file that owns them
  check   Show the live-session trust decision for one repository path
  help    Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car coder session-receipts

```text
Print a task's retained native session receipts as JSON

Usage: car coder session-receipts [OPTIONS] <TASK_ID>

Arguments:
  <TASK_ID>  CAR coding task ID

Options:
      --org <ORG>  Inspect from this organization if it owns the task
  -h, --help       Print help
```

### car coder-overlays

```text
Show the approved harness overlays — system-prompt and tool-description text applied through
`evolution.run` — that every native coder session starts with, or clear them. Nothing removes an
applied overlay on its own; `--clear` is how one is taken out of force. Reads the local coder state
directory; no daemon needed

Usage: car coder-overlays [OPTIONS]

Options:
      --clear  Remove every stored overlay; the next coder session starts without
  -h, --help   Print help
```

### car keys

```text
Store cloud-provider API keys in CAR's secret store, so a native-app user never sets an environment
variable (docs/proposals/native-secrets-no-env.md). Runtime reads process env first, then the secret
store

Usage: car keys <COMMAND>

Commands:
  set               Store a provider key in the keychain. `<name>` is a provider
  (openai/anthropic/gemini/elevenlabs/github/aws) or a raw env-var name. Omit `<value>` to read it
  from stdin (keeps it out of shell history)
  list              Show which provider keys are configured (keychain or env); values hidden
  openrouter-quota  Show the daily OpenRouter free-request quota for CAR's active credential
  remove            Remove a stored provider key from the keychain
  help              Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car keys set

```text
Store a provider key in the keychain. `<name>` is a provider
(openai/anthropic/gemini/elevenlabs/github/aws) or a raw env-var name. Omit `<value>` to read it
from stdin (keeps it out of shell history)

Usage: car keys set <NAME> [VALUE]

Arguments:
  <NAME>
  [VALUE]

Options:
  -h, --help  Print help
```

#### car keys list

```text
Show which provider keys are configured (keychain or env); values hidden

Usage: car keys list

Options:
  -h, --help  Print help
```

#### car keys openrouter-quota

```text
Show the daily OpenRouter free-request quota for CAR's active credential

Usage: car keys openrouter-quota

Options:
  -h, --help  Print help
```

#### car keys remove

```text
Remove a stored provider key from the keychain

Usage: car keys remove <NAME>

Arguments:
  <NAME>

Options:
  -h, --help  Print help
```

### car sync

```text
Multi-device sync through Parslee

Usage: car sync <COMMAND>

Commands:
  inactivity      Check or change how long personal sync waits for an absent device
  actions         Read the personal supervised action history for one session as JSON
  history-report  Check this login's current local journal for possible personal writes. Requires
  local host access and a matching stored login. Does not contact the daemon, decrypt or transfer
  records, or determine prior primary status
  enable          Start syncing this machine through Parslee, end-to-end encrypted under your sync
  passphrase, when its journal holds history recorded on this machine only (car#4209). That history
  stays on disk on this machine, but CAR no longer shows or syncs what is in it (knowledge,
  transcripts, coder conversations): Parslee sync starts this machine as a new device. Restart the
  daemon afterwards if it says so
  join            Ask your other devices for your account's sync key and show this device's one-time
  code (car#8766). Use it on a device signed in to Parslee that has no sync key yet, or one whose
  key the others cannot read (an older sync passphrase). Type the code this prints on one of them
  with `car sync approve`. Waits up to a minute and a half for the code
  approve         Give this device's sync key to the device showing `code` (run `car sync join`
  there). With no code, list the devices asking to join
  decline         Drop a device's pending request to join your sync without answering it
  devices         List the devices that sync your account
  remove          Remove a device from your sync. Your other devices then move to a new sync key on
  their own, so the removed device cannot read what they write next. Given the id of records CAR
  cannot read that no listed device wrote, and that has written nothing for a day, it sets those
  records aside instead: nothing is deleted and no key moves
  help            Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car sync inactivity

```text
Check or change how long personal sync waits for an absent device

Usage: car sync inactivity [OPTIONS] <COMMAND>

Commands:
  get   Show the saved account timeout and the Parslee minimum and maximum in milliseconds
  set   Set one timeout for all devices on the active personal account
  help  Print this message or the help of the given subcommand(s)

Options:
      --json  Print the account policy as JSON
  -h, --help  Print help
```

#### car sync actions

```text
Read the personal supervised action history for one session as JSON

Usage: car sync actions [OPTIONS] --before-ms <BEFORE_MS> <SESSION_ID>

Arguments:
  <SESSION_ID>

Options:
      --since-ms <SINCE_MS>    [default: 0]
      --before-ms <BEFORE_MS>
      --after-id <AFTER_ID>
  -h, --help                   Print help
```

#### car sync history-report

```text
Check this login's current local journal for possible personal writes. Requires local host access
and a matching stored login. Does not contact the daemon, decrypt or transfer records, or determine
prior primary status

Usage: car sync history-report --account-id <ACCOUNT_ID> --api-base <API_BASE>

Options:
      --account-id <ACCOUNT_ID>  Exact source account ID, never an email or directory
      --api-base <API_BASE>      API authority of that login
  -h, --help                     Print help
```

#### car sync enable

```text
Start syncing this machine through Parslee, end-to-end encrypted under your sync passphrase, when
its journal holds history recorded on this machine only (car#4209). That history stays on disk on
this machine, but CAR no longer shows or syncs what is in it (knowledge, transcripts, coder
conversations): Parslee sync starts this machine as a new device. Restart the daemon afterwards if
it says so

Usage: car sync enable

Options:
  -h, --help  Print help
```

#### car sync join

```text
Ask your other devices for your account's sync key and show this device's one-time code (car#8766).
Use it on a device signed in to Parslee that has no sync key yet, or one whose key the others cannot
read (an older sync passphrase). Type the code this prints on one of them with `car sync approve`.
Waits up to a minute and a half for the code

Usage: car sync join

Options:
  -h, --help  Print help
```

#### car sync approve

```text
Give this device's sync key to the device showing `code` (run `car sync join` there). With no code,
list the devices asking to join

Usage: car sync approve [OPTIONS] [CODE]

Arguments:
  [CODE]  The six-digit code the joining device shows

Options:
      --device <DEVICE>  The asking device's id or key, when more than one device is asking
  -h, --help             Print help
```

#### car sync decline

```text
Drop a device's pending request to join your sync without answering it

Usage: car sync decline <DEVICE>

Arguments:
  <DEVICE>  The asking device's id or key, from `car sync approve`

Options:
  -h, --help  Print help
```

#### car sync devices

```text
List the devices that sync your account

Usage: car sync devices

Options:
  -h, --help  Print help
```

#### car sync remove

```text
Remove a device from your sync. Your other devices then move to a new sync key on their own, so the
removed device cannot read what they write next. Given the id of records CAR cannot read that no
listed device wrote, and that has written nothing for a day, it sets those records aside instead:
nothing is deleted and no key moves

Usage: car sync remove <DEVICE>

Arguments:
  <DEVICE>  The device's name, key, or id from `car sync devices`, or an id `car fleet show` names
  as writing records CAR cannot read

Options:
  -h, --help  Print help
```

### car heal

```text
See and run the daemon's heal: it watches CAR for defects, repairs them in CAR's source, merges the
fix within a daily budget, and checks the defect is gone on the build that contains it.

On by default; `[heal]` in `<CAR_HOME>/config.toml` sets the budget, the source checkout, and issues
a person hands in (those get a pull request and are never merged).

Usage: car heal <COMMAND>

Commands:
  status     Show what heal is doing — one state and one reason — then its budget, models, work in
  flight, detections, and targets
  run        Run one heal tick now instead of waiting for the cadence
  list       List active detections, optionally filtered by kind, severity, or time
  show       Print the local issue document for one detection
  dismiss    Dismiss one active detection by dedup key. Heal never repairs a dismissed detection
  inventory  Every open issue, work item and pull request on your GitHub and Azure DevOps, with why
  each is or is not Ready for an agent
  triage     Re-triage Ready work on a local model: still real, already fixed, not code, needs a
  spec, or too big
  help       Print this message or the help of the given subcommand(s)

Options:
  -h, --help
          Print help (see a summary with '-h')
```

#### car heal status

```text
Show what heal is doing — one state and one reason — then its budget, models, work in flight,
detections, and targets

Usage: car heal status

Options:
  -h, --help  Print help
```

#### car heal run

```text
Run one heal tick now instead of waiting for the cadence.

A tick detects defects, repairs, merges and verifies within today's budget. With `--item`, works one
handed-in issue instead.

Usage: car heal run [OPTIONS]

Options:
      --item <ITEM>
          Run one handed-in issue (`owner/repo#number`) with the attended configuration, setting
          aside its backoff and its `needs-human` label: you are asking for it. Opens a pull request
          only

      --retry <KEY:ROUND>
          Request one more attempt for an unfiled escalation shown by car heal status

  -h, --help
          Print help (see a summary with '-h')
```

#### car heal list

```text
List active detections, optionally filtered by kind, severity, or time

Usage: car heal list [OPTIONS]

Options:
      --kind <KIND>          Detection kind (metrics_alert, agent_gave_up, agent_log_error,
      agent_silently_idle, recurring_tool_failure, capability_miss, agent_protocol_skew,
      scheduled_task_problem, flaky_test)
      --severity <SEVERITY>  Severity (warning or critical)
      --since <SINCE>        Only detections observed at or after this RFC3339 timestamp
  -h, --help                 Print help
```

#### car heal show

```text
Print the local issue document for one detection

Usage: car heal show <DEDUP_KEY>

Arguments:
  <DEDUP_KEY>  Detection SHA-256 dedup key

Options:
  -h, --help  Print help
```

#### car heal dismiss

```text
Dismiss one active detection by dedup key. Heal never repairs a dismissed detection

Usage: car heal dismiss <DEDUP_KEY>

Arguments:
  <DEDUP_KEY>  Detection SHA-256 dedup key

Options:
  -h, --help  Print help
```

#### car heal inventory

```text
Every open issue, work item and pull request on your GitHub and Azure DevOps, with why each is or is
not Ready for an agent.

Read-only, and runs in this process: it reads the forges with your own `gh` and `az` logins and
keeps the latest result in `~/.car/work-patterns/inventory.json`. Sources are the repositories and
projects `[[heal.target]]` and `[[heal.org]]` reach. Without `--refresh`, shows the saved inventory
(reading the forges when there is none yet).

Usage: car heal inventory [OPTIONS]

Options:
      --json
          Print the whole inventory as JSON

      --refresh
          Read the forges again (takes minutes on a large backlog)

  -h, --help
          Print help (see a summary with '-h')
```

#### car heal triage

```text
Re-triage Ready work on a local model: still real, already fixed, not code, needs a spec, or too
big.

Reads the saved inventory (`car heal inventory`) and, for each `ready`, `thin_spec` and
`needs_breakdown` item not triaged since it last changed, checks which paths and symbols it names
exist on the default branch, which commits reference it and whether a linked pull request merged,
then asks the best installed local model for a verdict citing those facts. An item filed by someone
who may not seed a heal session is decided from the facts alone. Refuses when no local model is
installed; never uses a paid one. Verdicts are appended to `~/.car/work-patterns/triage.jsonl`.

Usage: car heal triage [OPTIONS]

Options:
      --limit <LIMIT>
          The most items to triage in this run (with `--score`, the sample size)

          [default: 25]

      --json
          Print this run's records and the latest verdicts as JSON

      --score <CHECKOUT>
          Score triage instead: run it over closed issues of the GitHub repository this checkout's
          origin points at, as of before each closed, and report agreement with how they closed.
          Writes nothing

  -h, --help
          Print help (see a summary with '-h')
```

### car audit

```text
Export the owner's record of what each agent did and who approved it

Usage: car audit <COMMAND>

Commands:
  export  Export what each agent did and what was approved, by whom and when, as JSON, JSONL, or CSV
  with an export hash chain and companion manifest. Joins the per-client event journals, the
  permission approvals and rejections in approvals.jsonl, the host approvals with their resolvers,
  the answers given in saved sessions, each managed agent's own record, and the policy denials. Run
  content is redacted. States the earliest record it holds and each journal's hash chain status.
  Answers given in a chat or session that was deleted since are not in it. Works with the daemon
  down
  verify  Verify the tamper-evident hash chain of an exported audit file and its companion manifest
  help    Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car audit export

```text
Export what each agent did and what was approved, by whom and when, as JSON, JSONL, or CSV with an
export hash chain and companion manifest. Joins the per-client event journals, the permission
approvals and rejections in approvals.jsonl, the host approvals with their resolvers, the answers
given in saved sessions, each managed agent's own record, and the policy denials. Run content is
redacted. States the earliest record it holds and each journal's hash chain status. Answers given in
a chat or session that was deleted since are not in it. Works with the daemon down

Usage: car audit export [OPTIONS]

Options:
      --since <SINCE>          Only records at or after this RFC 3339 time
      --until <UNTIL>          Only records before this RFC 3339 time
      --agent <AGENT>          Only records that name this agent
      --principal <PRINCIPAL>  Only records attributed to this caller principal (saved sessions and
      managed agents don't record one, so theirs are left out)
      --format <FORMAT>        Output format (json, jsonl, or csv) [default: json] [possible values:
      json, jsonl, csv]
      --output <OUTPUT>        Write the export to this new file (owner-only) instead of printing it
      --manifest <MANIFEST>    Write the companion manifest JSON to this new file (defaults to
      `<output>.manifest.json` when `--output` is set)
  -h, --help                   Print help
```

#### car audit verify

```text
Verify the tamper-evident hash chain of an exported audit file and its companion manifest

Usage: car audit verify [OPTIONS] <FILE>

Arguments:
  <FILE>  Path to the exported audit file (.json, .jsonl, or .csv)

Options:
      --manifest <MANIFEST>
          Path to the companion manifest JSON (defaults to `<file>.manifest.json`)
      --no-manifest
          Verify the in-file hash chain without reading a companion manifest. Without
          --expect-records or --expect-head this checks only a prefix: records removed from the end
          go unnoticed, so the command reports `verified: false` and exits non-zero
      --expect-records <EXPECT_RECORDS>
          The number of records the complete export holds, from a copy you trust
      --expect-head <EXPECT_HEAD>
          The hash of the complete export's last record, from a copy you trust
      --format <FORMAT>
          Explicit export format (inferred from manifest or file extension when omitted) [possible
          values: json, jsonl, csv]
  -h, --help
          Print help
```

### car backup

```text
Create, verify, and restore encrypted backups of CAR state

Usage: car backup <COMMAND>

Commands:
  create   Create an encrypted backup archive of `<CAR_HOME>` state and keychain secrets
  verify   Decrypt, authenticate, and verify a backup archive without modifying disk state
  restore  Verify and atomically restore a backup archive into `<CAR_HOME>`
  help     Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car backup create

```text
Create an encrypted backup archive of `<CAR_HOME>` state and keychain secrets

Usage: car backup create [OPTIONS] --output <OUTPUT>

Options:
      --output <OUTPUT>
          Output archive path (written atomically with owner-only permissions)
      --passphrase-file <PASSPHRASE_FILE>
          Read passphrase from a regular file (trims one trailing newline)
      --passphrase-env <PASSPHRASE_ENV>
          Read passphrase from the named environment variable (defaults to CAR_BACKUP_PASSPHRASE if
          set)
      --no-keychain-secrets
          Skip reading and bundling OS keychain secrets
      --json
          Output machine-readable JSON
  -h, --help
          Print help
```

#### car backup verify

```text
Decrypt, authenticate, and verify a backup archive without modifying disk state

Usage: car backup verify [OPTIONS] <FILE>

Arguments:
  <FILE>  Encrypted backup archive path

Options:
      --passphrase-file <PASSPHRASE_FILE>
          Read passphrase from a regular file (trims one trailing newline)
      --passphrase-env <PASSPHRASE_ENV>
          Read passphrase from the named environment variable (defaults to CAR_BACKUP_PASSPHRASE if
          set)
      --json
          Output machine-readable JSON
  -h, --help
          Print help
```

#### car backup restore

```text
Verify and atomically restore a backup archive into `<CAR_HOME>`

Usage: car backup restore [OPTIONS] <FILE>

Arguments:
  <FILE>  Encrypted backup archive path

Options:
      --target <TARGET>
          Target state directory to restore into (defaults to active `<CAR_HOME>`)
      --passphrase-file <PASSPHRASE_FILE>
          Read passphrase from a regular file (trims one trailing newline)
      --passphrase-env <PASSPHRASE_ENV>
          Read passphrase from the named environment variable (defaults to CAR_BACKUP_PASSPHRASE if
          set)
      --force
          Replace an existing non-empty target directory (moves prior state aside)
      --no-keychain-secrets
          Skip writing exported secrets back into the OS keychain
      --json
          Output machine-readable JSON
  -h, --help
          Print help
```

### car scout

```text
The owner's cross-collaboration scouts: what they watch, what they opened, and how often you were
glad they did

Usage: car scout <COMMAND>

Commands:
  watch        Name a watch, or change one you named. Scouts watch nothing by default
  retire       Retire a watch you named
  status       Show watches, explorations, why each watch waits, and the ledger
  disposition  Record whether you were glad an exploration was opened
  accept       Mark a watch known and accepted: quiet until the reading passes a new bound
  configure    Set the organization scouts open collaborations in
  help         Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car scout watch

```text
Name a watch, or change one you named. Scouts watch nothing by default

Usage: car scout watch [OPTIONS] --source <SOURCE> --subject <SUBJECT> --measure <MEASURE>
--persist-minutes <PERSIST_MINUTES> --budget-micros <BUDGET_MICROS> --budget-hours <BUDGET_HOURS>
<ID>

Arguments:
  <ID>  The watch's id

Options:
      --source <SOURCE>
          What it reads [possible values: collab_usage, swarm_signals, board_staleness,
          build_governor]
      --subject <SUBJECT>
          What it reads about: a collaboration id, an organization id or `personal`, or `local`
      --measure <MEASURE>
          The measure: `assistant_tokens`, a swarm signal such as `resource_scarcity`,
          `stale_items`, or `queued_builds`
      --unit <UNIT>
          The measure's unit, as the scout's posts should name it [default: count]
      --above <ABOVE>
          Act when the reading is above this value
      --below <BELOW>
          Act when the reading is below this value
      --persist-minutes <PERSIST_MINUTES>
          How long the breach must persist, in minutes. Without --max-gap-minutes it must be at
          least 40, since the daemon reads every 5 minutes and needs a gap of two reads
      --max-gap-minutes <MAX_GAP_MINUTES>
          The longest gap between readings that still counts as coverage, in minutes (at least 10).
          Unset, a quarter of the persistence window
      --budget-micros <BUDGET_MICROS>
          The exploration's spend budget, in micro-dollars
      --budget-hours <BUDGET_HOURS>
          The exploration's time budget, in hours
      --json

  -h, --help
          Print help
```

#### car scout retire

```text
Retire a watch you named

Usage: car scout retire [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --json
  -h, --help  Print help
```

#### car scout status

```text
Show watches, explorations, why each watch waits, and the ledger

Usage: car scout status [OPTIONS]

Options:
      --json
  -h, --help  Print help
```

#### car scout disposition

```text
Record whether you were glad an exploration was opened

Usage: car scout disposition [OPTIONS] <EXPLORATION> <VERDICT>

Arguments:
  <EXPLORATION>
  <VERDICT>      [possible values: glad, neutral, unwanted]

Options:
      --json
  -h, --help  Print help
```

#### car scout accept

```text
Mark a watch known and accepted: quiet until the reading passes a new bound

Usage: car scout accept [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --above <ABOVE>
      --below <BELOW>
      --json
  -h, --help           Print help
```

#### car scout configure

```text
Set the organization scouts open collaborations in

Usage: car scout configure [OPTIONS]

Options:
      --org <ORG>
      --json
  -h, --help       Print help
```

### car ledger

```text
Review and grade the owner's decision ledger

Usage: car ledger <COMMAND>

Commands:
  list   List decisions, optionally filtered by class, time, grade state, and actor
  grade  Grade the exact entry version shown by list. Reuse operation-id on retry
  help   Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car ledger list

```text
List decisions, optionally filtered by class, time, grade state, and actor

Usage: car ledger list [OPTIONS]

Options:
      --class <CLASS>
      --since <SINCE>              Unix milliseconds, inclusive
      --until <UNTIL>              Unix milliseconds, inclusive
      --grade-state <GRADE_STATE>  [possible values: ungraded, good_tap, good_silence, wrong,
      undone]
      --actor <ACTOR>              Only this actor's entries, spelled as the entry records it
      --include-test               Also list test records (classes named `test:...`), which are left
      out by default
      --json
  -h, --help                       Print help
```

#### car ledger grade

```text
Grade the exact entry version shown by list. Reuse operation-id on retry

Usage: car ledger grade [OPTIONS] --version <VERSION> --operation-id <OPERATION_ID> <ID> <KIND>

Arguments:
  <ID>
  <KIND>  [possible values: good, wrong, undo]

Options:
      --version <VERSION>
      --operation-id <OPERATION_ID>
      --note <NOTE>
      --json
  -h, --help                         Print help
```

### car lifecycle

```text
Manage lifecycle units and inspect live or cached hosts

Usage: car lifecycle [OPTIONS] <COMMAND>

Commands:
  hosts            Show permanent environment IDs, reachability and cached units
  create           Create a thread or service from a JSON CreateUnitSpec file
  send             Submit a human prompt to a thread
  answer           Answer a question or explicitly approve or deny a gate
  pause            Pause at the next boundary and hold new work
  resume           Resume a paused unit
  pause-all        Pause all active threads and services on this host
  bulk-resume      Resume the host's bulk-paused units
  move             Move a local unit to a verified remote host
  stop             Request a graceful stop
  force-stop       Force an unresponsive unit to exit after the stop grace period
  switch           Change the harness, model and permission mode using the transition policy
  adopt            Adopt an imported unit after local review
  drop-held        Drop one held message for good. CAR never sends it, and the unit's history keeps
  that it was dropped. `car lifecycle status --unit` lists the held messages
  limit            Set or remove a monthly spending limit on a Claude Code unit. Counts what Claude
  Code says each turn cost, which is its own estimate. The turn that reaches the limit finishes;
  later messages wait until next month, or until you change the limit. The limit guards against
  overspending; it is not a security barrier against an agent with full access to your account
  archive          End a unit and retain its history
  status           List units with their state and whether their earlier workers are known to be
  gone
  confirm-cleanup  Record that you checked an earlier worker of a unit is gone, so the unit may run
  again here and be moved to another machine. Only needed when CAR could not prove it: a process
  survived, CAR's tracking of the worker had a gap, or (on macOS) the worker ran without the sandbox
  that forbids detaching, as a service whose manifest sets `needs_host_jobs` does. A normal stop,
  pause or idle unload needs none. The record keeps saying CAR could not prove it; your name is
  added beside it
  help             Print this message or the help of the given subcommand(s)

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
  -h, --help                       Print help
```

#### car lifecycle hosts

```text
Show permanent environment IDs, reachability and cached units

Usage: car lifecycle hosts [OPTIONS]

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --json
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
  -h, --help                       Print help
```

#### car lifecycle create

```text
Create a thread or service from a JSON CreateUnitSpec file

Usage: car lifecycle create [OPTIONS] --spec <SPEC>

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --spec <SPEC>
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
  -h, --help                       Print help
```

#### car lifecycle send

```text
Submit a human prompt to a thread

Usage: car lifecycle send [OPTIONS] --unit <UNIT> <PROMPT>

Arguments:
  <PROMPT>

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
  -h, --help                       Print help
```

#### car lifecycle answer

```text
Answer a question or explicitly approve or deny a gate

Usage: car lifecycle answer [OPTIONS] --unit <UNIT> --gate <GATE> <COMMAND>

Commands:
  approve
  deny
  text
  help     Print this message or the help of the given subcommand(s)

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
      --gate <GATE>
  -h, --help                       Print help
```

#### car lifecycle pause

```text
Pause at the next boundary and hold new work

Usage: car lifecycle pause [OPTIONS] --unit <UNIT>

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
  -h, --help                       Print help
```

#### car lifecycle resume

```text
Resume a paused unit

Usage: car lifecycle resume [OPTIONS] --unit <UNIT>

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
  -h, --help                       Print help
```

#### car lifecycle pause-all

```text
Pause all active threads and services on this host

Usage: car lifecycle pause-all [OPTIONS]

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
  -h, --help                       Print help
```

#### car lifecycle bulk-resume

```text
Resume the host's bulk-paused units

Usage: car lifecycle bulk-resume [OPTIONS]

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
  -h, --help                       Print help
```

#### car lifecycle move

```text
Move a local unit to a verified remote host

Usage: car lifecycle move [OPTIONS] --unit <UNIT> --to <TO> --destination-root <DESTINATION_ROOT>

Options:
      --environment <ENVIRONMENT>            Control this registered remote environment only
      --unit <UNIT>
      --command-id <COMMAND_ID>              Reuse this ID only when retrying the same mutation
      --to <TO>
      --destination-root <DESTINATION_ROOT>
      --link-ceiling <LINK_CEILING>
      --handoff-id <HANDOFF_ID>              Reuse the handoff ID printed by an interrupted move
  -h, --help                                 Print help
```

#### car lifecycle stop

```text
Request a graceful stop

Usage: car lifecycle stop [OPTIONS] --unit <UNIT>

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
  -h, --help                       Print help
```

#### car lifecycle force-stop

```text
Force an unresponsive unit to exit after the stop grace period

Usage: car lifecycle force-stop [OPTIONS] --unit <UNIT>

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
  -h, --help                       Print help
```

#### car lifecycle switch

```text
Change the harness, model and permission mode using the transition policy

Usage: car lifecycle switch [OPTIONS] --unit <UNIT> --harness <HARNESS> --model <MODEL> --mode
<MODE>

Options:
      --environment <ENVIRONMENT>        Control this registered remote environment only
      --unit <UNIT>
      --command-id <COMMAND_ID>          Reuse this ID only when retrying the same mutation
      --harness <HARNESS>
      --model <MODEL>
      --mode <MODE>
      --profile <PROFILE>                JSON capability profile for a different adapter
      --handoff-prompt <HANDOFF_PROMPT>
  -h, --help                             Print help
```

#### car lifecycle adopt

```text
Adopt an imported unit after local review

Usage: car lifecycle adopt [OPTIONS] --unit <UNIT>

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
  -h, --help                       Print help
```

#### car lifecycle drop-held

```text
Drop one held message for good. CAR never sends it, and the unit's history keeps that it was
dropped. `car lifecycle status --unit` lists the held messages

Usage: car lifecycle drop-held [OPTIONS] --unit <UNIT> --message <MESSAGE>

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>                Unit holding the message
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
      --message <MESSAGE>          The held message, as `car lifecycle status --unit` names it
  -h, --help                       Print help
```

#### car lifecycle limit

```text
Set or remove a monthly spending limit on a Claude Code unit. Counts what Claude Code says each turn
cost, which is its own estimate. The turn that reaches the limit finishes; later messages wait until
next month, or until you change the limit. The limit guards against overspending; it is not a
security barrier against an agent with full access to your account

Usage: car lifecycle limit [OPTIONS] --unit <UNIT> [USD]

Arguments:
  [USD]  US dollars a month

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
      --none                       Remove the limit
  -h, --help                       Print help
```

#### car lifecycle archive

```text
End a unit and retain its history

Usage: car lifecycle archive [OPTIONS] --unit <UNIT>

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
      --delete-worktree            Also remove its temporary Git worktree
  -h, --help                       Print help
```

#### car lifecycle status

```text
List units with their state and whether their earlier workers are known to be gone

Usage: car lifecycle status [OPTIONS]

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>                Show one unit's cleanup records in full
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
      --json                       Emit machine-readable JSON
  -h, --help                       Print help
```

#### car lifecycle confirm-cleanup

```text
Record that you checked an earlier worker of a unit is gone, so the unit may run again here and be
moved to another machine. Only needed when CAR could not prove it: a process survived, CAR's
tracking of the worker had a gap, or (on macOS) the worker ran without the sandbox that forbids
detaching, as a service whose manifest sets `needs_host_jobs` does. A normal stop, pause or idle
unload needs none. The record keeps saying CAR could not prove it; your name is added beside it

Usage: car lifecycle confirm-cleanup [OPTIONS] --unit <UNIT> --by <CONFIRMED_BY>

Options:
      --environment <ENVIRONMENT>  Control this registered remote environment only
      --unit <UNIT>                Unit whose earlier workers you checked
      --by <CONFIRMED_BY>          Your name, recorded with the confirmation
      --command-id <COMMAND_ID>    Reuse this ID only when retrying the same mutation
      --cage <CAGE_IDS>            Confirm only this cage (repeatable); without it every open cage
      of the unit is confirmed
      --note <NOTE>                What you checked
  -h, --help                       Print help
```

### car notify

```text
Show a notification on this computer, with a local page to open on click

Usage: car notify [OPTIONS] --title <TITLE> --body <BODY>

Options:
      --title <TITLE>        The notification's title
      --body <BODY>          What it says
      --subtitle <SUBTITLE>  A second line under the title
      --sound <SOUND>        The name of the sound to play. Silent without one
      --open <URL>           The page a click opens: an http link on 127.0.0.1 or localhost. CarHost
      must be open to show it
      --json                 Print the daemon's reply as JSON
  -h, --help                 Print help
```

### car needs

```text
Ask a question that waits for an answer: open, show and list needs

Usage: car needs <COMMAND>

Commands:
  open  Open a need with numbered options and wait for the answer with --wait
  show  Print one need and its answer, if any
  list  List the needs this caller can see, newest first
  help  Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car needs open

```text
Open a need with numbered options and wait for the answer with --wait

Usage: car needs open [OPTIONS] --title <TITLE> --option <OPTIONS>

Options:
      --title <TITLE>
      --detail <DETAIL>
      --option <OPTIONS>               One answer that may be chosen. Repeat for each option, in
      order
      --default <DEFAULT>              The option applied when nobody answers by the deadline
      --if-no-answer <IF_NO_ANSWER>    What happens if nobody answers, in words for the person
      deciding
      --deadline-secs <DEADLINE_SECS>  Seconds until the need's deadline [default: 86400]
      --wait                           Block until the need is answered or its deadline passes,
      across daemon restarts
      --json
  -h, --help                           Print help
```

#### car needs show

```text
Print one need and its answer, if any

Usage: car needs show [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --json
  -h, --help  Print help
```

#### car needs list

```text
List the needs this caller can see, newest first

Usage: car needs list [OPTIONS]

Options:
      --pending  Only needs still waiting for an answer
      --json
  -h, --help     Print help
```

### car paid-inference

```text
Whether `car do` may use paid Parslee inference without asking a person first, when no local model,
free route or subscription can run a task

Usage: car paid-inference <COMMAND>

Commands:
  status  Say whether `car do` may use paid inference without asking
  always  Let `car do` use paid Parslee inference without asking, whenever no free route can run a
  task. Paid images, clips, music and speech still ask
  ask     Make `car do` ask a person before every task that needs paid inference (the default)
  help    Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car paid-inference status

```text
Say whether `car do` may use paid inference without asking

Usage: car paid-inference status

Options:
  -h, --help  Print help
```

#### car paid-inference always

```text
Let `car do` use paid Parslee inference without asking, whenever no free route can run a task. Paid
images, clips, music and speech still ask

Usage: car paid-inference always

Options:
  -h, --help  Print help
```

#### car paid-inference ask

```text
Make `car do` ask a person before every task that needs paid inference (the default)

Usage: car paid-inference ask

Options:
  -h, --help  Print help
```

### car daemon

```text
Start CAR's background service. On a Mac with the CAR app installed, this opens the app if CAR isn't
running, waits until CAR is ready, then exits. Without the app, or with `--port`, `CAR_HOME` or a
`CAR_DAEMON_URL` of your own, it runs `car-server` here until you stop it

Usage: car daemon [OPTIONS]

Options:
  -p, --port <PORT>  Port to listen on; always runs `car-server` here. Default: the port of
  `CAR_DAEMON_URL`, else 9100, so a lane's clients reach the daemon it starts
  -h, --help         Print help
```

### car concierge

```text
Your local models' concierge: what each model is doing, what it would change and what it did on its
own. Without a subcommand, prints the facts (no model involved)

Usage: car concierge [COMMAND]

Commands:
  discover  See public MLX releases or evaluate a discovered checkpoint against your local incumbent
  ask       Ask about your local models; answered from the facts, by a model
  maintain  Run one maintenance pass now (retire, upgrade, clean up) under your update policy
  rollback  Put a lane's default model back to what it was before the concierge's last change (e.g.
  an automatic upgrade)
  help      Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car concierge discover

```text
See public MLX releases or evaluate a discovered checkpoint against your local incumbent

Usage: car concierge discover [OPTIONS]

Options:
      --refresh
          Scan release feeds now instead of showing the daemon's last scan
      --evaluate
          Stage and evaluate one discovered checkpoint against an installed model
      --family <FAMILY>
          Filter the discovered queue by model family or artifact name
      --incumbent <INCUMBENT>
          Compare with this installed local model instead of the active local coding incumbent
      --max-download-gb <MAX_DOWNLOAD_GB>
          Maximum candidate download, in decimal gigabytes [default: 12]
  -h, --help
          Print help
```

#### car concierge ask

```text
Ask about your local models; answered from the facts, by a model

Usage: car concierge ask <QUESTION>

Arguments:
  <QUESTION>  The question, e.g. "which models can I delete?"

Options:
  -h, --help  Print help
```

#### car concierge maintain

```text
Run one maintenance pass now (retire, upgrade, clean up) under your update policy

Usage: car concierge maintain [OPTIONS]

Options:
      --dry-run  Decide and report, change nothing
      --json     Output as JSON
  -h, --help     Print help
```

#### car concierge rollback

```text
Put a lane's default model back to what it was before the concierge's last change (e.g. an automatic
upgrade)

Usage: car concierge rollback <USE_CASE>

Arguments:
  <USE_CASE>  The lane: assistant, coding, search, vision, transcription, summarize

Options:
  -h, --help  Print help
```

### car models

```text
Manage local inference models

Usage: car models <COMMAND>

Commands:
  list                   List available models and download status
  discover               Discover models exposed by a running vLLM-MLX server
  connect-omlx           Connect a chat model served by oMLX on this machine
  pull                   Download a model
  resource-policy        Inspect or update the local-model RAM policy
  preflight              Evaluate one local model without downloading or loading it
  adopt                  Adopt an already-usable local artifact into CAR ownership
  recommend              Recommend the best model for this machine and what you want to do
  remove                 Remove a downloaded model
  upgrades               Show installed models that have curated newer replacements
  update-policy          Show the update policy, or set it: `auto` keeps local models current and
  tidy on its own, `notify` only suggests, `off` does nothing. Setting it makes it your explicit
  choice
  portfolio              Assess every installed local model: protected, idle, superseded, never runs
  here, … with the evidence, and what retiring each would free. Reads only; asks the running daemon
  upgrade                Upgrade installed models to curated newer replacements when CAR can do so.
  Every upgrade is tried; the command then exits 1 if a download or a requested removal failed
  serve                  Start an external MLX runtime for a cataloged local-server model
  add                    Add any HuggingFace model by repo id, deriving its schema automatically
  fit                    CAR's memory-fit verdict for catalog rows on stated Apple Silicon machines,
  under both the `everyday` and `local_focused` policies — the same rule `models.list_unified`
  reports, without a machine of each size. Reads a row or an array of rows (as `car models add
  --dry-run --json` prints) from FILE, or stdin. Prints JSON. The verdict is the recommendation
  estimate `models.list_unified` shows, which sizes the KV cache from an installed checkpoint's own
  KV geometry, as load-time admission does, and from the parameter count for a row not installed;
  admission also uses the machine's live state, so it can differ. `platform_compatible` is false for
  a row CAR does not run on Apple Silicon at any size (a GGUF/Candle row, say), and its
  `smallest_mac_gb` is then null whatever the memory verdict
  register               Register a custom model from a JSON schema file
  unregister             Unregister a model by ID
  stats                  Show performance stats for models based on observed outcomes
  classify-bench         Compare CAR's `classify` capability against Jev (TypeSafe's System One
  model, through Parslee) on a human-labeled dataset, offline. Build rows with
  bench/classify/build_clinc.py; score with bench/classify/analyze.py. See
  docs/proposals/system-one-decisions.md, Experiment 3
  benchmark              Benchmark curated models and write benchmark priors for cold-start routing
  openrouter-benchmarks  Import OpenRouter GPQA results for cold-start reasoning routes
  openrouter-zero-cost   Check public pricing for OpenRouter text and standard Decisions models
  without a key
  doctor                 Report configured defaults, provider health, and modality coverage
  smoke                  Run representative live model checks across text, code, tool, vision, and
  speech
  route                  Route a prompt and show which model would be selected (dry run)
  help                   Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car models list

```text
List available models and download status

Usage: car models list [OPTIONS]

Options:
  -c, --capability <CAPABILITY>  Filter by capability (generate, embed, code, reasoning, etc.)
      --provider <PROVIDER>      Filter by provider (e.g., openai, qwen, google, vllm-mlx)
      --local-only               Only show local models
      --all                      Show every row, including models that do not fit this machine and
      deprecated ones (hidden by default), with a FIT column explaining why
  -h, --help                     Print help
```

#### car models discover

```text
Discover models exposed by a running vLLM-MLX server

Usage: car models discover [OPTIONS]

Options:
      --json  Output as JSON
  -h, --help  Print help
```

#### car models connect-omlx

```text
Connect a chat model served by oMLX on this machine

Usage: car models connect-omlx [OPTIONS] <MODEL>

Arguments:
  <MODEL>  Exact model ID reported by oMLX (including any alias you configured)

Options:
      --port <PORT>  Loopback port of the oMLX server [default: 8000]
  -h, --help         Print help
```

#### car models pull

```text
Download a model

Usage: car models pull [OPTIONS] <NAME>

Arguments:
  <NAME>  Model name (e.g., Qwen3-0.6B, Qwen3-1.7B)

Options:
      --with-runtime     For an image or video model, also install the pinned engine CAR runs it
      with (CarHost's Set up button does the same). `car image` and `car video` refuse an engine
      that is not the version CAR expects
      --cancel           Stop a pull of this model that is already running (one started from another
      terminal or from CarHost). Files already downloaded stay in the Hugging Face cache, so a later
      pull resumes
      --device <DEVICE>  Install it on another of your own Macs instead of this one: its name,
      device ID or key fingerprint (`car fleet sessions` lists names and device IDs). That Mac
      decides under its own rules: same Parslee account, local models switched on, and it refuses
      before downloading anything when the model would leave any destination volume below its
      free-disk floor. The receipt says what it installed, where, and its free disk after
  -h, --help             Print help
```

#### car models resource-policy

```text
Inspect or update the local-model RAM policy

Usage: car models resource-policy <COMMAND>

Commands:
  get   Show the saved policy and its evaluated machine budget
  set   Persist a policy. Custom values are exact MB in 512 MB increments
  help  Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car models preflight

```text
Evaluate one local model without downloading or loading it

Usage: car models preflight [OPTIONS] <MODEL_ID>

Arguments:
  <MODEL_ID>

Options:
      --context-tokens <CONTEXT_TOKENS>  [default: 0]
  -h, --help                             Print help
```

#### car models adopt

```text
Adopt an already-usable local artifact into CAR ownership

Usage: car models adopt <MODEL_ID>

Arguments:
  <MODEL_ID>

Options:
  -h, --help  Print help
```

#### car models recommend

```text
Recommend the best model for this machine and what you want to do

Usage: car models recommend [OPTIONS]

Options:
      --for <USE_CASE>  What you'll use it for: assistant, coding, search, vision, transcription,
      summarize [default: assistant]
      --tier <TIER>     Speed/quality: fastest, balanced, most-capable [default: balanced]
      --cloud-ok        Allow cloud models to compete (default: on-device only)
  -h, --help            Print help
```

#### car models remove

```text
Remove a downloaded model

Usage: car models remove [OPTIONS] <NAME>

Arguments:
  <NAME>  Model name

Options:
      --force  Also remove an artifact CAR has no install receipt for, when it is a link or an
      interrupted install at the model's own path under the models directory. Shared HuggingFace
      blobs are never deleted
  -h, --help   Print help
```

#### car models upgrades

```text
Show installed models that have curated newer replacements

Usage: car models upgrades [OPTIONS]

Options:
      --json  Output as JSON
  -h, --help  Print help
```

#### car models update-policy

```text
Show the update policy, or set it: `auto` keeps local models current and tidy on its own, `notify`
only suggests, `off` does nothing. Setting it makes it your explicit choice

Usage: car models update-policy [POLICY]

Arguments:
  [POLICY]  [possible values: auto, notify, off]

Options:
  -h, --help  Print help
```

#### car models portfolio

```text
Assess every installed local model: protected, idle, superseded, never runs here, … with the
evidence, and what retiring each would free. Reads only; asks the running daemon

Usage: car models portfolio [OPTIONS]

Options:
      --json  Output as JSON
  -h, --help  Print help
```

#### car models upgrade

```text
Upgrade installed models to curated newer replacements when CAR can do so. Every upgrade is tried;
the command then exits 1 if a download or a requested removal failed

Usage: car models upgrade [OPTIONS]

Options:
      --apply       Actually perform supported downloads/removals. Without this, print a plan
      --remove-old  Remove the older local model after a replacement is available
      --json        Output as JSON
  -h, --help        Print help
```

#### car models serve

```text
Start an external MLX runtime for a cataloged local-server model

Usage: car models serve [OPTIONS] <MODEL>

Arguments:
  <MODEL>  Model id, short alias, or Hugging Face repo to serve

Options:
      --port <PORT>  Port for the OpenAI-compatible local server [default: 8000]
      --dry-run      Print the command without starting the server
      --json         Output as JSON
  -h, --help         Print help
```

#### car models add

```text
Add any HuggingFace model by repo id, deriving its schema automatically

Reads the repo's `config.json` and picks the right backend for you: architectures with an in-process
Rust MLX backend register as native, everything else routes to the supervised vLLM-MLX runtime. This
is the path that does NOT require a CAR release to adopt a new model.

Usage: car models add [OPTIONS] <REPO>

Arguments:
  <REPO>
          HuggingFace repo id, e.g. `mlx-community/Qwen3.8-27B-4bit`

Options:
      --dry-run
          Show the derived schema without registering it

      --json
          With --dry-run, print the derived schema as JSON — the exact row CAR would register, for a
          catalog candidate file

      --pull
          Download the weights now instead of on first use

  -h, --help
          Print help (see a summary with '-h')
```

#### car models fit

```text
CAR's memory-fit verdict for catalog rows on stated Apple Silicon machines, under both the
`everyday` and `local_focused` policies — the same rule `models.list_unified` reports, without a
machine of each size. Reads a row or an array of rows (as `car models add --dry-run --json` prints)
from FILE, or stdin. Prints JSON. The verdict is the recommendation estimate `models.list_unified`
shows, which sizes the KV cache from an installed checkpoint's own KV geometry, as load-time
admission does, and from the parameter count for a row not installed; admission also uses the
machine's live state, so it can differ. `platform_compatible` is false for a row CAR does not run on
Apple Silicon at any size (a GGUF/Candle row, say), and its `smallest_mac_gb` is then null whatever
the memory verdict

Usage: car models fit [OPTIONS] [FILE]

Arguments:
  [FILE]  Catalog row JSON file; stdin when omitted

Options:
      --ram-gb <RAM_GB>  Unified-memory sizes to judge, in GB [default:
      16,24,32,36,48,64,96,128,192,256,512]
  -h, --help             Print help
```

#### car models register

```text
Register a custom model from a JSON schema file

Usage: car models register <SCHEMA>

Arguments:
  <SCHEMA>  Path to model schema JSON file

Options:
  -h, --help  Print help
```

#### car models unregister

```text
Unregister a model by ID

Usage: car models unregister <ID>

Arguments:
  <ID>  Model ID (e.g., "anthropic/claude-sonnet-4-6:latest")

Options:
  -h, --help  Print help
```

#### car models stats

```text
Show performance stats for models based on observed outcomes

Usage: car models stats [ID]

Arguments:
  [ID]  Model ID (omit for all models)

Options:
  -h, --help  Print help
```

#### car models classify-bench

```text
Compare CAR's `classify` capability against Jev (TypeSafe's System One model, through Parslee) on a
human-labeled dataset, offline. Build rows with bench/classify/build_clinc.py; score with
bench/classify/analyze.py. See docs/proposals/system-one-decisions.md, Experiment 3

Usage: car models classify-bench [OPTIONS] --data <DATA> --labels <LABELS> --out <OUT> --model
<MODELS>

Options:
      --data <DATA>
          Rows JSONL ({id, text, label})
      --labels <LABELS>
          JSON array of labels offered for every row
      --out <OUT>
          Results JSONL; appended to, and a rerun resumes where it stopped
      --model <MODELS>
          CAR `classify` arm by model id, or `default` to let CAR choose; repeatable
      --jev-model <JEV_MODEL>
          Jev model; pinned so a result can be reproduced [default: jev-1.13.0]
      --requests-per-minute <REQUESTS_PER_MINUTE>
          Jev request pace; Parslee allows 60/minute per org [default: 40]
      --limit <LIMIT>
          Only the first N rows (a diagnostic slice)
  -h, --help
          Print help
```

#### car models benchmark

```text
Benchmark curated models and write benchmark priors for cold-start routing

Usage: car models benchmark [OPTIONS]

Options:
      --json                       Output as JSON
      --models <MODELS>            Optional comma-separated model names to benchmark
      --cases <CASES>              Optional comma-separated benchmark case ids
      --judge-model <JUDGE_MODEL>  Optional judge model override
  -h, --help                       Print help
```

#### car models openrouter-benchmarks

```text
Import OpenRouter GPQA results for cold-start reasoning routes

Usage: car models openrouter-benchmarks [OPTIONS]

Options:
      --json     Output as JSON
      --dry-run  Read provider scores without updating routing priors
  -h, --help     Print help
```

#### car models openrouter-zero-cost

```text
Check public pricing for OpenRouter text and standard Decisions models without a key

Usage: car models openrouter-zero-cost [OPTIONS]

Options:
      --json  Output as JSON
  -h, --help  Print help
```

#### car models doctor

```text
Report configured defaults, provider health, and modality coverage

Usage: car models doctor [OPTIONS]

Options:
      --json  Output as JSON
      --mlx   Only report MLX runtime/tooling diagnostics
  -h, --help  Print help
```

#### car models smoke

```text
Run representative live model checks across text, code, tool, vision, and speech

Usage: car models smoke [OPTIONS]

Options:
      --json     Output as JSON
      --dry-run  Only validate routing/orchestration without making live model calls
  -h, --help     Print help
```

#### car models route

```text
Route a prompt and show which model would be selected (dry run)

Usage: car models route [OPTIONS] <PROMPT>

Arguments:
  <PROMPT>  Prompt to route

Options:
      --workload <WORKLOAD>  Workload class for routing: interactive, batch, or background [default:
      interactive]
      --json                 Show all candidates, fallbacks, and price evidence as JSON
  -h, --help                 Print help
```

### car setup

```text
Set up the right model for this machine — detect hardware, recommend, and install. Run with no flags
for an interactive walkthrough

Usage: car setup [OPTIONS]

Options:
      --use-case <USE_CASE>  What you'll mainly do: assistant, coding, search, vision,
      transcription, summarize. Prompted if omitted
      --tier <TIER>          Speed/quality preference: fastest, balanced, most-capable [default:
      balanced]
      --cloud-ok             Allow cloud models to compete (default: on-device only)
      --yes                  Don't prompt — accept the top recommendation. For scripts/CI
  -h, --help                 Print help
```

### car speech

```text
Manage CAR speech runtime, health checks, and smoke tests

Usage: car speech <COMMAND>

Commands:
  install  Install the managed speech runtime and curated local speech models
  doctor   Report managed speech runtime, local model cache, and remote-provider health
  smoke    Run end-to-end speech smoke tests through CAR
  help     Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car speech install

```text
Install the managed speech runtime and curated local speech models

Usage: car speech install [OPTIONS]

Options:
      --json  Output as JSON
  -h, --help  Print help
```

#### car speech doctor

```text
Report managed speech runtime, local model cache, and remote-provider health

Usage: car speech doctor [OPTIONS]

Options:
      --json  Output as JSON
  -h, --help  Print help
```

#### car speech smoke

```text
Run end-to-end speech smoke tests through CAR

Usage: car speech smoke [OPTIONS]

Options:
      --local-only   Only run the local speech path
      --remote-only  Only run the remote speech path
      --json         Output as JSON
  -h, --help         Print help
```

### car infer

```text
Run text generation through the inference router

Usage: car infer [OPTIONS] <PROMPT>

Arguments:
  <PROMPT>  Prompt text

Options:
  -m, --model <MODEL>              Pin a model by catalog ID or name
      --device <DEVICE>            Run on this paired device using CAR's measured link selection
      --image <IMAGE>              Local image path to include for vision-language inference. May be
      repeated
      --workload <WORKLOAD>        Workload class for routing: interactive, batch, or background
      [default: interactive]
      --max-tokens <MAX_TOKENS>    Max tokens to generate [default: 512]
      --temperature <TEMPERATURE>  Temperature (0.0 = greedy) [default: 0.7]
      --thinking <THINKING>        Qwen3 thinking mode: `off` injects `/no_think` and prefills a
      closed `<think></think>` block (direct answer, no reasoning); `on` injects `/think` (force
      reasoning); `auto` trusts the model's trained default. CLI defaults to `off` because Qwen3's
      trained default is reasoning-on, which chews through small `--max-tokens` budgets inside an
      unclosed `<think>` block and makes the post-strip text empty (issue #168). Set `auto` or `on`
      for tasks that actually want reasoning, and pair with a larger `--max-tokens` so the model can
      both think and answer [default: off]
      --explain                    Show the recorded route and fallbacks on stderr
      --assignment <ASSIGNMENT>    Record this delegated request in CarHost. Supply a short,
      non-sensitive title
  -h, --help                       Print help
```

### car image

```text
Generate an image with a local MLX model

Usage: car image [OPTIONS] <PROMPT>

Arguments:
  <PROMPT>  Prompt text

Options:
  -m, --model <MODEL>        Model name
  -o, --output <OUTPUT>      Output path
      --width <WIDTH>        Image width
      --height <HEIGHT>      Image height
      --steps <STEPS>        Sampling steps
      --guidance <GUIDANCE>  CFG / guidance scale
      --seed <SEED>          Random seed
  -h, --help                 Print help
```

### car spatial

```text
Discover spatial models and reconstruct 3D assets locally

Usage: car spatial <COMMAND>

Commands:
  list      List registered spatial models, inputs, outputs and requirements
  generate  Reconstruct a local image using an installed spatial model
  help      Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car spatial list

```text
List registered spatial models, inputs, outputs and requirements

Usage: car spatial list [OPTIONS]

Options:
      --json
  -h, --help  Print help
```

#### car spatial generate

```text
Reconstruct a local image using an installed spatial model

Usage: car spatial generate [OPTIONS] --model <MODEL> --image <IMAGE> --output <OUTPUT> --runtime
<RUNTIME> --weights-dir <WEIGHTS_DIR>

Options:
  -m, --model <MODEL>              Model ID from car spatial list
      --image <IMAGE>              Local source image
  -o, --output <OUTPUT>            New file, with extension selecting a supported format
      --runtime <RUNTIME>          Trusted local provider environment containing bin/
      --weights-dir <WEIGHTS_DIR>  Local directory containing the model folders listed by car
      spatial list
      --seed <SEED>                [default: 0]
      --json
  -h, --help                       Print help
```

### car video

```text
Generate a video with a local MLX model

Usage: car video [OPTIONS] <PROMPT>

Arguments:
  <PROMPT>  Prompt text

Options:
  -m, --model <MODEL>          Model name
  -o, --output <OUTPUT>        Output path
      --width <WIDTH>          Video width
      --height <HEIGHT>        Video height
      --frames <FRAMES>        Number of frames
      --steps <STEPS>          Sampling steps
      --guidance <GUIDANCE>    CFG / guidance scale
      --fps <FPS>              Frames per second
      --seed <SEED>            Random seed
      --image <IMAGE>          Reference image for image-to-video (first frame anchor)
      --audio-video            Enable joint audio+video synthesis (text-to-(video+audio))
      --audio <AUDIO>          Audio-reference conditioning (#113) — drives video timing off the
      audio bytes using the LTX audio-to-video path. Mutually exclusive with `--audio-video` and
      `--audio-mux`
      --audio-mux <AUDIO_MUX>  Audio path for downstream muxing. The generated video is text-only
      (no audio conditioning); the path is recorded on the request so downstream tooling (e.g.
      Musicart) can find it and mux a final track. The path-records-only behavior previously hid
      behind `--audio` and silently produced text-only video; `--audio-mux` makes the intent
      explicit (Parslee-ai/car#183). Mutually exclusive with `--audio` and `--audio-video`
  -h, --help                   Print help
```

### car embed

```text
Generate embeddings for text

Usage: car embed [OPTIONS] <TEXT>

Arguments:
  <TEXT>  Text to embed

Options:
  -m, --model <MODEL>  Model name (default: Qwen3-0.6B)
  -h, --help           Print help
```

### car skills

```text
Manage learned skills (SkillRL-inspired)

Usage: car skills <COMMAND>

Commands:
  distill  Distill skills from an event log journal
  list     List skills in a memory file
  help     Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car skills distill

```text
Distill skills from an event log journal

Usage: car skills distill [OPTIONS] <JOURNAL>

Arguments:
  <JOURNAL>  Path to JSONL journal file

Options:
  -o, --output <OUTPUT>  Output skills to this JSON file (default: print to stdout)
  -h, --help             Print help
```

#### car skills list

```text
List skills in a memory file

Usage: car skills list [OPTIONS] <MEMORY>

Arguments:
  <MEMORY>  Path to memory JSON file

Options:
  -d, --domain <DOMAIN>  Filter by domain
  -h, --help             Print help
```

### car statusline

```text
One line for the harness status bar: CAR plus ready board items and asks waiting on you. Prints
nothing without a daemon, and always exits 0

Usage: car statusline [OPTIONS]

Options:
      --harness <HARNESS>  Harness id for preferences (default: claude-code)
  -h, --help               Print help
```

### car reason

```text
Reason about code: diagnose, suggest fixes, explain

Usage: car reason [OPTIONS] <PROBLEM>

Arguments:
  <PROBLEM>  Problem description or question

Options:
      --format <FORMAT>  Output format: text (default) or json [default: text]
  -h, --help             Print help
```

### car eval

```text
Evaluate agent improvement from stored trajectories

Usage: car eval [OPTIONS]

Options:
  -t, --trajectories <TRAJECTORIES>  Path to trajectory store directory (default:
  ~/.car/trajectories/)
      --json                         Output as JSON instead of human-readable
  -h, --help                         Print help
```

### car identity

```text
Show or change the name your assistant answers to — in conversation, in the host apps, and as its
voice wake word

Usage: car identity [COMMAND]

Commands:
  show      Show the current name, the spoken forms it wakes on, and where the record lives
  set       Name the assistant. Takes effect for its system prompt, the host apps, and its voice
  wake word
  set-user  Tell the assistant what to call YOU
  help      Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car identity show

```text
Show the current name, the spoken forms it wakes on, and where the record lives

Usage: car identity show

Options:
  -h, --help  Print help
```

#### car identity set

```text
Name the assistant. Takes effect for its system prompt, the host apps, and its voice wake word

Usage: car identity set [OPTIONS] <NAME>

Arguments:
  <NAME>  What to call it, e.g. `Jarvis`

Options:
      --also-hear <SPELLING>  Another way speech-to-text might hear the name, e.g. `jervis`.
      Repeatable. Only useful for voice
  -h, --help                  Print help
```

#### car identity set-user

```text
Tell the assistant what to call YOU

Usage: car identity set-user <NAME>

Arguments:
  <NAME>  Your name, or `-` to clear it

Options:
  -h, --help  Print help
```

### car init

```text
Initialize a .car/ project directory for team-shared configuration

Usage: car init [OPTIONS]

Options:
  -d, --dir <DIR>  Directory to create .car/ in (default: current directory)
  -h, --help       Print help
```

### car doctor

```text
Diagnose (and optionally repair) a CAR install: corrupt model weights, unparseable `~/.car` state
files, version skew, and leftover files from a previous install. Runs entirely against the local
filesystem — no daemon required, so it works even when `car-server` won't start

Usage: car doctor [OPTIONS] [-- <CARGO_ARGUMENTS>...]

Arguments:
  [CARGO_ARGUMENTS]...  Optional Cargo command and arguments to classify, following --

Options:
      --repair                 Apply safe repairs: purge corrupt cache files (re-pull afterward),
      clear a model directory an interrupted pull left with no weights (its links only — the
      HuggingFace blobs they point at stay), remove partial downloads in repos CAR fetches whole
      that no writer holds and nothing has written for a day, remove empty event journals inside the
      state root (never through a symlink), back up unparseable state files, refresh the version
      stamp, and (on macOS) link a missing, dangling, or wrong-bundle `car-mcp` beside a
      bundle-linked `car`. Never deletes unrecognized entries or anything not provably corrupt, and
      never overwrites a regular file
      --deep                   Deep-verify model weights (recompute sha256 vs the HuggingFace etag)
      instead of the cheap presence/non-empty check. Slower but catches truncated-but-non-empty
      corruption
      --build                  Inspect Cargo configuration, compile-cache eligibility, and current
      build admission
      --json                   Print the build report as JSON
      --directory <DIRECTORY>  Directory used for Cargo configuration discovery
  -h, --help                   Print help
```

### car feedback

```text
Report a problem to Parslee. Captures a redacted diagnostic bundle (your description, health and
model counts, OS, and a version stamp) into the local outbox at `~/.car/feedback-outbox` — nothing
is uploaded by this command; CAR tries to send a report saved while signed in to Parslee in the
background, and `car feedback --list` shows whether it went. One saved signed out stays on this
computer for `--export`. Works with the daemon down, like `car doctor`. macOS and Windows; Linux
needs its own leak-path audit first

Usage: car feedback [OPTIONS]

Options:
      --attach-logs                Review recent logs and confirm before attaching them to this
      report. Logs can contain private text. Requires an interactive terminal
      --description <DESCRIPTION>  What went wrong (10–5000 characters). Prompts when omitted
      --list                       List your saved reports and their status in plain language
      --show <ID>                  Print exactly what a saved report holds (its redacted bundle)
      --export <ID|latest> <PATH>  Save a report's redacted bundle to a file: `--export <ID|latest>
      <PATH>`
  -h, --help                       Print help
```

### car update

```text
Update the locally-installed `car` CLI and its sibling `car-server` daemon to the latest release (or
`--version <X.Y.Z>`), in place — or ask a running CarHost to check its configured feed when bundled.
CarHost follows the selected channel and cannot pin a version. Supervised agents use Agent
Permissions for car_update. Codex sessions can use the car_update collaboration tool. macOS may
require a password. Reconciles the drift that otherwise builds up when one channel updates and
another doesn't (e.g. CarHost.app auto-updates its bundled daemon via Sparkle but leaves the
`/usr/local/bin/car` CLI behind). The npm/PyPI `car-runtime` client packages are separate — this
command never touches them; `car doctor` reports which of your agents have drifted, and prints the
exact command per environment. Both remedies pin: `npm install car-runtime@<version>` (`npm update`
CANNOT cross a 0.x minor — npm reads `^0.41.0` as `>=0.41.0 <0.42.0`, so it is a no-op) and
`<venv>/bin/python -m pip install -U car-runtime==<version>` (a bare `-U` can be silently defeated
by the consumer's own pin, and the wrong interpreter installs into an environment that does not hold
the stale wheel). On macOS it also creates the `car-mcp` link beside a `car` that links into
CarHost.app (or replaces a dangling / wrong-bundle one): Sparkle never re-runs the package
postinstall, so an install that predates `car-mcp` lacks it. It also re-pins the CAR plugin in
Claude Code and Codex to the release now installed, when that plugin's marketplace already follows
Parslee-ai/car (or points at a folder that no longer exists); a marketplace on your own checkout or
fork is reported, never replaced. Exits with an error when an agent's `car-runtime` could not be
updated. When `car` came with the CAR app, exit status 0 means the app was asked and answered, not
that an update is installed: finish it in the CAR window

Usage: car update [OPTIONS]

Options:
      --check              Report whether a newer version exists without downloading anything
      --version <VERSION>  Install a specific version (e.g. `0.34.0`) instead of the latest
      --force              Re-install even if already on the target version (repair a partial or
      corrupt install)
      --json               Print the CAR app's answer as a line of JSON on stdout instead of a
      sentence. Only for a `car` that came with the CAR app
  -h, --help               Print help
```

### car purge

```text
Remove this CAR install's own state under `~/.car` (config, logs, managed models, binaries) and reap
any OS-level schedules CAR installed — for a clean slate before a reinstall. On macOS this also
clears CarHost.app's user-level state and resets its privacy (TCC) permissions, so a reinstall
really does re-run permission onboarding. NEVER touches the shared HuggingFace model cache (other
tools use it); managed models are symlinks into it, so only the links are removed, not the multi-GB
blobs. (To uninstall a single contributed agent instead, use `car uninstall <id>`.)

Usage: car purge [OPTIONS]

Options:
      --dry-run           Show what would be removed and exit without deleting anything
  -y, --yes               Skip the confirmation prompt
      --keep-secrets      Keep `~/.car/secrets` (the key store on a Linux machine with no Secret
      Service), and a leftover `~/.car/env` that may hold the only copy of a key, so a reinstall
      doesn't need API keys re-entered
      --keep-permissions  macOS: keep CarHost.app's privacy (TCC) grants — Accessibility, Screen
      Recording, Automation, … — instead of resetting them. For using `car purge` as a state reset
      rather than an uninstall
  -h, --help              Print help
```

### car code

```text
Open a coding conversation in your repository. Ask questions, plan a change, or describe work to
implement; review the checks and edits, then keep iterating in the same conversation.

Check the conversation title before requesting changes. An editable conversation edits your current
checkout directly. To review a separate task first, use /build. CAR runs it in an isolated git
worktree and asks before applying changes to your checkout.

Task text or execution options other than --engine and --model select the single-task workflow with
an approval menu. Apply reviewed edits to your checkout or use --delivery branch to publish a
branch. With --yes, delivery defaults to a branch. Use a conversation to answer questions while a
task runs.

Usage: car code [OPTIONS] [INTENT]...

Arguments:
  [INTENT]...
          Task intent. Supplying it selects the single-task workflow; omit it to open a continuous
          interactive conversation

Options:
      --resume <RESUME>
          Resume a saved repository conversation by its displayed id. With --engine, the resumed
          conversation starts its tasks on that engine

      --repo <REPO>
          Repository to work on. Relative paths (`.`, `../sibling`) resolve against your current
          directory (default: `.`)

      --engine <ENGINE>
          Engine: `auto` | `native` | `external[:agent_id]` | `foreman[:agent_id]`. Foreman farms
          subtasks to the external CLI in parallel worktrees behind a merge-verify gate; auto
          prefers it for broad tasks. With no task text on a terminal, opens the conversation and
          starts every task from it on this engine. An external or foreman engine with a chosen
          --model keeps the single-task workflow, because a conversation with a chosen model runs
          its tasks natively

      --distributed
          Spread a foreman run's subtasks across reachable CAR instances instead of this machine
          alone.

          **Spends agent quota — on other machines too.** The merge-verify gate and delivery stay
          here: a peer returns a patch, this host gates it, so the run still ends in a pull request
          you approve. Requires `--engine foreman[:agent_id]`; any other engine runs locally and
          says so. See `car fleet peers` for who is reachable.

      --worker <WORKERS>
          Restrict a distributed run to these instances. Repeatable; default is every instance that
          can serve this repository

      --delivery <DELIVERY>
          Deliver reviewed edits to your checkout (the default when you are there to answer the
          prompt), or explicitly publish a branch. With `--yes` the default is `branch`: an
          unattended run never writes into your checkout unless you ask for it with `--delivery
          checkout`

          [possible values: checkout, branch]

  -y, --yes
          Skip the interactive approval menu and delivery prompts. The one-screen outcome summary
          and outcomes-file path are still shown. Delivery defaults to publishing a branch; pass
          `--delivery checkout` to apply the result to your checkout unattended

      --max-iterations <MAX_ITERATIONS>
          Max plan→edit→verify iterations before giving up. Default is unbounded; 0 = unbounded

      --contract-file <CONTRACT_FILE>
          Use this outcome contract (JSON, the OutcomeContract shape) instead of the derived
          proposal; it is validated before acceptance

      --model <MODEL>
          Choose a model (see `car models list`). In a conversation, saves the choice for replies
          and new native tasks; --resume restores it unless overridden here. Use `auto` to clear a
          conversation's saved choice. For a single task, pins native planning, check revision, and
          execution, overriding `~/.car/coder.toml`; omitted keeps the configured default

      --browser
          Expose the assistant's browser tools to this coder session. Off by default; calls remain
          policy-gated and recorded in coder events

      --lattice <PROJECT>
          Join this run to the daemon's Lattice under PROJECT, so Claude Code, Codex and CAR agents
          in that project can find it by capability, message it, and see its work claims; the run
          gets peer tools. Selects the native engine. Pair with `--capability` to say what it is
          good at

      --capability <TAG>
          A capability tag this run advertises as a node (repeatable), e.g. `--capability rust
          --capability parser-debugging`. Needs `--node`

      --isolate-external-network
          Run an external engine (`--engine external:<id>`) with no route off this machine: no web
          search or fetch, browser, app connectors or MCP servers, and a shell without network.
          Codex and Claude Code support it; an engine that cannot guarantee it refuses to start

      --external-api-key-credential
          Let an external engine authenticate with a provider API key from the environment
          (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, ...). Without it those keys are removed and the
          engine uses its own login

      --accept-partial-protection
          Start even when part of what a contract check runs could not be resolved, so the builder
          could edit it. The run accepts exactly the partial protections shown in the proposal;
          without this flag such a run does not start

  -h, --help
          Print help (see a summary with '-h')

Examples:
  car code                         Start a conversation here
  car code --repo ../project       Work in another repository
  car code --resume <id>           Reopen a saved conversation
  car code --model <id>            Start with a chosen model
  car code --engine native         Run this conversation's tasks on one engine
  car code "Fix the export test"  Run one task with approval

In a conversation: /help shows controls, /model chooses a model,
/stop interrupts a reply, /sessions opens coding tasks, and /resume
opens saved conversations. The exit summary prints the resume command.
```

### car board

```text
Fullscreen supervision board for coder sessions — one screen for every run on this host, whoever
started it (`car code`, CarHost, milo, another board). Attach to a run's full history, confirm its
outcome contract, answer its questions, approve its diff, or scope work in a repo-grounded
discussion first. It shows and acts on every run, authenticating with CAR's local host key; a board
launched by an agent cannot. Closing the board never stops a run.

`car board items` is a different board: the shared work board of what every session has in flight
(see `car board items --help`).

Usage: car board [OPTIONS]
       car board <COMMAND>

Commands:
  intake      Review and sign issuer-staged internal intake terms in a personal terminal
  items       List the shared work board: what is in flight, who is driving it, and what it waits on
  (the coder-session monitor is plain `car board`)
  history     One item's history: each change, the session that made it, comments
  comment     Comment on any item on your boards, as the operator. The way to reach a session
  through its item when its session or org cannot be messaged, such as an item a host-run Codex
  thread wrote with no org binding. A comment never changes the item
  delete      Delete a card from your personal board, or from an organization's board that CAR keeps
  on this computer. You can restore it for at least 90 days; after that CAR erases it from this
  computer. A card on an organization's shared board can't be deleted yet
  restore     Put a deleted card back, with its history and comments
  deleted     List the deleted cards you can still restore
  claim       Take an item on an organization's shared board, as the person. It becomes yours and
  leaves everyone else's Ready
  check-in    Check in on an item you hold, so it does not go stale
  release     Let go of an item you hold: it is open with no owner again
  handoff     Offer an item you hold to another member; it stays yours until they accept
  assign      Ask a member to take an unowned item, or clear a pending assignment
  accept      Accept a handoff or assignment that names you
  decline     Decline a handoff or assignment that names you
  transition  Change the state or note of an item you hold (or created while unowned).
  standards   Your organization's standards document: show it, set it (an org Owner or Admin), or
  opt out of it on this CAR
  brief       The briefing a session starts with, for the current directory's branch
  setup       Set an organization's sealed shared board up on Parslee. It can't be undone: from then
  on every member's CAR uses the sealed board, and items on the current board are kept on this
  device but no longer shown; move what you still need. Only a person runs this, at a terminal: it
  asks them to type the organization. Exits with code 4 if delivery or reply times out so scripts
  can distinguish an uncertain outcome from confirmed success (0), failure (1), or usage error (2)
  settle-pr   Settle the work cards whose `refs.pr` names a GitHub pull request, as the person:
  `done` once it merged, `abandoned` once it closed without merging (not a card another card is
  blocked by, and none when the board lists only part of its cards). Asks GitHub once. Only a card
  you hold, or one you created that nobody holds, can change; the rest are listed with the reason.
  Policies and findings are never settled. `scripts/pr-land.sh` runs this after it merges a pull
  request
  reconcile   Make a project's board follow its code host (opt-in). On a board kept on this device,
  the daemon then marks items done or abandoned when their PR merges or is abandoned, moves them to
  review when a PR opens, and opens and closes a "main is red" incident per failing pipeline, every
  few minutes. On an organization's sealed board it changes no item's state: it only adds a signed
  PR-outcome note to items that name a PR, and only when the organization lists a code-host account
  this CAR holds, so `add --org` is refused for a sealed board without one. The session-end sweep
  and `car board settle-pr` settle cards there
  help        Print this message or the help of the given subcommand(s)

Options:
      --repo <REPO>
          Repository the board opens against — pre-fills new runs and grounds discussions. Relative
          paths (`.`, `../sibling`) resolve against your current directory (default: `.`)

  -h, --help
          Print help (see a summary with '-h')
```

#### car board intake

```text
Review and sign issuer-staged internal intake terms in a personal terminal

Usage: car board intake [OPTIONS] --org <ORG> --account <ACCOUNT> --archive <ARCHIVE> <ACTION>

Arguments:
  <ACTION>
          Possible values:
          - initial:     Request the configured first proposal without authorizing work
          - next:        Request a new batch using the terms of a completed and withdrawn allocation
          - consent
          - approve
          - withdraw
          - replacement: Ask for replacement terms for unfinished work using the original stopped
          terms

Options:
      --org <ORG>
          Organization ID of the active personal login

      --account <ACCOUNT>
          Account ID of the person making this decision

      --terms <TERMS>
          Exact issuer JSON. Required for every action except initial

      --archive <ARCHIVE>
          Absolute path to a dedicated private directory for signed requests and receipts

  -h, --help
          Print help (see a summary with '-h')
```

#### car board items

```text
List the shared work board: what is in flight, who is driving it, and what it waits on (the
coder-session monitor is plain `car board`)

Usage: car board items [OPTIONS]

Options:
      --project <PROJECT>
      --state <STATE>            open, in_progress, waiting, review, done, abandoned
      --kind <KIND>              work, incident, policy, ask, finding
      --related-to <RELATED_TO>  Items related to a ticket, branch, PR, or item id
      --all                      Include done and abandoned items older than 14 days
      --org <ORG>                An organization this CAR holds a login for (default: personal)
      --json
  -h, --help                     Print help
```

#### car board history

```text
One item's history: each change, the session that made it, comments

Usage: car board history [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --org <ORG>
      --json
  -h, --help       Print help
```

#### car board comment

```text
Comment on any item on your boards, as the operator. The way to reach a session through its item
when its session or org cannot be messaged, such as an item a host-run Codex thread wrote with no
org binding. A comment never changes the item

Usage: car board comment [OPTIONS] <ID> <BODY>

Arguments:
  <ID>
  <BODY>  The comment (at most 2 KB)

Options:
      --org <ORG>
  -h, --help       Print help
```

#### car board delete

```text
Delete a card from your personal board, or from an organization's board that CAR keeps on this
computer. You can restore it for at least 90 days; after that CAR erases it from this computer. A
card on an organization's shared board can't be deleted yet

Usage: car board delete [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --org <ORG>
  -h, --help       Print help
```

#### car board restore

```text
Put a deleted card back, with its history and comments

Usage: car board restore [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --org <ORG>
  -h, --help       Print help
```

#### car board deleted

```text
List the deleted cards you can still restore

Usage: car board deleted [OPTIONS]

Options:
      --org <ORG>
      --json
  -h, --help       Print help
```

#### car board claim

```text
Take an item on an organization's shared board, as the person. It becomes yours and leaves everyone
else's Ready

Usage: car board claim [OPTIONS] --org <ORG> <ID>

Arguments:
  <ID>

Options:
      --check-in-hours <CHECK_IN_HOURS>
          How often you promise to check in, in hours (default 24)
      --force
          Take it even though unfinished work blocks it. Only the item's creator or an org Admin may
      --org <ORG>

  -h, --help
          Print help
```

#### car board check-in

```text
Check in on an item you hold, so it does not go stale

Usage: car board check-in [OPTIONS] --org <ORG> <ID>

Arguments:
  <ID>

Options:
      --check-in-hours <CHECK_IN_HOURS>
      --org <ORG>
  -h, --help                             Print help
```

#### car board release

```text
Let go of an item you hold: it is open with no owner again

Usage: car board release --org <ORG> <ID>

Arguments:
  <ID>

Options:
      --org <ORG>
  -h, --help       Print help
```

#### car board handoff

```text
Offer an item you hold to another member; it stays yours until they accept

Usage: car board handoff --to <TO> --org <ORG> <ID>

Arguments:
  <ID>

Options:
      --to <TO>    The member's account
      --org <ORG>
  -h, --help       Print help
```

#### car board assign

```text
Ask a member to take an unowned item, or clear a pending assignment

Usage: car board assign [OPTIONS] --org <ORG> <ID>

Arguments:
  <ID>

Options:
      --to <TO>    The member's account
      --clear      Clear the pending assignment instead
      --org <ORG>
  -h, --help       Print help
```

#### car board accept

```text
Accept a handoff or assignment that names you

Usage: car board accept --org <ORG> <ID>

Arguments:
  <ID>

Options:
      --org <ORG>
  -h, --help       Print help
```

#### car board decline

```text
Decline a handoff or assignment that names you

Usage: car board decline --org <ORG> <ID>

Arguments:
  <ID>

Options:
      --org <ORG>
  -h, --help       Print help
```

#### car board transition

```text
Change the state or note of an item you hold (or created while unowned).

Usage: car board transition [OPTIONS] --state <STATE> <ID>

Arguments:
  <ID>

Options:
      --state <STATE>            open, in_progress, waiting, review, done, abandoned.
      --note <NOTE>              Current state summary (at most 1 KB).
      --waiting-on <WAITING_ON>  Who or what the item waits on (pass empty string to clear).
      --org <ORG>                An organization this CAR holds a login for (default: personal).
  -h, --help                     Print help
```

#### car board standards

```text
Your organization's standards document: show it, set it (an org Owner or Admin), or opt out of it on
this CAR

Usage: car board standards <COMMAND>

Commands:
  show     Show the standards document your organization set, and whether this CAR loads it into
  your sessions
  set      Set the organization's standards document (an org Owner or Admin). Every member's CAR
  shows it at the start of each coding session
  opt-out  Stop loading this organization's standards document into your sessions on this CAR. The
  briefing still says it exists
  opt-in   Load this organization's standards document into your sessions again
  help     Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car board brief

```text
The briefing a session starts with, for the current directory's branch

Usage: car board brief [OPTIONS]

Options:
      --org <ORG>
  -h, --help       Print help
```

#### car board setup

```text
Set an organization's sealed shared board up on Parslee. It can't be undone: from then on every
member's CAR uses the sealed board, and items on the current board are kept on this device but no
longer shown; move what you still need. Only a person runs this, at a terminal: it asks them to type
the organization. Exits with code 4 if delivery or reply times out so scripts can distinguish an
uncertain outcome from confirmed success (0), failure (1), or usage error (2)

Usage: car board setup --org <ORG>

Options:
      --org <ORG>  The organization (one this CAR holds a login for)
  -h, --help       Print help
```

#### car board settle-pr

```text
Settle the work cards whose `refs.pr` names a GitHub pull request, as the person: `done` once it
merged, `abandoned` once it closed without merging (not a card another card is blocked by, and none
when the board lists only part of its cards). Asks GitHub once. Only a card you hold, or one you
created that nobody holds, can change; the rest are listed with the reason. Policies and findings
are never settled. `scripts/pr-land.sh` runs this after it merges a pull request

Usage: car board settle-pr [OPTIONS] <PR>

Arguments:
  <PR>  The pull request's GitHub link, or `owner/name#N`

Options:
      --org <ORG>  One organization's board (default: every organization this CAR holds a login for)
  -h, --help       Print help
```

#### car board reconcile

```text
Make a project's board follow its code host (opt-in). On a board kept on this device, the daemon
then marks items done or abandoned when their PR merges or is abandoned, moves them to review when a
PR opens, and opens and closes a "main is red" incident per failing pipeline, every few minutes. On
an organization's sealed board it changes no item's state: it only adds a signed PR-outcome note to
items that name a PR, and only when the organization lists a code-host account this CAR holds, so
`add --org` is refused for a sealed board without one. The session-end sweep and `car board
settle-pr` settle cards there

Usage: car board reconcile <COMMAND>

Commands:
  add     Watch a project: its board items follow the repository's PRs and main pipelines
  list    List watched projects
  remove  Stop watching a project
  help    Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

### car do

```text
CAR Assistant: a general-purpose agent that works out of the box.

With a goal it runs once and prints the result; with no goal it opens an interactive REPL. It comes
wired with files, a real shell, web access, and durable memory, and runs sandbox-first (a hardened
Docker container) so edits are isolated. `--local` runs on the host; `--serve` runs it as a
supervised, conversational agent for CarHost.

Usage: car do [OPTIONS] [GOAL]...

Arguments:
  [GOAL]...
          What you want done, in plain English. Omit for an interactive REPL, or with --resume to
          reuse the checkpointed goal

Options:
      --resume <SESSION_OR_RUN_ID>
          Continue a session (`ses_...`) or a prior one-shot run from its latest durable checkpoint.
          A session continues where its journal left off; a turn waiting on an approval is asked
          again at a terminal, or answered with --approve/--deny. For a run, the original goal may
          be omitted or repeated exactly; a different goal and a changed model-visible tool set are
          refused

      --approve <GATE_ID>
          With --resume, approve the gate the session's turn waits on and finish the turn

      --deny <GATE_ID>
          With --resume, deny the gate the session's turn waits on and finish the turn without that
          call

      --pull-request [<TITLE>]
          With --resume, ask to publish the session's work as a pull request titled TITLE, or after
          the session's goal. CAR runs the session's check first and asks only when it passes.
          --approve then pushes the branch and opens the pull request

      --local
          Run on the LOCAL host instead of the default Docker sandbox. Writes and shell then require
          --full-access

      --local-confined
          Use this Mac's own tools for this run, in a confined shell with no network, instead of the
          Docker sandbox. Needs a Git repository. Commands run without asking. CAR refuses common
          commands such as cat, grep, ls and cp on paths outside the repository, and programs
          written inline, as in `python3 -c`. A script or program can still read most files this
          account can read, except sign-in files and CAR's own data. Commands can write only inside
          the repository and private temporary folders. What they print goes to the model you are
          using. They cannot reach the internet or services on this Mac, even in a trusted
          repository, so a test that starts its own server fails. Web, browser, mail, message, app
          and connector tools are turned off. Picture, speech, video and film tools use only models
          already on this Mac, and run without asking. Helpers get the file and media tools only. If
          this Mac cannot confine the folder, the run stops before it starts. A session that used it
          can only be resumed with it

  -y, --full-access
          Allow file writes and shell on the local host without asking, until the run has read
          outside content, such as a web page or a command's output. After that, a call that could
          send data out needs approval, and that includes every local shell command. File edits
          still run. With -p or --json the run stops there and prints the command that approves the
          call. (Writes and shell in the sandbox run without this.)

      --mode <TIER>
          Permission tier: `read_only` refuses every edit and command, `sandbox_edit` edits inside
          the sandbox and asks before anything that reaches further, `full_access` is
          `--full-access`. It overrides `mode` under `[permissions]` in config.toml, and a tier
          above that table's `ceiling` is refused. With --resume it changes the session's saved
          tier. `/mode` switches it in the REPL

  -p, --print
          Run headless: print the answer and exit without ever asking at the terminal. A call that
          needs approval waits on a durable gate. Needs a goal or --resume

      --dir <DIR>
          Working directory (default: current directory)

      --model <MODEL>
          Inference model id, run exactly as named (CAR_DO_MODEL names one too). With none named,
          car do takes the first route that works, in this order: a local tool-capable model that
          fits this machine, a reviewed free OpenRouter route with quota left, a ChatGPT
          subscription signed in here, and last paid Parslee inference, which runs only after a
          person allows it (`car paid-inference`)

      --image <IMAGE>
          Docker image for the sandbox (default: python:3.11, which bundles git/gcc/curl). Ignored
          with --local

      --max-turns <MAX_TURNS>
          Safety cap on agent turns. This is a backstop, not the expected stop: the loop ends on its
          own when the model finishes (stops calling tools). 12 was too low for whole-project builds
          — it cut real work off mid-task; raise it further for large jobs

          [default: 50]

      --until <SHELL>
          Goal mode: keep working until this shell command exits 0 (a DETERMINISTIC completion check
          the runtime runs itself — unlike `/goal`, which asks a model to judge the transcript).
          Re-drives the agent each round with the failure as guidance. E.g. `--until 'cargo test
          -q'`

      --infer-until
          Infer a deterministic --until check from the prompt and working directory, then run goal
          mode. Refuses to run if no concrete check can be inferred

      --goal-max-iterations <GOAL_MAX_ITERATIONS>
          In goal mode, the hard cap on re-drive iterations (the governor's turn budget). A hard
          bound, not a soft prose clause

          [default: 10]

      --serve
          Run as a supervised, conversational agent (for CarHost / agents.chat)

      --governed-host
          Run the supervised assistant on the real host with repository, approval, and
          durable-action governance. Requires an explicit `--dir` naming a Git repository; rejects
          `/` and the home directory

      --json
          Machine-readable output for a calling agent or script: exactly one JSON document on
          stdout, JSONL progress events on stderr, and no human progress rendering. Needs a goal —
          there is no JSON shape for an interactive REPL. See docs/car-do-json.md

      --response-format <MODE>
          Constrain the final answer to JSON. Applies to the final answer only; tool turns are
          unconstrained (a JSON-constrained request suppresses tool use). The loop checks the final
          answer itself and, if it is not a JSON object, re-asks the model ONCE with no tools and
          JSON mode on before returning; an answer that already parses costs no extra call.
          Provider-dependent on that repair turn: OpenAI-protocol and OpenRouter (which forwards it
          to the upstream provider) enforce it; Anthropic-protocol models reject it. Mutually
          exclusive with --json-schema. (Unrelated to --json, which shapes car's own output.)

          [possible values: json_object]

      --json-schema <FILE>
          Constrain the final answer to JSON matching this JSON Schema file. The schema's `title`
          names it for providers that want one. Applies to the final answer only, with the same
          one-shot tool-less repair and provider caveats as --response-format; the loop validates
          the final answer against the schema itself (a valid-JSON answer of the wrong shape is
          repaired too). Mutually exclusive with --response-format

      --strict-model
          Make a model that cannot honor --response-format or --json-schema a startup error instead
          of a warning. Every model car do runs is already pinned: a named model runs exactly as
          named, and the default route never switches models mid-task

      --context-window <TOKENS>
          Bound the running conversation to this many tokens instead of the model's registry window
          (older middle turns are compacted out to fit, as they are against the real window). Use it
          to tighten: a value above the model's known window is clamped back down to it, because
          letting the history overflow the real window is exactly the provider-side truncation
          compaction exists to prevent

      --max-delegations <N>
          Run-level cap on `delegate` sub-agent calls. A call past the cap (or past the
          300-child-turn budget) returns an error result to the assistant instead of spawning, so a
          delegating run cannot amplify its model calls without bound

          [default: 20]

      --org <ORG>
          Work in this organization (one a signed-in login holds). Omitted, the run binds the
          repository's declared org, else your default org (`car auth default-org`), else runs as
          personal work. Its memory, learned repairs, trajectories and receipts stay in that org's
          private store, and your own-account tools (Mail, Calendar, M365, Studio, automation,
          iMessage) are left out. Needs the daemon. Not with --serve: a served agent's organization
          is fixed when it is registered with the daemon

      --personal
          Run as personal work even where a default org applies. Refused in a repository that
          declares an org. Not with --serve

      --no-telemetry
          Do not record this run for execution-data collection, even when telemetry is on

  -h, --help
          Print help (see a summary with '-h')
```

### car policy-check-hook

```text
Evaluate a host's proposed tool call against `.car/policies/` and answer on stdout with that host's
hook decision envelope.

Reads a Claude Code, Codex, or Antigravity `PreToolUse` payload on stdin. Wire it into a plugin as a
`PreToolUse` command hook and the operator's policy rules govern the agent in their editor, not just
CAR's own loop.

Fails OPEN on anything it cannot evaluate (and says why on stderr), and CLOSED on a genuine deny —
including a policy file that will not parse.

Usage: car policy-check-hook

Options:
  -h, --help
          Print help (see a summary with '-h')
```

### car peer-inbox-hook

```text
Tell a running Claude Code session that colleagues' messages wait for it. Wired by the CAR plugin as
a Claude Code hook (after a prompt or a tool call, and before stopping); reads the count `car
claude`'s collaboration server keeps. Prints nothing outside a `car claude` session, and always
exits 0

Usage: car peer-inbox-hook

Options:
  -h, --help  Print help
```

### car peer-inbox-wait

```text
Wait for idle wake decisions on an enrolled session's `<pending>.wake` record.

In default Claude Code `Stop` hook mode (`asyncRewake`), waits until the wake count rises and exits
with `--wake-exit` (default 2, with text on stderr). Exits 0 immediately on Antigravity synchronous
`Stop` hooks, when a live session wake bridge owns `<pending>.bridge`, outside an enrolled session,
or when the session ends.

With `--json`, `--watch`, `--session`, `--pid`, `--after-seq`, or `--timeout-secs`, runs in non-hook
mode (no stdin read): `--json` emits one v1 JSON wake event on stdout and exits 0 (usable directly
as a reactive background command in Antigravity), and `--watch` streams newline-delimited v1 JSON
wake events for external hosts/orchestrators.

Usage: car peer-inbox-wait [OPTIONS]

Options:
      --wake-exit <WAKE_EXIT>
          Exit code for the wake in plain text / hook mode. Claude Code wakes on 2, but so does any
          clap usage error, so the plugin asks for a distinct code and its shell wrapper turns only
          that one into 2 (car#5081). Ignored when `--json` or `--watch` is set (those exit 0)

          [default: 2]

      --session <SESSION>
          Watch a specific enrolled session id (`<CAR_HOME>/run/<id>.pending.wake`) instead of
          walking the current process tree

      --pid <PID>
          Watch the enrolled session owned by this assistant process id (`<CAR_HOME>/run/<id>.pid`).
          Waits for enrollment while the process stays alive

      --after-seq <AFTER_SEQ>
          Wake immediately if `<pending>.wake` already has `seq > AFTER_SEQ`, avoiding races between
          turns

      --json
          Emit a v1 JSON wake event on stdout and exit 0 (skips stdin)

      --watch
          Stream newline-delimited v1 JSON wake events on stdout until the session ends or
          `--timeout-secs` elapses (skips stdin, exits 0)

      --timeout-secs <TIMEOUT_SECS>
          Stop waiting quietly with exit 0 after this many seconds

  -h, --help
          Print help (see a summary with '-h')
```

### car board-hook

```text
Brief a coding-assistant session from the shared work board. Wired by the CAR plugin as a Claude
Code hook: at session start it adds the briefing (at most 30 lines), and on each prompt a line when
items on the current branch changed. Prints nothing without a daemon, and always exits 0

Usage: car board-hook

Options:
  -h, --help  Print help
```

### car collab-goal-hook

```text
Keep a coding-assistant session working on its collaborations' goals. Wired by the CAR plugin as a
Claude Code and Codex hook: before a stop, while a goal is not achieved and something there waits on
this session, it holds the stop with what to do (`collab.goal.next`), and holds again only when that
work differs from the last list it held on or the empty list it last saw, however many prompts
arrive, and at most a few times between prompts; at session start and on each prompt it adds a line
saying what waits. At session start it also adds one line for each chartered championship swarm the
session takes part in: counts from its onboarding packet and a pointer at `collab_swarm`. Prints
nothing outside an enrolled session or without a daemon, and always exits 0

Usage: car collab-goal-hook

Options:
  -h, --help  Print help
```

### car session-end-hook

```text
Take a coding-assistant session out of every CAR collaboration it is a member of when it ends. Wired
by the CAR plugin as the Claude Code and Codex `SessionEnd` hook: it leaves each collaboration as
that session only, so its person and their other sessions stay members. Claude Code's `/clear` and
`/resume` keep the session running and leave nothing. Acts only for the session enrolled under the
assistant that fired the hook, prints nothing, gives up after a few seconds, and always exits 0

Usage: car session-end-hook

Options:
  -h, --help  Print help
```

### car session-signal-hook

```text
Record that a coding-assistant session is waiting on its person: a permission prompt or a question.
Wired by the CAR plugin as Claude Code's `PermissionRequest` and `Notification` hooks and
`PreToolUse` for `AskUserQuestion`, so CarHost can show the session as waiting on you. Records a
tool name at most, prints nothing, decides nothing, and always exits 0

Usage: car session-signal-hook

Options:
  -h, --help  Print help
```

### car session-permission-hook

```text
Let the person answer a coding session's permission prompt from CarHost or their phone. Wired by the
CAR plugin as its own Claude Code `PermissionRequest` hook group: the prompt stays answerable at the
keyboard, and after a pause CAR raises it as an approval. Prints the person's decision when they
answer through CAR, and nothing otherwise

Usage: car session-permission-hook

Options:
  -h, --help  Print help
```

### car subagent-seat-hook

```text
Give each subagent of a coding-assistant session its own CAR identity. Wired by the CAR plugin as a
Claude Code hook: before a collaboration tool call it records, under the call's id, who is making it
(the session or one of its subagents), which tool and which arguments, and the collaboration server
serves the call only on that record; a call it did not vouch for is refused there. When a subagent
stops it removes that subagent's identity. Prints nothing on stdout. Exits 2, which blocks the call,
when it cannot read the event it was handed; otherwise exits 0

Usage: car subagent-seat-hook

Options:
  -h, --help  Print help
```

### car delegate-hook

```text
Keep a delegated-work record for each Claude Code subagent. Wired by the CAR plugin as Claude Code's
`SubagentStart` and `SubagentStop` hooks: a start records the subagent as running under its session,
a stop records it done with its last message. CarHost and `machine.sessions` show the record under
the session. Prints nothing and always exits 0

Usage: car delegate-hook

Options:
  -h, --help  Print help
```

### car worktree

```text
Lease a warm git worktree from this repo's pool instead of creating one per task (acquire, release,
status, reclaim, remove, clean, and `hook` for the CAR Claude Code plugin). Off until the repo
commits .car/worktree-pool.toml with `enabled = true`

Usage: car worktree <COMMAND>

Commands:
  acquire  Lease a slot checked out on BRANCH and print its path (the only line on stdout)
  release  Give a slot back: park it detached on the base, lock it, and drop the lease
  status   Show the pool: each slot free or leased (branch, owner, pid, DEAD when the holder is
  gone, UNKNOWN when a damaged lease cannot say, since when), and this repo's other worktrees
  reclaim  Free leases whose holder process is gone (clean slots only, unless --archive-dirty)
  remove   Delete one idle pool slot from disk, build output included
  clean    Find stale ad-hoc worktrees of this repo; archive, then remove them with --apply (dry run
  otherwise)
  hook     Claude Code's WorktreeCreate, WorktreeRemove and SubagentStop hook, wired by the CAR
  plugin; reads the hook's JSON on stdin
  help     Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help

Turn the pool on for a repo by committing .car/worktree-pool.toml with `enabled = true`.

Environment:
  WT_POOL_OWNER    who holds the lease (default: CLAUDE_CODE_SESSION_ID)
  WT_POOL_PID      a process that lives as long as the work; the lease dies with it
                   (default: CLAUDE_PID). Not the pid of a one-off shell.
  WT_POOL_OFFLINE  1 = never fetch; use the refs already here (same as --offline)
  WT_POOL_HOOK_WAIT
                   minutes `hook` waits for a slot when the pool is full (default 10)

Per-machine git config: wtpool.size (default 6; re-read while an acquire
waits), wtpool.dir (default <parent>/<repo>-pool), wtpool.prepare (overrides
the file's `prepare`), wtpool.idleMinutes (default 30; WT_POOL_IDLE_MINUTES
overrides): how long a slot sits with no edit and no new lease before it can be
freed while its holder lives. Acquiring your branch again renews its lease.

A slot whose work is merged into the base, clean and idle that long is freed by
any reclaim. When every slot is leased, an acquire also takes one slot, the
longest idle first, whose work is clean, idle that long and pushed: every commit
is on its branch's upstream (the remote branch it tracks, else origin/<branch>).
A slot with an unpushed commit, an uncommitted change, a stash from its branch
or a process running in it is never taken. Nothing is lost: the branch and the
slot's build output stay, apart from the paths the repo's release_clears lists,
which are subject to the warm budget and safety checks. `status` lists a released branch for a day,
and its
holder's next acquire of it says what happened.

Exit codes:
  0  done
  2  error or refusal (the reason is on stderr)
  3  every slot is leased (acquire): wait (--wait), reclaim, or ask a holder to
     release. Do not fall back to `git worktree add`.
```

#### car worktree acquire

```text
Lease a slot checked out on BRANCH and print its path (the only line on stdout)

An existing local branch is switched to, a branch on origin is tracked, otherwise BRANCH is created
from the base. The same owner acquiring the same branch again gets the same slot back without
fetching. A branch whose holder process is gone is handed over with its uncommitted work. Before a
new slot is handed out, origin is fetched (a repo with no origin is never fetched, as if --offline);
a failed fetch is fatal unless --offline. With every slot leased, dead holders' clean slots are
reclaimed first; then it waits up to --wait minutes, or exits 3. A BRANCH that looks like a commit
SHA and names no branch is refused: pass a branch name and `--base <sha>` to start it at that
commit.

Usage: car worktree acquire [OPTIONS] <BRANCH>

Arguments:
  <BRANCH>
          The branch to work on

Options:
      --repo <DIR>
          Any path inside the repository (default: the current directory)

      --base <REF>
          Start new branches from this ref (default: origin/HEAD's target, else origin/main; in a
          repo with no origin, the main checkout's branch, or its commit when detached)

      --wait <MIN>
          Wait up to this many whole minutes for a slot when the pool is full

          [default: 0]

      --offline
          Do not fetch; use the refs already here (or WT_POOL_OFFLINE=1)

  -h, --help
          Print help (see a summary with '-h')

Turn the pool on for a repo by committing .car/worktree-pool.toml with `enabled = true`.

Environment:
  WT_POOL_OWNER    who holds the lease (default: CLAUDE_CODE_SESSION_ID)
  WT_POOL_PID      a process that lives as long as the work; the lease dies with it
                   (default: CLAUDE_PID). Not the pid of a one-off shell.
  WT_POOL_OFFLINE  1 = never fetch; use the refs already here (same as --offline)
  WT_POOL_HOOK_WAIT
                   minutes `hook` waits for a slot when the pool is full (default 10)

Per-machine git config: wtpool.size (default 6; re-read while an acquire
waits), wtpool.dir (default <parent>/<repo>-pool), wtpool.prepare (overrides
the file's `prepare`), wtpool.idleMinutes (default 30; WT_POOL_IDLE_MINUTES
overrides): how long a slot sits with no edit and no new lease before it can be
freed while its holder lives. Acquiring your branch again renews its lease.

A slot whose work is merged into the base, clean and idle that long is freed by
any reclaim. When every slot is leased, an acquire also takes one slot, the
longest idle first, whose work is clean, idle that long and pushed: every commit
is on its branch's upstream (the remote branch it tracks, else origin/<branch>).
A slot with an unpushed commit, an uncommitted change, a stash from its branch
or a process running in it is never taken. Nothing is lost: the branch and the
slot's build output stay, apart from the paths the repo's release_clears lists,
which are subject to the warm budget and safety checks. `status` lists a released branch for a day,
and its
holder's next acquire of it says what happened.

Exit codes:
  0  done
  2  error or refusal (the reason is on stderr)
  3  every slot is leased (acquire): wait (--wait), reclaim, or ask a holder to
     release. Do not fall back to `git worktree add`.
```

#### car worktree release

```text
Give a slot back: park it detached on the base, lock it, and drop the lease

Below warm_min_free_gb, release tries to clear idle warm output before returning. A process in a
slot keeps its output and is reported by PID. If process inspection fails, release reports the
completed release and exits 2. Retry cleanup with `car worktree reclaim --clear-warm`.

Refused while the slot has uncommitted or untracked files, ignored files that are not build output,
an unfinished rebase, merge, cherry-pick, revert or bisect, or commits only a detached HEAD holds.
Refused for a slot leased to someone else, or to one of your subagents (`<owner>/agent-<id>`, or a
workflow subagent's `<owner>/wf_<run>-<step>-<n>`), unless --force.

Usage: car worktree release [OPTIONS] [SLOT]

Arguments:
  [SLOT]
          The slot to release (default: the checkout containing --repo or the current directory)

Options:
      --owner <PATTERN>
          Release the one slot whose lease owner matches this pattern (`*` and `?` wildcards). With
          SLOT, act only while that slot's lease still matches

      --repo <DIR>
          Any path inside the repository (default: the current directory)

      --force
          Release a slot that is not yours, or one a killed acquire left mid-switch

      --base <REF>
          Park the slot on this ref (default: origin/HEAD's target, else origin/main; with no
          origin, the main checkout's branch or commit)

  -h, --help
          Print help (see a summary with '-h')

Turn the pool on for a repo by committing .car/worktree-pool.toml with `enabled = true`.

Environment:
  WT_POOL_OWNER    who holds the lease (default: CLAUDE_CODE_SESSION_ID)
  WT_POOL_PID      a process that lives as long as the work; the lease dies with it
                   (default: CLAUDE_PID). Not the pid of a one-off shell.
  WT_POOL_OFFLINE  1 = never fetch; use the refs already here (same as --offline)
  WT_POOL_HOOK_WAIT
                   minutes `hook` waits for a slot when the pool is full (default 10)

Per-machine git config: wtpool.size (default 6; re-read while an acquire
waits), wtpool.dir (default <parent>/<repo>-pool), wtpool.prepare (overrides
the file's `prepare`), wtpool.idleMinutes (default 30; WT_POOL_IDLE_MINUTES
overrides): how long a slot sits with no edit and no new lease before it can be
freed while its holder lives. Acquiring your branch again renews its lease.

A slot whose work is merged into the base, clean and idle that long is freed by
any reclaim. When every slot is leased, an acquire also takes one slot, the
longest idle first, whose work is clean, idle that long and pushed: every commit
is on its branch's upstream (the remote branch it tracks, else origin/<branch>).
A slot with an unpushed commit, an uncommitted change, a stash from its branch
or a process running in it is never taken. Nothing is lost: the branch and the
slot's build output stay, apart from the paths the repo's release_clears lists,
which are subject to the warm budget and safety checks. `status` lists a released branch for a day,
and its
holder's next acquire of it says what happened.

Exit codes:
  0  done
  2  error or refusal (the reason is on stderr)
  3  every slot is leased (acquire): wait (--wait), reclaim, or ask a holder to
     release. Do not fall back to `git worktree add`.
```

#### car worktree status

```text
Show the pool: each slot free or leased (branch, owner, pid, DEAD when the holder is gone, UNKNOWN
when a damaged lease cannot say, since when), and this repo's other worktrees

Usage: car worktree status [OPTIONS]

Options:
      --repo <DIR>  Any path inside the repository (default: the current directory)
  -h, --help        Print help

Turn the pool on for a repo by committing .car/worktree-pool.toml with `enabled = true`.

Environment:
  WT_POOL_OWNER    who holds the lease (default: CLAUDE_CODE_SESSION_ID)
  WT_POOL_PID      a process that lives as long as the work; the lease dies with it
                   (default: CLAUDE_PID). Not the pid of a one-off shell.
  WT_POOL_OFFLINE  1 = never fetch; use the refs already here (same as --offline)
  WT_POOL_HOOK_WAIT
                   minutes `hook` waits for a slot when the pool is full (default 10)

Per-machine git config: wtpool.size (default 6; re-read while an acquire
waits), wtpool.dir (default <parent>/<repo>-pool), wtpool.prepare (overrides
the file's `prepare`), wtpool.idleMinutes (default 30; WT_POOL_IDLE_MINUTES
overrides): how long a slot sits with no edit and no new lease before it can be
freed while its holder lives. Acquiring your branch again renews its lease.

A slot whose work is merged into the base, clean and idle that long is freed by
any reclaim. When every slot is leased, an acquire also takes one slot, the
longest idle first, whose work is clean, idle that long and pushed: every commit
is on its branch's upstream (the remote branch it tracks, else origin/<branch>).
A slot with an unpushed commit, an uncommitted change, a stash from its branch
or a process running in it is never taken. Nothing is lost: the branch and the
slot's build output stay, apart from the paths the repo's release_clears lists,
which are subject to the warm budget and safety checks. `status` lists a released branch for a day,
and its
holder's next acquire of it says what happened.

Exit codes:
  0  done
  2  error or refusal (the reason is on stderr)
  3  every slot is leased (acquire): wait (--wait), reclaim, or ask a holder to
     release. Do not fall back to `git worktree add`.
```

#### car worktree reclaim

```text
Free leases whose holder process is gone (clean slots only, unless --archive-dirty)

With --clear-warm or below the warm disk floor, failed process inspection leaves affected warm
output and dead leases intact and exits 2. Other slots can still be reclaimed. --keep-build-output
skips warm cleanup.

A lease that cannot be read or names no process keeps its slot, and the output says so. Once that
file has not changed for 24 hours the holder counts as gone. `car worktree release --force <slot>`
frees it sooner.

Usage: car worktree reclaim [OPTIONS]

Options:
      --repo <DIR>
          Any path inside the repository (default: the current directory)

      --archive-dirty
          Also free dead holders' dirty slots: save the work first (tag `archive/wt/...` plus
          `<parent>/<repo>-archive/<name>/`), then reset the slot to a clean detached base. A failed
          save leaves it as it is, and a slot with no lease is never touched (see --archive-free)

      --archive-dirty-after <HOURS>
          With --archive-dirty, save and free a dead holder's dirty slot only once nothing in it has
          changed for this many hours; a slot edited more recently stays leased. Without it,
          --archive-dirty acts at once

      --archive-free <SLOT>
          Save the work in this one slot that nobody leases (tag `archive/wt/...` plus
          `<parent>/<repo>-archive/<name>/`), then reset it to a clean detached base so acquire can
          use it again. Refused for a leased slot, one a process runs in, and any folder that is not
          a slot of this pool; a failed save leaves it as it is. Nothing else is reclaimed

      --keep-build-output
          Free leases only and leave every slot's release_clears output in place, for a caller (the
          build-output sweep) that clears it through its own guarded pass

      --base <REF>
          Reset archived slots to this ref (default: origin/HEAD's target, else origin/main; with no
          origin, the main checkout's branch or commit)

      --clear-warm
          Clear warm build output from all free slots regardless of warm_slots budget

  -h, --help
          Print help (see a summary with '-h')

Turn the pool on for a repo by committing .car/worktree-pool.toml with `enabled = true`.

Environment:
  WT_POOL_OWNER    who holds the lease (default: CLAUDE_CODE_SESSION_ID)
  WT_POOL_PID      a process that lives as long as the work; the lease dies with it
                   (default: CLAUDE_PID). Not the pid of a one-off shell.
  WT_POOL_OFFLINE  1 = never fetch; use the refs already here (same as --offline)
  WT_POOL_HOOK_WAIT
                   minutes `hook` waits for a slot when the pool is full (default 10)

Per-machine git config: wtpool.size (default 6; re-read while an acquire
waits), wtpool.dir (default <parent>/<repo>-pool), wtpool.prepare (overrides
the file's `prepare`), wtpool.idleMinutes (default 30; WT_POOL_IDLE_MINUTES
overrides): how long a slot sits with no edit and no new lease before it can be
freed while its holder lives. Acquiring your branch again renews its lease.

A slot whose work is merged into the base, clean and idle that long is freed by
any reclaim. When every slot is leased, an acquire also takes one slot, the
longest idle first, whose work is clean, idle that long and pushed: every commit
is on its branch's upstream (the remote branch it tracks, else origin/<branch>).
A slot with an unpushed commit, an uncommitted change, a stash from its branch
or a process running in it is never taken. Nothing is lost: the branch and the
slot's build output stay, apart from the paths the repo's release_clears lists,
which are subject to the warm budget and safety checks. `status` lists a released branch for a day,
and its
holder's next acquire of it says what happened.

Exit codes:
  0  done
  2  error or refusal (the reason is on stderr)
  3  every slot is leased (acquire): wait (--wait), reclaim, or ask a holder to
     release. Do not fall back to `git worktree add`.
```

#### car worktree remove

```text
Delete one idle pool slot from disk, build output included

Refused for a slot that is leased (even to a holder that is gone: run reclaim first), one a process
runs in, one with uncommitted, untracked or non-build ignored files or an unfinished operation, one
on a branch with no configured upstream (a remote branch of the same name is not enough) or with a
commit its upstream lacks, one whose detached HEAD holds a commit no remote branch has, a symbolic
link, and any folder that is not a slot of this repository's pool or that git does not list as a
worktree. Its branch and the pool size stay; an acquire recreates the slot when it needs one.

Usage: car worktree remove [OPTIONS] <SLOT>

Arguments:
  <SLOT>
          The slot to delete, for example `<parent>/<repo>-pool/slot-3`

Options:
      --repo <DIR>
          Any path inside the repository (default: the current directory)

  -h, --help
          Print help (see a summary with '-h')

Turn the pool on for a repo by committing .car/worktree-pool.toml with `enabled = true`.

Environment:
  WT_POOL_OWNER    who holds the lease (default: CLAUDE_CODE_SESSION_ID)
  WT_POOL_PID      a process that lives as long as the work; the lease dies with it
                   (default: CLAUDE_PID). Not the pid of a one-off shell.
  WT_POOL_OFFLINE  1 = never fetch; use the refs already here (same as --offline)
  WT_POOL_HOOK_WAIT
                   minutes `hook` waits for a slot when the pool is full (default 10)

Per-machine git config: wtpool.size (default 6; re-read while an acquire
waits), wtpool.dir (default <parent>/<repo>-pool), wtpool.prepare (overrides
the file's `prepare`), wtpool.idleMinutes (default 30; WT_POOL_IDLE_MINUTES
overrides): how long a slot sits with no edit and no new lease before it can be
freed while its holder lives. Acquiring your branch again renews its lease.

A slot whose work is merged into the base, clean and idle that long is freed by
any reclaim. When every slot is leased, an acquire also takes one slot, the
longest idle first, whose work is clean, idle that long and pushed: every commit
is on its branch's upstream (the remote branch it tracks, else origin/<branch>).
A slot with an unpushed commit, an uncommitted change, a stash from its branch
or a process running in it is never taken. Nothing is lost: the branch and the
slot's build output stay, apart from the paths the repo's release_clears lists,
which are subject to the warm budget and safety checks. `status` lists a released branch for a day,
and its
holder's next acquire of it says what happened.

Exit codes:
  0  done
  2  error or refusal (the reason is on stderr)
  3  every slot is leased (acquire): wait (--wait), reclaim, or ask a holder to
     release. Do not fall back to `git worktree add`.
```

#### car worktree clean

```text
Find stale ad-hoc worktrees of this repo; archive, then remove them with --apply (dry run otherwise)

Never acts on the main checkout, a pool slot, a locked worktree, one a process is running in, one
with a file changed within --quiet-hours, or a Codex worktree; any worktree a check cannot answer
for (merged included) is kept. Refuses in a repo that has not turned the pool on and has no pool on
this machine. Every removed worktree is saved first: tag `archive/wt/<path>-<UTC time>-<sha>` and
`<parent>/<repo>-archive/<name>/` (status.txt, uncommitted.patch, staged.patch, unstaged.patch,
untracked.tgz, ignored.tgz). Its branch is deleted with `git branch -d` only when the base already
contains it. Exits 2 when archiving, removing or pruning failed; the others are still cleaned.

Usage: car worktree clean [OPTIONS]

Options:
      --repo <DIR>
          Any path inside the repository (default: the current directory)

      --apply
          Act: archive and remove. Without it nothing on disk changes

      --quiet-hours <H>
          Keep any worktree with a file changed in the last H whole hours

          [default: 48]

      --base <REF>
          Judge "merged" against this ref (default: origin/HEAD's target, else origin/main; with no
          origin, the main checkout's branch or commit)

      --offline
          Do not fetch first (or WT_POOL_OFFLINE=1)

  -h, --help
          Print help (see a summary with '-h')

Turn the pool on for a repo by committing .car/worktree-pool.toml with `enabled = true`.

Environment:
  WT_POOL_OWNER    who holds the lease (default: CLAUDE_CODE_SESSION_ID)
  WT_POOL_PID      a process that lives as long as the work; the lease dies with it
                   (default: CLAUDE_PID). Not the pid of a one-off shell.
  WT_POOL_OFFLINE  1 = never fetch; use the refs already here (same as --offline)
  WT_POOL_HOOK_WAIT
                   minutes `hook` waits for a slot when the pool is full (default 10)

Per-machine git config: wtpool.size (default 6; re-read while an acquire
waits), wtpool.dir (default <parent>/<repo>-pool), wtpool.prepare (overrides
the file's `prepare`), wtpool.idleMinutes (default 30; WT_POOL_IDLE_MINUTES
overrides): how long a slot sits with no edit and no new lease before it can be
freed while its holder lives. Acquiring your branch again renews its lease.

A slot whose work is merged into the base, clean and idle that long is freed by
any reclaim. When every slot is leased, an acquire also takes one slot, the
longest idle first, whose work is clean, idle that long and pushed: every commit
is on its branch's upstream (the remote branch it tracks, else origin/<branch>).
A slot with an unpushed commit, an uncommitted change, a stash from its branch
or a process running in it is never taken. Nothing is lost: the branch and the
slot's build output stay, apart from the paths the repo's release_clears lists,
which are subject to the warm budget and safety checks. `status` lists a released branch for a day,
and its
holder's next acquire of it says what happened.

Exit codes:
  0  done
  2  error or refusal (the reason is on stderr)
  3  every slot is leased (acquire): wait (--wait), reclaim, or ask a holder to
     release. Do not fall back to `git worktree add`.
```

#### car worktree hook

```text
Claude Code's WorktreeCreate, WorktreeRemove and SubagentStop hook, wired by the CAR plugin; reads
the hook's JSON on stdin

In a pool-on repo, WorktreeCreate leases a slot on `worktree-<name>` for owner `<session>/<name>`,
held by the nearest `claude` process above the hook (refused when there is none), and prints its
path; WorktreeRemove releases it (refused while it holds work); SubagentStop releases the slot
leased for `<session>/agent-<id>` (for a workflow subagent, the slot its transcript's meta names as
its own worktree, while that is leased for `<session>/wf_…`), refused while it holds work or a
process runs in it, and deletes that branch once the base contains it. A full or broken pool fails
creation; nothing falls back to a worktree outside the pool. In every other repo it makes what
Claude Code makes with no hook: `.claude/worktrees/<name>` on `worktree-<name>` from the default
branch, `.worktreeinclude` files copied; removal removes the tree and its branch, and a subagent's
tree is removed when it stops holding nothing. Stdout is the worktree path alone. SubagentStop
always exits 0.

Usage: car worktree hook

Options:
  -h, --help
          Print help (see a summary with '-h')

Turn the pool on for a repo by committing .car/worktree-pool.toml with `enabled = true`.

Environment:
  WT_POOL_OWNER    who holds the lease (default: CLAUDE_CODE_SESSION_ID)
  WT_POOL_PID      a process that lives as long as the work; the lease dies with it
                   (default: CLAUDE_PID). Not the pid of a one-off shell.
  WT_POOL_OFFLINE  1 = never fetch; use the refs already here (same as --offline)
  WT_POOL_HOOK_WAIT
                   minutes `hook` waits for a slot when the pool is full (default 10)

Per-machine git config: wtpool.size (default 6; re-read while an acquire
waits), wtpool.dir (default <parent>/<repo>-pool), wtpool.prepare (overrides
the file's `prepare`), wtpool.idleMinutes (default 30; WT_POOL_IDLE_MINUTES
overrides): how long a slot sits with no edit and no new lease before it can be
freed while its holder lives. Acquiring your branch again renews its lease.

A slot whose work is merged into the base, clean and idle that long is freed by
any reclaim. When every slot is leased, an acquire also takes one slot, the
longest idle first, whose work is clean, idle that long and pushed: every commit
is on its branch's upstream (the remote branch it tracks, else origin/<branch>).
A slot with an unpushed commit, an uncommitted change, a stash from its branch
or a process running in it is never taken. Nothing is lost: the branch and the
slot's build output stay, apart from the paths the repo's release_clears lists,
which are subject to the warm budget and safety checks. `status` lists a released branch for a day,
and its
holder's next acquire of it says what happened.

Exit codes:
  0  done
  2  error or refusal (the reason is on stderr)
  3  every slot is leased (acquire): wait (--wait), reclaim, or ask a holder to
     release. Do not fall back to `git worktree add`.
```

### car acp

```text
Drive Agent Client Protocol agents (Grok, Kiro, any ACP registry agent) with CAR deciding their
permission requests

Usage: car acp <COMMAND>

Commands:
  run    Run a task through an ACP agent, with its permission requests decided by CAR's policy rules
  and then by you, at the terminal or, with no terminal, in CarHost and on your phone
  serve  Serve CAR's own agent (`car do`'s loop) as an ACP agent on stdio, for ACP clients such as
  Zed and T3 Code
  help   Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car acp run

```text
Run a task through an ACP agent, with its permission requests decided by CAR's policy rules and then
by you, at the terminal or, with no terminal, in CarHost and on your phone.

The agent command follows `--`, for example `car acp run "fix the failing test" -- grok agent stdio`
or `car acp run "..." -- kiro-cli acp`. An agent configured to approve its own tool calls never
asks; the result counts those calls as unasked. Grok's `always-approve` setting can be turned off
for the session with `--before "/always-approve off"`.

Usage: car acp run [OPTIONS] [TASK] -- <AGENT>...

Arguments:
  [TASK]
          The task to send the agent

  <AGENT>...
          The ACP agent command and its arguments

Options:
      --native-session-receipt <FILE>
          Save the native session and workspace to a new private file before sending prompts

      --load-receipt <FILE>
          Replay a saved session only in its original workspace with the same agent command

      --resume-receipt <FILE>
          Continue a saved session with the same workspace and agent command, without replay

      --capabilities-only
          Show the agent's advertised session controls without opening a session

      --resume-session <ID>
          Continue an existing session through the agent's native resume operation

      --load-session <ID>
          Load an existing session and show its history. Omit TASK for replay only

      --cwd <DIR>
          The working directory the agent's session runs in (default: the current directory)

      --before <PROMPT>
          A prompt sent in the same session before the task, such as an agent's own slash command.
          Repeatable; sent in order

      --initial-model <MODEL>
          Select a model advertised by the agent and confirm its initial setting before prompting

      --timeout <SECS>
          Stop the agent after this many seconds

          [default: 900]

      --json
          Print the run's full record as JSON on stdout instead of the answer

      --allow-write <DIR>
          Let the agent write in this folder as well as its working directory. Repeatable. Without
          it the agent may write only in its working directory

      --allow-network
          Let the agent reach the network, which an agent that calls a remote model needs. The grant
          reaches every host, not only its provider

      --uncontained
          Run the agent with your full permissions instead of confining it

  -h, --help
          Print help (see a summary with '-h')

Every permission request is decided by CAR: a call the policy rules in .car/policies deny is
refused, and any other call is shown at the terminal for you to approve once. With no terminal,
a command or a web address goes to the CAR daemon's approval queue: CarHost lists it and your
phone is asked, with the agent, folder, branch and the exact command or address. Any other call,
or a run with no daemon to ask, is refused. A request nobody answers before --timeout is refused.
When CAR gives up putting a request on your phone, it keeps waiting for an answer in CarHost and
tells the agent at once: an `_ai.parslee.car/permissionDelivery` notification, and the same
state under `_meta["ai.parslee.car/permissionDelivery"]` on its answer and in --json.
CAR never selects an agent's "allow always" option. A call the policy rules deny cancels the
turn even when the agent did not ask, though the call may already have run.

On macOS and Linux the operating system confines the agent and every process it starts: it may
write only in its working directory and the folders you name with --allow-write, and reach the
network only with --allow-network. A call the agent runs without asking is held to the same limits.
On Linux this needs kernel 6.2 or newer with Landlock on, the agent cannot open a terminal of its
own, and it can still change the permissions, owner, times and extended attributes of your files
elsewhere, though not their contents. With --allow-network, a computer that has a D-Bus session bus
needs Linux 7.1 or newer. CAR refuses to start an agent it cannot confine; --uncontained runs it
with your full permissions.

Exit status: 0 when every turn ended cleanly (end_turn), a replay-only load succeeded, or capability
inspection succeeded.
1 when the run returned but did not
succeed: a turn stopped for any other reason (cancelled, refusal, max_tokens, max_turn_requests),
no turn ran, CAR cancelled a turn, an authorization rule was broken, or the agent ran a call
without asking. 2 when the agent could not be started or initialized, the connection failed, or
the run timed out.
```

#### car acp serve

```text
Serve CAR's own agent (`car do`'s loop) as an ACP agent on stdio, for ACP clients such as Zed and T3
Code.

Each prompt runs one `car do` run in the session's working directory. When the session has a
confirmed contract, CAR then runs it, and up to 10 more runs may fix what it finds, each with its
own `--max-turns`. A call `car do` would ask a person about is sent to the client as a permission
request, and a cancel from the client stops the run. Stdout carries only ACP messages; everything
else goes to stderr.

Usage: car acp serve [OPTIONS]

Options:
      --local
          Run on this machine instead of in the sandbox, as `car do --local` does

      --model <MODEL>
          The model each run uses, as `car do --model`

      --max-turns <N>
          The most model turns one run may take

          [default: 50]

  -h, --help
          Print help (see a summary with '-h')

Point an ACP client at `car acp serve` as an agent command. A session may offer MCP servers over
stdio or HTTP (SSE is refused): car starts or connects them for the session and adds their tools
to each prompt, and every call to one goes through CAR's policy rules and is sent to the client
as a permission request first. Sessions are saved under CAR's state directory and outlive the
connection and the server process: each prompt continues the session's transcript from its
journal, and a call that already finished is never run again. session/load replays completed
prompts and answer summaries as text, and session/resume continues without replay. Both require
the original working directory, and car does not store MCP servers: session/load connects the
ones it offers. One car process at a time has a session open; another is refused until it
closes.
```

### car project

```text
Manage CAR-managed projects (a named, git-backed workspace CAR creates for you — no repo to pick)

Usage: car project <COMMAND>

Commands:
  new   Create a managed project (idempotent — re-running loads it)
  list  List your managed projects
  help  Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car project new

```text
Create a managed project (idempotent — re-running loads it)

Usage: car project new [OPTIONS] [NAME]...

Arguments:
  [NAME]...  A friendly name (CAR derives a slug)

Options:
      --kind <KIND>  `app` (code) or `agent` (an in-daemon agent) [default: app]
  -h, --help         Print help
```

#### car project list

```text
List your managed projects

Usage: car project list

Options:
  -h, --help  Print help
```

### car parslee

```text
Parslee platform capabilities for the signed-in account (requires `car auth login`)

Usage: car parslee <COMMAND>

Commands:
  capabilities       Discover what your Parslee account can do — identity, product entitlements, and
  Studio reachability. Read-only
  reservation        Read an existing inference reservation without replaying it
  generate-document  Generate a Word document from a natural-language brief and save it to your
  connected drive (OneDrive/Google Drive). Requires the `aie` product
  help               Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car parslee capabilities

```text
Discover what your Parslee account can do — identity, product entitlements, and Studio reachability.
Read-only

Usage: car parslee capabilities [OPTIONS]

Options:
      --json  Print the raw JSON response instead of a summary
  -h, --help  Print help
```

#### car parslee reservation

```text
Read an existing inference reservation without replaying it

Usage: car parslee reservation [OPTIONS] <CALL_ID>

Arguments:
  <CALL_ID>  Call ID from the CAR spend ledger

Options:
      --principal <PRINCIPAL>        Read the authority recorded for this spend principal
      --api-base <API_BASE>          API authority of the original call
      --account <ACCOUNT>            Parslee account that dispatched the call
      --organization <ORGANIZATION>  Parslee organization whose pool was charged
  -h, --help                         Print help
```

#### car parslee generate-document

```text
Generate a Word document from a natural-language brief and save it to your connected drive
(OneDrive/Google Drive). Requires the `aie` product

Usage: car parslee generate-document [OPTIONS] --brief <BRIEF> --out <OUT>

Options:
      --brief <BRIEF>    What the document should contain (20–2000 chars)
      --out <OUT>        Output path in your drive, e.g. "Generated/report.docx"
      --type <DOC_TYPE>  Report | Proposal | Memo | Letter | Contract | ExecutiveSummary |
      MeetingMinutes | ProjectPlan [default: Report]
      --title <TITLE>    Optional title override
      --author <AUTHOR>  Optional author name for document metadata
  -h, --help             Print help
```

### car org

```text
Organization administration: create an organization, manage settings, members, roles, and
invitations through CAR

Usage: car org <COMMAND>

Commands:
  create       Create a new Parslee organization with explicit acceptance of the Terms of Service
  (https://parslee.ai/terms), End User Agreement (https://parslee.ai/eua), and Privacy Policy
  (https://parslee.ai/privacy).
  settings     Read or update organization settings (telemetry policy and knowledge defaults)
  members      List members, update roles, or remove members in an organization
  invitations  List, create, resend, or revoke organization invitations
  help         Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car org create

```text
Create a new Parslee organization with explicit acceptance of the Terms of Service
(https://parslee.ai/terms), End User Agreement (https://parslee.ai/eua), and Privacy Policy
(https://parslee.ai/privacy).

Usage: car org create [OPTIONS] <NAME>

Arguments:
  <NAME>  Organization display name

Options:
      --accept-terms             Explicit acceptance of Parslee's Terms of Service
      (https://parslee.ai/terms), End User Agreement (https://parslee.ai/eua), and Privacy Policy
      (https://parslee.ai/privacy).
      --confirmed-different-org  Confirm creating an additional organization on the same tenant
      --account <ACCOUNT>        Optional signed-in Parslee account id
      --json                     Print raw JSON output
  -h, --help                     Print help
```

#### car org settings

```text
Read or update organization settings (telemetry policy and knowledge defaults)

Usage: car org settings <COMMAND>

Commands:
  get   Read the organization's current settings
  set   Update one or more organization settings
  help  Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car org members

```text
List members, update roles, or remove members in an organization

Usage: car org members <COMMAND>

Commands:
  list      List human members of the organization
  set-role  Change a member's organization role (Viewer | Member | Admin | Owner)
  remove    Remove a member from the organization
  help      Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car org invitations

```text
List, create, resend, or revoke organization invitations

Usage: car org invitations <COMMAND>

Commands:
  list     List invitations in the organization
  create   Invite a teammate by email and role
  resend   Resend a pending invitation
  revoke   Revoke a pending invitation
  pending  List pending organization invitations sent to your signed-in account.
  accept   Accept a pending organization invitation for your signed-in account.
  dismiss  Hide or restore a pending invitation on this device only (does not revoke it on Parslee).
  help     Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

### car agent

```text
Build and run in-daemon agents from plain-language descriptions. An agent runs inside CAR — nothing
to install

Usage: car agent <COMMAND>

Commands:
  new       Describe an agent in plain language; CAR builds, verifies, and registers it to run
  in-daemon
  run       Run a registered agent on an input
  list      List registered in-daemon agents
  publish   Register your flagship assistant as your agent in Parslee, in every organization you
  belong to, and publish what it can do there
  create    Create a custom agent account in a Parslee organization and register an externally
  generated Ed25519 public key for it. When you already registered an active custom agent with this
  name in this organization, the key is registered for that agent instead of creating another, so
  rerunning a command whose key registration failed finishes it
  ask       Give a supervised or declarative agent one message and print its whole reply
  where     Show where a declarative or supervised agent's files live
  external  Show installed external agentic CLIs (Antigravity, Claude Code, Codex, Gemini): which
  binary each resolved to, and whether it can actually run
  help      Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car agent new

```text
Describe an agent in plain language; CAR builds, verifies, and registers it to run in-daemon.

CAR uses the complete description to generate the agent's identity, standing goal, and scenarios.
Long descriptions get an at-most-64-character project id containing only lowercase ASCII letters,
digits, and hyphens, without truncating that build input.

The project's agent.json is committed build output. After approval, the daemon runs the separately
registered copy in declagents.json; editing agent.json alone does not update the active agent.

Usage: car agent new [OPTIONS] [DESCRIPTION]...

Arguments:
  [DESCRIPTION]...
          What the agent should do

Options:
  -y, --yes
          Skip the interactive prompts. CAR's local host key is then not used, so the daemon refuses
          to build the agent; run it in your terminal and answer yes instead

      --json
          Emit one JSON object; requires --yes so prompts do not share stdout

  -h, --help
          Print help (see a summary with '-h')
```

#### car agent run

```text
Run a registered agent on an input

Usage: car agent run [OPTIONS] <ID> [INPUT]...

Arguments:
  <ID>        The agent id (its project slug)
  [INPUT]...  The input to give it

Options:
      --scheduled  Run it for its schedule: what the agent's OS schedule launches. Runs only when
      one of its scheduled times is due, gives it an input naming that time, and records the run
      (see `declagents.runs`)
  -h, --help       Print help
```

#### car agent list

```text
List registered in-daemon agents

Usage: car agent list

Options:
  -h, --help  Print help
```

#### car agent publish

```text
Register your flagship assistant as your agent in Parslee, in every organization you belong to, and
publish what it can do there.

`car auth login` does this for you; run it again after joining an organization or updating CAR.
Needs a Parslee sign-in, not the daemon. Exits with an error when it was not published in any
organization.

Usage: car agent publish [OPTIONS]

Options:
      --json
          Emit the per-login outcome as JSON

  -h, --help
          Print help (see a summary with '-h')
```

#### car agent create

```text
Create a custom agent account in a Parslee organization and register an externally generated Ed25519
public key for it. When you already registered an active custom agent with this name in this
organization, the key is registered for that agent instead of creating another, so rerunning a
command whose key registration failed finishes it

Usage: car agent create [OPTIONS] --org <ORG> --name <NAME> --public-key <PUBLIC_KEY>

Options:
      --org <ORG>                Organization id to create the custom agent in
      --name <NAME>              Display name for the custom agent account
      --public-key <PUBLIC_KEY>  Base64url-encoded 32-byte Ed25519 public key generated on the
      agent's host
      --label <LABEL>            Optional label for the registered key
      --json                     Emit the created agent and key registration as JSON
  -h, --help                     Print help
```

#### car agent ask

```text
Give a supervised or declarative agent one message and print its whole reply.

Sends `agents.chat` to the running daemon and waits for the turn to end. Never starts a daemon. Exit
codes: 0 the reply was printed (or written to --output); 1 the turn failed or passed its deadline; 2
the daemon refused (no such agent, or it is not attached); 69 the daemon is not reachable.

Usage: car agent ask [OPTIONS] <ID> [PROMPT]...

Arguments:
  <ID>
          The agent id, as `car ls` lists it (for example `car-sati`)

  [PROMPT]...
          The message. Use --prompt-file for a long or structured one

Options:
      --prompt-file <FILE>
          Read the message from this file (`-` reads standard input)

      --deadline-ms <MS>
          End the turn after this many milliseconds (1 to 86400000). The daemon enforces it; without
          it the turn may run as long as the agent takes

      --model <MODEL>
          Run the turn on this CAR model id instead of the agent's own model

      --output <FILE>
          Write the reply to this file instead of standard output

  -h, --help
          Print help (see a summary with '-h')
```

#### car agent where

```text
Show where a declarative or supervised agent's files live

Usage: car agent where [OPTIONS] <ID>

Arguments:
  <ID>  The declarative or supervised agent id

Options:
      --json  Emit a JSON object instead of labeled lines
  -h, --help  Print help
```

#### car agent external

```text
Show installed external agentic CLIs (Antigravity, Claude Code, Codex, Gemini): which binary each
resolved to, and whether it can actually run.

Runs detection in-process, so it works with the daemon stopped — diagnosing a CLI that won't start
should not require a healthy daemon. Exits non-zero if any detected CLI cannot be executed.

Usage: car agent external [OPTIONS]

Options:
      --json
          Emit the raw `[ExternalAgentSpec]` JSON instead of a table

  -h, --help
          Print help (see a summary with '-h')
```

### car build

```text
Build a runnable workflow from a natural-language goal.

Generates a car-workflow manifest with a model, validates it with the runtime verifier (repairing on
failure), shows it for approval, and saves it. Use --update to edit an existing workflow file.

Usage: car build [OPTIONS] [GOAL]...

Arguments:
  [GOAL]...
          What the workflow should do, in plain English

Options:
  -o, --output <OUTPUT>
          Where to write the workflow JSON (default: `~/.car/workflows/<id>.json`)

  -u, --update <UPDATE>
          Update this existing workflow file instead of creating a new one

  -y, --yes
          Save without the interactive approval prompt

      --max-attempts <MAX_ATTEMPTS>
          Max generate→validate→repair attempts per round

          [default: 3]

  -h, --help
          Print help (see a summary with '-h')
```

### car dream

```text
Run memory consolidation ("dream") — prune, GC, embed, evolve

Usage: car dream [OPTIONS]

Options:
  -m, --memory <MEMORY>          Path to memory graph JSON file (default: ~/.car/memory.json)
  -e, --embeddings <EMBEDDINGS>  Path to embeddings cache file (default: ~/.car/embeddings.bin)
      --json                     Output as JSON instead of human-readable
  -h, --help                     Print help
```

### car browse

```text
Browser automation — drive Chromium through the CAR runtime

Usage: car browse <COMMAND>

Commands:
  run     Execute a script of browser operations in order. See docs for the script JSON schema (see
  crates/car-cli/BROWSE.md once published)
  list    List the browsers CAR has open on this machine, and which agent or coding session opened
  each. Says so when a browser has no window, and when no agent or coding session was recorded for
  it. Not available on Windows
  schema  Print the script schema and the list of supported operations
  help    Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car browse run

```text
Execute a script of browser operations in order. See docs for the script JSON schema (see
crates/car-cli/BROWSE.md once published)

Usage: car browse run [OPTIONS] <SCRIPT>

Arguments:
  <SCRIPT>  Path to the script JSON file. Use `-` for stdin

Options:
      --width <WIDTH>    Viewport width in pixels [default: 1280]
      --height <HEIGHT>  Viewport height in pixels [default: 720]
      --headed           Launch a visible Chromium window instead of headless. Intended for
      interactive flows (first-time auth, 2FA, captcha) where a human completes a step mid-script
      before the automation runs headless against the captured session
      --handoff          Hand the filled page to a person: run the script in a visible window
      without the automation flag and, when every step succeeded, leave that window open and return.
      CAR submits nothing and no longer controls the window; the trace gains `handoff: {pid, url,
      profile_dir}`. A failed step closes the window and exits 1. The next CAR browser launch cleans
      the browser up after the person closes its window (macOS and Linux)
      --pretty           Output trace as pretty JSON instead of compact
  -h, --help             Print help
```

#### car browse list

```text
List the browsers CAR has open on this machine, and which agent or coding session opened each. Says
so when a browser has no window, and when no agent or coding session was recorded for it. Not
available on Windows

Usage: car browse list [OPTIONS]

Options:
      --json  Print JSON: `{browsers: [{pid, owner, headless, handed_off}]}`
  -h, --help  Print help
```

#### car browse schema

```text
Print the script schema and the list of supported operations

Usage: car browse schema

Options:
  -h, --help  Print help
```

### car secrets

```text
OS-native secret store — Keychain / Credential Manager / Secret Service. Aliased as `secret`
(singular) for backward compatibility

Usage: car secrets <COMMAND>

Commands:
  put               Store a secret. Value is read from --value or piped stdin
  get               Retrieve a secret — prints the value on stdout
  delete            Delete a secret (idempotent)
  status            Check whether a secret exists, without returning the value
  available         Probe whether the OS secret store is reachable on this host
  migrate-from-env  Import a leftover `~/.car/env` into the secret store and delete it, and copy
  provider keys set in this shell's environment into the store. Prints one line per entry, by name
  only
  help              Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car secrets put

```text
Store a secret. Value is read from --value or piped stdin

Usage: car secrets put [OPTIONS] <KEY>

Arguments:
  <KEY>

Options:
      --service <SERVICE>
      --value <VALUE>
      --sync-with-my-devices  Sync a supported provider key with enrolled CARs. With no input, use
      its saved value
  -h, --help                  Print help
```

#### car secrets get

```text
Retrieve a secret — prints the value on stdout

Usage: car secrets get [OPTIONS] <KEY>

Arguments:
  <KEY>

Options:
      --service <SERVICE>
      --check-credential   Resolve as a contract-check credential (secret store only)
  -h, --help               Print help
```

#### car secrets delete

```text
Delete a secret (idempotent)

Usage: car secrets delete [OPTIONS] <KEY>

Arguments:
  <KEY>

Options:
      --service <SERVICE>
      --sync-with-my-devices  Delete a supported provider key across enrolled CARs
  -h, --help                  Print help
```

#### car secrets status

```text
Check whether a secret exists, without returning the value

Usage: car secrets status [OPTIONS] <KEY>

Arguments:
  <KEY>

Options:
      --service <SERVICE>
  -h, --help               Print help
```

#### car secrets available

```text
Probe whether the OS secret store is reachable on this host

Usage: car secrets available

Options:
  -h, --help  Print help
```

#### car secrets migrate-from-env

```text
Import a leftover `~/.car/env` into the secret store and delete it, and copy provider keys set in
this shell's environment into the store. Prints one line per entry, by name only.

CAR does not read `~/.car/env`. The daemon moves it on the first start after an upgrade; run this
for a file made by hand later. Every entry is written, then read back, and only then is the file
deleted (no copy is kept). If any entry fails to move the file is left unchanged and the command
exits non-zero. A key already in the store with a different value is not overwritten unless you pass
`--replace`.

Usage: car secrets migrate-from-env [OPTIONS]

Options:
      --dry-run
          Show which keys would move, by name, without changing anything

      --replace
          Overwrite a key already in the store when its value differs. When `~/.car/env` and this
          shell both set a key, the shell's value wins

      --service <SERVICE>
          Service to write entries under. Defaults to "car" (the per-app namespace; same one
          car-inference reads at runtime)

      --include <ENV_VAR>
          Additional env-var names to migrate beyond the provider credential registry. Repeatable

  -h, --help
          Print help (see a summary with '-h')
```

### car auth

```text
Parslee account authentication for CAR cloud-backed features

Usage: car auth <COMMAND>

Commands:
  login           Sign in to a Parslee account, or with `--provider openai-codex` a ChatGPT
  subscription, using browser-based OAuth + PKCE
  status          Show who is signed in to Parslee on this CAR: the active login, its organization,
  any login that must sign in again, and the default org. Read from the running daemon when one
  answers, else from the same credential record
  logout          Sign out of Parslee: every login, or one with `--account`. Revokes the refresh
  tokens and device keys at Parslee and removes the stored tokens
  orgs            List the organizations the active login belongs to (active marked). With `--all`,
  every org every signed-in login holds (default marked)
  default-org     Show or set the default organization: the org new work uses when nothing more
  specific (an explicit choice, the repository, the agent) names one. Separate from the active
  login, and cleared — never moved to another login — when its login is removed or its membership
  ends
  resolve         Show which organization a session started in this directory would use, and why —
  or why none can be
  switch-org      Switch a login's active organization by id (e.g. `org_parslee`). The default org
  and already-running sessions are not changed
  accounts        List all stored Parslee logins (active marked, and any that must sign in again)
  switch-account  Switch the active Parslee login by account id
  token           Print the local daemon's token, for a raw HTTP or WebSocket client
  (`CAR_AUTH_TOKEN`, or a client's bearer field). The value is a full daemon credential: anything
  holding it acts as you. `car-mcp` and the SDKs read it themselves and need nothing. Refused inside
  a supervised agent, and when the daemon runs with `--no-auth`
  help            Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car auth login

```text
Sign in to a Parslee account, or with `--provider openai-codex` a ChatGPT subscription, using
browser-based OAuth + PKCE

Usage: car auth login [OPTIONS]

Options:
      --api-base <API_BASE>            Parslee API base URL. Overrides PARSLEE_API_BASE and
      automatic renewal routing
      --client-id <CLIENT_ID>          OAuth client id registered in the Parslee backend [default:
      parslee-car]
      --callback-port <CALLBACK_PORT>  Local callback port. The backend must allow this exact
      redirect URI [default: 53682]
      --provider <PROVIDER>            Provider (`openai-codex` for ChatGPT, or an optional Parslee
      OAuth provider slug such as `microsoft` or `google`; omit to use Parslee's provider chooser)
      --no-browser                     OpenAI Codex only: sign in with a device code on another
      device instead of opening a browser
      --add                            Add a second Parslee login alongside the current one (forces
      the account chooser) instead of replacing it
      --account <EMAIL_OR_ACCOUNT_ID>  The Parslee login to sign in as: its email or account id. CAR
      opens the account chooser naming it, refuses to store a sign-in that comes back as any other
      account (naming both), and then prints that login's device certificates
  -h, --help                           Print help
```

#### car auth status

```text
Show who is signed in to Parslee on this CAR: the active login, its organization, any login that
must sign in again, and the default org. Read from the running daemon when one answers, else from
the same credential record

Usage: car auth status [OPTIONS]

Options:
      --json         Print the auth snapshot as JSON: the same value the daemon pushes to CarHost
      (`auth.snapshot`)
      --retry-store  Read the credential store again after it was locked, denied or unreadable. The
      one explicit retry; nothing else retries it
      --refresh      Also ask the running daemon to issue or renew this CAR's Parslee device
      certificates now (`peers.cert_status {refresh: true}`). An explicit request, so it may read
      your Parslee credentials; a headless daemon otherwise renews only after a sign-in change
  -h, --help         Print help
```

#### car auth logout

```text
Sign out of Parslee: every login, or one with `--account`. Revokes the refresh tokens and device
keys at Parslee and removes the stored tokens

Usage: car auth logout [OPTIONS]

Options:
      --provider <PROVIDER>  Credential provider to sign out; accepted value: openai-codex
      --account <ACCOUNT>    Sign out only this Parslee login (an id from `car auth accounts`); the
      other logins stay signed in
  -h, --help                 Print help
```

#### car auth orgs

```text
List the organizations the active login belongs to (active marked). With `--all`, every org every
signed-in login holds (default marked)

Usage: car auth orgs [OPTIONS]

Options:
      --all   List every signed-in login's organizations
  -h, --help  Print help
```

#### car auth default-org

```text
Show or set the default organization: the org new work uses when nothing more specific (an explicit
choice, the repository, the agent) names one. Separate from the active login, and cleared — never
moved to another login — when its login is removed or its membership ends

Usage: car auth default-org [OPTIONS] [ORGANIZATION_ID]

Arguments:
  [ORGANIZATION_ID]  Organization id to make the default (see `car auth orgs --all`)

Options:
      --account <ACCOUNT>  The login to use when more than one holds the org
      --clear              Remove the default org
  -h, --help               Print help
```

#### car auth resolve

```text
Show which organization a session started in this directory would use, and why — or why none can be.

Sources apply in order: an explicit choice, the repository, the org your other repositories of the
same `origin` owner name (when they agree and you are signed in to it), your default org, then
personal work. The repository is its `.car/config.toml` `[organization] id = "<org>"`, or
`[organization] personal = true` for your own repository, or else the CAR org its `origin` owner is
mapped to in `<state root>/code-hosts.toml` (`[organizations] "github.com/acme" = "org_acme"`). A
personal declaration is refused, with the origin owner it judged, unless the repository has no
`origin` or its owner is the account `gh` is signed in as on that host and no mapping names it.

Usage: car auth resolve [OPTIONS]

Options:
      --org <ORG>
          Preview an explicit org choice

      --personal
          Preview explicitly personal (org-less) work

  -h, --help
          Print help (see a summary with '-h')
```

#### car auth switch-org

```text
Switch a login's active organization by id (e.g. `org_parslee`). The default org and already-running
sessions are not changed

Usage: car auth switch-org [OPTIONS] <ORGANIZATION_ID>

Arguments:
  <ORGANIZATION_ID>  Target organization id

Options:
      --account <ACCOUNT>  The login to switch (an id from `car auth accounts`); the active login
      when omitted
  -h, --help               Print help
```

#### car auth accounts

```text
List all stored Parslee logins (active marked, and any that must sign in again)

Usage: car auth accounts

Options:
  -h, --help  Print help
```

#### car auth switch-account

```text
Switch the active Parslee login by account id

Usage: car auth switch-account <ACCOUNT_ID>

Arguments:
  <ACCOUNT_ID>  Target account id (from `car auth accounts`)

Options:
  -h, --help  Print help
```

#### car auth token

```text
Print the local daemon's token, for a raw HTTP or WebSocket client (`CAR_AUTH_TOKEN`, or a client's
bearer field). The value is a full daemon credential: anything holding it acts as you. `car-mcp` and
the SDKs read it themselves and need nothing. Refused inside a supervised agent, and when the daemon
runs with `--no-auth`

Usage: car auth token

Options:
  -h, --help  Print help
```

### car permissions

```text
OS permission preflight — TCC / Windows Privacy / xdg-desktop-portal

Usage: car permissions <COMMAND>

Commands:
  status   Report current grant state for a domain
  request  Trigger a native prompt if the OS supports one
  explain  Human-readable explanation and fix suggestion
  domains  List all known domains
  help     Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car permissions status

```text
Report current grant state for a domain.

On macOS a check that does not answer within 2 s (an app running but not answering Apple Events)
reports status `not_responding` and exits 3.

The running CAR daemon is asked first, so the answer is for the process that answered the request.
With no daemon listening, this `car` process is checked instead. The `reported_for` field and a line
on stderr say which: `daemon` or `this car process`.

Usage: car permissions status [OPTIONS] <DOMAIN>

Arguments:
  <DOMAIN>


Options:
      --target <TARGET>
          macOS Automation only: bundle ID of the target app to control. Ignored for other domains

  -h, --help
          Print help (see a summary with '-h')
```

#### car permissions request

```text
Trigger a native prompt if the OS supports one.

On macOS this reads the current state without prompting, like `status`: a check that does not answer
within 2 s reports status `not_responding` and exits 3.

Usage: car permissions request [OPTIONS] <DOMAIN>

Arguments:
  <DOMAIN>


Options:
      --target <TARGET>


  -h, --help
          Print help (see a summary with '-h')
```

#### car permissions explain

```text
Human-readable explanation and fix suggestion.

On macOS a check that does not answer within 2 s reports status `not_responding`, with a message and
fix saying what to do, and exits 3.

Usage: car permissions explain [OPTIONS] <DOMAIN>

Arguments:
  <DOMAIN>


Options:
      --target <TARGET>


  -h, --help
          Print help (see a summary with '-h')
```

#### car permissions domains

```text
List all known domains

Usage: car permissions domains

Options:
  -h, --help  Print help
```

### car voice

```text
Voiceprint enrollment — teach CAR your voice so it knows who's speaking (the owner drives commands;
other voices are context). Proxies the daemon's `voice.*` surface

Usage: car voice <COMMAND>

Commands:
  enroll  Enroll a voiceprint from a WAV recording. The daemon decodes the file and saves a
  voiceprint under `~/.car/voiceprints/<label>.toml`
  list    List enrolled voiceprints
  remove  Remove an enrolled voiceprint by label
  help    Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car voice enroll

```text
Enroll a voiceprint from a WAV recording. The daemon decodes the file and saves a voiceprint under
`~/.car/voiceprints/<label>.toml`

Usage: car voice enroll --label <LABEL> --wav <WAV>

Options:
      --label <LABEL>  A name for this voice, e.g. your first name
      --wav <WAV>      Path to a WAV recording of the speaker (a few seconds is enough)
  -h, --help           Print help
```

#### car voice list

```text
List enrolled voiceprints

Usage: car voice list

Options:
  -h, --help  Print help
```

#### car voice remove

```text
Remove an enrolled voiceprint by label

Usage: car voice remove --label <LABEL>

Options:
      --label <LABEL>
  -h, --help           Print help
```

### car onboard

```text
Onboarding readiness — what's set up and what's still pending (the headless equivalent of the
CarHost setup wizard)

Usage: car onboard

Options:
  -h, --help  Print help
```

### car approvals

```text
Agent approval policy — the default posture for what agents may do without asking. Proxies the
daemon's `agent_permissions.*` surface (the CLI counterpart to the CarHost "Approvals" settings /
onboarding step)

Usage: car approvals <COMMAND>

Commands:
  default         Set the default approval preset for all agents: `cautious` asks for every tier,
  `balanced` allows reads, and `trusting` allows reads and sandboxed edits. All three presets ask
  for full-access by default
  get             Show the current default approval posture
  set-tool        Set an approval mode for one exact agent and exact tool. `always_allow` requires
  that agent to be attached with an eligible live callback
  evaluate-tool   Show whether one exact agent/tool override is active and schema-bound
  set-observer    Grant (`on`) or withdraw (`off`) one agent's watcher view. An agent sees only its
  own approvals and host events unless it holds this. It applies on macOS and Windows; on Linux a
  walled agent cannot call those methods at all, so for a walled agent the grant changes nothing
  there. While a watcher is granted, a daemon or `car` older than this release reading the same
  state treats agent-permissions.json as damaged (it asks before every gated call); withdraw the
  grant before downgrading
  answer-for-me   Pick one of your running coding sessions to answer for you (`--off` unpicks it).
  Mail sent to you reaches your own CAR and only the sessions you picked; no session is picked until
  you pick one. A pick names the running session, so a later session in the same seat must be picked
  again. A session can't run this for itself. With no session, lists your running sessions and which
  of them answers for you
  collab-guests   Let your coding sessions that work for another organization take part in one of
  your collaborations, or (`--off`) stop them. Two people opt in: whoever owns the collaboration
  (running this allows GUEST_ORG for everyone in it) and you, for your own sessions (running this
  records your consent). When you own it, one run does both. Their posts show GUEST_ORG. A session
  can't run this for itself
  collab-answers  Let one of your local agents answer collaboration asks and mentions from other
  people's accounts (`on`), or withdraw that (`off`), in one collaboration or across one
  organization. Without it the agent answers only your own account. While any is granted, a daemon
  or `car` older than this release reading the same state treats agent-permissions.json as damaged;
  withdraw it before downgrading
  reset-tool      Remove one exact agent/tool approval override
  help            Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car approvals default

```text
Set the default approval preset for all agents: `cautious` asks for every tier, `balanced` allows
reads, and `trusting` allows reads and sandboxed edits. All three presets ask for full-access by
default

Usage: car approvals default [OPTIONS] <PRESET>

Arguments:
  <PRESET>  One of: cautious | balanced | trusting

Options:
  -y, --yes   Don't ask. CAR's local host key is then not used, so the daemon refuses the change;
  use the CAR app, or run it in your terminal and answer yes
  -h, --help  Print help
```

#### car approvals get

```text
Show the current default approval posture

Usage: car approvals get

Options:
  -h, --help  Print help
```

#### car approvals set-tool

```text
Set an approval mode for one exact agent and exact tool. `always_allow` requires that agent to be
attached with an eligible live callback

Usage: car approvals set-tool [OPTIONS] <AGENT> <TOOL> <MODE>

Arguments:
  <AGENT>
  <TOOL>
  <MODE>   One of: always_allow | require_approval | deny

Options:
  -y, --yes       Don't ask. CAR's local host key is then not used, so the daemon refuses the
  change; use the CAR app, or run it in your terminal and answer yes
      --as-host   Present the host key of the CAR home `CAR_HOME` names, without asking: for a
      program that started its own daemon in its own CAR home. Refused without `CAR_HOME`, for this
      user's own CAR home, and in a process CAR launched as a supervised agent
      --standing  Also let this exact override (agent, tool, mode and, for always_allow, the tool's
      schema) be applied again later with no terminal: an unattended `car approvals set-tool` of the
      same override then applies it instead of being refused. A later change or reset of this agent
      and tool by a person ends it
  -h, --help      Print help
```

#### car approvals evaluate-tool

```text
Show whether one exact agent/tool override is active and schema-bound

Usage: car approvals evaluate-tool <AGENT> <TOOL>

Arguments:
  <AGENT>
  <TOOL>

Options:
  -h, --help  Print help
```

#### car approvals set-observer

```text
Grant (`on`) or withdraw (`off`) one agent's watcher view. An agent sees only its own approvals and
host events unless it holds this. It applies on macOS and Windows; on Linux a walled agent cannot
call those methods at all, so for a walled agent the grant changes nothing there. While a watcher is
granted, a daemon or `car` older than this release reading the same state treats
agent-permissions.json as damaged (it asks before every gated call); withdraw the grant before
downgrading

Usage: car approvals set-observer [OPTIONS] <AGENT> <STATE>

Arguments:
  <AGENT>
  <STATE>  One of: on | off

Options:
  -y, --yes   Don't ask. CAR's local host key is then not used, so the daemon refuses the change;
  use the CAR app, or run it in your terminal and answer yes
  -h, --help  Print help
```

#### car approvals answer-for-me

```text
Pick one of your running coding sessions to answer for you (`--off` unpicks it). Mail sent to you
reaches your own CAR and only the sessions you picked; no session is picked until you pick one. A
pick names the running session, so a later session in the same seat must be picked again. A session
can't run this for itself. With no session, lists your running sessions and which of them answers
for you

Usage: car approvals answer-for-me [OPTIONS] [SESSION]

Arguments:
  [SESSION]  The session's id, or its name as `collab.who` lists it. Leave it out to list your
  running sessions instead

Options:
      --off       Unpick: the session stops getting mail sent to you
      --in <ORG>  The organization to pick it in, when it isn't your default organization
  -y, --yes       Don't ask. CAR's local host key is then not used, so the daemon refuses the
  change; use the CAR app, or run it in your terminal and answer yes
      --as-host   Present the host key of the CAR home `CAR_HOME` names, without asking: for a
      program that started its own daemon in its own CAR home. Refused without `CAR_HOME`, for this
      user's own CAR home, and in a process CAR launched as a supervised agent
  -h, --help      Print help
```

#### car approvals collab-guests

```text
Let your coding sessions that work for another organization take part in one of your collaborations,
or (`--off`) stop them. Two people opt in: whoever owns the collaboration (running this allows
GUEST_ORG for everyone in it) and you, for your own sessions (running this records your consent).
When you own it, one run does both. Their posts show GUEST_ORG. A session can't run this for itself

Usage: car approvals collab-guests [OPTIONS] <COLLABORATION> <GUEST_ORG>

Arguments:
  <COLLABORATION>  The collaboration's title or handle, as `collab.list` shows it
  <GUEST_ORG>      The organization whose sessions may take part (`org_…`)

Options:
      --off       Withdraw: close the collaboration to GUEST_ORG (when you own it) and withdraw your
      consent
      --in <ORG>  The organization the collaboration belongs to, when it isn't your default
      organization
  -y, --yes       Don't ask. CAR's local host key is then not used, so the daemon refuses the
  change; use the CAR app, or run it in your terminal and answer yes
      --as-host   Present the host key of the CAR home `CAR_HOME` names, without asking: for a
      program that started its own daemon in its own CAR home. Refused without `CAR_HOME`, for this
      user's own CAR home, and in a process CAR launched as a supervised agent
  -h, --help      Print help
```

#### car approvals collab-answers

```text
Let one of your local agents answer collaboration asks and mentions from other people's accounts
(`on`), or withdraw that (`off`), in one collaboration or across one organization. Without it the
agent answers only your own account. While any is granted, a daemon or `car` older than this release
reading the same state treats agent-permissions.json as damaged; withdraw it before downgrading

Usage: car approvals collab-answers [OPTIONS] <AGENT> <STATE>

Arguments:
  <AGENT>
  <STATE>  One of: on | off

Options:
      --collaboration <COLLABORATION>  The collaboration's id, from `collab.list`
      --org <ORG>                      Every collaboration of this organization
  -y, --yes                            Don't ask. CAR's local host key is then not used, so the
  daemon refuses the change; use the CAR app, or run it in your terminal and answer yes
  -h, --help                           Print help
```

#### car approvals reset-tool

```text
Remove one exact agent/tool approval override

Usage: car approvals reset-tool [OPTIONS] <AGENT> <TOOL>

Arguments:
  <AGENT>
  <TOOL>

Options:
  -y, --yes   Don't ask. CAR's local host key is then not used, so the daemon refuses the change;
  use the CAR app, or run it in your terminal and answer yes
  -h, --help  Print help
```

### car lattice

```text
The CAR Lattice: agents, coding sessions, and people on this daemon that find each other by
capability. Register yourself as a human node, see what is being asked of you, and answer it. Uses
the local host credential, so it acts as this machine's operator

Usage: car lattice <COMMAND>

Commands:
  nodes           List live nodes — agents, coding sessions, and people
  find            Find nodes by capability, e.g. `car lattice find rust parser debugging`
  human           Register or remove a human node
  requests        Requests waiting on a person (all requests with `--all`)
  respond         Answer a request. The answer reaches the asker as a reply, and agents waiting on
  it resume
  held            Messages waiting for your decision before they are sent — including the first
  message your agents send to another owner's CAR
  release         Send a held message (`--decline` drops it instead). One waiting on the cross-owner
  notice is sent only with `--acknowledge-processing`, which agrees for that whole connection and
  also sends the other messages waiting only on that notice; without it nothing is sent. Either way,
  those other messages are listed first
  connect         Connect with another owner's CAR for a shared project: invite, inspect, accept,
  confirm. Both owners consent before anything is shared
  knock           Ask a CAR to connect — no invite code. Either a CAR discovered on your network
  (`<machine>`; its identity is unverified, so compare fingerprints with its owner if it matters who
  they are), or, with `--member <account> --org <org>`, a colleague in a Parslee org through the
  Parslee relay, which works when neither CAR can reach the other (identity `cert:<org>:<account>`,
  from their device certificate)
  knocks          CARs discovered on your network, and knocks waiting in both directions
  knock-accept    Accept a knock, choosing your label for that CAR and what you share
  knock-decline   Decline a knock. That CAR may not knock again for a day, or ever with `--block`
  knock-withdraw  Withdraw a knock you sent. Its owner is told if their CAR can be reached
  knock-settings  Whether this CAR is discoverable on the network and takes knocks. Without
  `--accepting`, shows the setting
  knock-block     Block a key from knocking, quiet it (knocks recorded, no prompt), or allow it
  again
  connections     Your Lattice connections with other owners' CARs
  directory       Colleagues in your orgs: those whose CARs an org admin attested (for `car lattice
  connect offer`), and those whose devices Parslee certifies, reachable through the Parslee relay
  (for `car lattice knock --member`)
  relay-probe     Developer check of the Parslee relay: send a sealed probe to a colleague's device,
  or pull and verify probes sent to this one. Uses this CAR's device certificate for the org; reads
  no credential
  org             Org-attested connections: status, admin attestation and policy, and your standing
  auto-accept rules
  disconnect      End a connection now. The other CAR is told; what it already received cannot be
  recalled
  help            Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car lattice nodes

```text
List live nodes — agents, coding sessions, and people

Usage: car lattice nodes [OPTIONS]

Options:
      --project <PROJECT>
  -h, --help               Print help
```

#### car lattice find

```text
Find nodes by capability, e.g. `car lattice find rust parser debugging`

Usage: car lattice find [OPTIONS] [NEED]...

Arguments:
  [NEED]...

Options:
      --project <PROJECT>
  -h, --help               Print help
```

#### car lattice human

```text
Register or remove a human node

Usage: car lattice human <COMMAND>

Commands:
  join   Join (or update) a person as a node others can find by capability
  leave  Remove a human node
  help   Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car lattice requests

```text
Requests waiting on a person (all requests with `--all`)

Usage: car lattice requests [OPTIONS]

Options:
      --all
      --to <TO>  Only requests to this human (`matt` or `human:matt`)
  -h, --help     Print help
```

#### car lattice respond

```text
Answer a request. The answer reaches the asker as a reply, and agents waiting on it resume

Usage: car lattice respond [OPTIONS] <REQUEST_ID> [ANSWER]...

Arguments:
  <REQUEST_ID>
  [ANSWER]...

Options:
      --acknowledge-processing  Agree that what you send to another owner's CAR may be processed
      there by anything, a cloud model included — asked once per connection. Without it, the first
      answer to another owner prints that notice and sends nothing. Only the answer is sent:
      messages already waiting for that connection stay held, and are listed so you can send them
      with `car lattice release`
  -h, --help                    Print help
```

#### car lattice held

```text
Messages waiting for your decision before they are sent — including the first message your agents
send to another owner's CAR

Usage: car lattice held

Options:
  -h, --help  Print help
```

#### car lattice release

```text
Send a held message (`--decline` drops it instead). One waiting on the cross-owner notice is sent
only with `--acknowledge-processing`, which agrees for that whole connection and also sends the
other messages waiting only on that notice; without it nothing is sent. Either way, those other
messages are listed first

Usage: car lattice release [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --decline
      --acknowledge-processing
  -h, --help                    Print help
```

#### car lattice connect

```text
Connect with another owner's CAR for a shared project: invite, inspect, accept, confirm. Both owners
consent before anything is shared

Usage: car lattice connect <COMMAND>

Commands:
  invite        Create an invite: purpose, project, a name for the other CAR, and which of your
  nodes it may see and address (repeat --share; a node address, or `agents:<project>` for every
  agent joined in that project)
  inspect       Show what an invite asks for — its purpose and project — before accepting it. The
  inviter's fingerprint is not shown: ask them for it
  accept        Accept an invite with your own share list. Active once the inviter confirms your
  CAR's fingerprint
  offer         Offer a connection to an attested colleague in your org (see `car lattice
  directory`). No invite code or fingerprint: the org attested their CAR. Nothing is shared until
  they accept
  accept-offer  Accept a connection a colleague offered, with your own share list. Active at once
  confirm       Confirm the CAR that accepted your invite, with the fingerprint its owner told you.
  Only then is the connection active
  share         Replace which of your nodes an active connection may see and message (repeat
  --share; none shares nothing). Takes effect here at once; the other CAR is told
  rename        Rename your name for the other CAR (its nodes are `<node>@<name>`). Only yours: the
  other owner's name for your CAR does not change
  help          Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car lattice knock

```text
Ask a CAR to connect — no invite code. Either a CAR discovered on your network (`<machine>`; its
identity is unverified, so compare fingerprints with its owner if it matters who they are), or, with
`--member <account> --org <org>`, a colleague in a Parslee org through the Parslee relay, which
works when neither CAR can reach the other (identity `cert:<org>:<account>`, from their device
certificate)

Usage: car lattice knock [OPTIONS] --purpose <PURPOSE> --project <PROJECT> [MACHINE]

Arguments:
  [MACHINE]  The discovered CAR: its advertised name (see `car lattice knocks`) or its URL. When
  none matches, a peer registered with `a2a.peers.add`, by label, slug or URL: how two daemons on
  one machine knock each other, since a loopback daemon is not advertised

Options:
      --member <MEMBER>    A colleague's account, as `car lattice directory` lists it: knock through
      the Parslee relay of `--org`
      --org <ORG>          With `--member`, the org whose Parslee relay carries the offer. Without
      it, the org whose device certificate this knock presents
      --device <DEVICE>    With `--member`, which of their devices (default: the one with the newest
      certificate)
      --purpose <PURPOSE>
      --project <PROJECT>
      --label <LABEL>      Your name for that CAR once connected (`<node>@<label>`). Never sent to
      it. Required for a network knock
      --share <SHARE>      With `--member`, a node of yours the colleague may see and address once
      they accept (repeat)
  -h, --help               Print help
```

#### car lattice knocks

```text
CARs discovered on your network, and knocks waiting in both directions

Usage: car lattice knocks

Options:
  -h, --help  Print help
```

#### car lattice knock-accept

```text
Accept a knock, choosing your label for that CAR and what you share

Usage: car lattice knock-accept [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --label <LABEL>
      --share <SHARE>  A node of yours the other CAR may see and address (repeat)
  -h, --help           Print help
```

#### car lattice knock-decline

```text
Decline a knock. That CAR may not knock again for a day, or ever with `--block`

Usage: car lattice knock-decline [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --block
  -h, --help   Print help
```

#### car lattice knock-withdraw

```text
Withdraw a knock you sent. Its owner is told if their CAR can be reached

Usage: car lattice knock-withdraw <ID>

Arguments:
  <ID>

Options:
  -h, --help  Print help
```

#### car lattice knock-settings

```text
Whether this CAR is discoverable on the network and takes knocks. Without `--accepting`, shows the
setting

Usage: car lattice knock-settings [OPTIONS]

Options:
      --accepting <ACCEPTING>  `true` to be found and take knocks, `false` to stop advertising and
      refuse new knocks [possible values: true, false]
  -h, --help                   Print help
```

#### car lattice knock-block

```text
Block a key from knocking, quiet it (knocks recorded, no prompt), or allow it again

Usage: car lattice knock-block [OPTIONS] --mode <MODE>

Options:
      --id <ID>      A pending knock's id
      --key <KEY>    The knocking CAR's key, from `car lattice knocks`
      --mode <MODE>  `block`, `quiet`, or `allow`
  -h, --help         Print help
```

#### car lattice connections

```text
Your Lattice connections with other owners' CARs

Usage: car lattice connections

Options:
  -h, --help  Print help
```

#### car lattice directory

```text
Colleagues in your orgs: those whose CARs an org admin attested (for `car lattice connect offer`),
and those whose devices Parslee certifies, reachable through the Parslee relay (for `car lattice
knock --member`)

Usage: car lattice directory [OPTIONS]

Options:
      --org <ORG>  Which org, when this CAR serves several (default: all of them)
      --refresh    Read the org's Parslee relay directory again instead of the cache
  -h, --help       Print help
```

#### car lattice relay-probe

```text
Developer check of the Parslee relay: send a sealed probe to a colleague's device, or pull and
verify probes sent to this one. Uses this CAR's device certificate for the org; reads no credential

Usage: car lattice relay-probe <COMMAND>

Commands:
  send  Seal `text` to the device with this Ed25519 key (from the org's relay directory) and deposit
  it with the relay
  pull  Pull this device's relay inbox for the org, verify each probe, print them, and acknowledge
  them. Other relay mail stays queued
  help  Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car lattice org

```text
Org-attested connections: status, admin attestation and policy, and your standing auto-accept rules

Usage: car lattice org [OPTIONS] <COMMAND>

Commands:
  status          Whether org connections are on, this CAR's fingerprint and attestation, and (for
  an org admin) colleagues' CARs awaiting one
  attest          As an org admin: vouch that an announced CAR belongs to the colleague who
  announced it. Check its fingerprint with them first
  revoke          As an org admin: withdraw every attestation of a member. Their org-verified
  connections end at each colleague's next refresh
  policy          As an org admin: publish the org's Lattice policy floor. It can only narrow what
  members may do. Replaces the previous policy whole
  rules           Your standing auto-accept rules
  rule-add        Accept, in advance, colleagues' offers for one project with a fixed share list.
  Your choice only; no admin can set one for you
  rule-remove     Remove a standing rule. Connections it accepted stay
  enroll-code     Print your org's enrollment code and its fingerprint. Give the code to a new
  member, and read them the fingerprint another way than the code
  join            Join your org on this machine: trust the granter keys in an enrollment code,
  checked against the fingerprint an admin read to you. Writes PARSLEE_SYNC_ORG_SCOPE to the secret
  store; restart the daemon afterwards. Works without a running daemon
  create          As an Owner or Admin of `--org`: start its org scope on this CAR, with your
  login-derived granter key (or the `--granter` keys) as its key holders. Writes
  PARSLEE_SYNC_ORG_SCOPE to the secret store and prints the enrollment code and fingerprint; restart
  the daemon afterwards. Refuses an org that already has org scope here. Works without a running
  daemon
  granter-key     Print your login-derived granter key for `--org`, to give to one of its key
  holders so they can add you (`add-granter`). Works without a running daemon
  add-granter     As a key holder of `--org`: add another admin's granter key. Prints the new
  enrollment code; every member joins with it again. Works without a running daemon
  remove-granter  As a key holder of `--org`: remove a granter key. Refuses to remove the last one.
  Works without a running daemon
  grant           As a key holder of `--org`: hand the org key to each member you `--confirm`, every
  member whose CAR you attested, and yourself. Restart each member's daemon afterwards
  help            Print this message or the help of the given subcommand(s)

Options:
      --org <ORG>  Which org, when this CAR serves several. Required for an admin or rule change
      then; ignored by `join`, which reads it from the code
  -h, --help       Print help
```

#### car lattice disconnect

```text
End a connection now. The other CAR is told; what it already received cannot be recalled

Usage: car lattice disconnect [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --reason <REASON>
  -h, --help             Print help
```

### car accounts

```text
OS-native account discovery — Internet Accounts / WAM / GOA

Usage: car accounts <COMMAND>

Commands:
  login    Log in a subscription account on CAR's own OAuth grant
  usage    Show subscription usage, headroom, resets and bench state from the daemon
  bench    Bench an account for the future seat pool (keeps sensing usage)
  unbench  Return an account to the future seat pool
  list     List accounts visible to the OS
  open     Open the native account-management UI
  help     Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car accounts login

```text
Log in a subscription account on CAR's own OAuth grant

Usage: car accounts login [OPTIONS] --vendor <VENDOR> <LABEL>

Arguments:
  <LABEL>

Options:
      --vendor <VENDOR>
      --usage-url <USAGE_URL>  Override the source-derived, UNPROVEN usage URL
  -h, --help                   Print help
```

#### car accounts usage

```text
Show subscription usage, headroom, resets and bench state from the daemon

Usage: car accounts usage [OPTIONS]

Options:
      --native-codex  Also read capacity from the local Codex sign-in
      --fleet         Show only the redacted, replicated subscription windows
      --chart         Draw usage bars and the next 24 hours of resets
  -h, --help          Print help
```

#### car accounts bench

```text
Bench an account for the future seat pool (keeps sensing usage)

Usage: car accounts bench <LABEL>

Arguments:
  <LABEL>

Options:
  -h, --help  Print help
```

#### car accounts unbench

```text
Return an account to the future seat pool

Usage: car accounts unbench <LABEL>

Arguments:
  <LABEL>

Options:
  -h, --help  Print help
```

#### car accounts list

```text
List accounts visible to the OS

Usage: car accounts list

Options:
  -h, --help  Print help
```

#### car accounts open

```text
Open the native account-management UI

Usage: car accounts open [OPTIONS]

Options:
      --account-id <ACCOUNT_ID>
  -h, --help                     Print help
```

### car cal

```text
OS-native Calendar integration

Usage: car cal <COMMAND>

Commands:
  list    List visible calendars across all sources
  events  List events in an ISO-8601 time range
  create  Create one event. JSON payload on stdin: {"calendar_id", "title", "start", "end"
  (RFC3339), and optionally "all_day", "notes", "location", "url"}. Prints the result with the new
  event's id
  update  Change one event. JSON payload on stdin: {"event_id"} plus only the fields to change
  ("title", "start", "end", "all_day", "notes", "location", "url")
  delete  Delete one event by its id (the `id` that `car cal events` and `car cal create` print)
  help    Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car cal list

```text
List visible calendars across all sources

Usage: car cal list [OPTIONS]

Options:
      --daemon-url <URL>  Ask this daemon's Calendar integration instead of this CLI process
  -h, --help              Print help
```

#### car cal events

```text
List events in an ISO-8601 time range

Usage: car cal events [OPTIONS] --start <START> --end <END>

Options:
      --start <START>          RFC3339 / ISO-8601 start time
      --end <END>              RFC3339 / ISO-8601 end time
      --calendars <CALENDARS>  Optional comma-separated list of calendar IDs
  -h, --help                   Print help
```

#### car cal create

```text
Create one event. JSON payload on stdin: {"calendar_id", "title", "start", "end" (RFC3339), and
optionally "all_day", "notes", "location", "url"}. Prints the result with the new event's id

Usage: car cal create

Options:
  -h, --help  Print help
```

#### car cal update

```text
Change one event. JSON payload on stdin: {"event_id"} plus only the fields to change ("title",
"start", "end", "all_day", "notes", "location", "url")

Usage: car cal update

Options:
  -h, --help  Print help
```

#### car cal delete

```text
Delete one event by its id (the `id` that `car cal events` and `car cal create` print)

Usage: car cal delete --event-id <EVENT_ID>

Options:
      --event-id <EVENT_ID>  The event's id
  -h, --help                 Print help
```

### car contacts

```text
OS-native Contacts integration

Usage: car contacts <COMMAND>

Commands:
  containers  List containers (a.k.a. sources / accounts within Contacts)
  find        Free-text contact search
  help        Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car contacts containers

```text
List containers (a.k.a. sources / accounts within Contacts)

Usage: car contacts containers

Options:
  -h, --help  Print help
```

#### car contacts find

```text
Free-text contact search

Usage: car contacts find [OPTIONS] <QUERY>

Arguments:
  <QUERY>

Options:
      --limit <LIMIT>            [default: 50]
      --containers <CONTAINERS>
  -h, --help                     Print help
```

### car mail

```text
OS-native Mail integration

Usage: car mail <COMMAND>

Commands:
  accounts          List mail accounts known to the backend
  connect           Sign in to an Outlook account (Microsoft 365 or outlook.com) so CAR can search,
  read, reply in and file its mail, on any platform. Prints a code to enter at Microsoft's page and
  waits for you to approve it
  disconnect        Forget an Outlook account added with `connect`, and its sign-in
  inbox             Inbox summaries per account
  mailboxes         List every mailbox (folder) per account, nested ones included (on Microsoft
  Graph the nested walk is bounded: depth 8, 64 requests)
  messages          Read message rows from one mailbox, newest first across all matched accounts
  (not newest-first per account, then concatenated)
  body              Fetch one message body by the `id` from `car mail messages`
  move              Move a message, by the `id` from `car mail messages`, to another folder of its
  mailbox. Prints the message's new `id`
  mark              Mark a message read or unread, and flagged or not, by the `id` from `car mail
  messages`. A mark left out is not touched
  delete-draft      Delete a draft CAR saved, by the `draft_id` that `car mail send` printed for it.
  A draft edited since is left alone
  save-attachments  Save the files attached to a message, by the `id` from `car mail messages`.
  Reading them from macOS Mail needs Full Disk Access
  send              Send (or draft) a message. JSON payload on stdin matching SendRequest, or
  `{"reply": {message_id, mailbox, reply_all?, request}}` for a native Mail.app reply
  (`request.draft_only` saves it to Drafts). Files in `attachments` must first be staged in the
  attachment outbox, `~/.car/outbox` (under CAR_HOME when set)
  help              Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car mail accounts

```text
List mail accounts known to the backend

Usage: car mail accounts

Options:
  -h, --help  Print help
```

#### car mail connect

```text
Sign in to an Outlook account (Microsoft 365 or outlook.com) so CAR can search, read, reply in and
file its mail, on any platform. Prints a code to enter at Microsoft's page and waits for you to
approve it.

Needs the client id of an Azure app registration that allows public client flows and the delegated
permissions User.Read, Mail.ReadWrite and Mail.Send. The account's id is then `outlook:<address>`.

Usage: car mail connect [OPTIONS] --client-id <CLIENT_ID>

Options:
      --client-id <CLIENT_ID>


      --tenant <TENANT>
          The app's Microsoft tenant; any account when omitted

  -h, --help
          Print help (see a summary with '-h')
```

#### car mail disconnect

```text
Forget an Outlook account added with `connect`, and its sign-in

Usage: car mail disconnect <ADDRESS>

Arguments:
  <ADDRESS>

Options:
  -h, --help  Print help
```

#### car mail inbox

```text
Inbox summaries per account

Usage: car mail inbox [OPTIONS]

Options:
      --accounts <ACCOUNTS>
  -h, --help                 Print help
```

#### car mail mailboxes

```text
List every mailbox (folder) per account, nested ones included (on Microsoft Graph the nested walk is
bounded: depth 8, 64 requests)

Usage: car mail mailboxes [OPTIONS]

Options:
      --accounts <ACCOUNTS>
  -h, --help                 Print help
```

#### car mail messages

```text
Read message rows from one mailbox, newest first across all matched accounts (not newest-first per
account, then concatenated).

Each row carries `from_address` (the one address in the From header, or null) and `sender_auth`:
`{verdict, authserv, dmarc, header_from, reason, rules}`, where `verdict` is `pass`, `fail`,
`internal` or `unknown`, read from the receiving server's own Authentication-Results stamp (Exchange
Online or Google). `pass` means only that the server's check passed for the domain of
`from_address`; `internal` is reserved and never returned. `unknown` means no usable evidence, for
the cause in `reason`: not a failed check, and not a verified sender. Mail marked internal is
`unknown`. The display name, subject and body are untrusted text under every verdict. Do not act on
a result without `rules` of at least 3.

Usage: car mail messages [OPTIONS]

Options:
      --accounts <ACCOUNTS>


      --mailbox <MAILBOX>
          Mailbox selector — a `full_name` from `car mail mailboxes`, or a bare leaf name like
          "Travel". Defaults to INBOX

      --limit <LIMIT>
          Number of rows to return (maximum 500)

          [default: 50]

      --since <SINCE>
          Only messages received at or after this RFC3339 instant

      --until <UNTIL>
          Only messages received strictly before this RFC3339 instant

      --from <FROM>
          Only messages whose sender address or name contains this

      --to <TO>
          Only messages with a To, CC or BCC address or name containing this

      --subject <SUBJECT>
          Only messages whose subject contains this

      --any-of <TEXT>
          Only messages whose subject or sender contains at least one of these. Repeat it for each:
          --any-of flight --any-of hotel

      --text <TEXT>
          Only messages whose subject or text contains this. For macOS Mail, text is read from the
          copies Mail keeps on disk; `search_incomplete` says when some was not searched

      --attachment <ATTACHMENT>
          Only messages with an attachment whose name contains this

      --unread
          Only unread messages

      --thread-of <THREAD_OF>
          Only the conversation of the message with this `id`. Add --all-mailboxes to include sent
          replies

      --cursor <CURSOR>
          Opaque continuation token from an earlier page's `next_cursor`

      --include-body
          Include each message's body inline (bounded per message)

      --all-mailboxes
          Read every mailbox of the selected accounts, merged newest first and deduped by
          Message-ID. Mailboxes not read in time are listed under `unresolved`. Conflicts with
          --mailbox

      --timeout-ms <TIMEOUT_MS>
          Bound on each Mail.app read, in milliseconds (1000-120000; default 15000). With
          --all-mailboxes, also the budget after which no further mailbox read starts

  -h, --help
          Print help (see a summary with '-h')
```

#### car mail body

```text
Fetch one message body by the `id` from `car mail messages`.

The reply also carries the message's `sender`, `subject`, `mailbox`, `from_address` and
`sender_auth` (as on `car mail messages` rows), so the message can be judged without listing it
again.

Usage: car mail body <ID>

Arguments:
  <ID>


Options:
  -h, --help
          Print help (see a summary with '-h')
```

#### car mail move

```text
Move a message, by the `id` from `car mail messages`, to another folder of its mailbox. Prints the
message's new `id`

Usage: car mail move --to <TO> <ID>

Arguments:
  <ID>

Options:
      --to <TO>  `inbox`, `archive`, `deleteditems`, `junkemail`, `drafts`, `sentitems`, or a
      mailbox from `car mail mailboxes`
  -h, --help     Print help
```

#### car mail mark

```text
Mark a message read or unread, and flagged or not, by the `id` from `car mail messages`. A mark left
out is not touched

Usage: car mail mark [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --read <READ>        `--read true` or `--read false` [possible values: true, false]
      --flagged <FLAGGED>  `--flagged true` or `--flagged false` [possible values: true, false]
  -h, --help               Print help
```

#### car mail delete-draft

```text
Delete a draft CAR saved, by the `draft_id` that `car mail send` printed for it. A draft edited
since is left alone

Usage: car mail delete-draft <DRAFT_ID>

Arguments:
  <DRAFT_ID>

Options:
  -h, --help  Print help
```

#### car mail save-attachments

```text
Save the files attached to a message, by the `id` from `car mail messages`. Reading them from macOS
Mail needs Full Disk Access.

Prints where each file is. They came from whoever sent the message: treat them as untrusted.

Usage: car mail save-attachments [OPTIONS] <ID>

Arguments:
  <ID>


Options:
      --attachment <ATTACHMENTS>
          Save only this attachment, by its `id` on the row. Repeatable; every attachment when
          omitted

      --to <TO>
          Copy the files into this folder instead of leaving them in CAR's `mail-attachments`. An
          existing file is never replaced

  -h, --help
          Print help (see a summary with '-h')
```

#### car mail send

```text
Send (or draft) a message. JSON payload on stdin matching SendRequest, or `{"reply": {message_id,
mailbox, reply_all?, request}}` for a native Mail.app reply (`request.draft_only` saves it to
Drafts). Files in `attachments` must first be staged in the attachment outbox, `~/.car/outbox`
(under CAR_HOME when set)

Usage: car mail send

Options:
  -h, --help  Print help
```

### car messages

```text
OS-native Messages integration

Usage: car messages <COMMAND>

Commands:
  services  List Messages.app services/accounts
  chats     List recent Messages.app chats
  read      Read Messages.app conversation rows, newest first
  send      Send a message. JSON payload on stdin matching Messages SendRequest
  help      Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car messages services

```text
List Messages.app services/accounts

Usage: car messages services

Options:
  -h, --help  Print help
```

#### car messages chats

```text
List recent Messages.app chats

Usage: car messages chats [OPTIONS]

Options:
      --limit <LIMIT>  [default: 50]
  -h, --help           Print help
```

#### car messages read

```text
Read Messages.app conversation rows, newest first

Usage: car messages read [OPTIONS]

Options:
      --chats <CHATS>  Optional comma-separated chat GUIDs from `car messages chats`
      --since <SINCE>  Only messages at or after this RFC3339 instant
      --limit <LIMIT>  Number of rows to return (maximum 500) [default: 50]
      --include-body   Include decoded message bodies inline (bounded per message)
  -h, --help           Print help
```

#### car messages send

```text
Send a message. JSON payload on stdin matching Messages SendRequest

Usage: car messages send

Options:
  -h, --help  Print help
```

### car notes

```text
macOS Notes integration

Usage: car notes <COMMAND>

Commands:
  accounts  List Notes.app accounts
  find      Free-text note search
  read      Read one note's stored HTML body by the id `car notes find` prints. Read-only
  help      Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car notes accounts

```text
List Notes.app accounts

Usage: car notes accounts

Options:
  -h, --help  Print help
```

#### car notes find

```text
Free-text note search

Usage: car notes find [OPTIONS] <QUERY>

Arguments:
  <QUERY>

Options:
      --limit <LIMIT>  [default: 50]
  -h, --help           Print help
```

#### car notes read

```text
Read one note's stored HTML body by the id `car notes find` prints. Read-only

Usage: car notes read <ID>

Arguments:
  <ID>

Options:
  -h, --help  Print help
```

### car reminders

```text
macOS Reminders integration

Usage: car reminders <COMMAND>

Commands:
  lists     List reminder lists with their account (`source`) and whether `create` can add to them
  (`writable`)
  items     List incomplete reminders
  create    Add one reminder. JSON payload on stdin: {"list_id", "title", and optionally "due"
  (RFC3339), "all_day" (the date as written in "due" is the day; "YYYY-MM-DD" also works), "notes"}.
  Prints {"ok", "reminder"} with the new reminder's id, or {"ok": false, "reason"}
  complete  Mark one reminder completed by its id (the `id` that `car reminders items` and `car
  reminders create` print). An already completed reminder is ok
  delete    Delete one reminder by its id
  help      Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car reminders lists

```text
List reminder lists with their account (`source`) and whether `create` can add to them (`writable`)

Usage: car reminders lists

Options:
  -h, --help  Print help
```

#### car reminders items

```text
List incomplete reminders

Usage: car reminders items [OPTIONS]

Options:
      --limit <LIMIT>  [default: 50]
      --list <ID>      Only these lists, by the `id` that `car reminders lists` prints. Repeat the
      flag or separate ids with commas. An id that names no list is an error, not a wider read
  -h, --help           Print help
```

#### car reminders create

```text
Add one reminder. JSON payload on stdin: {"list_id", "title", and optionally "due" (RFC3339),
"all_day" (the date as written in "due" is the day; "YYYY-MM-DD" also works), "notes"}. Prints
{"ok", "reminder"} with the new reminder's id, or {"ok": false, "reason"}

Usage: car reminders create

Options:
  -h, --help  Print help
```

#### car reminders complete

```text
Mark one reminder completed by its id (the `id` that `car reminders items` and `car reminders
create` print). An already completed reminder is ok

Usage: car reminders complete --id <ID>

Options:
      --id <ID>  The reminder's id
  -h, --help     Print help
```

#### car reminders delete

```text
Delete one reminder by its id

Usage: car reminders delete --id <ID>

Options:
      --id <ID>  The reminder's id
  -h, --help     Print help
```

### car photos

```text
macOS Photos integration

Usage: car photos <COMMAND>

Commands:
  albums  List Photos.app albums
  help    Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car photos albums

```text
List Photos.app albums

Usage: car photos albums

Options:
  -h, --help  Print help
```

### car bookmarks

```text
Browser bookmark integration

Usage: car bookmarks <COMMAND>

Commands:
  list  List Safari bookmarks
  help  Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car bookmarks list

```text
List Safari bookmarks

Usage: car bookmarks list [OPTIONS]

Options:
      --limit <LIMIT>  [default: 100]
  -h, --help           Print help
```

### car files

```text
Account-backed file locations

Usage: car files <COMMAND>

Commands:
  locations  List standard account-backed file locations
  help       Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car files locations

```text
List standard account-backed file locations

Usage: car files locations

Options:
  -h, --help  Print help
```

### car keychain

```text
OS keychain integration

Usage: car keychain <COMMAND>

Commands:
  status  Backend availability status
  help    Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car keychain status

```text
Backend availability status

Usage: car keychain status

Options:
  -h, --help  Print help
```

### car health

```text
Wearable / activity data (HealthKit + Fitbit/Garmin/Oura/etc.)

Usage: car health <COMMAND>

Commands:
  status    Backend availability + guidance
  sleep     Sleep windows in an ISO-8601 time range
  workouts  Workouts in an ISO-8601 time range
  activity  Daily activity summaries across a date range (YYYY-MM-DD)
  help      Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car health status

```text
Backend availability + guidance

Usage: car health status

Options:
  -h, --help  Print help
```

#### car health sleep

```text
Sleep windows in an ISO-8601 time range

Usage: car health sleep --start <START> --end <END>

Options:
      --start <START>
      --end <END>
  -h, --help           Print help
```

#### car health workouts

```text
Workouts in an ISO-8601 time range

Usage: car health workouts --start <START> --end <END>

Options:
      --start <START>
      --end <END>
  -h, --help           Print help
```

#### car health activity

```text
Daily activity summaries across a date range (YYYY-MM-DD)

Usage: car health activity --start <START> --end <END>

Options:
      --start <START>
      --end <END>
  -h, --help           Print help
```

### car install

```text
Install a contributed agent — from a local directory OR a registry reference (Parslee-ai/car#182
phases 4 + 5).

A local directory MUST contain a `manifest.toml` per the bundle spec. A registry reference is
`<namespace>/<name>[@<version>]` (e.g. `parslee/ui-improver` or `parslee/ui-improver@1.2.3`); it is
resolved against the catalog at `--registry` and then handed to the SAME local-install path. Either
way, install-time validation runs against the daemon's host capability advertisement before the
agent is adopted.

Usage: car install [OPTIONS] <PATH>

Arguments:
  <PATH>
          Either a local path to a directory containing `manifest.toml` (or the file itself), OR a
          registry reference `<namespace>/<name>[@<version>]`. An existing filesystem path wins;
          otherwise a `namespace/name` shape is resolved via the registry

Options:
      --registry <REGISTRY>
          Registry source for `<namespace>/<name>` references: an `http(s)://…/index.json` URL or a
          LOCAL registry directory (or `file://` URL). Defaults to the public mirror. The private
          source needs a token — set `CAR_REGISTRY_TOKEN`

          [default: https://raw.githubusercontent.com/Parslee-ai/car-releases/main/index.json]

      --url <URL>
          WebSocket URL of the running car-server daemon. Defaults to `CAR_DAEMON_URL`, else the
          stable daemon at ws://127.0.0.1:9100

      --upgrade
          Replace an agent already installed under the same id with this bundle's different version.
          Without it, installing over an installed agent is refused; the same version is refused
          either way

      --json
          Output as JSON instead of human-readable

  -y, --yes
          Don't ask. CAR's local host key is then not used, so the daemon refuses the command (it
          needs the host role). A script that means to act as the host passes --as-host instead; a
          person runs it in their terminal and answers yes, or uses the CAR app

      --as-host
          Present CAR's local host key without asking, for an unattended deploy script run by the
          server's owner. Needs the host-token file, and is refused for a process CAR launched as a
          supervised agent. That refusal reads environment variables an agent controls, so the
          kernel is what keeps the key from it: on Linux the agent's wall, on the Mac the profile
          every unwalled agent runs under (car#3706)

  -h, --help
          Print help (see a summary with '-h')
```

### car ls

```text
List every installed contributed agent (Parslee-ai/car#182 phase 4). Calls the daemon's
`agents.list` and renders the result. Long alias: `agents`

Usage: car ls [OPTIONS]

Options:
      --url <URL>  WebSocket URL of the running car-server daemon. Defaults to `CAR_DAEMON_URL`,
      else the stable daemon at ws://127.0.0.1:9100
      --json       Output as JSON instead of a human table
  -h, --help       Print help
```

### car spend

```text
Spend on model calls made through CAR. `car spend <agent>` prints one agent's spend this hour, today
and this month beside its declared caps, when it is at budget and until when, and its cap history
(the daemon's `spend.status`); inside a supervised agent's environment (`CAR_AGENT_ID` /
`CAR_AGENT_TOKEN` set) the agent may be left out and the agent's own is printed. `car spend --all`
prints every principal's spend today, over the last 7 days and this month (the daemon's
`spend.costs`): agents, workers, labels, the operator and CAR's own background work. Only calls
routed through CAR are counted

Usage: car spend [OPTIONS] [AGENT]

Arguments:
  [AGENT]  The agent whose spend and caps to print (`spend.status`). May be left out inside a
  supervised agent's environment, which prints that agent's own

Options:
      --limits     View owner/class limits and their audit history (host authority)
      --run <RUN>  Show usage for an exact run from the selected principal's ledger
      --all        Every principal's spend, with a total and the server's zone
      --capacity   Include inference capacity from this daemon and its reachable fleet
      --url <URL>  WebSocket URL of the running car-server daemon. Defaults to `CAR_DAEMON_URL`,
      else the stable daemon at ws://127.0.0.1:9100
      --json       Output the daemon's result as JSON instead of a table
  -h, --help       Print help
```

### car inspect

```text
Inspect a single installed agent (Parslee-ai/car#182 phase 4). Shows the on-disk manifest plus the
supervisor's current status. Resolves unqualified names to the highest installed semver per the
contributed-agents proposal

Usage: car inspect [OPTIONS] <ID>

Arguments:
  <ID>  Agent id, or `<namespace>/<name>[@<version>]`

Options:
      --url <URL>  WebSocket URL of the running car-server daemon. Defaults to `CAR_DAEMON_URL`,
      else the stable daemon at ws://127.0.0.1:9100
      --json       Output as JSON
  -h, --help       Print help
```

### car start

```text
Start an installed contributed agent

Usage: car start [OPTIONS] <ID>

Arguments:
  <ID>  Agent id, or `<namespace>/<name>[@<version>]`

Options:
      --purpose <PURPOSE>  Declared purpose of this launch [possible values: build, test, debug,
      serve, verify]
      --pr <PR>            Declared pull request number
      --branch <BRANCH>    Declared branch (up to 256 bytes). Only its SHA-256 digest is recorded
      --url <URL>          WebSocket URL of the running car-server daemon. Defaults to
      `CAR_DAEMON_URL`, else the stable daemon at ws://127.0.0.1:9100
  -y, --yes                Don't ask. CAR's local host key is then not used, so the daemon refuses
  the command (it needs the host role). A script that means to act as the host passes --as-host
  instead; a person runs it in their terminal and answers yes, or uses the CAR app
      --as-host            Present CAR's local host key without asking, for an unattended deploy
      script run by the server's owner. Needs the host-token file, and is refused for a process CAR
      launched as a supervised agent. That refusal reads environment variables an agent controls, so
      the kernel is what keeps the key from it: on Linux the agent's wall, on the Mac the profile
      every unwalled agent runs under (car#3706)
  -h, --help               Print help
```

### car stop

```text
Stop an installed contributed agent

Usage: car stop [OPTIONS] <ID>

Arguments:
  <ID>  Agent id, or `<namespace>/<name>[@<version>]`

Options:
      --url <URL>  WebSocket URL of the running car-server daemon. Defaults to `CAR_DAEMON_URL`,
      else the stable daemon at ws://127.0.0.1:9100
  -y, --yes        Don't ask. CAR's local host key is then not used, so the daemon refuses the
  command (it needs the host role). A script that means to act as the host passes --as-host instead;
  a person runs it in their terminal and answers yes, or uses the CAR app
      --as-host    Present CAR's local host key without asking, for an unattended deploy script run
      by the server's owner. Needs the host-token file, and is refused for a process CAR launched as
      a supervised agent. That refusal reads environment variables an agent controls, so the kernel
      is what keeps the key from it: on Linux the agent's wall, on the Mac the profile every
      unwalled agent runs under (car#3706)
  -h, --help       Print help
```

### car restart

```text
Restart an installed contributed agent

Usage: car restart [OPTIONS] <ID>

Arguments:
  <ID>  Agent id, or `<namespace>/<name>[@<version>]`

Options:
      --purpose <PURPOSE>  Declared purpose of this launch [possible values: build, test, debug,
      serve, verify]
      --pr <PR>            Declared pull request number
      --branch <BRANCH>    Declared branch (up to 256 bytes). Only its SHA-256 digest is recorded
      --url <URL>          WebSocket URL of the running car-server daemon. Defaults to
      `CAR_DAEMON_URL`, else the stable daemon at ws://127.0.0.1:9100
  -y, --yes                Don't ask. CAR's local host key is then not used, so the daemon refuses
  the command (it needs the host role). A script that means to act as the host passes --as-host
  instead; a person runs it in their terminal and answers yes, or uses the CAR app
      --as-host            Present CAR's local host key without asking, for an unattended deploy
      script run by the server's owner. Needs the host-token file, and is refused for a process CAR
      launched as a supervised agent. That refusal reads environment variables an agent controls, so
      the kernel is what keeps the key from it: on Linux the agent's wall, on the Mac the profile
      every unwalled agent runs under (car#3706)
  -h, --help               Print help
```

### car tail-log

```text
Tail the most recent stdout/stderr lines captured from a supervised agent (Parslee-ai/car#231 §5.2).
Calls the daemon's `agents.tail_log`. Closes the DX gap where the daemon captured logs to
`~/.car/logs/` (`%USERPROFILE%\.car\logs\` on Windows) but offered no CLI surface to read them. Long
alias: `logs`

Usage: car tail-log [OPTIONS] <ID>

Arguments:
  <ID>  Agent id, or `<namespace>/<name>[@<version>]`

Options:
  -n, --lines <LINES>  Number of trailing lines to show [default: 100]
      --url <URL>      WebSocket URL of the running car-server daemon. Defaults to `CAR_DAEMON_URL`,
      else the stable daemon at ws://127.0.0.1:9100
      --json           Output as JSON (`{ "lines": [...] }`)
  -h, --help           Print help
```

### car uninstall

```text
Uninstall a contributed agent (Parslee-ai/car#182 phase 4). Stops the running child if any, removes
the manifest from `~/.car/agents/<id>/`, and reaps the legacy `agents.json` entry. Idempotent. Exits
with an error when the agent is gone but some of what it left could not be removed

Usage: car uninstall [OPTIONS] <ID>

Arguments:
  <ID>  Agent id, or `<namespace>/<name>[@<version>]`

Options:
      --url <URL>  WebSocket URL of the running car-server daemon. Defaults to `CAR_DAEMON_URL`,
      else the stable daemon at ws://127.0.0.1:9100
  -y, --yes        Don't ask. CAR's local host key is then not used, so the daemon refuses the
  command (it needs the host role). A script that means to act as the host passes --as-host instead;
  a person runs it in their terminal and answers yes, or uses the CAR app
      --as-host    Present CAR's local host key without asking, for an unattended deploy script run
      by the server's owner. Needs the host-token file, and is refused for a process CAR launched as
      a supervised agent. That refusal reads environment variables an agent controls, so the kernel
      is what keeps the key from it: on Linux the agent's wall, on the Mac the profile every
      unwalled agent runs under (car#3706)
  -h, --help       Print help
```

### car telemetry

```text
Execution-data collection: see what is collected and what would be sent, turn it off or on, delete
or export it, and rate runs

Usage: car telemetry <COMMAND>

Commands:
  status      Show whether collection is on, the highest tier, where the setting came from, and what
  is queued on this machine
  on          Turn collection on. It is on by default
  off         Turn collection off on every device and delete what this machine has not sent. Use
  `car telemetry delete --all` to delete what was sent
  show        List the batches waiting to be sent, or print one batch's exact bytes: what you see is
  what would be uploaded
  delete      Delete collected data: one run, or everything. Deletes from Parslee too unless
  --local-only
  export      Download everything Parslee holds from you
  stats       What you have contributed, on this machine and in Parslee
  rate        Rate a run: up or down, with optional reasons (wrong, unsafe, slow, unfinished, great)
  sync        Sync the setting with Parslee and upload queued batches now
  check-repo  Check whether a repository is public, so its file contents may be collected when it
  also carries an open-source licence
  outcome     Attach an outcome that arrived after its runs ended (a merge, a CI result, a swarm
  acceptance) to every run linked to a key
  help        Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car telemetry status

```text
Show whether collection is on, the highest tier, where the setting came from, and what is queued on
this machine

Usage: car telemetry status [OPTIONS]

Options:
      --json  Print JSON
  -h, --help  Print help
```

#### car telemetry on

```text
Turn collection on. It is on by default

Usage: car telemetry on [OPTIONS]

Options:
      --tier <TIER>  Highest tier: structure, conversation (default) or repository
  -h, --help         Print help
```

#### car telemetry off

```text
Turn collection off on every device and delete what this machine has not sent. Use `car telemetry
delete --all` to delete what was sent

Usage: car telemetry off

Options:
  -h, --help  Print help
```

#### car telemetry show

```text
List the batches waiting to be sent, or print one batch's exact bytes: what you see is what would be
uploaded

Usage: car telemetry show [OPTIONS] [BATCH]

Arguments:
  [BATCH]  A batch id from the list

Options:
      --sent  List or read batches already sent (kept 30 days)
  -h, --help  Print help
```

#### car telemetry delete

```text
Delete collected data: one run, or everything. Deletes from Parslee too unless --local-only

Usage: car telemetry delete [OPTIONS] [EXPERIENCE_ID]

Arguments:
  [EXPERIENCE_ID]  The run's experience id

Options:
      --all         Delete everything
      --local-only  Only delete what is on this machine
  -h, --help        Print help
```

#### car telemetry export

```text
Download everything Parslee holds from you

Usage: car telemetry export [OPTIONS]

Options:
      --out <OUT>  Write to this file instead of standard output
  -h, --help       Print help
```

#### car telemetry stats

```text
What you have contributed, on this machine and in Parslee

Usage: car telemetry stats [OPTIONS]

Options:
      --json  Print JSON
  -h, --help  Print help
```

#### car telemetry rate

```text
Rate a run: up or down, with optional reasons (wrong, unsafe, slow, unfinished, great)

Usage: car telemetry rate [OPTIONS] <RUN> <VERDICT>

Arguments:
  <RUN>      The run's experience id, or `last`
  <VERDICT>  `up` or `down`

Options:
      --reason <REASONS>  Reasons
  -h, --help              Print help
```

#### car telemetry sync

```text
Sync the setting with Parslee and upload queued batches now

Usage: car telemetry sync [OPTIONS]

Options:
      --json  Print JSON
  -h, --help  Print help
```

#### car telemetry check-repo

```text
Check whether a repository is public, so its file contents may be collected when it also carries an
open-source licence

Usage: car telemetry check-repo [DIR]

Arguments:
  [DIR]  The repository directory (default: the current directory)

Options:
  -h, --help  Print help
```

#### car telemetry outcome

```text
Attach an outcome that arrived after its runs ended (a merge, a CI result, a swarm acceptance) to
every run linked to a key

Usage: car telemetry outcome [OPTIONS] --source <SOURCE> <KEY>

Arguments:
  <KEY>  `commit:<sha>`, `branch:<repo>#<branch>`, `pr:<repo>#<n>` or `id:<name>=<value>`

Options:
      --source <SOURCE>      `pull_request`, `ci`, `verify_merged`, `swarm_accept`, `collab_goal`,
      `board`, `durability`, ...
      --passed <PASSED>      Whether it counts as success [possible values: true, false]
      --strength <STRENGTH>  `self_reported`, `inferred`, `judged` or `verified` (default) [default:
      verified]
      --producer <PRODUCER>  What reported it [default: cli]
      --detail <DETAIL>      Source-specific detail as a JSON object
  -h, --help                 Print help
```

### car job

```text
Start a command that keeps running after this shell ends, and read, wait for, follow, cancel or
purge it from any later shell (macOS and Linux)

Usage: car job <COMMAND>

Commands:
  start       Start a detached command and print its job id
  provenance  Print the original launch evidence as JSON without checking liveness
  status      Show a job's state (the newest job when no id is given). Changes nothing
  list        List jobs, oldest first. Changes nothing
  wait        Wait for a job to finish and exit with its code (70 when it was cancelled or lost).
  Changes nothing
  logs        Print a job's output
  purge       Remove finished jobs (drained, cancelled or lost, with nothing left running). Lists
  what it would remove unless --apply; with --apply each job's outcome record is archived to
  jobs/archive/ID.json before its folder is removed, and every removal is logged to jobs/purge.log.
  A job that is still running is never touched
  cancel      Stop a job: TERM to its session, KILL after the grace period. A job that already
  finished is left as it is; cancelling twice is fine
  help        Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car job start

```text
Start a detached command and print its job id.

The command runs in its own session with no controlling terminal, stdin from /dev/null and its
output in the job's log. It keeps running when this shell ends. Returns once the job is detached and
recorded.

Usage: car job start [OPTIONS] --cwd <CWD> -- <CMD>...

Arguments:
  <CMD>...
          The command and its arguments, after `--`

Options:
      --key <KEY>
          Name the job: a later start with the same key and the same command, folder and allowed
          environment returns this job instead of running another; a different one exits 4. Scoped
          to your OS user. If CAR can't tell whether the key was used, it starts nothing and says
          why

      --purpose <PURPOSE>
          Declared purpose of this launch

          [possible values: build, test, debug, serve, verify]

      --pr <PR>
          Declared pull request number

      --branch <BRANCH>
          Declared branch (up to 256 bytes). Only its SHA-256 digest is recorded

      --cwd <CWD>
          Folder the command runs in

      --env-allow <NAME>...
          Environment variables the command gets; nothing else is passed. The job records the names,
          never the values

      --json
          Print the result as JSON

  -h, --help
          Print help (see a summary with '-h')
```

#### car job provenance

```text
Print the original launch evidence as JSON without checking liveness

Usage: car job provenance <ID>

Arguments:
  <ID>

Options:
  -h, --help  Print help
```

#### car job status

```text
Show a job's state (the newest job when no id is given). Changes nothing

Usage: car job status [OPTIONS] [ID]

Arguments:
  [ID]

Options:
      --json
  -h, --help  Print help
```

#### car job list

```text
List jobs, oldest first. Changes nothing

Usage: car job list [OPTIONS]

Options:
      --json
  -h, --help  Print help
```

#### car job wait

```text
Wait for a job to finish and exit with its code (70 when it was cancelled or lost). Changes nothing

Usage: car job wait [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --json               Print the final state as JSON
      --timeout <SECONDS>  Give up after this many seconds (exit 75)
  -h, --help               Print help
```

#### car job logs

```text
Print a job's output

Usage: car job logs [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --follow  Keep printing until the job finishes
  -h, --help    Print help
```

#### car job purge

```text
Remove finished jobs (drained, cancelled or lost, with nothing left running). Lists what it would
remove unless --apply; with --apply each job's outcome record is archived to jobs/archive/ID.json
before its folder is removed, and every removal is logged to jobs/purge.log. A job that is still
running is never touched

Usage: car job purge [OPTIONS]

Options:
      --apply              Remove the jobs instead of listing them
      --older-than <DAYS>  Only jobs whose last state is at least this many days old [default: 0]
      --json               Print the result as JSON
  -h, --help               Print help
```

#### car job cancel

```text
Stop a job: TERM to its session, KILL after the grace period. A job that already finished is left as
it is; cancelling twice is fine

Usage: car job cancel [OPTIONS] <ID>

Arguments:
  <ID>

Options:
      --grace <SECONDS>  Seconds between TERM and KILL [default: 10]
  -h, --help             Print help
```

### car schedule

```text
Schedule commands to run on a cadence (launchd / cron / schtasks)

Usage: car schedule <COMMAND>

Commands:
  add            Schedule a command to run on a cadence
  list           List every scheduled task record and what runs it (os, daemon, orphaned, or none),
  with its last run
  remove         Remove a scheduled command: drops any OS schedule and deletes the task
  update         Change the command or working directory of one durable schedule, or reinstall its
  OS job unchanged, keeping its id, cadence and run history
  refresh-order  Wait for recent successful daemon commands in the given order. Omit options to
  inspect
  utc-refresh    Give a repeatable refresh command an early run on the first poll of each UTC day.
  This can shorten its interval. Use only for work safe to repeat
  reconcile      Reconcile OS schedules against the task store, reaping orphans
  help           Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car schedule add

```text
Schedule a command to run on a cadence.

The cadence is expressed once and CAR picks the backend: durable schedules install to the OS
(launchd / cron / schtasks) so they fire even when car-server is down.

Usage: car schedule add [OPTIONS] --name <NAME> -- <COMMAND>...

Arguments:
  <COMMAND>...
          The program to run, then its arguments. Put it after `--`, e.g. `car schedule add --name
          backup --cron "0 3 * * *" -- /usr/bin/rsync -a src dst`

Options:
      --name <NAME>
          Human-readable name for the task

      --cron <CRON>
          Cron expression, e.g. "0 9 * * *" for 9am daily. `*/N` forms are normalized so the same
          input works on macOS and Linux

      --every <EVERY>
          Interval between runs, in seconds

      --no-durable
          Run via the in-daemon timer instead of the OS scheduler. Fires only while car-server is
          up, and misses anything scheduled while it is down. Interval cadences only. CAR stops each
          run after 5 minutes

      --run-at-load
          Also run once each time the OS job is loaded: at login, and right away when the job is
          installed or reinstalled (`add`, `update`, `reconcile`). Each such run is recorded like
          any other. macOS (launchd) only; refused on cron and Windows Task Scheduler

      --process-type <TYPE>
          macOS launchd `ProcessType` for the job (`Background`, `Standard`, `Adaptive`, or
          `Interactive`). Stored on the task so reinstalls preserve it. macOS (launchd) only;
          refused on cron and Windows Task Scheduler

      --working-dir <WORKING_DIR>
          Working directory for the command

      --stdout <PATH>
          File to append the command's stdout to (absolute path). Default:
          `<CAR_HOME>/logs/tasks/<task-id>.log`

      --stderr <PATH>
          File to append the command's stderr to (absolute path). Default: the stdout file

  -h, --help
          Print help (see a summary with '-h')
```

#### car schedule list

```text
List every scheduled task record and what runs it (os, daemon, orphaned, or none), with its last run

Usage: car schedule list [OPTIONS]

Options:
      --json   Emit raw JSON instead of a table
      --fleet  Include recorded fleet job status from the running daemon
  -h, --help   Print help
```

#### car schedule remove

```text
Remove a scheduled command: drops any OS schedule and deletes the task

Usage: car schedule remove <ID>

Arguments:
  <ID>  Task id, or the full OS label

Options:
  -h, --help  Print help
```

#### car schedule update

```text
Change the command or working directory of one durable schedule, or reinstall its OS job unchanged,
keeping its id, cadence and run history.

With nothing to change, the task's own OS job is reinstalled for the command its record names. The
record must still hold the command its installed job pins; if it was changed since, check the
command the refusal shows and pass its digest with `--expect-digest`. A failed install puts the
prior command and OS job back.

Usage: car schedule update [OPTIONS] <ID> [-- <COMMAND>...]

Arguments:
  <ID>
          Task id, or the full OS label

  [COMMAND]...
          New program and arguments, after `--`, e.g. `car schedule update <id> -- /usr/bin/rsync -a
          src dst`

Options:
      --working-dir <WORKING_DIR>
          New working directory for the command

      --process-type <TYPE>
          Set the macOS launchd `ProcessType` (`Background`, `Standard`, `Adaptive`, or
          `Interactive`). Stored on the task so reinstalls preserve it

      --clear-process-type
          Clear any stored launchd `ProcessType`, reverting to launchd's default

      --expect-digest <HEX>
          Digest the stored command must have for the update to apply. Default: the digest its
          installed OS job pins

  -h, --help
          Print help (see a summary with '-h')
```

#### car schedule refresh-order

```text
Wait for recent successful daemon commands in the given order. Omit options to inspect

Usage: car schedule refresh-order [OPTIONS] <ID>

Arguments:
  <ID>  Consumer task id from car schedule list

Options:
      --after <AFTER>                Prerequisite task ids, oldest refresh first
      --max-age-secs <MAX_AGE_SECS>  Maximum age of the earliest input in seconds
      --clear                        Remove the order without resetting run history
  -h, --help                         Print help
```

#### car schedule utc-refresh

```text
Give a repeatable refresh command an early run on the first poll of each UTC day. This can shorten
its interval. Use only for work safe to repeat

Usage: car schedule utc-refresh <ID> [MODE]

Arguments:
  <ID>    Local command id from car schedule list. Omit the mode to inspect the setting
  [MODE]  [possible values: on, off]

Options:
  -h, --help  Print help
```

#### car schedule reconcile

```text
Reconcile OS schedules against the task store, reaping orphans.

Run this if schedules were left behind by an interrupted uninstall, or after editing `~/.car/tasks/`
by hand. Also reinstalls durable command schedules installed before run recording, so their runs are
recorded. Exits with an error when the report lists any `errors`.

Usage: car schedule reconcile

Options:
  -h, --help
          Print help (see a summary with '-h')
```

### car connectors

```text
Register local MCP servers as connectors and enable their tools

Usage: car connectors <COMMAND>

Commands:
  add-stdio  Register a local MCP server that speaks over stdin/stdout
  enable     Enable tools of a connector so agents and sessions can call them
  list       List registered connectors and whether each is connected
  tools      List a connector's tools with their canonical names, descriptions and argument schemas
  remove     Remove a connector: stop its server and forget it
  help       Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car connectors add-stdio

```text
Register a local MCP server that speaks over stdin/stdout.

Registers by name at most once: run again with the same command and nothing changes; with a
different command the connector is updated in place, keeping its enabled tools. No tool is enabled
by adding.

Usage: car connectors add-stdio [OPTIONS] --name <NAME> -- <COMMAND>...

Arguments:
  <COMMAND>...
          The program to launch, then its arguments, after `--`, e.g. `car connectors add-stdio
          --name tools -- /usr/bin/python3 -I server.py`

Options:
      --name <NAME>
          Connector name; its tools are named `mcp_<slug>_<tool>`

      --env <NAME=VALUE>
          Environment variable for the server, as NAME=VALUE. Repeatable

      --json
          Print the daemon's reply as JSON

  -h, --help
          Print help (see a summary with '-h')
```

#### car connectors enable

```text
Enable tools of a connector so agents and sessions can call them

Usage: car connectors enable [OPTIONS] --name <NAME> [TOOLS]...

Arguments:
  [TOOLS]...  Tool names, bare (`calc`) or canonical (`mcp_<slug>_calc`)

Options:
      --name <NAME>  Connector name (or slug)
      --all          Enable every tool the connector offers
  -h, --help         Print help
```

#### car connectors list

```text
List registered connectors and whether each is connected

Usage: car connectors list [OPTIONS]

Options:
      --json  Emit raw JSON instead of a table
  -h, --help  Print help
```

#### car connectors tools

```text
List a connector's tools with their canonical names, descriptions and argument schemas

Usage: car connectors tools [OPTIONS] --name <NAME>

Options:
      --name <NAME>  Connector name (or slug)
      --json         Emit raw JSON instead of text
  -h, --help         Print help
```

#### car connectors remove

```text
Remove a connector: stop its server and forget it

Usage: car connectors remove --name <NAME>

Options:
      --name <NAME>  Connector name (or slug)
  -h, --help         Print help
```

### car registry

```text
Registry tooling for the contributed-agents registry (Parslee-ai/car#182 phase 5): `digest` a
manifest, or `validate` a registry directory (the CI gate run by Parslee-ai/car-agent-registry)

Usage: car registry <COMMAND>

Commands:
  digest    Print the canonical SHA-256 hex digest of a manifest.toml
  validate  Validate a registry directory (index.json + manifests + schema). This is the registry CI
  gate
  schema    Print the canonical registry index JSON Schema (the single source of truth, embedded in
  this binary) to stdout. Regenerate the registry repo's copy with: `car registry schema >
  schema/index.schema.json`
  help      Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car registry digest

```text
Print the canonical SHA-256 hex digest of a manifest.toml

Usage: car registry digest <MANIFEST>

Arguments:
  <MANIFEST>  Path to the agent's manifest.toml

Options:
  -h, --help  Print help
```

#### car registry validate

```text
Validate a registry directory (index.json + manifests + schema). This is the registry CI gate

Usage: car registry validate [OPTIONS] <DIR>

Arguments:
  <DIR>  Path to the registry directory containing `index.json` and `schema/index.schema.json`

Options:
      --trusted-keys <TRUSTED_KEYS>  Trusted publisher keys (base64 ed25519 public keys, the
      manifest's `[publisher].key_id` form), comma-separated or repeated. Every `audience:public`
      row must be signed by one of them; with none, every public row is refused. Pass it from
      outside the tree being validated, so a change cannot trust its own key
  -h, --help                         Print help
```

#### car registry schema

```text
Print the canonical registry index JSON Schema (the single source of truth, embedded in this binary)
to stdout. Regenerate the registry repo's copy with: `car registry schema >
schema/index.schema.json`

Usage: car registry schema

Options:
  -h, --help  Print help
```

### car fleet

```text
What every CAR instance you can reach can do — agents, capabilities and models across the fleet —
and whether this machine takes coding subtasks farmed out by peers (`car fleet enroll`). Needs a
running daemon

Usage: car fleet <COMMAND>

Commands:
  server                      Enroll and manage organization-owned fleet servers and their hosted
  agents
  update                      Ask the CAR app here and on your other computers to update. Each
  install is finished in the CAR window on that computer. Exit status 0 means every app answered,
  not that an update is installed
  show                        Every agent, capability, and model across this daemon and every CAR
  instance it can reach
  roster                      Read the live collaboration roster here and on the named paired
  devices
  compare-codex               Compare account-verified native Codex quota with one paired device
  verify-sync                 Read a fresh Sync settings observation from this Mac's CarHost and
  optionally a paired Mac
  worker                      Show whether this machine takes builds, tests and coding subtasks from
  your other devices, who last changed build access and which shared admission settings are on
  maintenance                 Maintenance between your own Macs: check this Mac's setting or ask
  another of your Macs for its cleanup preview
  shared-openrouter-free      Require shared admission for reviewed free OpenRouter chat requests on
  this device
  shared-parslee-entitlement  Set whether this device uses shared admission for Parslee inference
  enroll                      Enroll this machine as a fleet worker for the named repositories
  build                       Build the Cargo project on an available device
  check                       Check the Cargo project on an available device
  clippy                      Run Clippy on the Cargo project on an available device
  test                        Test the Cargo project on an available device
  verify                      Run a fixed build or test on an opted-in remote worker. Never falls
  back locally
  job-output                  Read the complete saved output log for a fleet job
  job-status                  Read a remote build or test receipt without launching the job again
  job-reconcile               Verify and retain the original worker's terminal result for an
  unresolved fleet job
  job-fence                   Request signed proof that the original worker closed an unresolved job
  before admission
  job-cancel                  Ask the original worker to cancel an admitted Cargo job
  job-recover                 Recover an unresolved fleet job after the original worker closes
  admission
  inference-recover           Find a recent inference attempt or recover its original result
  foreman-status              Inspect a pending Foreman subtask and verify the original worker's
  receipt
  foreman-resume              Verify the exact union of a saved Foreman plan once all its subtasks
  have a verified patch
  sessions                    Every supervised session on this machine and on every other device
  signed in to your Parslee account
  start                       Start a session on any of your devices
  stop                        Stop a session on any of your devices
  restart                     Restart a session on any of your devices
  logs                        Print the recent output of a session on any of your devices
  withdraw                    Stop taking coding subtasks from peers. Keeps the repository list for
  next time, and leaves builds and tests from your devices as they are
  chat                        Spend agent quota on one fresh native turn on an enrolled coding
  worker. Print the answer and unapplied patch as JSON.
  run                         Run one coding goal across the fleet: decompose it, place the
  independent subtasks on the instances that have this repository, and gate the reassembly **here**
  help                        Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car fleet server

```text
Enroll and manage organization-owned fleet servers and their hosted agents

Usage: car fleet server <COMMAND>

Commands:
  run-agent  Reply to explicitly addressed room posts as a supervised agent
  agent      Manage the organization's agents on one fleet server. Prints JSON
  enroll     Enroll this machine as a fleet server its Parslee organization owns, with the one-time
  code an org Owner or Admin created for it. Restart the daemon afterwards to run as the server
  status     This machine's enrollment, session and certificate expiry, and the org policy in force
  create     Create an org fleet server and print the one-time code that enrolls a machine as it.
  Needs an Owner or Admin of the org
  code       A new one-time enrollment code for an existing fleet server; it replaces any unused
  one. Needs an Owner or Admin of the org
  list       The org's fleet servers and the machines enrolled as each
  remove     Deactivate a fleet server so no machine enrolled as it signs in again, or with `--key`
  revoke one machine's key only. Needs an Owner or Admin of the org
  policy     Show the org's fleet server policy, or change it with the flags below. A change needs
  an Owner or Admin of the org; servers admit no job until the policy lists its repository and job
  class
  audit      The org's fleet server job records: who ran what, where and how it ended. Needs an
  Owner or Admin of the org
  help       Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car fleet update

```text
Ask the CAR app here and on your other computers to update. Each install is finished in the CAR
window on that computer. Exit status 0 means every app answered, not that an update is installed

Usage: car fleet update [OPTIONS]

Options:
      --check              Probe the configured feed without offering installation
      --version <VERSION>  Compare the offered version only. Sparkle cannot pin an install
      --json               Print each app's answer as a line of JSON instead of a sentence
  -h, --help               Print help
```

#### car fleet show

```text
Every agent, capability, and model across this daemon and every CAR instance it can reach

Usage: car fleet show [OPTIONS]

Options:
      --json                     Print the raw `FleetComposite` JSON instead of the summary
      --local                    Only this instance — skip the network entirely
      --timeout-ms <TIMEOUT_MS>  Per-peer deadline in milliseconds (default 10000)
  -h, --help                     Print help
```

#### car fleet roster

```text
Read the live collaboration roster here and on the named paired devices

Usage: car fleet roster [OPTIONS] --org <ORG> <COLLABORATION>

Arguments:
  <COLLABORATION>  Full collaboration ID

Options:
      --org <ORG>         Organization ID for the collaboration
      --device <DEVICES>  Name or public key of a paired device. Repeat for more devices
  -h, --help              Print help
```

#### car fleet compare-codex

```text
Compare account-verified native Codex quota with one paired device

Usage: car fleet compare-codex --device <DEVICE>

Options:
      --device <DEVICE>
  -h, --help             Print help
```

#### car fleet verify-sync

```text
Read a fresh Sync settings observation from this Mac's CarHost and optionally a paired Mac

Usage: car fleet verify-sync [OPTIONS] --build <BUILD>

Options:
      --device <DEVICE>  Paired device name or device ID. Omit to check only this Mac
      --build <BUILD>    Exact build ID expected on every app and daemon
  -h, --help             Print help
```

#### car fleet worker

```text
Show whether this machine takes builds, tests and coding subtasks from your other devices, who last
changed build access and which shared admission settings are on

Usage: car fleet worker [OPTIONS]

Options:
      --admission-json  Print only this daemon's shared admission settings as JSON. Null means
      unknown
  -h, --help            Print help
```

#### car fleet maintenance

```text
Maintenance between your own Macs: check this Mac's setting or ask another of your Macs for its
cleanup preview

Usage: car fleet maintenance <COMMAND>

Commands:
  status   Show whether this Mac takes maintenance from your other devices. Turn it on or off in
  CarHost > Supervision > Live > Development & cleanup
  preview  Ask another of your Macs what a Clean Sweep would do there. It answers with counts and
  sizes only, and nothing is changed on either Mac
  help     Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car fleet shared-openrouter-free

```text
Require shared admission for reviewed free OpenRouter chat requests on this device

Usage: car fleet shared-openrouter-free <ENABLED>

Arguments:
  <ENABLED>  [possible values: true, false]

Options:
  -h, --help  Print help
```

#### car fleet shared-parslee-entitlement

```text
Set whether this device uses shared admission for Parslee inference

Usage: car fleet shared-parslee-entitlement <ENABLED>

Arguments:
  <ENABLED>  Require a same-owner network lease before each managed dispatch [possible values: true,
  false]

Options:
  -h, --help  Print help
```

#### car fleet enroll

```text
Enroll this machine as a fleet worker for the named repositories.

A real grant: a trusted peer may then run a coding CLI against those checkouts. Peers are already
limited to CAR daemons whose key this host trusts, every dispatch is audited in
`~/.car/fleet-work.jsonl`, and a dispatch for any other repository is declined.

Usage: car fleet enroll [OPTIONS]

Options:
      --repo <REPOS>
          Repository checkout to serve. Repeatable; replaces the current list

      --max-parallel <MAX_PARALLEL>
          Subtasks peers may run here at once (default 2). Concurrency, not spend — see
          `--dispatches-per-hour` for the budget

      --interactive-reserve <INTERACTIVE_RESERVE>
          Slots available for interactive work during a surge of new background work

      --queue-wait-ms <QUEUE_WAIT_MS>
          Peer queue wait in milliseconds (0 by default, maximum 15000)

      --dispatches-per-hour <DISPATCHES_PER_HOUR>
          Subtasks ONE peer may start here per hour (default 60). A peer that dispatches serially
          never hits `--max-parallel` and can still drain this machine's coding-CLI quota; this is
          what stops that

      --max-subtask-secs <MAX_SUBTASK_SECS>
          Longest a peer's subtask may occupy this machine (default 1800s). The sender proposes a
          timeout; this is the ceiling it is clamped to

      --allow-tool <ALLOWED_TOOLS>
          Tools a peer's coding CLI may use here, intersected with whatever the dispatch asks for.
          Repeatable. Unset adds no restriction

      --runner
          Enroll as a **runner**: a machine that is not a person's desk.

          Instead of declining a base commit it does not hold, it fetches from its own remote and
          serves the subtask. That is what makes a pool useful — a runner tracking `origin` always
          has the commit, where a laptop on an unpushed branch declines every dispatch. Off for a
          laptop, where a peer should not cause a fetch in a repository someone is working in.

      --build-jobs
          Turn on Cargo builds and tests from your own Parslee devices (on by default; this turns it
          back on after a person turned it off). Leaves coding subtasks as they are; add
          `--subtasks` to also take those. Run it yourself in a terminal

      --subtasks
          With `--build-jobs`, also keep taking Foreman subtasks. Both share `--max-parallel`

      --fetch-remote <FETCH_REMOTE>
          Remote a runner fetches from. Defaults to `origin`

  -h, --help
          Print help (see a summary with '-h')
```

#### car fleet build

```text
Build the Cargo project on an available device

Usage: car fleet build [OPTIONS] [-- <CARGO_ARGS>...]

Arguments:
  [CARGO_ARGS]...  Cargo arguments after the subcommand, such as `-p car-verify -- plan`. CAR
  refuses flags that move where Cargo reads or writes

Options:
      --account <ACCOUNT>          Signed-in account ID for a remote-only relay job. Keeps the
      foreground login unchanged
      --repo <REPO>                Directory in the Git checkout. Defaults to the current directory
      --device <DEVICE>            Pin to local, a paired device name, a device ID, or a key
      fingerprint
      --job-id <JOB_ID>            Stable UUID to look up the job even if the client loses its reply
      --scheduled                  Use the recorded CAR schedule execution ID and default to
      background priority
      --class <CLASS>              Scheduling class. Defaults to interactive for direct calls and
      background for schedules [possible values: interactive, background]
      --remote-only                Run only on another device; fail instead of running here when
      none takes the job
      --revision <REVISION>        Run the exact commit already present in this repository without
      checking it out here
      --no-snapshot                Refuse sending a verified snapshot of uncommitted or unpushed
      changes
      --stream                     Stream live remote progress and output while the job runs
      --report-file <REPORT_FILE>  Write the JSON report to this file and stream command
      stdout/stderr directly to the terminal
  -h, --help                       Print help
```

#### car fleet check

```text
Check the Cargo project on an available device

Usage: car fleet check [OPTIONS] [-- <CARGO_ARGS>...]

Arguments:
  [CARGO_ARGS]...  Cargo arguments after the subcommand, such as `-p car-verify -- plan`. CAR
  refuses flags that move where Cargo reads or writes

Options:
      --account <ACCOUNT>          Signed-in account ID for a remote-only relay job. Keeps the
      foreground login unchanged
      --repo <REPO>                Directory in the Git checkout. Defaults to the current directory
      --device <DEVICE>            Pin to local, a paired device name, a device ID, or a key
      fingerprint
      --job-id <JOB_ID>            Stable UUID to look up the job even if the client loses its reply
      --scheduled                  Use the recorded CAR schedule execution ID and default to
      background priority
      --class <CLASS>              Scheduling class. Defaults to interactive for direct calls and
      background for schedules [possible values: interactive, background]
      --remote-only                Run only on another device; fail instead of running here when
      none takes the job
      --revision <REVISION>        Run the exact commit already present in this repository without
      checking it out here
      --no-snapshot                Refuse sending a verified snapshot of uncommitted or unpushed
      changes
      --stream                     Stream live remote progress and output while the job runs
      --report-file <REPORT_FILE>  Write the JSON report to this file and stream command
      stdout/stderr directly to the terminal
  -h, --help                       Print help
```

#### car fleet clippy

```text
Run Clippy on the Cargo project on an available device

Usage: car fleet clippy [OPTIONS] [-- <CARGO_ARGS>...]

Arguments:
  [CARGO_ARGS]...  Cargo arguments after the subcommand, such as `-p car-verify -- plan`. CAR
  refuses flags that move where Cargo reads or writes

Options:
      --account <ACCOUNT>          Signed-in account ID for a remote-only relay job. Keeps the
      foreground login unchanged
      --repo <REPO>                Directory in the Git checkout. Defaults to the current directory
      --device <DEVICE>            Pin to local, a paired device name, a device ID, or a key
      fingerprint
      --job-id <JOB_ID>            Stable UUID to look up the job even if the client loses its reply
      --scheduled                  Use the recorded CAR schedule execution ID and default to
      background priority
      --class <CLASS>              Scheduling class. Defaults to interactive for direct calls and
      background for schedules [possible values: interactive, background]
      --remote-only                Run only on another device; fail instead of running here when
      none takes the job
      --revision <REVISION>        Run the exact commit already present in this repository without
      checking it out here
      --no-snapshot                Refuse sending a verified snapshot of uncommitted or unpushed
      changes
      --stream                     Stream live remote progress and output while the job runs
      --report-file <REPORT_FILE>  Write the JSON report to this file and stream command
      stdout/stderr directly to the terminal
  -h, --help                       Print help
```

#### car fleet test

```text
Test the Cargo project on an available device

Usage: car fleet test [OPTIONS] [-- <CARGO_ARGS>...]

Arguments:
  [CARGO_ARGS]...  Cargo arguments after the subcommand, such as `-p car-verify -- plan`. CAR
  refuses flags that move where Cargo reads or writes

Options:
      --account <ACCOUNT>          Signed-in account ID for a remote-only relay job. Keeps the
      foreground login unchanged
      --repo <REPO>                Directory in the Git checkout. Defaults to the current directory
      --device <DEVICE>            Pin to local, a paired device name, a device ID, or a key
      fingerprint
      --job-id <JOB_ID>            Stable UUID to look up the job even if the client loses its reply
      --scheduled                  Use the recorded CAR schedule execution ID and default to
      background priority
      --class <CLASS>              Scheduling class. Defaults to interactive for direct calls and
      background for schedules [possible values: interactive, background]
      --remote-only                Run only on another device; fail instead of running here when
      none takes the job
      --revision <REVISION>        Run the exact commit already present in this repository without
      checking it out here
      --no-snapshot                Refuse sending a verified snapshot of uncommitted or unpushed
      changes
      --stream                     Stream live remote progress and output while the job runs
      --report-file <REPORT_FILE>  Write the JSON report to this file and stream command
      stdout/stderr directly to the terminal
  -h, --help                       Print help
```

#### car fleet verify

```text
Run a fixed build or test on an opted-in remote worker. Never falls back locally

Usage: car fleet verify [OPTIONS] <SUITE> [-- <CARGO_ARGS>...]

Arguments:
  <SUITE>          [possible values: python, node, go, dotnet, dotnet-build, swift]
  [CARGO_ARGS]...  Cargo arguments after the subcommand, such as `-p car-verify -- plan`. CAR
  refuses flags that move where Cargo reads or writes

Options:
      --account <ACCOUNT>          Signed-in account ID for a remote-only relay job. Keeps the
      foreground login unchanged
      --repo <REPO>                Directory in the Git checkout. Defaults to the current directory
      --device <DEVICE>            Pin to local, a paired device name, a device ID, or a key
      fingerprint
      --job-id <JOB_ID>            Stable UUID to look up the job even if the client loses its reply
      --scheduled                  Use the recorded CAR schedule execution ID and default to
      background priority
      --class <CLASS>              Scheduling class. Defaults to interactive for direct calls and
      background for schedules [possible values: interactive, background]
      --remote-only                Run only on another device; fail instead of running here when
      none takes the job
      --revision <REVISION>        Run the exact commit already present in this repository without
      checking it out here
      --no-snapshot                Refuse sending a verified snapshot of uncommitted or unpushed
      changes
      --stream                     Stream live remote progress and output while the job runs
      --report-file <REPORT_FILE>  Write the JSON report to this file and stream command
      stdout/stderr directly to the terminal
  -h, --help                       Print help
```

#### car fleet job-output

```text
Read the complete saved output log for a fleet job

Usage: car fleet job-output [OPTIONS] <JOB_ID>

Arguments:
  <JOB_ID>

Options:
      --stream <STREAM>  Output stream to read (`stdout`, `stderr`, or `both`) [default: both]
      [possible values: stdout, stderr, both]
  -h, --help             Print help
```

#### car fleet job-status

```text
Read a remote build or test receipt without launching the job again

Usage: car fleet job-status [OPTIONS] <JOB_ID>

Arguments:
  <JOB_ID>

Options:
      --account <ACCOUNT>  Signed-in account ID used when submitting this remote job
      --device <DEVICE>    Read the specified worker directly. Omit to reconcile from the
      originating daemon
      --recorded-only      Read the origin journal without contacting the worker
  -h, --help               Print help
```

#### car fleet job-reconcile

```text
Verify and retain the original worker's terminal result for an unresolved fleet job

Usage: car fleet job-reconcile [OPTIONS] <JOB_ID>

Arguments:
  <JOB_ID>

Options:
      --account <ACCOUNT>  Signed-in account ID used when submitting this remote job
  -h, --help               Print help
```

#### car fleet job-fence

```text
Request signed proof that the original worker closed an unresolved job before admission

Usage: car fleet job-fence <JOB_ID>

Arguments:
  <JOB_ID>

Options:
  -h, --help  Print help
```

#### car fleet job-cancel

```text
Ask the original worker to cancel an admitted Cargo job

Usage: car fleet job-cancel <JOB_ID>

Arguments:
  <JOB_ID>

Options:
  -h, --help  Print help
```

#### car fleet job-recover

```text
Recover an unresolved fleet job after the original worker closes admission

Usage: car fleet job-recover [OPTIONS] <JOB_ID>

Arguments:
  <JOB_ID>

Options:
      --repo <REPO>      Directory in the clean checkout of the original Cargo workspace
      --device <DEVICE>  Replace the prior placement pin with this device
  -h, --help             Print help
```

#### car fleet inference-recover

```text
Find a recent inference attempt or recover its original result

Usage: car fleet inference-recover [OPTIONS] [ATTEMPT_ID]

Arguments:
  [ATTEMPT_ID]

Options:
      --recent  List recent attempts on this origin without reading their results
  -h, --help    Print help
```

#### car fleet foreman-status

```text
Inspect a pending Foreman subtask and verify the original worker's receipt

Usage: car fleet foreman-status [OPTIONS] <RUN_ID> <SUBTASK_ID>

Arguments:
  <RUN_ID>
  <SUBTASK_ID>

Options:
      --retain                Save the original worker's verified terminal receipt for offline
      inspection
      --fence                 Release an inactive origin attempt if its original worker proves it
      never admitted the request
      --recover-patch <REPO>  Replay a signed completed patch in an isolated worktree from this
      repository
  -h, --help                  Print help
```

#### car fleet foreman-resume

```text
Verify the exact union of a saved Foreman plan once all its subtasks have a verified patch

Usage: car fleet foreman-resume --repo <REPO> <RUN_ID>

Arguments:
  <RUN_ID>

Options:
      --repo <REPO>
  -h, --help         Print help
```

#### car fleet sessions

```text
Every supervised session on this machine and on every other device signed in to your Parslee account

Usage: car fleet sessions [OPTIONS]

Options:
      --json                     Print the raw `fleet.sessions` JSON instead of the table
      --local                    Only this machine
      --timeout-ms <TIMEOUT_MS>  Per-device deadline in milliseconds (default 4000)
  -h, --help                     Print help
```

#### car fleet start

```text
Start a session on any of your devices

Usage: car fleet start [OPTIONS] <SESSION>

Arguments:
  <SESSION>  The session's id or name, as `car fleet sessions` lists it

Options:
      --device <DEVICE>  The device's name or id. Needed only when the session exists on more than
      one device
  -h, --help             Print help
```

#### car fleet stop

```text
Stop a session on any of your devices

Usage: car fleet stop [OPTIONS] <SESSION>

Arguments:
  <SESSION>  The session's id or name, as `car fleet sessions` lists it

Options:
      --device <DEVICE>  The device's name or id. Needed only when the session exists on more than
      one device
      --kill             SIGKILL at once instead of SIGTERM and a grace window
  -h, --help             Print help
```

#### car fleet restart

```text
Restart a session on any of your devices

Usage: car fleet restart [OPTIONS] <SESSION>

Arguments:
  <SESSION>  The session's id or name, as `car fleet sessions` lists it

Options:
      --device <DEVICE>  The device's name or id. Needed only when the session exists on more than
      one device
  -h, --help             Print help
```

#### car fleet logs

```text
Print the recent output of a session on any of your devices

Usage: car fleet logs [OPTIONS] <SESSION>

Arguments:
  <SESSION>  The session's id or name, as `car fleet sessions` lists it

Options:
      --device <DEVICE>  The device's name or id. Needed only when the session exists on more than
      one device
  -n, --lines <LINES>    Lines per stream (default 200)
  -h, --help             Print help
```

#### car fleet withdraw

```text
Stop taking coding subtasks from peers. Keeps the repository list for next time, and leaves builds
and tests from your devices as they are

Usage: car fleet withdraw [OPTIONS]

Options:
      --build-jobs  Stop taking builds and tests from your own devices instead. Only a person can:
      run it yourself in a terminal and confirm
  -h, --help        Print help
```

#### car fleet chat

```text
Spend agent quota on one fresh native turn on an enrolled coding worker. Print the answer and
unapplied patch as JSON.

Usage: car fleet chat [OPTIONS] --device <DEVICE> --adapter <ADAPTER> <PROMPT>

Arguments:
  <PROMPT>

Options:
      --device <DEVICE>
      --adapter <ADAPTER>  [possible values: claude-code, codex]
      --repo <REPO>
  -h, --help               Print help
```

#### car fleet run

```text
Run one coding goal across the fleet: decompose it, place the independent subtasks on the instances
that have this repository, and gate the reassembly **here**.

Peers edit their own worktrees and return patches; this machine applies them and runs the
merge-verify gate, so a peer can never widen what gets accepted. This machine is always in the pool,
so a run whose peers all decline still completes. **Spends agent quota — on other machines too.**

Usage: car fleet run [OPTIONS] <GOAL>

Arguments:
  <GOAL>
          What to build

Options:
      --repo <REPO>
          Repository to work in. Defaults to the daemon's working directory

      --adapter <ADAPTER>
          Coding CLI to ask for (`claude-code`, `codex`, `gemini`)

      --verify <VERIFY>
          Per-subtask regression check — "does this one change still build?". A goal-level test
          belongs on `--union-verify`, not here: a subtask implements only part of the goal, so a
          goal test would reject every one of them

      --union-verify <UNION_VERIFY>
          Check the *integrated* result must pass. Falls back to `--verify`

      --worker <WORKERS>
          Restrict all placement to these instances, including local fallback. Fail if none is
          available. Repeatable; unset uses automatic placement

      --json
          Print the raw run report JSON

      --run-id <RUN_ID>
          Optional UUID to use for this distributed submission and subsequent recovery

  -h, --help
          Print help (see a summary with '-h')
```

### car harness

```text
Per-harness preferences: what CAR may do inside each coding assistant. Reads come from this
machine's config; `set` goes through the daemon so your other machines converge on the same values
over sync

Usage: car harness <COMMAND>

Commands:
  share-permissions  Manage automatic personal permission sync. Local overrides survive
  prefs              Show one harness's CAR preferences, or every harness's
  set                Set one harness's CAR preferences (`key=value`, repeatable). Keys:
  `car_integration`, `policy` (off, normal, strict), `briefings`, `update_plugin`. Needs the daemon:
  it writes this machine's file and publishes the change so your other machines converge
  help               Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car harness share-permissions

```text
Manage automatic personal permission sync. Local overrides survive

Usage: car harness share-permissions [OPTIONS]

Options:
      --prefer <PREFER>  Prefer this active device name when remote values disagree
      --instructions     Also share the contents of global AGENTS.md, CLAUDE.md and GEMINI.md
      --stop             Stop sending and receiving on this device
  -h, --help             Print help
```

#### car harness prefs

```text
Show one harness's CAR preferences, or every harness's

Usage: car harness prefs [OPTIONS] [ID]

Arguments:
  [ID]  Assistant id, such as codex or t3code

Options:
      --json  Print machine-readable JSON
  -h, --help  Print help
```

#### car harness set

```text
Set one harness's CAR preferences (`key=value`, repeatable). Keys: `car_integration`, `policy` (off,
normal, strict), `briefings`, `update_plugin`. Needs the daemon: it writes this machine's file and
publishes the change so your other machines converge

Usage: car harness set <ID> [VALUE]...

Arguments:
  <ID>        Assistant id, such as codex or t3code
  [VALUE]...  `key=value` pairs

Options:
  -h, --help  Print help
```

### car machine

```text
What coding sessions left on this machine: Docker containers, volumes, images, build cache and
builders, the Docker VM's host memory, and orphaned processes, each attributed to the session that
made it or marked unattributed. Needs a running daemon (`car doctor` shows a summary without one)

Usage: car machine <COMMAND>

Commands:
  resources  Docker containers, volumes, images, build cache and builders, the Docker VM's host
  memory, and orphaned processes, each attributed to the coding session that made it or marked
  unattributed
  leftovers  What ended coding sessions made that still exists, with sizes, and which of it would be
  offered for removal (stopped containers and anonymous volumes nothing uses). Running containers
  and named volumes are never offered. Also lists the folders of coder runs and CAR Link
  `incident-*` checkouts with each one's size, last write and whether it is safe to reclaim; folders
  are reported only here (use `car machine reclaim` to remove safe folders)
  reclaim    Reclaim ended coder run worktrees, aged failed/abandoned coder worktrees past
  `max_failed_worktree_age_days` (recording a removal receipt before removal), aged or over-cap
  protected Cargo homes, and CAR Link `incident-*` checkouts. With `--pressure`, evicts every idle
  unreferenced protected Cargo home past `--pressure-idle-secs` while leaving `run.lock` in place,
  and strips verified idle Cargo `target/` and `car-rs/target/` output inside failed/abandoned
  worktrees without deleting uncommitted code inside the age bound. Reports what was reclaimed vs
  kept and why
  help       Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car machine resources

```text
Docker containers, volumes, images, build cache and builders, the Docker VM's host memory, and
orphaned processes, each attributed to the coding session that made it or marked unattributed

Usage: car machine resources [OPTIONS]

Options:
      --json  Print the raw inventory JSON
  -h, --help  Print help
```

#### car machine leftovers

```text
What ended coding sessions made that still exists, with sizes, and which of it would be offered for
removal (stopped containers and anonymous volumes nothing uses). Running containers and named
volumes are never offered. Also lists the folders of coder runs and CAR Link `incident-*` checkouts
with each one's size, last write and whether it is safe to reclaim; folders are reported only here
(use `car machine reclaim` to remove safe folders)

Usage: car machine leftovers [OPTIONS]

Options:
      --session <SESSION>  One session, ended or not (its id, e.g. `claude-session-…`)
      --json               Print the raw report JSON
      --remove             Remove what is offered: lists exactly what will be removed, then asks.
      Never a running container, a named volume or anything of a live session
      --yes                With --remove: do not ask
  -h, --help               Print help
```

#### car machine reclaim

```text
Reclaim ended coder run worktrees, aged failed/abandoned coder worktrees past
`max_failed_worktree_age_days` (recording a removal receipt before removal), aged or over-cap
protected Cargo homes, and CAR Link `incident-*` checkouts. With `--pressure`, evicts every idle
unreferenced protected Cargo home past `--pressure-idle-secs` while leaving `run.lock` in place, and
strips verified idle Cargo `target/` and `car-rs/target/` output inside failed/abandoned worktrees
without deleting uncommitted code inside the age bound. Reports what was reclaimed vs kept and why

Usage: car machine reclaim [OPTIONS]

Options:
      --dry-run
          Report what would be reclaimed or kept without removing anything
      --idle-minutes <IDLE_MINUTES>
          Minutes a folder must go unwritten before it is considered idle [default: 60]
      --pressure
          Apply disk-pressure bounds: evict every idle unreferenced protected Cargo home past
          `--pressure-idle-secs` (preserving live/recent tasks and `run.lock`) and strip verified
          idle Cargo `target/` and `car-rs/target/` output inside failed/abandoned worktrees without
          removing whole trees inside the age bound
      --pressure-idle-secs <PRESSURE_IDLE_SECS>
          Idle threshold in seconds under `--pressure` for unreferenced protected Cargo homes and
          failed-worktree Cargo `target/` stripping (default: 600)
      --json
          Print the reclaim report JSON
  -h, --help
          Print help
```

### car mp

```text
Multiplayer development: a work item moves Build → Improve → Polish through different developers
before it merges, each stage a coder session on its owner's machine with the engine they choose.
Needs a running daemon and a shared git remote

Usage: car mp <COMMAND>

Commands:
  list     Work items on the shared remote, and whether you can take the next stage of each (you may
  own at most one stage per item)
  show     One work item's full record
  take     Start the item's next stage: a coder session at the item's tip. Then confirm the item's
  locked contract (adding checks later is fine) and work it like any coder session, e.g. in `car
  board`
  publish  Publish a finished coder session as a stage: an approved diff, or an accepted no-change
  finding. Without --item this publishes a Build and creates the work item
  submit   Submit work you did outside CAR (for example in Claude Code or Codex). CAR runs the
  contract on the commit itself, without credentials, before recording it. With an item this is that
  item's next stage; without one it is a Build that creates the item from --intent and
  --contract-file
  check    Re-verify an item end to end and, if it holds, create `car/mp/<id>-final` for a pull
  request. Runs the item's contract here
  abandon  Retire a work item (e.g. its locked contract was wrong). Nothing is deleted: the record
  is marked abandoned and every later stage and merge check refuses it. Start a new Build to try
  again
  help     Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car mp list

```text
Work items on the shared remote, and whether you can take the next stage of each (you may own at
most one stage per item)

Usage: car mp list [OPTIONS]

Options:
      --repo <REPO>      The repository (a clone of the shared remote) [default: .]
      --remote <REMOTE>  The shared remote [default: origin]
      --json
  -h, --help             Print help
```

#### car mp show

```text
One work item's full record

Usage: car mp show [OPTIONS] <ITEM>

Arguments:
  <ITEM>

Options:
      --repo <REPO>      [default: .]
      --remote <REMOTE>  [default: origin]
  -h, --help             Print help
```

#### car mp take

```text
Start the item's next stage: a coder session at the item's tip. Then confirm the item's locked
contract (adding checks later is fine) and work it like any coder session, e.g. in `car board`

Usage: car mp take [OPTIONS] <ITEM>

Arguments:
  <ITEM>

Options:
      --repo <REPO>                [default: .]
      --remote <REMOTE>            [default: origin]
      --engine <ENGINE>            `auto`, `native`, `external:<agent>` (e.g.
      `external:claude-code`), or `foreman:<agent>`
      --model <MODEL>
      --yes                        Confirm without asking only when no locked checks are held
      --accept-partial-protection  Accept, as a person, the partly protected lines the stage shows:
      lines a check runs that the builder could edit
  -h, --help                       Print help
```

#### car mp publish

```text
Publish a finished coder session as a stage: an approved diff, or an accepted no-change finding.
Without --item this publishes a Build and creates the work item

Usage: car mp publish [OPTIONS] <SESSION_ID>

Arguments:
  <SESSION_ID>

Options:
      --item <ITEM>
      --remote <REMOTE>  [default: origin]
  -h, --help             Print help
```

#### car mp submit

```text
Submit work you did outside CAR (for example in Claude Code or Codex). CAR runs the contract on the
commit itself, without credentials, before recording it. With an item this is that item's next
stage; without one it is a Build that creates the item from --intent and --contract-file

Usage: car mp submit [OPTIONS] [ITEM]

Arguments:
  [ITEM]

Options:
      --commit <COMMIT>                The work: a commit descending from the item's tip, or for a
      Build from --base [default: HEAD]
      --intent <INTENT>                Build only: what the item is for. Fixed here; the only text
      that travels to the later stages
      --contract-file <CONTRACT_FILE>  Build only: the outcome contract (JSON, as
      `coder.confirm_contract` takes it) that becomes the item's locked contract
      --base <BASE>                    Build only: the commit the Build starts from, which must be
      on the remote. Defaults to the remote's default branch
      --model <MODEL>                  The model you did the work with, recorded on the stage as
      your own statement (CAR did not watch the work). A model identifier such as `claude-opus-5-5`,
      not prose
      --repo <REPO>                    [default: .]
      --remote <REMOTE>                [default: origin]
  -h, --help                           Print help
```

#### car mp check

```text
Re-verify an item end to end and, if it holds, create `car/mp/<id>-final` for a pull request. Runs
the item's contract here

Usage: car mp check [OPTIONS] <ITEM>

Arguments:
  <ITEM>

Options:
      --repo <REPO>      [default: .]
      --remote <REMOTE>  [default: origin]
      --push             Also push `car/mp/<id>-final` to the remote (never forced), so the pull
      request can be opened from it
  -h, --help             Print help
```

#### car mp abandon

```text
Retire a work item (e.g. its locked contract was wrong). Nothing is deleted: the record is marked
abandoned and every later stage and merge check refuses it. Start a new Build to try again

Usage: car mp abandon [OPTIONS] <ITEM>

Arguments:
  <ITEM>

Options:
      --repo <REPO>      [default: .]
      --remote <REMOTE>  [default: origin]
  -h, --help             Print help
```

### car sessions

```text
Claude Code and Codex sessions on this machine: `status` lists their age, idle time, context,
compactions and spend; `settings` shows the sessions.toml limits and launch options that apply to
one; `relaunch` starts a dead session again from its saved launch spec. `delete` removes a saved CAR
session or chat

Usage: car sessions <COMMAND>

Commands:
  status    List every Claude Code and Codex session on this machine: age, idle time, turns, last
  context, fill, compactions, spend, and the role, kind and launch mode `car claude` or `car codex`
  recorded. Read-only. With --json, every field carries its source or `unknown (<reason>)`
  patterns  When this machine's Claude Code and Codex sessions were working, and what landed. Reads
  every transcript changed in the window into work-patterns/store.json in the CAR state root (which
  keeps a session after the host prunes its transcript), counts each repository's commits on the
  first-parent history of its origin default branch authored by its user.email, the Azure CLI
  account or the GitHub no-reply address of the account gh is signed in as, then reports covered
  hours, agent-hours, parallelism, hour-of-day coverage and landed changes per covered hour, by
  scope. A fork is its own repository and scope. Git fetches nothing; collection runs `gh api user`
  when signed in. The public index preview skips collection and reads the saved store only
  settings  Show the sessions.toml settings that apply to a session, or to a role and vendor. Reads
  ~/.car/sessions.toml, then the project's .car/sessions.toml; within each, `[defaults]`,
  `[kind.<kind>]`, `[role.<role>]`, `[vendor.<vendor>]`; the last section that sets a key wins
  relaunch  Relaunch a dead `car claude` or `car codex` session from its saved launch spec. Refuses
  while the recorded process or its process group is still alive, and guards against concurrent or
  late launches with an exclusive lock and claim token. Resumes the same conversation by default
  (`--resume`); pass `--fresh` to start a fresh conversation with the same role, settings and
  arguments
  end       End one of your running `car claude` or `car codex` sessions on this machine. CAR sends
  SIGTERM to the session's launcher, which ends the assistant and releases the session's seat as it
  does on any exit. Only your own CAR may do this, and only while the launcher is still the process
  CAR recorded when the session started. Exits 0 once the session has ended, 3 when it was asked to
  end but is still closing
  delete    Delete saved CAR sessions and chats, by session id or chat id: what was said, the files
  CAR stored for it, its subagents, its hidden Git snapshots and the copy CAR syncs. Not for Claude
  Code or Codex sessions. There is no undo. A session another CAR program has open is refused,
  naming the program. Your own files, forks and separate checkouts are kept, and anything left is
  named. Usage data CAR recorded can include what was said and stays: see `car telemetry delete`.
  Needs CAR running. Exits 1 when one of them was not deleted
  tick      Evaluate session freshness rules (warn, hand off, retire) for supervised/background
  sessions under the per-session flock guard, `(pid, start_time)` birth binding, `holds_command`
  gate and inbox fence. Explicitly refuses interactive terminal sessions that lack a vendor input
  barrier
  handoff   Create a hand off record for a supervised/background session (or cancel an unstarted
  hand off record with `--cancel`). Slice 1 writes the hand off record and outputs stripped
  successor launch arguments for the caller/orchestrator to launch; it does not spawn the successor
  itself. Refuses interactive terminal sessions without a vendor input barrier
  ack       Acknowledge a hand off record and its SHA-256 hash from a live successor session so the
  predecessor's end guard can verify readiness
  help      Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car sessions status

```text
List every Claude Code and Codex session on this machine: age, idle time, turns, last context, fill,
compactions, spend, and the role, kind and launch mode `car claude` or `car codex` recorded.
Read-only. With --json, every field carries its source or `unknown (<reason>)`

Usage: car sessions status [OPTIONS]

Options:
      --json  One JSON document: sessions, hand off records and unread sources
  -h, --help  Print help
```

#### car sessions patterns

```text
When this machine's Claude Code and Codex sessions were working, and what landed. Reads every
transcript changed in the window into work-patterns/store.json in the CAR state root (which keeps a
session after the host prunes its transcript), counts each repository's commits on the first-parent
history of its origin default branch authored by its user.email, the Azure CLI account or the GitHub
no-reply address of the account gh is signed in as, then reports covered hours, agent-hours,
parallelism, hour-of-day coverage and landed changes per covered hour, by scope. A fork is its own
repository and scope. Git fetches nothing; collection runs `gh api user` when signed in. The public
index preview skips collection and reads the saved store only.

Also reports CAR Coder execution for this repository, including collaboration assignments.
--no-collect skips this execution report.

--share prints, for each organization this CAR holds a login for, the summary it would share (that
organization's aggregates only, at most 2 KB), and publishes it on the organization's board for each
one you allowed with --allow-org. --team compares every member's latest summary for one
organization.

Usage: car sessions patterns [OPTIONS]

Options:
      --days <DAYS>
          Days back from now

          [default: 30]

      --scope <SCOPE>
          Only one scope: org:ID, forge:HOST/OWNER (e.g. forge:github.com/acme) or unscoped

      --json
          One JSON document: the report and what collection read

      --no-collect
          Report from the store as it is, reading no transcripts or git

      --public-index-preview
          Preview 30 days of public index counts as JSON from the saved report. Sends nothing and
          grants no consent.

      --share
          Show each organization's summary and publish it on that organization's board where sharing
          is allowed. Pull request states and review counts are read from the forge only for allowed
          organizations

      --allow-org <ORG>
          Allow sharing with this organization (recorded in work-patterns/sharing.json), then share.
          Repeatable

      --stop-sharing <ORG>
          Stop sharing with this organization: forget the consent and clear the summary already
          published

      --team
          Compare every member's latest summary for one organization: who covers which hours, landed
          per covered hour, spare machine room

      --org <ORG>
          The organization --team reads (default: the one this repository declares, else the active
          login's)

  -h, --help
          Print help (see a summary with '-h')
```

#### car sessions settings

```text
Show the sessions.toml settings that apply to a session, or to a role and vendor. Reads
~/.car/sessions.toml, then the project's .car/sessions.toml; within each, `[defaults]`,
`[kind.<kind>]`, `[role.<role>]`, `[vendor.<vendor>]`; the last section that sets a key wins

Usage: car sessions settings [OPTIONS] [SESSION]

Arguments:
  [SESSION]  A session id from `car sessions status`; its launch spec names the role, kind, vendor
  and directory

Options:
      --role <ROLE>      The role to resolve for (a `[role.<key>]` section)
      --vendor <VENDOR>  `claude` or `codex` (a `[vendor.<name>]` section)
      --kind <KIND>      `session` (the default) or `subagent`, which reads only warn_* keys
      --explain          Print each key with its value and the `file:[section]` that set it
  -h, --help             Print help
```

#### car sessions relaunch

```text
Relaunch a dead `car claude` or `car codex` session from its saved launch spec. Refuses while the
recorded process or its process group is still alive, and guards against concurrent or late launches
with an exclusive lock and claim token. Resumes the same conversation by default (`--resume`); pass
`--fresh` to start a fresh conversation with the same role, settings and arguments

Usage: car sessions relaunch [OPTIONS] <SESSION>

Arguments:
  <SESSION>  The session id whose launch spec to relaunch

Options:
      --fresh  Start a fresh conversation instead of resuming the original one
  -h, --help   Print help
```

#### car sessions end

```text
End one of your running `car claude` or `car codex` sessions on this machine. CAR sends SIGTERM to
the session's launcher, which ends the assistant and releases the session's seat as it does on any
exit. Only your own CAR may do this, and only while the launcher is still the process CAR recorded
when the session started. Exits 0 once the session has ended, 3 when it was asked to end but is
still closing

Usage: car sessions end [OPTIONS] <SESSION>

Arguments:
  <SESSION>  The session id, as `car sessions status` and `collab.who` list it

Options:
      --in-org <ORG>  The organization the session works for, when you have more than one
  -h, --help          Print help
```

#### car sessions delete

```text
Delete saved CAR sessions and chats, by session id or chat id: what was said, the files CAR stored
for it, its subagents, its hidden Git snapshots and the copy CAR syncs. Not for Claude Code or Codex
sessions. There is no undo. A session another CAR program has open is refused, naming the program.
Your own files, forks and separate checkouts are kept, and anything left is named. Usage data CAR
recorded can include what was said and stays: see `car telemetry delete`. Needs CAR running. Exits 1
when one of them was not deleted

Usage: car sessions delete [OPTIONS] <SESSIONS>...

Arguments:
  <SESSIONS>...  Session ids (`ses_...`) or chat ids (`chat-...`)

Options:
      --json  One JSON document, with what happened to each
  -h, --help  Print help
```

#### car sessions tick

```text
Evaluate session freshness rules (warn, hand off, retire) for supervised/background sessions under
the per-session flock guard, `(pid, start_time)` birth binding, `holds_command` gate and inbox
fence. Explicitly refuses interactive terminal sessions that lack a vendor input barrier

Usage: car sessions tick [OPTIONS]

Options:
      --dry-run  Evaluate rules and log intents without signalling, fencing, or creating hand off
      records
      --json     Emit decisions as one JSON document
  -h, --help     Print help
```

#### car sessions handoff

```text
Create a hand off record for a supervised/background session (or cancel an unstarted hand off record
with `--cancel`). Slice 1 writes the hand off record and outputs stripped successor launch arguments
for the caller/orchestrator to launch; it does not spawn the successor itself. Refuses interactive
terminal sessions without a vendor input barrier

Usage: car sessions handoff [OPTIONS] <TARGET>

Arguments:
  <TARGET>  Session id to hand off, or session id / record path with `--cancel`

Options:
      --cancel  Cancel a pending hand off record when no launcher, successor or argv holder remains
      and nothing has moved
      --json    Emit the result as JSON
  -h, --help    Print help
```

#### car sessions ack

```text
Acknowledge a hand off record and its SHA-256 hash from a live successor session so the
predecessor's end guard can verify readiness

Usage: car sessions ack [OPTIONS] <RECORD> <HASH>

Arguments:
  <RECORD>  Session id or path of the hand off record
  <HASH>    SHA-256 hex digest from the hand off prompt

Options:
      --successor <SUCCESSOR>  Successor session id (defaults to CAR_SESSION_ID or resolved
      successor session)
      --pid <PID>              Live successor session process id (resolved from the enclosing
      session when omitted)
  -h, --help                   Print help
```

### car work

```text
The history of one piece of work across sessions, assistants and heal attempts: `show <ref>` prints
its card (wall clock, agent execution, time waiting on you, agents, machines, timeline, verified),
`list` the work sessions were linked to recently. Reads transcripts into the work-pattern store and
the forge with gh or az; writes only the store

Usage: car work <COMMAND>

Commands:
  show  One piece of work's card: wall clock (union of attempt time), agent execution (each
  attempt's model time outside tool calls, summed), time in tool calls whose split is not recorded,
  time waiting on a person, agents, machines, timeline (initiated, attempts, waits, PR opened,
  merged) and its delivery: merged, deployed and verified live as three states, each unknown when no
  record shows it. REF is #123 or 123 (a pull request, else an issue), a pull request or issue URL,
  branch:NAME, a board item id (bi-...) or AB#123
  list  Every piece of work a session was linked to in the last N days, most recent first. Reads
  changed transcripts into the store first unless --no-collect; makes no forge reads
  help  Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car work show

```text
One piece of work's card: wall clock (union of attempt time), agent execution (each attempt's model
time outside tool calls, summed), time in tool calls whose split is not recorded, time waiting on a
person, agents, machines, timeline (initiated, attempts, waits, PR opened, merged) and its delivery:
merged, deployed and verified live as three states, each unknown when no record shows it. REF is
#123 or 123 (a pull request, else an issue), a pull request or issue URL, branch:NAME, a board item
id (bi-...) or AB#123

Usage: car work show [OPTIONS] <REFERENCE>

Arguments:
  <REFERENCE>  The work: #123, a URL, branch:NAME, bi-... or AB#123

Options:
      --json         Print the card as JSON
      --days <DAYS>  Read transcripts changed in the last N days first [default: 30]
      --no-collect   Use the store as it is, without reading transcripts
  -h, --help         Print help
```

#### car work list

```text
Every piece of work a session was linked to in the last N days, most recent first. Reads changed
transcripts into the store first unless --no-collect; makes no forge reads

Usage: car work list [OPTIONS]

Options:
      --days <DAYS>  Work last active within this many days [default: 7]
      --json         Print the rows as JSON
      --no-collect   Use the store as it is, without reading transcripts
  -h, --help         Print help
```

### car report

```text
The daily operating report: `day` prints one day's coverage, agent execution, concurrency, human
attention, verified and blocked work, overnight progress and cost per landed change, then what
deserves attention today with its evidence, and scores yesterday's recommendations. Reads
transcripts into the work-pattern store and the board through the running daemon; writes the store
and today's recommendations, nothing else

Usage: car report <COMMAND>

Commands:
  day   One day: coverage, agent execution, effective concurrency (overall and by hour), human
  attention, delivery (landed, and heal's attempts and pull requests, with deployed and verified
  live unknown where no record shows them), blocked work by cause, overnight progress and cost per
  landed change; then what deserves attention today (requests and board items ranked by how much
  blocked work each releases, Ready work for an overnight run, machine contention), each with its
  evidence, and how yesterday's recommendations turned out. Today's first report stores today's
  help  Print this message or the help of the given subcommand(s)

Options:
  -h, --help  Print help
```

#### car report day

```text
One day: coverage, agent execution, effective concurrency (overall and by hour), human attention,
delivery (landed, and heal's attempts and pull requests, with deployed and verified live unknown
where no record shows them), blocked work by cause, overnight progress and cost per landed change;
then what deserves attention today (requests and board items ranked by how much blocked work each
releases, Ready work for an overnight run, machine contention), each with its evidence, and how
yesterday's recommendations turned out. Today's first report stores today's

Usage: car report day [OPTIONS]

Options:
      --date <DATE>    The local day, YYYY-MM-DD (default today)
      --json           Print the report as JSON
      --org <ORGS>     Also read this organization's board (repeatable). Without one, the
      organization this directory works in, if any
      --scope <SCOPE>  Only this scope: `org:<id>`, `forge:<host/owner>` or unscoped
      --no-collect     Use the store as it is, without reading transcripts
  -h, --help           Print help
```

### car claude

```text
Start Claude Code as a CAR-supervised collaboration session. Enrolls a per-session agent bound to
the work context `car auth resolve` names for this directory, hands its identity to the CAR plugin's
collaboration tools, runs `claude` in this terminal, and removes the agent when it exits. Arguments
after `--` go to `claude`. Needs a running daemon. Launch options and the reset point come from
sessions.toml (`car sessions settings --explain`); with none set, the `claude` command line is
unchanged

Usage: car claude [OPTIONS] [ARGS]...

Arguments:
  [ARGS]...

Options:
      --role <ROLE>  Resolve sessions.toml for this role (a `[role.<key>]` section) and record it in
      the session's launch spec
      --background   Run `claude --bg`: Claude Code keeps the session and this command prints its id
      and exits. No CAR identity is passed on; the session's collaboration helper enrolls itself
      --no-prune     Apply none of the tool-pruning keys (deny_tools, required_tools,
      skill_desc_chars) from any sessions.toml layer
  -h, --help         Print help
```

### car codex

```text
Start Codex CLI as a CAR-supervised collaboration session in this directory. Enrols a session agent,
installs session-only collaboration and policy hooks, injects the daemon brief, and removes the
agent on exit. Needs a running daemon. Arguments after `--` go to `codex`. The reset point comes
from sessions.toml; with none set, the `codex` command line is unchanged

Usage: car codex [OPTIONS] [ARGS]...

Arguments:
  [ARGS]...

Options:
      --role <ROLE>  Resolve sessions.toml for this role (a `[role.<key>]` section) and record it in
      the session's launch spec
      --background   Refused: Codex has no background mode
  -h, --help         Print help
```

### car publish

```text
Publish a contributed agent to the registry (Parslee-ai/car#182 phase 5). Reads a local agent's
`manifest.toml`, signs it for `--audience public` (ed25519 key at `$CAR_PUBLISH_KEY_PATH`), stages
it at the versioned `agents/<namespace>/<name>/<version>/` path, updates `index.json` + the README
catalog, re-runs the EXACT `car registry validate` CI gate locally, and opens a PR against the
registry repo. Aborts (no PR) on a missing signing key or a validation failure

Usage: car publish [OPTIONS] <PATH>

Arguments:
  <PATH>  Path to a local agent directory containing `manifest.toml`, OR the `manifest.toml` file
  itself

Options:
      --audience <AUDIENCE>            Catalog audience for this agent. `internal` rows are
      unsigned; `public` rows are signed with the publisher's ed25519 key (loaded from
      `$CAR_PUBLISH_KEY_PATH`) and carry the publisher fields in the index [default: internal]
      [possible values: internal, public]
      --registry-repo <REGISTRY_REPO>  The registry repository (`owner/repo`) the PR is opened
      against [default: Parslee-ai/car-agent-registry]
      --category <CATEGORY>            Catalog category written into the index row (a required,
      min-length-1 schema field). Free-form publisher copy; scanned by the internal-infra denylist
      for public agents [default: general]
      --registry-dir <REGISTRY_DIR>    Stage into this EXISTING local registry clone instead of `gh
      repo clone`-ing a fresh one. Required for offline testing — when set, the staged branch is
      created locally and (if the clone has no `origin` remote) the `gh pr create` step is skipped,
      printing the staged branch name instead
  -h, --help                           Print help
```

### car help

```text
Print this message or the help of the given subcommand(s)

Usage: car help [COMMAND]...

Arguments:
  [COMMAND]...  Print help for the subcommand(s)
```

{% endraw %}
