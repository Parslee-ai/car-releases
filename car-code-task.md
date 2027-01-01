{% raw %}
# `car code-task` — the headless coder contract

`car code` drives the coder through the daemon: sessions outlive the client and
several clients can watch one run. That is the right shape for a human at a
board and the wrong one for an outer orchestrator, which wants a coder session
as a plain child process it can hold, budget, kill, and read a stream from.

`car code-task` is that shape. It composes the same library pieces the daemon's
work loop composes — the session, the worktree executor, the native loop,
contract evaluation, and PR delivery — **in the calling process**. No daemon is
contacted and none needs to be running.

### Measure CAR Coder execution

Run `car sessions patterns` from a repository to see how many coding tasks
have complete execution evidence. `--json` includes `coder_execution.window`
for the selected dates and `first_100` for the first 100 retained tasks
created with instrumentation, independent of the date window. The target
is 95 fully attributed tasks. Snapshot retention applies. Older snapshots
remain in the window, with missing fields counted as gaps.

A task counts once across rounds. A failed task with known checks can have
complete attribution. Completion requires a terminal state, positive elapsed
time, recorded check results, a known engine and native builder responses
covering all recorded attempts with identified routes, usage, and provider,
local or subscription billing evidence. External execution, opaque gateway
routes and estimates stay visible as incomplete. Local and subscription
counts establish the source of billing only. They cannot establish hardware
or subscription cost. Dollar subtotals in millionths cover builder responses
only and keep provider charges separate from catalog estimates. Contract
planning and audit calls are outside this measure.

For a per-call view, native `code-task --json` emits an `inference_observation`
for each successful metered generation, including planning (`contract`) and
execution or review (`work`). It carries the resolved route when available,
fallback count, billing source, optional millionths of a dollar, and optional
disjoint token counts (`input`, `output`, cache `read`, cache `write`). A
gateway route can hide the upstream model. Only `provider` is a reported
charge. Do not sum these events together with `spend`. A retry notification
emits `inference_retry` and a failed generation emits `inference_failed`.
Missing events, including on other engines, do not establish zero usage.
See [matched CAR fixes](../bench/coder-ab/car-fixes/README.md) for a
comparison that includes the entire metered run.

Collaboration tasks are scoped to the authenticated work context. The report
uses the Git common directory across linked worktrees and checks exact result
commits against first-parent history and recorded PR heads. Finishing a task,
passing its checks and finding a commit in Git are separate observations.
Missing Git matches may include squash merges. The report runs locally during
collection, stays out of team sharing and is absent with `--no-collect`.

### Contribute to a collaboration

Coding work in a collaboration goes through two independent contributions,
both from CarHost or the CLI. **Add an Agent** seats a live Codex, Claude Code,
Gemini, Grok, Kiro, Antigravity or CAR assistant session in the room as your
teammate. **Add a Task Runner** seats a finite worker that runs up to N
contract-backed tasks with `car do` on any inference route you choose, verifies
every outcome itself, delivers the format asked for (such as a pull request)
and retires. See **Open rooms and contributing to a room** in
[collab.md](websocket-protocol/collab.md).

```bash
car collab add-agent --org <org> --room <handle> --harness codex \
  --workspace ~/src/project --prompt "Review the open goal and propose a plan."
car collab add-runner --org <org> --room <handle> --model <model-id> \
  --slots 2 --workspace ~/src/project --capability mac-build
car collab dispatch <handle> --runner <runner-id> --intent "Fix the flaky test" \
  --outcome "tests pass=cargo test -p my-crate" --delivery pull_request
```

To let whichever of your runners is free take the next task, start them with
`--pull` and queue tasks with `--runner next`. Your organization's shared work
board must be set up. If a runner stops partway, the task goes back to the queue
once its claim lapses (30 minutes), and it waits for you after three attempts.

Run Docker on a runner's machine. Without it, `car do` asks before each file edit
and a runner has nobody to answer, so those tasks fail. The alternative is
`mode = "full_access"` under `[permissions]` in `config.toml`, which lets tasks
edit files and run commands on that machine without asking.

```bash
car collab add-runner --org <org> --room <handle> --model <model-id> \
  --slots 5 --workspace ~/src/project --capability mac-build --pull
car collab dispatch <handle> --runner next --needs mac-build \
  --intent "Fix the flaky test" --outcome "tests pass=cargo test -p my-crate" \
  --delivery pull_request
```

### What the model can call

The same tools either way. Both entry points build the session's executor with
`WorktreeExecutor::for_coder_session`, and the coding loop advertises that
executor's built-ins: the worktree file tools (`read_file`, `list_dir`,
`find_files`, `grep_files`, `write_file`, `edit_file`) plus the policy-gated
`shell`. The daemon additionally attaches the Parslee platform tools as a
*delegate*, but those reach a model only on the **agent-build** project kind —
building a declarative agent, which `car code-task` does not run — and only when
the generated agent's spec allowlists them. So an orchestrator driving a headless
run gets the same surface as a supervised `car code` run. Both also accept
`--browser`; without that explicit option, browser names are absent.

The native coder asks for known checks and symbol lookups in the same
response, then requests the relevant file ranges together. Dependent edits
wait for file contents. The verifier can request independent checks together
and must inspect their results before grading each outcome with its own
probe evidence.

On the first verification round, CAR can run a single operator-supplied,
time-limited machine check before asking the verifier to grade it. This
uses the same isolated checkout, tool policy and recorded probe as a
verifier-requested check. Checks requiring a trusted environment, network,
credentials or console stay on the normal path. The verifier can gather
more evidence. The probe alone cannot pass an outcome.

When all checks are local exit-status commands and another iteration is
available, each command needs a positive timeout or a shared session deadline
for the builder to set `verify_after_edit` to true on
its last edit. CAR starts normal contract evaluation if the entire response
contains only successful edits, the worktree changed and no operator guidance
is waiting. A failed check returns to the builder for repair. The handoff
cannot supply a verdict or skip independent verification or audit.

For a known file and symbol, the native coder can locate and read a definition
in one call. For example, `read_file` with `{"path":"lib.py","anchor":"def parse("}`
returns up to 48 lines starting at the first line containing that exact text.
An optional zero-based `offset` skips earlier matches and `limit` sets the
page length. A blank `anchor` counts as leaving it out. An anchor that is not
in the file grants no read credit. Ordinary paging, byte limits and full-read
requirements still apply. The independent verifier uses ordinary reads.

Coder starts with a narrow search and widens it as needed. Consecutive matches
in the same file share one path heading in the model's search results.
Each match keeps its line number and source text. The tool's structured
result and coverage warnings are unchanged.

On top of the built-ins, the loop names the delegate tools it wants, one by one,
and nothing else: graph-memory `recall`, and — when you have granted it — the
two network tools below. The rest of what the executor carries stays attached but
unoffered.

**Governed network, gated on your say-so.** A coder session carries
`http_request` and `web_search`, the same host-side pair the assistant uses.
They are attached rather than withheld because withholding bought no
containment: the coder's `shell` can already run `curl`, and nothing inspects
it. What was missing was never egress — it was *governed* egress. These two pass
the coder inspector chain, so a `deny_tool` rule refuses them by name, and every
call lands in the event log, neither of which is true of `sh -c curl`.

They are closed until you open them. Both declare the `full_access` risk tier,
and the Balanced default posture resolves that tier to `RequireApproval`, which
a coder run hard-blocks because it has no interactive approval channel. The loop
checks the grant before building the prompt, so an ungranted session is shown
exactly the list it was shown before rather than two tools it would spend a turn
discovering it cannot call. To grant them, give the `car-coder` subject
`full_access` on the Agent Permissions screen — over the wire,
`agent_permissions.set` with
`{"agent_id": "car-coder", "tier": "full_access", "mode": "always_allow"}`.

**Browser access is explicit.** `car code --browser` and `car code-task
--browser` attach the same lazy `BrowserTools` integration the assistant uses:
`browse_navigate`, `browse_click`, `browse_type`, `browse_scroll`,
`browse_keypress`, `browse_wait`, `browse_observe`, `browse_select`,
`browse_check`, `browse_read_form`, `browse_set_files`,
`browser_await_answer`, `browser_await_signin`, `browser_show_window`,
`browser_handoff`, `browser_record_start`, and `browser_record_stop`.
`browse_set_files` is not session-approved: each call is admitted like a
`read_file` of every file it attaches and asks through the approval gate.
Chromium is not launched until the model calls one. `car code --browser` makes
`--engine auto` select the native loop; pairing it with an explicitly external
or foreman engine is refused because those processes do not receive CAR's tool
registry. A headless `code-task` process has no CarHost drawer, so a sign-in uses the visible Chromium window;
tasks that must remain unattended should avoid authenticated flows.

The flag is a session-scoped approval for those exact full-access tool names.
It satisfies the normal `RequireApproval` posture, but an Agent Permissions
`Deny` still wins. Every call then takes the ordinary coder path: parameter
validation in the browser executor, the frozen built-in and operator policy
inspector chain, and the session's `tool_call` / `tool_result` event receipts.
Without the flag, no browser delegate is attached or advertised, so a model
cannot invoke it by guessing the name.

```bash
car code-task \
  --repo /path/to/repo \
  --intent-file ./intent.txt \
  --contract-file ./contract.json \
  --target-branch goalpool/g_mt81ewky \
  --pr-base main --draft --deliver pr \
  --workspace-dir ~/.cache/goals/g_mt81ewky --keep-workspace \
  --browser --json
```

### What governs the model's calls

Every model-proposed tool call and every outcome-contract check passes through
an inspector chain before dispatch. First Deny wins. Two sources feed it.

**CAR's built-in guardrails:** deny git-remote mutation, forge publication,
history rewrite, privilege escalation, credential access, environment repair,
destructive commands outside the worktree, and path escape.
`coder::policy::coder_inspector_chain` is the model-facing list. All are always
on for the model. Contract checks keep the same list by default; the explicit
`allow_credentials` contract field removes only credential access from the
check chain, as described below.

**The operator's declarative rules**, merged from two directories in this order:

1. `<CAR_HOME>/policies/*.toml` — machine-wide
2. `.car/policies/*.toml` in the project's `.car/` — committed with the project.
   That is the nearest `.car/` from the worktree up to its git repository root
   (never CAR's own `~/.car`), the same discovery `car do` uses.

`car policy-check-hook` and `car-mcp`'s `policy_check` read the same two kinds of
location, in the same order, so a rule written once governs Claude Code, the
assistant, the daemon, and the coder alike. Those two read every
`.car/policies/` from their working directory up to the repository root, not
only the nearest, so a repo-root rule binds a hook fired from a subdirectory
even when a `.car/` without policies sits in between.

Four properties worth knowing before writing a rule:

- **Rules can only ever narrow.** Every kind is a prohibition — `allow_tool_param`
  states its prohibition as an allowlist, denying every value of that parameter
  it does not name — so a rule file cannot widen what the built-in chain permits.
- **Delegate tools are governed too.** Delegate-owned names (the `parslee_*`
  surface and opt-in browser tools) bypass the worktree path-clamp, because they execute on another
  substrate, but they still pass the inspector chain. Otherwise a `deny_tool`
  rule would stop a built-in and silently miss the same session's delegate. The
  built-ins are inert for those names — each early-returns Allow for a tool that
  is neither `shell` nor a known file tool — so only a rule naming the tool
  exactly can refuse one.
- **A rule file that will not parse fails the session**, before any model turn
  or baseline check, rather than starting a session with the rule silently
  dropped. `trace_rule` is rejected the same way: it needs a dispatch-time
  `TraceGate` that nothing outside tests constructs, so admitting it would
  report *N rules loaded* with one of them inert.
- **Rules are read once, at session start, and frozen.** This is deliberately
  unlike `car policy-check-hook`, which re-reads on every call so an operator can
  add a rule mid-session. The difference is who can write the directory: the
  coder's rules live inside the worktree the model has a mandate to edit, and a
  per-call re-read would make `rm -rf .car/policies` a one-command bypass.
  Editing a rule mid-session therefore requires restarting the session.

A refusal names the built-in that matched before it names a project rule, since
first-Deny-wins decides which reason the model is shown and a built-in's reason
("destructive command outside the worktree") tells it what to do differently.

### What the model is told about the repository

Repository conversations, initial and revised check planning, and native execution
load the same repository context. Reopening a saved conversation refreshes this
context while preserving its prior messages. Repository guidance does not expand
tool permissions. Contract derivation has a separate repository-conventions lane:
it turns applicable, machine-checkable delivery rules into outcomes, so required
tests, docs, changelog fragments, generated files, and local CI gates are graded
with the requested behavior instead of being left for human review. If both model
attempts for that lane fail, derivation keeps the intent-derived checks and records
`Repository conventions unavailable` under `Not verified by this contract`; the
operator and independent verifier see that limitation instead of losing the whole
contract.

Constraints distilled from a conversation are saved with new tasks and rechecked
when checks are revised. If the drafting model leaves one without a check after
the repair attempts, the proposal discloses it for manual review. This coverage
assessment uses a model; it is not proof that every constraint is enforced.
Older saved tasks without recorded constraints retain their previous behavior.

- **Root instructions** — both `AGENTS.md` and `CLAUDE.md` at the worktree
  root, labelled by source. Both apply; display order does not assign precedence.
  Explicit delegation between files is followed, and unresolved conflicts require
  clarification before the affected action. Their combined content budget is
  96,000 bytes, shared so one large file cannot hide the other. Truncation names
  the file whose remaining rules must be read before editing.
- **Directory-scoped instructions** — nested `CLAUDE.md` / `AGENTS.md` files,
  each labelled with the subtree it governs. Nested instructions activate the
  repository-conventions lane even when the repository has no root instruction
  file or tracked CI workflow. When directory rules conflict, the deepest
  applicable directory's rule wins inside its subtree. Sibling directories'
  rules do not apply elsewhere. Enumerated with `git ls-files`, so only tracked
  nested instruction files are included; untracked instruction files are ignored.
  Budgeted at 8 files, 6KB each
  and 12KB combined; past a budget the remainder are listed as paths to read
  rather than silently dropped.
  Root and nested instruction reads stay inside the repository: symlinks to
  repository files are supported, while links outside it and non-files are skipped.
- **Project skills** — `.claude/skills/*/SKILL.md`, indexed by name and
  description only. Bodies are ordinary files the model can `read_file`.
- **CI check inventory** — job ids from tracked `.github/workflows/*.yml` and
  `.yaml` files, bounded to 64 names. A workflow job is evidence of a CI surface,
  not proof that branch protection requires it. The derivation lane combines the
  inventory with maintainer instructions (or supplied branch-protection evidence)
  to identify the required subset, and does not invent a local command from a job
  name alone.
- **Rust target evidence for check planning** — when a request names a Rust
  file, initial and revised planning sample its nearest in-repository package
  manifest, explicit Cargo target declarations, conventional `src/lib.rs` and
  `src/main.rs` roots, and relevant parsed `mod` declarations in roots and ancestor
  module files. This lets a planner distinguish a binary's unit tests from a
  library's without assuming that `src/` means `--lib`. The sample is bounded to
  four named Rust files, 32 reads, 64 KiB per manifest, 2 MiB per Rust file,
  4 MiB total reads and 12 KiB of JSON rows. It retains at most 16 explicit targets
  per kind, eight ancestor directories and 32 relevant declarations per file.
  Ambiguous short paths are not resolved. Missing, oversized or unreadable files and malformed
  manifests are omitted. Rust declarations are sampled from tokenized source. The sample is not Cargo metadata or a complete
  module graph: other automatic targets, macros, includes and conditional
  compilation remain unresolved. Incomplete evidence calls for further inspection,
  not a guessed target or selector. Retrieval stays inside the repository, runs
  no Cargo command, and never rewrites a user-supplied command.
- **`.car/` knowledge** — identity and recorded team knowledge, up to 8KB.

Applicable rules with a worktree-local assertion become contract outcomes. Rules
that cannot be checked remain implementation constraints and are disclosed rather
than silently omitted. Neither kind may be weakened merely because the current
delivery fails it.

A note for anyone raising the root cap: it is guarded by a test
(`the_repos_own_instructions_fit_the_cap`) that fails when CAR's own `CLAUDE.md`
outgrows it. That guard exists because the previous 24,000-byte value went stale
as the file grew and began cutting 800 bytes before the "hard rules" heading —
the coder on this repo was receiving every architecture note and none of the
rules, with only a byte count to say so.

## The property that matters

**The runtime, not the model, decides the work is done.** After the coding loop
finishes, the command re-runs the gating checks in the worktree
and observes the exit codes. Only then can anything be delivered. The
`contract_evaluated` event carries `"by": "runtime"` and is emitted immediately
before `delivery_started`, so the log proves the ordering rather than asserting
it. A model self-report never reaches GitHub.

Before edits, a filtered run with no matching tests still gives a baseline warning.
After edits, for a filtered `cargo test` contract check, a successful exit with libtest
summaries showing zero executed tests is a failed check in both normal and
independent verification. The diagnostic points to the test-name filter and
selected target (`--lib`, `--bin` or `--test`). Empty harnesses do not fail a
multi-harness run when another harness passes a test. Unfiltered suites,
`--no-run`, `-- --list`, and unrelated commands retain their existing grading.

Delivery is host code, not a hole in the coder's tool policy. `git push`,
`gh pr create`, `gh release create`, `npm`/`cargo publish` and `docker push` are
all denied, and the forge CLIs are cut to a read-only allowlist (`gh pr view`,
`gh run view`, `gh api` GET) so the coder can still watch CI. The runtime pushes
and opens the pull request only after it has verified the work itself.

**This is hardening, not a sandbox, and the distinction is load-bearing.** The
inspector reads the verb in each shell segment, and the segment is then handed
to `/bin/sh`. Anything that moves the verb out of position — `sh -c '…'`,
`env`, `timeout`, a `$(…)` substitution, a `\gh` escape, an alias, a wrapper
script — is not caught, and neither is a delegated `car do "…push it"`, which
re-enters the assistant's own wider policy chain. A command-string matcher
cannot enforce an any-route property against an unrestricted shell, and
claiming otherwise here would be the same shape of defect as the gap it
describes: a stated boundary the enforcement does not implement.

What the deny-list buys is that publication cannot happen *by accident* or by
the obvious spelling. The property that does not depend on out-lexing `/bin/sh`
is **credential separation** of the environment, and that is now in place:
the model's shell removes every provider credential name CAR
declares, CAR's auth-token names, and every inherited credential-shaped name.
It also removes `GH_TOKEN`/`GITHUB_TOKEN` (and their enterprise spellings),
points `GH_CONFIG_DIR` at an empty directory, and overrides git's
`credential.helper` to empty for that child. The directory is
`coder/no-forge-config` under CAR's state folder, private to your account. When
the child's sandbox hides that folder, or it is a link or no longer empty, CAR
uses a new private folder in the temp folder instead.

Every publication route then fails on **authentication** rather than on being
recognised — `gh pr create`, `curl` to `api.github.com`, `\gh`, `sh -c '…'`,
and a delegated `car do "…push it"` alike. Environment removal is inherited by
the whole process tree, which is what covers the routes the matcher cannot see.

Delivery is unaffected: `coder::merge` is host code that builds its own `gh` and
`git` argv outside the model's shell and keeps the real credential. The runtime
publishes; the model cannot.

**One deliberate cost.** The read allowlist (`gh pr view`, `gh run view`,
`gh api` GET) is still permitted by policy, but on a **private** repository
those calls now fail unauthenticated, so a session cannot watch its own CI
there. Public repositories are unaffected. Restoring it would mean either
provisioning a scoped read-only token for the coder shell, or moving CI
observation into host code the way publication already is — both larger changes
than this one, and neither is done.

**A contract check inherits no credential from the daemon's environment and
receives only declared, operator-approved environment credentials. The model
shell inherits none and has no injection path.**

The scrub is paired with the secret sandbox described below. On macOS,
Seatbelt still cannot mediate `sysctl(KERN_PROCARGS2)`: a same-user process can
read a sibling's argv and environment through that API even though `ps`,
`proc_pidinfo`, and `lsof` are blocked. CAR therefore keeps tokens out of daemon
argv and denies the daemon's sockets and TCP ports so a token recovered through
that macOS gap is unusable from inside the sandbox. Do not claim macOS blocks
all peer-process argv or environment reads.

**Delivery refuses an approved value.** Before a branch is committed, the
staged tree is searched (`git grep --cached`, value passed on stdin) for every
credential value resolved for an approved check in this daemon process. A match
fails the session with a delivery failure that names the credential and files,
never the value. `car coder-ab` applies the same check to `delivered.patch` and
fails the attempt without writing the patch. Because `--binary` hunks are
compressed and encoded, it also searches the raw bytes of every binary file
version the patch carries, so a value stored uncompressed in a binary file (for
example a SQLite database) is refused too, even when a later commit deletes the
file. The search matches exact bytes: a value inside compressed or re-encoded
content, such as a zip archive or a PNG, is not found. Text files are covered
by the patch text alone, so a value in base lines the change does not touch
does not block delivery. Binary files follow the same rule: a binary version
is refused only when it holds the value more times than the version it
replaced (the old path, for a rename), so editing or renaming a binary file
whose base version already held the value still delivers. File versions are
streamed, never held whole: a text file is read only as far as the first 8000
bytes that show it is text, and a binary file is counted as it streams. The
scan's memory therefore grows with the size of the delivered patch, which is
held whole, and not with the size of the files it touches: a one-line edit to a
very large file stays small, while a large binary file that is added or
rewritten carries its whole content as a literal hunk in the patch.

At each local spawn, CAR removes the union of built-in model/provider declarations, explicit CAR secret and auth-token
constants, and inherited names ending in a credential suffix such as
`_API_KEY`, `_TOKEN`, `_PASSWORD`, or `_PRIVATE_KEY`. PATH, HOME, locale,
terminal, shell, temporary-directory, and toolchain variables remain. The
`car do` assistant is a separate caller and keeps its existing inherited
environment behavior.

A check asks for an environment credential with `credentials`:

*The inspector chain.* By default a check and the model's shell both go through
`DenyCredentialAccess`, which matches substrings in the **command text**:

- `_key`, `_token`, `_secret`, `_password`, `openai_`, `anthropic_`,
  `azure_client_`, `github_token`, `connection_string` (case-folded)
- the path segments `/.ssh`, `/.aws`, `/.gnupg`, `/.kube`, `/.car/secrets`,
  `/.netrc`, wherever they appear once `~/`, `$HOME/`, `%USERPROFILE%\` and
  `%HOMEPATH%\` are normalized — not only under a home directory. These are
  matched case-sensitively, unlike the substrings above, so `~/.AWS` is not
  denied
- keychain and Windows Credential Manager tooling: `find-generic-password` and
  `find-internet-password` (matched case-sensitively), `cmdkey` and `vaultcmd`
  (case-folded)
- dumping the environment with `printenv`, a bare `env`, or a bare `set`

A caller-supplied or user-edited contract may opt in at contract scope:

```json
{
  "description": "staging emits the repaired telemetry",
  "allow_credentials": true,
  "checks": [
    {
      "name": "telemetry",
      "command": "az monitor app-insights query …",
      "credentials": ["AZURE_CLIENT_SECRET"]
    }
  ]
}
```

`credentials` declares need; it never grants access. A caller-supplied
contract (including `--contract-file`) approves its declarations because the
contract itself is operator-authored. For a proposed daemon contract,
`coder.confirm` may add `approved_credentials: ["AZURE_CLIENT_SECRET"]` to
that exact payload check. Approval is keyed by check name and command, is
intersected with the declaration, and is lost when the name, command, or
declaration changes. Model-derived and model-revised checks never approve
themselves.

An unapproved declaration fails without executing and records
`credentials_withheld`. An approved name resolves from the CAR secret store
only; the daemon process environment is never a source.
An unresolved approval also fails without executing. Resolved values are
injected only after scrubbing, into that child only. Exact occurrences printed
by a check are replaced with `[REDACTED:NAME]` before output, events, session
snapshots, journals, or evidence files persist. A value split across the
stdout/stderr boundary in either direction, stdout into stderr or stderr into
stdout, is replaced with the full marker in both streams, so the two stream files
never hold complementary fragments.

Two other places do not check for that split: output shown live while a command
runs, and the combined text an assistant's own `shell` call returns. Both mask a
known value printed whole on one stream, including one that arrives in pieces. A
command that writes part of a value to stdout and the rest to stderr shows both
parts there. Masking protects against a credential printed by accident. It cannot
stop a command that breaks up or encodes a value on purpose, so approve a
credential only for commands you trust with it.

`allow_credentials` remains a separate command-policy switch. It defaults to
`false`; when true, every check in that contract uses a frozen twin of the
session's inspector chain with only
`DenyCredentialAccess` removed. Forge publication, history rewrite, privilege
escalation, destructive commands outside the worktree, path escape, environment
repair, and every machine/project `.car/policies` rule remain in the same order.
It does not approve or inject a credential. The model's own `shell` always
uses the full chain and has no credential-injection path.

Every `CheckResult` records `credentials_allowed`, `credential_sources`
(name to value-free source label), `credentials_withheld`, and
`network_isolation` plus `secret_isolation` and `keychain_access`,
including baseline results and `check_completed` / `contract_evaluated`
events. These are the effective policies used for that execution, not an
inference from the current contract.
Its human rerun line resolves each approved value at execution time as
`NAME="$(car secrets get NAME --check-credential)"`; no credential value is
embedded in the result.
It also records `cwd` and an `env` map containing only non-secret values CAR
injected for the check, including `CAR_CHECK_EVIDENCE_DIR`,
`CAR_CHECK_TMPDIR=<CAR_CHECK_EVIDENCE_DIR>/tmp`,
`CAR_HOME=<CAR_CHECK_EVIDENCE_DIR>/car-home`, the session's
`INTERCEPTOR_GROUP=cc-<session-id-prefix>`, and the effective `PATH` resolved
after the login-shell profile and CAR's inherited-PATH prepend. CAR creates the
per-check scratch and CAR home directories before dispatch. The operator's
`TMPDIR` remains inherited so tools can discover host services whose socket and
lock files live there. On macOS, sandboxed checks prepend a write-protected
`mktemp` shim to `PATH`. Bare calls, `-d`, `-q`, `-u`, and `-t prefix` gain
`-p "$CAR_CHECK_TMPDIR"`; calls with an explicit template or `-p` pass through
unchanged. The shim reaches nested scripts and execs root-owned
`/usr/bin/mktemp` directly, so a builder-planted `mktemp` later on `PATH` cannot
run. It uses `-p` because macOS `mktemp` ignores `TMPDIR` for an implicit
template and uses the per-user Darwin temp directory. Other POSIX platforms
retain the top-level shell prelude; Windows `cmd /C` receives neither mechanism.
A bare executor with no evidence directory
receives neither isolated variable. The result does not snapshot any other
inherited process environment.

The isolated `CAR_HOME` moves CAR's coder state, auth-token directory, and
`run/` socket and lock beneath the check evidence. CAR also removes inherited
narrower CAR state, profile, project, socket, daemon-endpoint, and daemon-token
overrides that would point back at operator state; `HOME` remains inherited for
toolchains. A check that needs a CAR daemon must start its own. That daemon and
clients in the same check share the isolated `CAR_HOME`; the operator daemon's
token is not available to the check.

CAR applies one composed OS sandbox to every coder-model shell and local
contract check. Builder children in trusted and untrusted repositories also
receive a write allowlist: the worktree; Git's object, ref, reflog,
`packed-refs`, and current linked-worktree administrative paths; the session's
private Cargo home and target; private temporary, SwiftPM, Clang module, npm,
pip, XDG, and Bun caches; and that session's shell/check evidence directories.
On macOS a confined check may allocate and use its own pseudo-terminal, but the
slave-device write rule requires Seatbelt's per-allocation pty extension, so the
check cannot open another process's `/dev/ttys*` device for writing. The Git
common directory remains closed, so builder writes cannot reach its
`config`, `hooks`, or `info`. `TMPDIR`, `CAR_CHECK_TMPDIR`,
`CARGO_TARGET_DIR`, `CLANG_MODULE_CACHE_PATH`, and the package-manager cache
variables point into the session-private state. Every sandboxed or protected
check and builder shell, and heal's sandboxed scripts, also get
`GGML_CCACHE=OFF`, except container-isolated checks (`car evaluate-contract`'s,
which report `Sandboxed` but run in the container). The shell result reports
`ggml_launcher_off: true` when it applied the setting, and the check's recorded
`env` shows `GGML_CCACHE=OFF` exactly when it did. whisper.cpp's CMake
(built through `whisper-rs-sys`) then compiles directly instead of through an
`sccache` it finds on PATH. On macOS CAR denies the daemon's own ports and known
host compiler-cache ports (`4226`, `4227`, `SCCACHE_SERVER_PORT`,
`CAR_SCCACHE_DEFAULT_PORT`, and any port recorded in
`$CAR_BUILD_SLOTS_DIR/sccache-basedirs-<port>`) so a check cannot reach the
host compiler-cache server outside the sandbox, while still allowing a check to
reach ephemeral loopback services it starts itself. Where no server is reachable
(no server on its port, or `car evaluate-contract`, whose checks are denied
loopback too), the `sccache` client tries to start one under the check's long
`TMPDIR` and every C/C++ compile fails with `path must be shorter than SUN_LEN`.
Only whisper.cpp's ggml looks for a compiler cache on its own among the C/C++
build scripts CAR compiles. A check command that sets `GGML_CCACHE` itself keeps
its value.

On macOS, checks get less of Git than the builder does. In the session worktree
and in a temporary copy, a check can write the object store and its own index, so
`git status`, `git diff`, `git merge-base`, `git add -N`, `git stash create` and
fetching a commit without updating a branch work. It cannot change the
repository's configuration, attributes, hooks, refs or the worktree's `HEAD`, so
a check that commits, branches, stashes or updates `origin/main` must do that in
a repository it creates under `$CAR_CHECK_TMPDIR`. When a write is refused,
the output says so beside the refused line and names that alternative.

On macOS, neither a check nor the builder can change which repository and
settings the worktree uses. CAR also records those when the session starts. If
they have changed, it stops before running Git there itself, names the worktree
and says what to do. Linux has neither limit yet
([car#15392](https://github.com/Parslee-ai/car/issues/15392)).

SwiftPM's PATH shims pass its supported `--cache-path`, `--config-path`, and `--security-path` flags; plain
`swift --version`, `swift -frontend`, and `swiftc` receive none of them.
Swift Build also creates Foundation atomic-save directories under the Darwin
user temporary directory instead of `TMPDIR`. On macOS CAR therefore admits
only `TemporaryItems` and randomized `TemporaryDirectory.*` descendants there.
Those directories are exclusively created and consumed by one build; shared
lookup caches such as `xcrun_db*` remain write-denied, so `xcrun` may print a
cache-write warning on a cold lookup without widening the boundary.

On macOS a contract check, the builder's or the verifier's `run_check`, writes
the shared `/tmp`, `/var/tmp` and Darwin user temporary directory only by the
names tools that ignore `TMPDIR` create there: bash here-document spools
(`sh-thd-<digits>`) and `mktemp`'s `tmp.<random>` files and folders. In `/tmp`
it may also create an sccache startup folder (`sccache` and six letters or
digits) and connect to the socket inside it: `sccache --start-server` makes that
folder in `$TMPDIR`, and a build that hands its long-lived cache server a
durable `TMPDIR=/tmp` (the build governor does) would fail macOS's 104-byte
`SUN_LEN` limit inside a session-private directory under `~/.car/coder/` and
could not start the server in a check otherwise. A name of any of these shapes
that already existed when the check started stays write-denied, and so does an
sccache socket inside one. While this `/tmp/sccacheXXXXXX` grant remains in
place, a check could watch `/tmp` for a new `sccacheXXXXXX` directory created
by another session or the operator and connect to or unlink its startup socket
first, causing that cache start to fail so the other build runs uncached
without leaking secrets or data across the sandbox. Any other write there fails, and the check's output names the path and says to write
under `$TMPDIR` instead. The model's own shell gets none of these names. On
Linux, where Landlock grants by path and cannot match a name, a contract check
gets none of the shared temporary directories at all: the verifier's
`run_check` and the builder's checks write only their private `$TMPDIR`, where
Linux bash spools here-documents and a bare `mktemp` creates its files and
folders, and a write to a fixed `/tmp` name fails.

Protected baseline and verifier checks do not execute tools from the merged
login PATH directly. CAR puts the trusted Cargo/rustup proxy directory first,
then keeps merged entries whose canonical path and every ancestor are owned by
root, are not group- or other-writable, and are not writable by the runner.
An already-present Homebrew `bin` or `sbin` is appended after those system
directories only when builder write confinement is enforced and the prefix
overlaps no builder-, verifier-, or CAR-writable root. Homebrew is
operator-writable, but no confined builder can write it and no builder spawn
may run unwrapped; operator processes are inside the trust boundary. This does
not cover pre-fix builder poisoning or an unconstrained platform, which is why
CAR checks confinement at run time. Other user-writable, relative, empty, and
`seats/bin` entries are dropped and recorded in check evidence. Each protected
Swift run also gets a fresh empty SwiftPM cache/config/security root and Clang
module cache under that check's private state.

Protected Cargo checks use one stable Cargo-home path per Git repository under
CAR's runtime-owned state root, next to the repository-keyed trusted baseline
target store. Builders are write-denied that path. A baseline publisher or
verifier `run_check` takes its exclusive lock for the whole check, removes the
previous materialization, and recreates it without credential files from the
pristine operator Cargo home. Registry sources Cargo has already unpacked are
not copied; Cargo unpacks the ones a build uses from the copied packages,
without a network. Consequently two protected checks never observe
one another's Cargo-home writes, while Cargo sees the same registry source path
and can reuse target fingerprints. Protected checks for the same repository
serialize; inability to obtain the lock within that check's remaining timeout
is an infrastructure failure, not a red contract result. A shorter wait comes
out of the check's own limit, and a check that then times out under the reduced
limit reports `deadline_clamped: true`: starved, not red. macOS uses CoW clones
where supported. Linux hosts without CoW retain the existing cold
empty/full-copy behavior, but at the stable path.

SwiftPM gets the equivalent of that seeded Cargo home. Protected checks run
with the network denied, so SwiftPM cannot clone a `remoteSourceControl` pin or
download a remote binary artifact inside them. Before a baseline or verifier
`run_check` starts, CAR finds every package in the check tree with both
`Package.swift` and a `Package.resolved` that pins remote dependencies
(packages without a `Package.resolved` are not examined). It
then copy-on-write clones that package's resolved dependency state —
`.build/repositories`, `checkouts`, `artifacts`, `registry`, and
`workspace-state.json`, never build products — from the same package in the
operator's checkout, the repository the session was started from. Absolute
paths in `workspace-state.json` are relocated to the check tree. SwiftPM then
builds offline with no extra flags. The source is never the session worktree:
`checkouts` is dependency source a check compiles and runs, and the builder
can write its own worktree. Before copying, CAR checks that the operator
checkout's state holds every pin at the revision (or registry version) the
check tree's `Package.resolved` names, that each checkout exists, and that
each remote artifact has been extracted. When it does not, the package is
reported unprepared: `swiftpm\tunprepared` in the check's `caches` evidence
and, when the check fails, a `dependency_preparation` message in the
verifier's `run_check` result or a plan-text event for a baseline check. Any
dependency state already in the check tree is replaced, never reused: a
verifier tree is what the builder delivered, and the builder can commit a
`.build`. When the operator checkout cannot replace it, the tree's dependency
entries are removed. The message names the package and says
to run `swift package resolve` in the operator checkout. A check whose command
is a plain `cargo build|check|test|clippy|doc|bench` naming its packages with
`-p`, with no shell syntax and no `--manifest-path`, only prepares and
reports a package that one of those packages reaches through workspace path
dependencies, read from `cargo metadata --no-deps --offline` for the workspace
that holds the package's nearest `Cargo.toml`. A package they cannot reach is
skipped and noted as `swiftpm\tnot-reached` in the `caches` evidence, so an
unprepared package never fails an unrelated check. Any other command, or a
package whose reachability cannot be read, is treated as reaching it. The check still runs,
because a check that never invokes SwiftPM is unaffected. The network stays
closed either way. Copying needs a CoW-capable filesystem (APFS, or Linux with
reflinks); without one the package is reported unprepared, not deep-copied.

**One build at a time on a short disk** (car#14994). The checks on the finished
work compile it in their own folder, and never read the coder's, because the
coder could have altered it. For a change to a large crate that is a second build
of the same size. Before a verification round, and before held checks run again,
CAR measures the coder's build output. If a second build of that size would leave
less free space than CAR's floor (15% of the volume, at least 20 GB), CAR removes
the coder's `cargo-target` first and says so in the plan, with the sizes. If the
work comes back for repair, the coder's next build starts from nothing. With enough
space, with less than 1 GB of output, or on Windows, nothing is removed.

**A build refused for lack of disk** (car#12417). The build governor on a CAR
development Mac exits 75 without running cargo while the disk is below its floor
(80 GB unless `CAR_BUILD_DISK_FLOOR_GB` says otherwise). A check that ends that
way tested nothing, whether it called cargo itself or through a script such as
`scripts/smart-test.sh`. When CAR's own reading also shows the disk below the
floor, it names the check, the free space and the floor, waits up to 60 minutes
for room, and runs the check again. No repair round is spent, and a refusal never
counts as a pass. The same applies to baselines, delivery rules and the
verifier's `run_check`; the check a multiplayer hand-off runs does not wait. If there is
still no room, the check is reported as held. When every failing check is held,
the run stops with `infra_setup`; when another check really failed, the work goes
back for that one. In the verifier, a check that stays held ends the round without a
verdict. Cancelling the task or reaching its time limit ends the wait. A refusal
printed while the disk has room is run once more and then graded like any other
failure.

The protected `CARGO_TARGET_DIR` remains a fresh check-private copy seeded from
the stable trusted target store; Cargo does not record that target-directory
path as a registry source identity. `RUSTUP_HOME` is the stable, shared,
read-only toolchain root. The check tree itself remains fresh, with workspace
members addressed relative to that root, and CAR injects no variable
`--remap-path-prefix` into protected checks.

Cargo does not rebuild a unit when a path it compiled in moves, so a seeded
unit that read `env!("CARGO_MANIFEST_DIR")` would keep the tree it was first
built in: the check fails when that tree is gone, or reads the wrong files when
it still exists. After every seed, CAR reads each unit's rustc dep-info and
removes the fingerprint of every unit that recorded `CARGO_MANIFEST_DIR`,
`CARGO_MANIFEST_PATH`, `CARGO_TARGET_TMPDIR` or a `CARGO_BIN_EXE_*` variable.
Cargo rebuilds those units and their dependents in the tree under test. This
covers only units whose rustc dep-info records the variable. A build-script run
unit that printed absolute `rerun-if-changed` paths into the old tree (car-cli's
does) is not covered yet: while that tree still exists and the files are
unchanged there, the run unit stays Fresh even when the tree under test changed
them (car#11680). `OUT_DIR` is left alone, because Cargo tracks the files it
names relative to the target and the workspace uses it only through
`include!`. The seed report's `baked-path-units` line counts and names the
removed fingerprints. When the dep-info cannot be read, the seed is discarded
and the check starts from an empty target (car#11637).

A final check receives only the caches a baseline check left behind, never its
other ignored output, so `dist/app.js` built from the start commit cannot pass a
final check. CAR keeps these ignored paths:

- a folder whose `CACHEDIR.TAG` starts with the standard signature (Cargo,
  pytest, mypy and ruff write one);
- `.build` beside a `Package.swift` in the start commit: SwiftPM compares its
  recorded inputs before it reuses a build step;
- `Package.resolved` beside that same `Package.swift`: it lists dependency
  versions and is not a build result;
- `DerivedData`: Xcode compares its recorded inputs before it reuses a build
  step;
- `__pycache__`: Python compares the source file's time and size with the ones
  stored in the bytecode file;
- `.gradle`: Gradle stores fingerprints of each task's inputs and outputs there
  and reruns a task when they differ;
- `node_modules`, `.venv` and `venv` nested deeper than `a/b/c/node_modules`:
  they hold installed packages, not the project's own build output.

At that depth or above, `node_modules`, `.venv` and `venv` come from the person's
checkout, never from a baseline check.

Each check must build whatever else it needs. The `left-out` line in the check's
`caches` evidence names what was not kept. When a check fails and its command or
output names one of those paths, its result says so; the verdict is unchanged.
Known limit: a check that only looks for a file inside `target`, `.build`,
`DerivedData` or a kept `node_modules` can still pass on old output or an old
install, so a check should run the build or the install (car#15582).

Protected verifier checks can also reuse SwiftPM dependencies from the baseline
cache snapshot without network access. A manifest-listed `.build` root belongs
to the verifier: CAR inspects every component of its package path without
following symlinks, removes any delivered directory or symlink at the final
`.build` path, then clones and relocates the baseline copy. A symlinked package
ancestor or a final root CAR cannot remove refuses the check; if the safe clone
fails, the root stays absent rather than falling back to package sources supplied
through the delivered tree.

Daemon-owned Git in builder-shared and verifier trees passes
`-c core.fsmonitor=false -c core.hooksPath=/dev/null`, preventing repository
configuration from executing builder-controlled programs. CAR does not set
`protocol.file.allow=never`: freezing a verifier tree legitimately performs a
local `clone --bare --no-local` from the session repository.

On macOS the composed profile denies read and write access to the daemon's
`$CAR_HOME/env` (a hand-made file; CAR itself does not read it), the
`secrets/` key-store directory, `run/` tree, auth-token directory, configured file-secret
directory, and the user's Keychains directory; denies Unix-socket connections
under the run/token directories; denies the daemon's registered TCP listener
ports — or, in a process that runs no daemon listener of its own (`car coder-ab`
builds the same sandbox), the ports of the daemon it talks to: the WebSocket port
from `CAR_DAEMON_URL` (default 9100), the dashboard port above it, and the MCP
port from `CAR_MCP_BIND` (default 9102); blocks SecurityServer/securityd lookup; and denies `process-info` for
other processes. Raw and canonical paths are both denied. Untrusted repository
shells and checks without explicit network approval deny non-loopback outbound
network. In an untrusted repository the model shell and the builder's contract
and baseline checks are also denied read and write access to the operator's
credential stores on macOS and Linux: the list the independent
verifier's shell is denied (`repo_trust::operator_credential_stores`):
`~/.aws`, `~/.ssh`, `~/.azure`, `~/.codex`, `~/.claude`, `~/.config`,
`~/.docker`, `~/.kube`, `~/.gnupg`, `~/Library/Keychains`, `~/.netrc`,
`~/.git-credentials`, `~/.npmrc`, `~/.pypirc`, Cargo's `credentials` files, and
wherever `AZURE_CONFIG_DIR`, `XDG_CONFIG_HOME`, `GH_CONFIG_DIR`, `CODEX_HOME`,
`CLAUDE_CONFIG_DIR`, `GNUPGHOME`, `DOCKER_CONFIG`, `CARGO_HOME`, `NETRC`,
`AWS_SHARED_CREDENTIALS_FILE`, `AWS_CONFIG_FILE`, `NPM_CONFIG_USERCONFIG` and
`KUBECONFIG` move them. Git's XDG configuration directories
(`~/.config/git`, `$XDG_CONFIG_HOME/git`) stay readable, never writable, so git
runs (`git/credentials` stays denied, and an `[include] path` into another store
still fails); `~/.gitconfig` stays readable and never writable; the worktree,
Git directory, toolchain and CAR state subtrees stay reachable when they sit
inside a store; and `SSH_AUTH_SOCK` is removed from the child's environment.
A symlink inside a credential store is denied at its target, wherever that
target is (a linked binary stays runnable but not readable), except a target in
installed software or a regular file inside an extracted NuGet package (a
`<cache>/<id>/<version>/` directory with NuGet's `.nupkg.metadata` or
`*.nupkg.sha512` marker, under `~/.nuget/packages` or an absolute
`NUGET_PACKAGES` that does not overlap a store). Links under the small stores
(`~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.kube`, `~/.docker`, `~/.azure`, the
Keychains) get no package exemption. The cache is trusted as NuGet wrote it:
the marker is not authenticated, so a file placed in a marked package directory
is not protected by this rule. Windows untrusted sessions get none
of these denies (the session's `repo_trust.sandbox_gap` says so). On macOS, repository trust is itself a network grant for ordinary
dependency resolution, including headless runs. The remaining macOS gap is
`sysctl(KERN_PROCARGS2)`, which Seatbelt does not mediate; see the paragraph
above.

On Linux the wrapper uses user, mount, and PID namespaces with a private
`/proc`. It first gives each write-allowed root its own bind mount, then
remounts every other filesystem mount read-only while preserving `nosuid`,
`nodev`, and `noexec`; it separately restores the permitted `/dev` devices.
It also overlays each existing secret directory with a mode-000 tmpfs and
bind-mounts `/dev/null` over each existing secret file. A mount that cannot be
made read-only is covered with an empty, read-only tmpfs instead, so neither it
nor any mount below it can be read or written. It is not covered when it holds
something the command needs: a write-allowed root, a toolchain folder, the
working folder, HOME or a folder on `PATH`. Then, and when any other setup mount
fails, the wrapper exits 125 without running the check. Commands in both trusted and untrusted
repositories receive a private network namespace, so model shells cannot reach
external hosts or the daemon's host-loopback TCP ports. CAR withholds trusted
dependency network on Linux because it cannot yet provide outbound egress from
that namespace. An individually network-approved check still runs without
`--net`; its existing host-network reach is an explicit operator grant. The
token/run files and peer `/proc` state remain hidden in either posture. Windows
and other platforms have no secret sandbox.

A network-denied Linux command needs iproute2: the sandbox runs
`ip link set lo up` inside the private namespace so the check can reach a
service it started on localhost. When `ip` is missing or fails, setup stops
with exit 125 and `car: secret sandbox setup failed: loopback could not be
enabled (iproute2 'ip' missing or failed)` before the check runs. A contract
check that ends this way did not run: the shared check runner returns
`infrastructure failure: the check's sandbox could not be set up, so the check
never ran: <reason>` instead of an exit code. The verifier's `run_check` ends
its round as Infrastructure on that error. A builder check records it with no
exit code and that reason (`check failed to run: …`), so a baseline check that
ends this way is reported as unable to run rather than as a red check. Install
iproute2 on the host to fix it.

Whether the sandbox can start is probed once per composed setup (the
wrapper, its network posture and group drop, and the policy's own denied
paths and confinement), and only a setup that started is remembered (up to
1024). A policy that fails to set up is refused on its own and probed again
on its next use; it never makes another policy unavailable, and another
policy's start never makes it available. Each command still runs under its
own wrapper, which fails closed. On Linux the daemon log says why a probe
failed and which mounts a started sandbox hides, without repeating the same
reason for every command.

A read-only mount does not stop `connect()` on a Unix socket, so a socket the
host user reaches through a supplementary group (a `root:docker 0660`
`docker.sock`, or a `libvirt` or `lxd` socket) would otherwise stay usable, and
those daemons act as root. When the user has supplementary groups, the wrapper
therefore drops all of them before the command runs: `newuidmap`/`newgidmap`
write the namespace's ID map from the user's `/etc/subuid` and `/etc/subgid`
ranges, which leaves `setgroups` allowed, and `setpriv --clear-groups` clears
the groups. util-linux 2.38 and later does this through `unshare --map-auto`; on
older util-linux (Ubuntu 22.04 ships 2.37) CAR runs the two helpers itself
before the command starts. The command keeps only its primary group. That
includes the effective group of the process that starts it, so a daemon started
with a privileged effective group (systemd `Group=docker`, or `sg docker`)
passes that group's access to its confined commands; start the daemon under the
user's own primary group. A host where the groups cannot be dropped (the
`uidmap` package or the user's subordinate ID ranges are missing) fails closed
like any other unavailable sandbox, and the refusal names the three ways out:
install the `uidmap` package, add `/etc/subuid` and `/etc/subgid` entries for
the user, or run the check outside write confinement. A check that needs
group-gated access, such as the `docker` group or a group-writable shared
repository, must run outside write confinement. A user with no supplementary
groups gets the same wrapper as before.

The same holds for sockets the user owns. Services such as the systemd user
manager (`systemctl --user`, `systemd-run --user`), rootless Docker and Podman
(and the Docker Desktop, Colima, Rancher Desktop, Lima and Podman machine
sockets under HOME), ssh-agent, gpg-agent, ssh connection masters, tmux, screen,
an Emacs server and the X server run outside the sandbox with the user's full
rights, so a confined command that reached one could have it run a process
outside confinement. A write-confined command's view therefore hides them,
re-read on every spawn.

On Linux, `/tmp` and `/var/tmp` are empty and unreadable apart from the
command's own confined roots, which come back writable at their paths, and
read-only inputs under them, which come back read-only; that covers sockets
under names no list can know (`/tmp/ssh-*`, `/tmp/tmux-<uid>`, `/tmp/.X11-unix`,
`dbus-*`, `vscode-ipc-*`, editor and container helpers). `/run/user/<uid>`
(submounts such as gvfs included), `/run/screen` and `/var/run/screen`, and the
directories `XDG_RUNTIME_DIR`, `SCREENDIR` and `TMUX_TMPDIR` name get the same
empty tmpfs, and so do `~/.docker`, `~/.colima`, `~/.rd`, `~/.lima`, `~/.screen`
and `~/.local/share/containers/podman/machine`. A socket is hidden through the
directory that holds it, so a service that makes its socket again, or a new one
beside it, stays out of reach: each socket under `~/.ssh` (a socket directly in
`~/.ssh` hides all of `~/.ssh`), the `S.*` sockets in `GNUPGHOME` or `~/.gnupg`
(which hides that directory), and the sockets `SSH_AUTH_SOCK`, `GPG_AGENT_INFO`,
`TMUX`, `DOCKER_HOST` or `CONTAINER_HOST` (`unix://`),
`DBUS_SESSION_BUS_ADDRESS` (`unix:path=`) and `VSCODE_IPC_HOOK_CLI` name. A
directory that is `/`, a top-level directory or `HOME`, or that holds, contains
or lies inside a confined root, is never hidden whole; there only the socket
itself is replaced by an unreadable file, which a service that recreates it gets
past. The command also gets a private devpts instance, so another process's pty
(the operator's terminal) cannot be opened by its path, and fresh empty
`/dev/shm` and, where it is world-writable, `/run/lock`. The locations are read
from the daemon's own environment and only absolute values count. A mask that
cannot be mounted stops setup and the command is refused. A socket at a path no
variable, fixed location or HOME directory above names, outside `/tmp` and
`/var/tmp`, stays reachable.

Abstract sockets have no path: a command in a private network namespace
(`--net`) cannot reach the host's, and a network-approved write-confined check,
which keeps the host's network namespace, runs under Landlock's abstract-socket
scope. The CAR binary applies that scope to itself inside the sandbox, as root
of its user namespace after the ID maps are written, so it needs no
`no_new_privs` and a user with supplementary groups keeps the check. The wrapper
holds the CAR binary open from before any mask goes up, so the scope still
applies when the binary's own directory is hidden inside the sandbox
(`~/.car/bin` under the verifier's and untrusted checks' read denies). A
network-approved write-confined check therefore needs Linux 6.12 or later
(Landlock ABI 6) and the CAR binary, and is refused before it runs otherwise,
with the cause and the way out: run it on Linux 6.12 or later with the CAR
binary, or withdraw the network approval, which runs it with a private network.
The refusal names one of three causes: "Landlock's abstract-socket scope needs
Linux 6.12 or later (Landlock ABI 6)" (Ubuntu 24.04's 6.8 among them), "there is
no CAR helper binary (CAR is embedded in another program)" (Node, Python), or
"the CAR helper binary is missing or was replaced since this process started"
(an upgrade replaced it). A verifier probe is never refused this way: no
source approves a probe's network, so it runs in a private network namespace
instead. The same decision picks the spawn and the refusal. This includes
every supplied check of a `car code` run that carries its own
`"network_approved": true`: on Linux before 6.12 each is refused, and the way out is
Linux 6.12 or later with the CAR binary, or withdrawing the network approval.
Only a 6.12+ kernel exercises the scope in tests.

On both platforms a write-confined command inherits no descriptor from the
daemon above stderr except the runtime's check-run marker, so an open connection
to an agent or bus cannot be passed down, and it gives up its controlling
terminal, so a check started by the `car code` CLI cannot type into the
operator's shell (`TIOCSTI`); `/dev/tty` is not writable to it. The A/B
re-score keeps its descriptors and terminal as before. The general assistant's
shell keeps its terminal but inherits no descriptor above stderr, and has its
own session-service masks (the car-server-core README, "The assistant shell's
OS sandbox").

On macOS a write-confined command may connect to a Unix socket only under its
confined roots (a symlink there to a socket elsewhere does not count), plus the
system's name-resolution and log sockets (`/private/var/run/mDNSResponder`,
`/private/var/run/syslog`), and it can start nothing outside its sandbox: no
launchd job (`launchctl submit`, `launchctl bootstrap`), no Launch Services open
(`open`, including `open -a Terminal`), and no Apple Event (`osascript`
scripting another app). It can read app settings but not change them. It can still reach any TCP service on loopback, such as
a Jupyter server, unlike a Linux check without network approval, which gets a
private network namespace (a network-approved Linux check keeps the host's).
`/tmp` stays readable on macOS.

This is deliberate and it takes away, inside write-confined checks and builder
shells: `systemctl --user` and `systemd-run --user`, rootless and desktop Docker
and Podman, ssh and gpg agents (signing, `git push` over ssh with an agent key,
connection masters), attaching to tmux or screen, and any X11 or Wayland client
including an Xvfb a check starts under `/tmp/.X11-unix`; on Linux also reading
anything under `/tmp` or `/var/tmp` outside the confined roots, the ssh keys and
config in a hidden `~/.ssh`, and the gpg keyring in a hidden `GNUPGHOME` or
`~/.gnupg`; and on macOS `open`, Apple Events, launchd jobs and
changing app settings. The coder A/B
re-score and a copied rerun line are not write-confined and keep them. The
general assistant's shell keeps agent-backed ssh and gpg, X11, the rest of
`/tmp`, ssh keys, the gpg keyring and on macOS `open` and Apple Events, but
loses the session services: `systemctl --user` and `systemd-run --user`,
rootless and desktop Docker and Podman, and tmux and screen (the
car-server-core README, "The assistant shell's OS sandbox").

Supervised agents remain separate from coder children and continue receiving
`CAR_AUTH_TOKEN` or `CAR_AGENT_TOKEN` in their environment. A macOS coder child
may recover a sibling value through the `KERN_PROCARGS2` gap, but its daemon
endpoint is denied. On Linux the coder child's private PID namespace hides the
supervised process and its environment.

On macOS, each command's exact composed profile is probed before it runs; a
profile that started is remembered until 1024 distinct profiles have started
(then the set clears and the next use probes again), and one that failed is
probed again on every use. On Linux the composed wrapper is probed once
per process/posture. If it cannot run
(including inside a parent sandbox), macOS and Linux refuse the local command
instead of spawning it unwrapped; the failed check records
`secret_isolation: "unavailable"`. A CarCoder builder also refuses a platform
that cannot enforce its write allowlist; a successfully wrapped check records
`"sandboxed"`.
`network_isolation` remains `"sandboxed"`, `"unwrapped_approved"`, or
`"unavailable"`; `"unwrapped_approved"` means only the network restriction was
omitted, not the secret sandbox. An explicit network approval is tied to the
exact check name and command, so editing a command removes it. Repository trust
is pinned to the session instead and, on macOS, grants dependency network to
every builder shell and contract check in that session. Linux records the same
trust decision but does not turn it into a network grant.

The proposal filter is deliberately narrower than the runtime isolation. It
holds commands whose own command words are recognized network tools or network
verbs, plus commands containing `http://`, `https://`, `ftp://`, `/dev/tcp`, or
`/dev/udp`. It still follows nested shell `-c`, `eval`, and AppleScript `do shell
script` commands. It does not inspect Python, Node, Ruby, Perl, awk, heredoc, or
redirected interpreter bodies for networking keywords; on Linux and macOS those
checks remain in the contract and the OS sandbox enforces their network
boundary. Windows has no such sandbox, so there a check is held as a network
check until approved unless every command it runs, read the way `cmd /C` reads
it (backslash paths, `^` escapes, `&`, `|`, parentheses, `if exist`), is a
known-local program: a file or text utility, a read-only Git command, a version
probe such as `python --version`, or a compiled toolchain (`cargo`, `go`, a C
compiler). Python, Node, Deno, Bun, PowerShell, Ruby, test runners such as
`pytest` and `jest`, package scripts such as `npm test` and `uv run`,
`node_modules\.bin` tools, `call`, `start`, `cmd /c`, batch scripts, and
`%VAR%` commands are all held. A compiled toolchain's tests and build scripts
still run without network isolation there. A recognized
network check without approval is moved to `Not verified by this contract`
before baseline, confirmation, execution, or restart adoption. It is never run
and never aborts the session merely because approval is absent.

Without the opt-in, read `DenyCredentialAccess` as command-text hardening.
The environment boundary does not depend on its spelling: inherited
credential-shaped variables are scrubbed either way, and a declared name is
injected only after exact operator approval.

### What a contract can and cannot assert

A point-in-time check asserts two things about one shell command: that it
exited zero, and that its combined output contains a substring. The *schema*
therefore has no comparison operator — but the command runs through a shell
(`sh -lc` on Unix, `cmd /C` on Windows) and is graded on its exit code, so a
threshold is writable today, and against a live system: on a POSIX host
`[ "$(psql -tAc 'select count(*) from orphans')" -lt 100000 ]` is a legal check.
Reach is not the limit, and neither is arithmetic.

At startup, standalone `grep`, `cmp` and `diff` checks on existing regular
files and the exact command `git diff --check` can skip preparing Cargo,
SwiftPM and local dependency caches. They still run in a disposable copy
with the same sandbox and protected files. For a protected `git diff --check`,
Git LFS uses private storage so its clean filter can compare large files
without writing to the shared repository.

When recording a baseline for a rerun, CAR compares materialized Git LFS
files with the pointers in the starting commit. A matching size and SHA-256
digest let CAR leave the unchanged asset out of the input patch. On Unix the
executable bit must also match. Checks still see the files in the workspace.
CAR checks the starting commit and the full Git status before reusing a
baseline. It accepts a materialized file only when it matches the indexed
pointer and there are no other changes. A checkout containing the pointer
text uses a different verdict cache key. A check that exited successfully
and passed before a shortened deadline can be reused. A timeout, missing
exit code or failure under a shortened deadline cannot.

**Before/after claims are expressible too** (car#1067). A check marked
`"baseline": true` is a *capture*: it runs once, at session start, during the
same baseline pass that detects a contract gating nothing, and its output
(the 4 KiB tail — keep a capture's output down to the one value that matters:
a count, a digest, a `curl` body) is kept as the before-value. A check carrying
a `"differential"` runs at every later evaluation, and the RUNTIME compares its
output against the named capture — the claim is exactly one of:

- `"changed"` — the output must differ from the capture ("this trace now
  appears and did not before", "the heartbeat flipped");
- `"unchanged"` — the output must be identical to the capture: the
  control-group claim ("the other tenant's rows did not move");
- `{"delta_within": {"min": …, "max": …}}` — both outputs carry a number and
  `after - before` must fall inside the stated bounds (either side optional,
  at least one required). "Orphaned rows fell by at least 100" is
  `{"max": -100.0}`.

```jsonc
{
  "description": "orphan cleanup works and the control tenant is untouched",
  "allow_credentials": true,
  "checks": [
    { "name": "orphan_rows", "command": "psql -tAc 'select count(*) from orphans'",
      "baseline": true },
    { "name": "control_rows", "command": "psql -tAc 'select count(*) from tenant_b'",
      "baseline": true },
    { "name": "orphans_fell", "command": "psql -tAc 'select count(*) from orphans'",
      "differential": { "baseline": "orphan_rows", "expect": { "delta_within": { "max": -100.0 } } } },
    { "name": "control_unmoved", "command": "psql -tAc 'select count(*) from tenant_b'",
      "differential": { "baseline": "control_rows", "expect": "unchanged" } }
  ]
}
```

Declare captures before the differentials that reference them; validation
rejects a differential naming a capture that does not exist, is not marked
baseline, or is declared after it, a `delta_within` with no bounds, and a
contract that is captures only. Both executions are runtime-owned — the capture
lands in the baseline results, the comparison in the check's own result, and a
failed differential's message names what was compared and how it missed. Model
claims count for nothing on either side, and a differential evaluated without
its capture fails closed rather than passing silently. At the baseline pass
itself the differentials are evaluated against the values captured moments
before, which gives the red-green story the honest reading: `changed` and a
moving `delta_within` are red before any work, while `unchanged` — the control
group — is green and must stay green. The external subject falls out of the
command being arbitrary, subject to the contract's effective policy chain —
what was missing was the before/after structure, not a transport.

What is still missing is an **evaluation point past delivery**. Every
evaluation is on this side of it: once against the unmodified worktree
before the loop, once per repair round inside it, and once as the gate that
admits delivery. Under `car code-task` that gate is a distinct re-run the
runtime performs after the loop, deliberately treating the loop's own verdict as
advisory; a daemon session has no separate re-run, and the loop's final
evaluation is the gate. Either way nothing is evaluated after.

So a contract can now say "fewer than before" — across the session's own work —
and still cannot say "fewer after the deploy this session does not perform".
The orphaned-rows table going from 435,594 to 76,330 *after a deploy*, or a
heartbeat flipping *once the new build is serving*, is a claim about a window
the session does not own; it belongs to the orchestrator wrapping
`car code-task`, which owns the deploy and therefore owns both sides of it.
One practical consequence: under `car code-task` the differential gate
currently evaluates with the captures of the in-process session that made them
— a `--contract-file` with baselines captures them at that run's own start,
never from an earlier invocation.

One caveat on outward-reaching checks: they are still policy-inspected. A check
runs through the same `.car/policies` inspector chain as the model's own shell,
so a project `deny_tool` rule can refuse it — the credential differs, the
governance does not. Optional operator caps from `--max-check-timeout-secs` and
`--max-session-wall-secs` also apply when set, so a check that polls a real
system can be starved rather than answered.

## Flags

| Flag | Meaning |
|---|---|
| `--repo <PATH>` | Repository to work in. Resolved to its top level; must be a git repo. |
| `--intent-file <PATH>` / `--intent <STRING>` | The task. Exactly one. |
| `--contract-file <PATH>` | JSON `OutcomeContract`. **When present, derivation does not run.** A check may declare `credentials: [ENV_NAME]`; because this file is operator-supplied, those exact declarations are approved. Network is not: a check that needs it carries `"network_approved": true`. `allow_credentials` separately removes only `DenyCredentialAccess` from check command inspection. Each check remains capped at `--max-check-timeout-secs`. See [The contract](#the-contract). |
| `--target-branch <NAME>` | Delivery branch, stable across sessions. Required for `--deliver pr`. |
| `--pr-base <NAME>` | PR base. Defaults to the repo's default branch. |
| `--body-prefix <TEXT>` | Trusted caller-supplied text placed verbatim at the start of the generated PR body. The model cannot edit it. Intended for stable orchestrator markers such as `<!-- my-orchestrator:key=… -->`; do not pass untrusted model output. |
| `--draft` | Open the pull request as a draft. |
| `--deliver <MODE>` | `pr` \| `branch` \| `none`. Defaults to `pr` with a target branch, else `branch`. Pull-request delivery selects GitHub for `github.com` origins and Azure DevOps for `dev.azure.com`, `ssh.dev.azure.com`, and `*.visualstudio.com` origins. GitHub requires an authenticated `gh` CLI; Azure DevOps requires the `azure-devops` extension for `az` plus `az login` or `AZURE_DEVOPS_EXT_PAT`. Set `CAR_CODER_FORGE=github` or `CAR_CODER_FORGE=azure-devops` for a self-hosted or otherwise unrecognized origin; an unknown origin fails before the delivery commit or push and names that override. GitLab, Bitbucket, and other forges are not supported. Use `branch` when an external orchestrator will open the review artifact. `branch` publishes a clean worktree whose HEAD is ahead of the base as a re-delivery, the same as `pr`; it fails only when the base already contains HEAD. |
| `--model <ID>` | Pin the inference model. The pin governs every contract-derivation lane, and an unparseable-reply retry re-asks that model instead of rotating away from it. |
| `--auditor-model <ID>` | Pin the independent audit model for this run. The configured selection applies when this flag is omitted. |
| `--max-iterations <N>` | Cap on contract-evaluation rounds per native loop invocation. Zero selects 30 rounds. Omitting the flag uses `default_max_iterations` from `~/.car/coder.toml`, then zero. Exhaustion is persisted as `failure_kind: "budget_exhausted"` and names the used iterations and cap. |
| `--max-session-wall-secs <N>` | Optional explicit operator cap on the baseline, loop, runtime re-run, and independent verification (a verifier still running at the cap is stopped). The default is unbounded (`max_session_wall_secs` unset or `0`). Exhaustion is persisted as `failure_kind: "budget_exhausted"` and names elapsed time and cap. |
| `--max-check-timeout-secs <N>` | Optional explicit operator ceiling for **one** contract check. The default is unbounded (`max_check_timeout_secs` unset). A check that reaches the cap is killed and judged red. The model's own `shell` tool keeps its separate ceiling regardless. |
| `--silence-window-secs <N>` | Stop the run when nothing makes progress for this many seconds. Default `900`; `0` disables it; a value from `1` to `29` is raised to the `30` second floor with a warning, because sandboxed start-up can take about 5 s under load. A silent check is killed and judged red. A silent session ends `stalled`; an external or foreman CLI that streams output for one window without changing its pinned worktree ends `no_progress`. Streamed lines alone are not progress. |
| `--workspace-dir <PATH>` | Stable per-goal workspace. Reused when it is already a worktree of this repo. |
| `--keep-workspace` | Keep the workspace on any non-zero exit, and on a green `--deliver none` run. A deadline-starved post-loop gate is always retained because the loop already verified that tree green; a stalled run is always retained for diagnosis. Native no-progress and iteration stops retain worktrees containing unfinished changes even without this flag. |
| `--transcript <PATH>` | Mirror the JSONL stream to a file. A path that cannot be created or opened is a `config_error` refusal before any spend — never a silent downgrade to no transcript. |
| `--json` | Emit the JSONL stream on stdout, one compact object per line. |
| `--local-only` | Run on local models only, for a caller nobody is watching. Every remote dispatch is refused (`remote_in_local_only_scope`, and `remote_in_local_worker` from the restricted engine), routing chooses among on-device models, and `auditor_model = "auto"` picks the largest local text model from a vendor other than the builder's. Nothing is spent. |

The session and check clocks have no finite default. External-agent invocations likewise have no default wall-clock
stop; the silence watchdog and no-progress rule govern them unless an explicit
session cap supplies the remaining timeout. An explicit cap remains
authoritative. Separately,
`no_progress_turn_limit` defaults to `30`: that many agent turns whose actions
change nothing trigger grading. If checks remain red, the run ends with
`failure_kind: "no_progress"`. Set the limit to `0`
to disable this turn limit. The native iteration cap and repeated-failure
guard still apply. An unchanged candidate that fails identically for three
rounds without successful tools or six rounds even with successful tools
ends as `no_progress`. If the build governor refused every failing check for
a reason other than disk space, the stop reports `infra_setup` instead. Both stops retain unfinished work
for review. The guard compares failing names, commands, exit codes
and failure lines after grading (the output tail when no line reports a
failure). It ignores detail that changes on every run, such as elapsed times,
thread ids and temporary folder names. Timeouts, missing exits and unknown worktree
states break the streak, as does new operator guidance. Within a round, 30
tool turns with unknown worktree state force grading. A confirmed new state
resets that counter. External and foreman engines instead compare
the worker's Git status-plus-diff fingerprint at most every five seconds. A
streamed line does not count as progress; a worktree change does. Output inside
the silence window that just elapsed ends `no_progress`; no output inside that
window ends `stalled`, even if an older line preceded it. A silent command that
Claude Code or Codex runs, such as a long test, gets up to two more windows on
macOS and Linux while it keeps using CPU (at least 1% of the window); any change
to the worktree or build folder starts that count again. The engine's own CPU
never counts. A command still using CPU after the third window is stopped, and
the reason says it changed nothing for that long. Setting
`silence_window_secs` to `0` disables both outcomes. A
non-JSON run prints its terminal label and reason to stderr; `run_end` carries
the same reason and retained workspace path.

While `car code` waits on the daemon, it prints a line to stderr every 30
seconds, for example `still waiting: enumerating for 2m10s (this wait 5m02s)`:
the phase (the request it is waiting on, then each state the session moves
to), how long that phase and the whole wait have run. When the daemon has sent
nothing at all for 45 seconds the line adds `the CAR service has not answered
for <time>, still waiting`. None of this ends the wait or claims that work
moved: the daemon's silence and no-progress rules above end stalled work, never
a client clock. While it watches a session, `car code` also reads the session's
recorded state once a minute, so a session that ended without its event
reaching the CLI is reported once the daemon answers that read, normally
within a minute. One read is outstanding at a time, and an unanswered one
holds nothing: the session's events, Ctrl-C and the keepalive are handled
while it is out.

With red checks, a headless native session keeps iterating until it succeeds or
ends through `NoProgress` (the idle-iteration guard or session no-progress turn
guard), the silence watchdog, cancellation, or a genuine infrastructure,
authentication, or configuration failure. A repeated-read trip ends only that
attempt. If the worker itself reports an execution error, the session records
`failure_kind: "error"` with that text followed by the final red-check summary.

Output from a command the native builder runs through its own `shell` tool, and
from the verifier's `shell` probes and `run_check` runs, keeps the session
alive the same way contract-check output does: each chunk resets the silence
window, so a fifteen-minute build that prints throughout is never killed as
silent. A command that stops printing for a full window is still killed and the
session still ends `stalled`. That output is liveness only. It never counts as
a worktree change, so a builder that prints on every turn but changes nothing
still ends `no_progress` at `no_progress_turn_limit`.

A silent command whose processes keep using CPU also counts as alive on macOS
and Linux, so a long quiet compile is not killed. For a contract check, from
the builder or the verifier's `run_check`, CPU use counts only when the same
silence window also shows the check's processes writing files. A check that
only spins on the CPU, writing nothing and printing nothing for a full window,
is killed as no progress and judged red, and its output says it used CPU but
wrote no files. If CAR cannot read a live process's write counters, it does not
treat that as proof of no writes, and CPU use alone keeps the check alive for
that window. A check that keeps printing or keeps writing is outside this rule
and still runs until it ends, times out, or is cancelled.

A contract check whose command exits while a process it started still holds
its output open, such as a background server or a process that left its
process group, fails even when the command exits 0. CAR waits 2 seconds for
that output, then kills the remaining processes, and the check's output says a
descendant process still held its output open.

## Exit codes

| Code | Meaning | What an orchestrator should do |
|---|---|---|
| `0` | The task completed successfully. | `verified` means checks passed with delivery disabled. `delivered` means a branch or PR is ready. `reported` means CAR accepted a no-change conclusion. |
| `1` | Work not done: the contract stayed red, a cap was exhausted, the session stalled, or the no-progress rule fired. | Read the terminal class and persisted `failure_kind`. `car code` and `car agent new` also exit `1` when the task is stopped from another window, the CAR app or another command while they wait for it. A `stalled` run keeps its workspace for diagnosis; `budget_exhausted` names usage and cap; `no_progress` names either the native turn or repeated-failure limit or the external unchanged-chatter window. |
| `2` | Retriable infrastructure, **or** an already-satisfied request. | Read `failure_class`: requeue infrastructure; do not retry `already_satisfied`. |
| `3` | Non-retryable — bad invocation, unusable contract, missing credential, a vacuous contract, **or** a no-change finding that needs a human this command cannot reach. | Park it and quote the failure class. For `finding_needs_review`, a person reads the finding; re-running changes nothing. |
| `130` / `143` / `129` | A prompt was interrupted — Ctrl-C, or Escape or Ctrl-D at a terminal (`130`), SIGTERM (`143`) or SIGHUP (`129`) — and the session was cancelled, with unfinished work retained. The same codes `car do` uses. `car code` and `car agent new` also exit `130` on Ctrl-C while CAR works on the task: they ask CAR to cancel it and print what CAR answered. If CAR does not confirm within 5 seconds, they say the task may still be running. A second Ctrl-C exits without waiting. | Not done and not a failure of the task: the operator or the system stopped it. Re-run only if the stop was not intended. |

`run_end.failure_class` ∈ `none` · `contract_not_green` · `delivery_failed` ·
`task_max_turns` · `session_wall_exhausted` · `stalled` · `no_progress` · `infra_setup` · `infra_inference` ·
`config_error` · `already_satisfied` · `car_bug` · `finding_needs_review`.

| Persisted `failure_kind` | Trigger | Exit |
|---|---|---|
| `budget_exhausted` | The iteration cap or an explicit session-wall cap is exhausted. The reason names elapsed/used and cap. | `1` |
| `stalled` | No runtime-owned progress for `silence_window_secs`, with no streamed external output during the window; the reason names the check, tool, model call, or runtime step. | `1` |
| `no_progress` | Native: the unchanged-turn or repeated-failure limit is reached. External/foreman: the silence window that just elapsed contains streamed output but no worktree fingerprint change. | `1` |
| `already_satisfied` | The repaired derived contract's ordinary checks all pass on untouched code. The session is `abandoned`; every passing check is named in `run_end.error`. | `2` |

## When the right answer is to change nothing

A session that investigates correctly and concludes no code should change used
to have nowhere to land: the only non-failure terminal required a diff that
turned a contract green, so restraint scored as a loss and an orchestrator
branching on exit codes was told to retry a task that was answered the first
time. That pressure is worst exactly where restraint matters most.

The model can now call **`report_no_change`** with a `kind`
(`premise_wrong` · `deliberate_behavior` · `non_code_decision`), a `summary` and
`evidence`. This is a **nomination, not a verdict** — the tool cannot set a
terminal state. The runtime judges it against facts it collected itself, and
almost every branch of that judgement is a refusal:

- **A session that ever edited is ineligible**, and reverting does not restore
  eligibility. Mutation history is monotonic, deliberately: otherwise "try, fail,
  revert, declare the premise wrong, exit 0" is a laundry for any hard task. A
  `shell` call is judged by effect — the worktree is fingerprinted either side —
  so investigating with grep, builds and tests costs nothing, while a shell that
  actually writes disqualifies the session exactly as `edit_file` would.
- **The worktree must be pristine right now**, and if git cannot answer, that is
  not a clean bill of health.
- **The baseline must have completed.** A run the session clock cut short is not
  evidence of anything.

Only one path terminates without a human, and every conjunct is load-bearing:
the kind is `premise_wrong`, **every** check of the contract passed against the
untouched baseline, **and** the contract is trusted. Then the run ends
`status: "reported"`, exit 0.

**Trusted** means the bytes came from somewhere other than this session's model
— `--contract-file`, a human-confirmed contract, or a runtime-generated
reproduction. A contract the model derived itself is never trusted at any tier,
because a model citing its own checks as proof it need not work is precisely the
escape hatch this gate exists to close. That is also why an issue body cannot
mint one: on a public tracker it is attacker-controlled text.

Everything else — both judgement-shaped kinds, and `premise_wrong` without a
trusted green baseline — is recorded and routed to a person. Headless, that is
`finding_needs_review` at **exit 3**, never exit 0: a pending approval is not a
verified result.

`delivery_failed` and `contract_not_green` are **distinct and never conflated**:
a green contract whose push was rejected reports `delivery_failed`, and under
`--keep-workspace` reports `workspace_kept: true`, so the next round re-delivers
the same work instead of redoing it. Without `--keep-workspace` the worktree is
reaped and the next round redoes the session.

### A starved gate is not a red contract

When an operator sets a session wall-clock cap, that clock is never allowed to
interrupt an iteration mid-flight, so the loop can finish *just past* its ceiling: the last round is admitted at
t=3580, returns green at t=3720, and the runtime's own contract re-run then
starts with zero budget left. Each check's `timeout_secs` is clamped to what
remains, floored at one second, so a `cargo test` check is killed after a second
through no fault of the change.

That is a run that ran out of time, not a change that failed. When **every**
failing check in the runtime's re-run was killed by the session clock — each one
reporting `timed_out: true` *and* `deadline_clamped: true` — the run reports
`failure_class: "session_wall_exhausted"`, preceded by a `budget_exhausted`
event naming the mechanism. It never reports `contract_not_green`. Nothing is
delivered either: the gate produced no green, and the loop's own results are
advisory by design.

The rule is **all**, not **any**. A check that exited non-zero inside its own
timeout is a genuine red verdict and keeps the run on `contract_not_green`
however many of its siblings the clock starved — otherwise one starved check
would launder a real failure into a budget excuse. A check that blew its *own*
`timeout_secs` (`timed_out: true`, `deadline_clamped: false`) is likewise a real
red: a hang is a defect.

"Its own timeout" means the **effective** ceiling. A check's explicit
`timeout_secs` is further clamped by `max_check_timeout_secs` only when the
operator sets that optional flag/config key. With both omitted, the check has no
total-duration ceiling; the `900`-second silence watchdog is the default guard
against a genuine hang. A check that declares `timeout_secs: 900` therefore gets
its full declared duration unless an explicit check or session cap is lower.
The model's own `shell` tool keeps its separate ceiling regardless.

The reclassification also yields to the loop's own verdict. If the loop itself
ended on a named machinery or configuration fault — an exhausted inference retry
chain (`infra_inference`, exit 2) or an expired token (`config_error`, exit 3) —
that class stands even though the gate that followed it was equally starved.
Only a loop that reached no verdict of its own, or one purely about the work
being red, can be reclassified as `session_wall_exhausted`. A missing credential
must not surface as a budget problem: for these two failure classes, exit 2
still means requeue and exit 3 still means park it.

The workspace is retained on this path even without `--keep-workspace`, and
`run_end` reports `workspace_kept: true` plus its `workspace_path`. The loop had
already verified that tree green; deleting it because the runtime exhausted the
budget for its own second verdict would destroy finished work. This is the one
exception to the flag's ordinary failure-retention policy.

A missing GitHub or Azure DevOps credential is **not** a `delivery_failed`, and neither is
either delivery-head refusal — an ambiguous head, or a closed pull request into
this round's base (see Delivery semantics ▸ 2). All are checked before any work,
so nothing has been coded and no workspace exists; all report `config_error`
(still exit 3). The `delivery_failed` playbook — "green work
exists on disk, retry the delivery only" — has nothing to act on here. The
`delivery_failed` event that precedes either still carries
`stage: "preflight"`. A forge's pull-request listing that *fails* at the
preflight is not a refusal: only a positive answer parks a run, so the round
proceeds and delivery reports the listing failure as `stage: "pr", retriable: true`
if it persists.

## Check evidence

For an artifact verdict, the verifier must read a produced document in full
with `read_file` before grading it `PASS`. A single read with `offset: 0`
and `limit: 100` covers a three-line document. For a longer document, retry
from the beginning with a limit at least as large as the reported line count,
or omit both fields. A truncated result cannot establish a full read.

The approved check must identify one changed document by a literal path.
For example, `grep -Fx ready README.md` requires a full read of `README.md`.
Reading a different changed file gives no credit. Pipelines, scripts and
checks with multiple file operands leave the target unresolved. Without a
contract, the verifier can use a single changed document only when there is
one artifact outcome. A source file under `docs/` does not qualify by location
alone. If the target is unresolved, grade the outcome `UNPROVEN` and specify
the missing evidence as a manual prerequisite.

Every contract evaluation writes check output beneath
`<state dir>/<session-id>/evidence/<evaluation-n>/<check-name>/`: `stdout.txt`,
`stderr.txt`, `result.json`, and any artifact the check writes through
`$CAR_CHECK_EVIDENCE_DIR`. While a verifier `run_check` or shell probe is
running, the daemon observes `fleet.build_job` submissions targeting that
probe's worktree in memory and classifies each reply as `executed` (with
`exit_code` and `success`), `not_executed` (a busy worker that never started
it, with `reason`), or `unknown` (no result came back, including a placement
refusal, with the daemon's error as `reason`). The verifier reads only those
daemon-observed records—never files in the check-writable evidence directory—so
checked code cannot forge an unrun-job disposition. When a verifier `run_check`
or shell probe exits non-zero, a daemon-observed fleet job is `not_executed` or
`unknown`, and no observed job executed and failed, the round ends as
Infrastructure instead of grading the check. A shell probe whose command plainly
starts a fleet job (`car fleet test`, `build`, `check` or `clippy`) never gets
that far: it is refused before it runs, the round goes on, and the verifier is
told to use `run_check` where that can run. Each check also receives a pre-created `tmp/` below
that directory as `CAR_CHECK_TMPDIR`. On macOS, the runtime's write-protected
PATH shim redirects implicit-template `mktemp` calls there while leaving host
`TMPDIR` unchanged for daemon discovery; nested scripts inherit the PATH and
receive the same behavior. Other POSIX platforms retain the top-level shell
prelude. Scratch output is retained, capped, and scrubbed
with the rest of the check evidence. Evaluation numbers cover the
baseline, each repair round, and the final gate in order. Text evidence uses the feedback-bundle
redaction scrub up to 64 MiB per file; any larger stream or text artifact is replaced
with a placeholder instead of being retained unredacted, while a larger binary
artifact is kept as it always was. `output_tail` keeps
its type and size bound but is redacted with the same scrub before it is emitted
or persisted. Credential redaction also catches a value split across the two
streams in either direction. A stream cut off before a value finished (by a
timeout, a size cap, or a read error) also has a trailing start of a resolved
value, at least 4 bytes long, replaced with the marker.

When a check fails, the builder's repair feedback carries `output_tail`. If the
tail was cut and the saved output holds failure verdict lines the tail lost
(test names, panics, assertions), the feedback lists those first: at most 3 KiB,
400 characters a line, redacted the same way, with a count of any left out. The
native builder is also told where `stdout.txt` and `stderr.txt` are. An external
engine is not, because its own sandbox may not let it read them. Output with no
recognised failure line is shown as the tail alone.

`car coder-ab rescore` captures each check's stdout and stderr as they arrive.
A check that times out keeps the redacted output it printed before its deadline
instead of recording empty streams. Once the check exits, or is killed at its
deadline, output is collected for at most 5 more seconds. A background process
the check left holding a pipe cannot stall the re-score, and a clean exit never
waits out the check's timeout. Each stream keeps at most 64 MiB, and the rest is
drained and discarded. A plain `output_contains` marker is still looked for in
everything the check printed, so a marker past 64 MiB passes; `$exact:` and
`$json:` assertions are graded on the kept output, as the session grades them.
A note at the end of the stream records a truncation, a read error, or that
collection stopped while a process still held the stream.

Before a contract check runs, CAR lexically checks redirections, `tee`,
`-o`/`--output`/`--out`/`--output-file`/`--path` values, and `cp`/`mv`/`install`
destinations. A redirection does not hide a destination wherever it sits in the
command (before the verb, between operands, or after them, including here-docs,
`2>&1`, `&>`, `>|`, and bash's `>&file`, which is itself checked as a target),
and a command substitution among the operands counts as one operand. Any `case`
word inside a command substitution is refused, even as an argument, and so is a
comment or here-doc inside one, or a substitution that is never closed. A
command is judged past carriers such as `env`, `timeout`, `sudo`, and `cmd /c`;
a `-t`/`--target-directory` value, or any abbreviation GNU accepts such as
`--target`, is the destination; and a comment's words are not operands. A
construct whose command is decided at run time is refused by name: `eval`, an
alias definition or `shopt -s expand_aliases`, a shell function definition, and
a write verb behind `xargs` or `find -exec`/`-execdir`/`-ok`/`-okdir` (`xargs
grep` and `find -exec cat` still run). A target that is exactly one `$(mktemp)`
or `$(mktemp -d)` substitution is admitted by the same rule `cd "$(mktemp -d)"`
uses, only in the top-level check shell; a nested `sh -c` does not get the
scratch-root shim, so its mktemp writes are denied. A here-doc body never moves
the directory later writes are judged in, and it is judged as a program of its
own, since a shell may run it (`sh <<EOF`). A body whose delimiter is unquoted
and that holds `$(…)` or a backtick substitution is refused (quote the
delimiter, `<<'EOF'`), and so is a here-doc missing its delimiter line or whose
delimiter holds `$`, a backtick or a parenthesis. A body line ending in `\`
under an unquoted delimiter is refused too, since the shell joins it with the
next line, a delimiter line included, and so is a here-doc piped into a command
that changes directory or starts a shell or interpreter (give the shell the
here-doc directly, `sh <<'EOF'`). A POSIX check holding a carriage return is
refused: save it with Unix line endings. A `cd` can fail and leave the shell
where it was, so a write is judged from every directory the shell may be in: a
command chained with `&&` after a `cd` is judged from the `cd`'s target alone,
and once the check holds an `||` or a negated `cd`, not even that. A write
target or `cd` operand holding any `$` other than the runtime roots above,
including a positional or special parameter such as `$1`, `$@` or `$?`, is
judged as an unknown variable. A check that sets CDPATH, `DIRSTACK`, `BASHOPTS`
or `SHELLOPTS` (by assignment, as an `export`, `unset`, `read`, `printf -v`,
`for` or zsh `set -A` name, or through `${NAME:=…}` or zsh's `${NAME::=…}`), or
a shell option that changes how `cd` works (such as `autocd`, `cdable_vars` or
`chase_links`, in any case and spelling, through `set -o`, a shell's `-o`/`-O`
or long flag, or zsh's `options`), however it is quoted, or that runs `trap`,
`shopt` or `setopt`, is refused, since each can move a later `cd`; a check that
only mentions one of those words (`cargo test cdpath`) still runs; so is a
variable name built at run time where `export`, `declare`, `env`, `read` or
`printf -v` takes one, and a `cd` or `pushd` with more than one operand or a
directory-stack index, `pushd -n`, a `popd` with an operand, and `dirs` with
one. `set -e`, `set -u`, `set -x` and `set -o pipefail` still run. On Windows
cmd has no here-docs, so every line there is a command, and an apostrophe is
read both as ordinary text (cmd's reading, where a `>` between apostrophes is
still a redirection) and as a quote (the reading of a program cmd starts, such
as `bash` or `sed`): a check is refused if either reading refuses it. A Windows
check holding `^`, cmd's escape character, or a `\"` inside double quotes, where
cmd ends the string, is refused. cmd also expands `%NAME%` and `!NAME!` before
it reads redirections, so a check there refuses any variable reference other
than the runtime roots above, `%CD%`, the OS paths `%SystemRoot%`, `%windir%`
and `%SystemDrive%`, and `%INTERCEPTOR_GROUP%`, `%HOME%`, `%USERPROFILE%`,
`%RUSTUP_HOME%` and `%CARGO_HOME%`, whose values the check's author does not
control, and refuses a `set` of one of those names, whose value it trusts to be
a path. The check inspects the command's text and does not follow a program
handed to an interpreter: a script piped or redirected into a shell, a script
file it runs, or an inline `-c`/`-e` program.

The check denies targets outside the worktree (or its baseline copy) and
the check's evidence directory, then records the denial as the failed check and
in `stderr.txt`. `/dev/null`, `/dev/stdout`, `/dev/stderr`, `/dev/tty`, and paths
under `$CAR_CHECK_EVIDENCE_DIR`, `$CAR_CHECK_TMPDIR`, or `$CAR_HOME` are
allowed. A write through `$TMPDIR` is denied because it names the host temp
directory, outside the worktree and evidence roots. A variable assigned
directly from `$(mktemp)`, `$(mktemp -d)`, or the equivalent backtick form is
treated as contained for writes to the variable itself (and descendants for
`-d`), only in the top-level check shell; a nested `sh -c` does not get the
scratch-root shim, so its mktemp writes are denied. An explicit outside template such as `mktemp /tmp/x.XXXX`, an explicit
`/tmp/x`, `$HOME/x`, `../x`, or `/etc/x` remains denied. On Windows, where a
check runs under `cmd /C`, the inspector also checks `copy`/`move`/`xcopy`/
`robocopy`/`md`/`mklink` destinations and robocopy's `/LOG:` and `/UNILOG:`
files. A target that cmd would rewrite before the write happens is refused: an
unresolved `%NAME%` (including one whose closing `%` is later on the line), a
`for` loop variable such as `%~i`, or a delayed-expansion `!NAME!`.
`%CAR_CHECK_EVIDENCE_DIR%`, `%CAR_CHECK_TMPDIR%`, and `%CAR_HOME%` match in any
letter case, and a leading `%CD%` resolves against the check's current
directory, which `cd` and `chdir` update. The same inspector and
representative baseline/evidence context run during contract admission, so a
denied model proposal enters repair before review; a still-denied check is kept
under Not verified and removed before baseline. This checks those recognizable
shell patterns; it is not a sandbox.

In any builder coder shell command, whether from the model or a contract check, every
`interceptor` browser verb must carry exactly one literal
`--context interceptor-test`. Verifier shells instead require a dedicated verifier
context (`--context interceptor-verify`, or per-session `--context interceptor-verify-<id>`),
and refuse `--context interceptor-test` so browser-backed verifier walks are isolated from
builder browser state; builder shells refuse verifier contexts for the same reason. A missing
`--context` is denied because Interceptor auto-routes it to whichever single profile remains,
which may be the operator's own. Any other value, and any environment-variable or command
indirection, is denied too. Page PASS grading rejects browser walk probes that did not target
the verifier's assigned context. Checks therefore drive isolated profiles rather than the
operator profile. `interceptor --version`, `status`,
`help`, and CarHost `macos` window automation such as
`interceptor macos trust --no-prompt` remain available without a context. If
Interceptor is not running, the check fails with Interceptor's own error in
`stderr.txt`.

The same `INTERCEPTOR_GROUP=cc-<session-id-prefix>` is injected into every
model-facing `shell` command in the session, not only runtime-owned contract
checks. Labels keep at most 24 valid session-id characters and hash short or
otherwise unusable ids, so they remain stable and never exceed Interceptor's
32-character limit. A bare executor created without session context injects no
group.

After every baseline, repair-round, and final evaluation pass whose contract
contains an Interceptor command, `car code-task` starts a detached cleanup task
that runs
`interceptor group close cc-<session-id-prefix> --context interceptor-test`.
The evaluation returns as soon as its results exist; it never awaits cleanup.
The same detached, 15-second-bounded cleanup starts once more after a daemon or
`car code-task` session has durably entered merged/delivered, reported, failed,
abandoned/cancelled, or stalled; restart adoption persists the orphan's failed
state before starting its one cleanup. Session-end cleanup is skipped only when
the contract has no Interceptor check and no model shell invoked Interceptor.
Cleanup never changes an evaluation verdict or terminal state. The JSONL stream records
`interceptor_group_close {group, success, detail, trigger}` with `trigger` set
to `contract_pass` or `session_end`; `success: false` carries the redacted
spawn, timeout, or non-zero-exit failure. At process exit, `car code-task`
waits at most two seconds total for unfinished cleanup tasks. It then exits
without killing a still-running Interceptor child and appends a journal-only
close event with `success: false` and `detail: "not awaited at exit"`; the child
can finish independently.

If a check's latest output says Cargo is `Blocking waiting for file lock`, or
says it is `waiting for` or `waiting on` the build lock, CAR appends
`[runtime] still waiting on the build lock (Ns)` every third of the silence
window and counts that line as progress. The silence watchdog therefore leaves
a check queued behind another build running, while the check's own timeout
still applies.

At every terminal outcome, `car code-task` writes `Evidence: <session evidence
dir>` to stderr. If the directory exceeds 1 GiB it also writes one
`warning: evidence directory is <human size> (over 1 GiB): <dir>` line without
changing state or exit code. It then writes `rerun <check-name>:
<copy-pasteable shell line>` for every failed check in the latest evaluation.
Those lines restore the recorded working directory and CAR-injected
environment, including the check's `CAR_CHECK_TMPDIR`, isolated `CAR_HOME`, and
exact effective `PATH` before invoking the command, so tool resolution
matches the original check. A sandboxed result includes the complete
`sandbox-exec` or `unshare` wrapper, so the copied line reproduces the network
posture that produced the evidence. Approved and unavailable results print the
plain shell invocation. They stay on stderr, so `--json` stdout remains a
JSONL event stream. The board, CarHost, and ledger link the same proof by
session id at `<state dir>/<session-id>/evidence`, outside the disposable
worktree so successful cleanup does not remove it.

## The event stream

One compact JSON object per line on stdout under `--json`, **flushed per line**,
so a `SIGKILL` leaves a parseable partial stream. Every line has a `type`, and a
consumer must tolerate types it does not know.

```jsonc
{"type":"target_merge","branch":"goalpool/g_1","action":"merged","policy":"merge","commit":"…"}
{"type":"base_merge","base":"main","action":"already_current","policy":"merge"}
{"type":"run_start","repo":"…","target_branch":"…","worktree":"…","workspace_reused":false,
 "model":"…","outcomes_path":"…/coder-….outcomes.md","contract_checks":7,"contract_supplied":true,"max_iterations":0,
 "max_session_wall_secs":0,"max_check_timeout_secs":null,"silence_window_secs":900,"deliver":"pr",
 "base_branch":"main","draft":true,
 "base_merge":"already_current","target_merge":"merged"}
{"type":"contract_baseline","gates_nothing":false,"workspace_reused":false,
 "carries_prior_work":false,"results":[{"name":"build","command":"cargo build",…}]}
{"type":"outcomes_step","step":"enumerate","group":"page","phase":"finished",
 "outcomes":3,"detail":null}
{"type":"outcomes_step","step":"baseline_repair","group":null,"phase":"finished",
 "outcomes":3,"detail":"repaired_with_failing_check"}
{"type":"outcome_dropped","kept":"…","dropped":"…","group":"page","reason":"…"}
{"type":"outcomes_written","path":"…/coder-….outcomes.md",
 "groups":[{"group":"page","outcomes":3},{"group":"artifact","outcomes":2}]}
{"type":"iteration_start","n":1}
{"type":"spend","phase":"contract","cost_usd":0.0143,"cumulative_usd":0.0143}
{"type":"check_started","name":"build"}
{"type":"check_completed","name":"build","command":"cargo build","started_at":1781234559,
 "passed":true,"exit_code":0,"duration_ms":8123,"output_tail":"…","timed_out":false,
 "deadline_clamped":false,"credentials_allowed":false,"network_isolation":"sandboxed",
 "evidence_dir":"/…/evidence/1/build",
 "evidence_files":["/…/evidence/1/build/result.json","/…/evidence/1/build/stderr.txt","/…/evidence/1/build/stdout.txt"],
 "env":{"CAR_CHECK_EVIDENCE_DIR":"/…/evidence/1/build","CAR_CHECK_TMPDIR":"/…/evidence/1/build/tmp","CAR_HOME":"/…/evidence/1/build/car-home","GGML_CCACHE":"OFF","PATH":"/…","PYTHONDONTWRITEBYTECODE":"1"},
 "cwd":"/…/worktree"}
{"type":"interceptor_group_close","group":"cc-coder-…","success":true,"detail":"closed","trigger":"contract_pass"}
{"type":"provider_error","status":429,"retry_after_ms":60000,"message":"…"}
{"type":"delivery_rule_checks","results":[{"name":"fragment","command":"test -f changelog.d/example.md","status":"failed","exit_code":1,"evidence_dir":"/…/evidence/4/fragment"}]}
{"type":"contract_evaluated","passed":true,"by":"runtime","iteration":3,"results":[…]}
{"type":"delivery_started","branch":"goalpool/g_1","draft":true,"base":"main"}
{"type":"artifact_excluded","path":"car_runtime/car_runtime.abi3.so","reason":"compiled_binary","size_bytes":127926272}
{"type":"delivery_completed","branch":"…","commit":"abc1234","pushed":true,"pr_number":123,
 "pr_url":"…","pr_action":"opened","draft":true,"body_names_commit":true,
 "excluded_artifacts":[{"path":"car_runtime/car_runtime.abi3.so","reason":"compiled_binary","size_bytes":127926272}]}
{"type":"delivery_failed","reason":"…","retriable":true,"stage":"push"}
{"type":"budget_exhausted","reason":"explicit session cap exhausted: elapsed 1800s of 1800s","elapsed_secs":1800,"iterations":5}
{"type":"auth_required","message":"…"}
{"type":"error","message":"…"}
{"type":"run_end","status":"delivered","failure_class":"none","iterations":3,"cost_usd":0.0421,
 "contract_cost_usd":0.0143,"contract_billing":"metered",
 "workspace_path":"…","workspace_kept":false,"branch":"…","commit":"…","pr_number":123,
 "pr_url":"…","delivered":true,"excluded_artifacts":[{"path":"car_runtime/car_runtime.abi3.so","reason":"compiled_binary","size_bytes":127926272}],"error":null}
```

`contract_baseline.results` contains full `CheckResult` objects, not the former
`{name, passed, exit_code}` projection, so its command, evidence, environment,
and working-directory fields match later check events and the persisted session.

`run_start.outcomes_path` names the outcomes file written for both derived and
`--contract-file` contracts. `spend.phase` is `contract` or `work`, so callers
can separate contract derivation from the coding loop. `run_end.cost_usd` is
the total reported spend; `run_end.contract_cost_usd` is its optional
contract-derivation subtotal. `run_end.contract_billing` is `"metered"`,
`"subscription"`, `"unknown"`, or `null` when no derivation call ran. Any
subscription call makes the aggregate `subscription`; otherwise any
unpriceable call makes it `unknown`; otherwise it is `metered`. Dollar totals
sum only metered calls, so mixed derivation can retain a metered subtotal
without fabricating a price for subscription or unknown calls.
`outcomes_step` reports fan-out, critic, merge, and all-green baseline-repair
progress; nullable `group`, `outcomes`, and `detail` fields apply only to steps
that have those values.
`outcome_dropped` records a duplicate or contradiction removed by the merge,
and `outcomes_written` names the artifact plus the outcome count by group. An
enumerator or critic call that stays silent past the session's effective
`silence_window_secs` counts as a failed attempt; `0` disables that per-call
limit. The completeness critic is retried once; a second failure stops
derivation as an infrastructure failure rather than proposing a contract that
skipped its completeness review.

`run_end.status` ∈ `verified` · `delivered` · `reported` · `needs_review` · `contract_failed`
· `abandoned` · `failed`. A request that does not say what should change or
how anyone would see it ends as `abandoned` with `failure_class: "config_error"`
and exit 3; its `run_end.error` asks for the missing observable change.
An authored request whose checks all still pass after baseline repair also ends
`abandoned`, but with `failure_class: "already_satisfied"` and exit 2; its
error names every passing check and ends `Nothing to change.`

With `--deliver none`, a successful edit ends with `status: "verified"`,
`delivered: false` and no branch, commit or PR. Older versions used
`status: "delivered"` even when delivery was disabled. Check the `delivered`
boolean when counting actual deliveries across versions.

The session lifecycle retains the legacy `merged` state for compatibility.
Read `result_delivery` for the recorded action (`none`, `checkout`, `branch`
or `pr`). A missing value leaves the delivery unknown. Neither the state nor a
PR link proves a merge into the base branch.

`budget_exhausted`, `stalled`, `no_progress`, and `auth_required` are the
persisted failure kinds an orchestrator most often acts on: an explicit cap, a
silent phase, unchanged native turns or unchanged external chatter, or a missing
credential. `error` carries a mid-run loop error that did not end the run.

## The cross-vendor audit

Before anything is delivered, a model from a different vendor than the builder
reads the verified work and may raise findings. When charges are allowed, the preferred auditor is Kimi K3
through OpenRouter (`openrouter/moonshotai/kimi-k3`), so the CAR daemon needs
`OPENROUTER_API_KEY` in its own environment. With no OpenRouter or Google key,
an operator signed in to Parslee (`car auth login`) is audited through a
Parslee route whose upstream vendor the catalog records —
`parslee/openrouter/frontier-general` (GPT-5.4) for an Anthropic builder,
`parslee/openrouter/frontier-multimodal` (Gemini 3.1 Pro) for an OpenAI one.
What must differ from every writer's vendor is that upstream vendor, not Parslee. The
Parslee capability routes (`parslee/reasoning`, `parslee/advisor`,
`parslee/fast`) cannot be auditors: the gateway chooses what serves them, so
the catalog records no vendor for them and naming one is refused with that
reason. (A builder running on one of those routes is placed as OpenAI by
assumption, since that is what they have served.) Without an eligible auditor
the run is refused, and the refusal names
`OPENROUTER_API_KEY` and the Parslee sign-in. Anthropic models are never used
as the auditor, whether through an Anthropic API key, OpenRouter, a Parslee
alias, or a Claude subscription, and naming one in `auditor_model` in
`~/.car/coder.toml` is refused. Automatic selection uses local models only for local-only runs. You can
also name a local model in `auditor_model`. The full selection rules are under
`auditor_model` in `docs/websocket-protocol.md`.

When a run requires no additional charge, automatic selection filters out
charged and unpriced auditors before dispatch, keeping the existing order among
eligible no-charge routes. If only charged or unpriced candidates remain, the
refusal explains the no-charge requirement instead of suggesting a missing key.
An explicit auditor pin is not replaced or exempted from the spend check, and
local-only runs keep their local-only selection rules.

If a provider refuses the automatically chosen model or OpenRouter reports
it is unavailable, CAR immediately tries the next eligible auditor under the
same spend check. CAR selects each candidate at most once. A data policy
restriction does not authorize a switch. Generic inference errors still stop
the audit after three failed attempts.
CAR doesn't ask again first. The next auditor uses a key you already configured
or, as a last option, a Parslee route. Parslee charges that usage to your
organization's shared dollar balance. A spent OpenRouter key limit, a rejected
key or a refusal with no known cause stops the audit and says so. No other
model is charged for it, and an auditor you named is never replaced.

If OpenRouter gives the auditor a retry time within the next minute, CAR
waits until then and tries the same model once more with the same evidence.
If the time has passed, CAR retries immediately. This also applies to a
pinned auditor. CAR keeps the passing checks and the same spending limits.
A rate limit with no retry time or a longer wait stops the audit. If the
retry fails, the audit stops without switching models.

This page covers `car code-task`, which always builds with CAR's own loop, so
its builder's vendor is the vendor of the model that loop ran. When the loop
ran models from more than one vendor, including in a repair round after a
failed check, none of those vendors may audit the change. Daemon sessions
started with `car code --engine external:<cli>` or `foreman:<cli>` have no
such model when CAR's loop wrote none of the change. The audit then takes the
vendor from what the CLI ran: the models Claude Code names in its stream, then
the `--model` pin (single-session runs only), then the vendor the CLI itself
runs, but only when it ran without its user's own configuration
(`--isolate-external-network` or a bound session). Codex's stream names no
model, so an unpinned Codex session that read `~/.codex/config.toml` is
refused. A distributed foreman run is refused because this host never sees
its fleet workers' streams. The full rules are under `auditor_model` in
`docs/websocket-protocol.md`.

The auditor is offered no tools: a reply that is only a tool call carries no
text. Its initial
payload includes each graded probe's exit code plus redacted, head-and-tail
capped stdout and stderr. The `start..delivered` diff is also capped and names
whether it is complete or truncated, along with the delivered and total byte
counts.

The reply may wrap its JSON in prose or Markdown fences. Only an object with a
`findings` field counts as an audit, and the last such object wins, so trailing
unrelated JSON such as `{"usage":123}` cannot replace the audit before it. A
reply with no such object is unusable and fails closed rather than passing as a
clean audit.

Audit findings are typed as `defect`, `challenge`, or `note`. A `defect`
contradicts a verdict and carries a confined reproduction command. A known
outcome id stays scoped to that outcome, and a recorded scoped probe id maps to
its outcome. A missing, unknown, or unscoped id instead creates the reserved
session grade `_audit_session`; the original id remains in the claim. A
non-zero reproduction makes the affected grade FAIL with that probe as its
reproducer. A missing reproduction, tool error, or exit zero makes it UNPROVEN
with a manual prerequisite. Session-level reproductions run as `_unscoped`
probes through the same confined shell. Legacy findings without `kind` are
defects when `reproduction` is non-empty after trimming and notes otherwise;
an explicit `kind: "note"` is always a note and its reproduction never runs.

A failing check can only be a FAIL's reproducer if some change the builder may
make could turn it green. A lone `grep`, `cmp` or `diff` whose every operand is
a file the contract protects, still byte-identical to its session-start
version, fails the same way whatever the builder does. CAR therefore refuses a
verifier FAIL that cites such a shell probe, and the refusal asks for a
reproducer the builder can satisfy, such as a check of a new test file. An
audit defect whose reproduction is such a command may still be real, for example
when the change renamed something a protected test uses, so it keeps blocking as
UNPROVEN until the person accepts it. Where a person approves the diff, CAR asks
them at once, naming the claim, the reproduction and the protected files. Their
`hold` moves the finding to the audit's `unresolved` items. `gate`, any other
answer, an agent's answer, no answer, a headless run and a run an agent started
all leave it blocking. CAR keeps each such finding apart from the grades, as
`verification.protected_findings`, because a grade holds one verdict per
outcome. The next round runs its reproduction again before anything else, and
the run ends, naming the claim and the files, unless that run passes or the
person holds that claim. Fixing another finding on the same outcome, a later
audit that does not repeat it, and the builder's `cannot_show_here` do not
clear it. A prior UNPROVEN probe of that
kind is not turned into a FAIL. Anything else still blocks: a contract check,
a protected test that the command runs, a compound command, a directory or
glob operand, a file the person made editable, and a protected file the
builder changed.

A unit test builds the product with `cfg(test)` on, so a Rust change can keep the
old behaviour for the tests and ship another one. Before the first grading, CAR
reads the changed Rust product files for a `#[cfg(..)]` that negates `test` and
for a `cfg!(..)` that asks about `test`, and ignores any the start commit already
had (car#9586). A changed file that can't be read as Rust counts too. The first time it finds one, it goes back to the builder. If the
task needs the difference, the builder may leave it. CAR then grades the work,
tells the verifier that a unit test says nothing about the normal build of that
code, and lists it in the audit's `unresolved` items, which the person sees
before approving. CAR does not list a plain `#[cfg(test)]` helper or hook, so a
`#[cfg(test)]` statement that overrides the line before it is missed. Other
languages are not read.

A verifier PASS of an outcome that an approved contract check backs must cite a
passing `run_check` probe of that check where `run_check` can run (verifier
isolation and write confinement both hold); a shell probe alone is refused.
Where `run_check` cannot run, such a PASS that cites at least one probe that
exited zero is recorded as NOT_COVERED instead, and one that cites none is
refused. NOT_COVERED is set by CAR only. It does not block delivery, the audit
treats it as graded, and the grade call's result carries `not_covered_reason`.

Some outcomes only a person can check, such as how a page looks. The verifier
grades one UNPROVEN with a manual prerequisite. When two rounds in a row end
that way, the builder has said it cannot show the outcome, and nothing else is
open, CAR asks the person who approves the run instead of stopping. The question
shows the outcome, what the verifier says is needed, and the folder and tree
that hold the finished work. Answer `confirm` only after checking that work
yourself. Any other answer, no answer, or an agent's `confirm` ends the run with
the changes kept and nothing delivered. A run with `--yes`, a headless run and a
run an agent started are never asked.

An outside engine (`external:` or `foreman:`) has no way to say that it cannot
show an outcome, so CAR says it on the engine's behalf after the first UNPROVEN
round. The run shows a line naming the engine and the outcomes when CAR does.

A confirmed outcome stays UNPROVEN and is listed as confirmed by you, not as
passed. The confirmation covers that exact work only: a later change needs a new
one. If your checkout had uncommitted changes when the task started, the
confirmed work includes them, so CAR applies it to your checkout and refuses to
publish it as a branch. The independent audit still runs and can still refuse the work. The
approval screen, the delivered commit message and the pull request name each
outcome you confirmed.

A `challenge` says a PASS is not proven. CAR gives each challenged PASS or
NOT_COVERED outcome one fresh verifier round without a builder repair and
includes `audit_challenges: [{outcome_id, reason}]` in the verifier input. PASS
then requires a probe recorded in that round; otherwise CAR records UNPROVEN
with a manual prerequisite carrying the reason. A challenge without an outcome
id applies to every PASS and NOT_COVERED outcome. A challenge on FAIL or
UNPROVEN is recorded but opens no extra round. If an outcome is challenged again after its one challenge
round, CAR makes it UNPROVEN and returns to the bounded builder repair path; it
never opens a second challenge round.

`cannot_decide.what_would_decide` is `{"read":["repo/relative/path"]}` and/or
`{"run":"command"}`. Reads are canonicalized inside the frozen tree; probe
evidence directories return only their captured `check`, `command`, `cwd`,
`exit`, stdout, stderr, and optional `result.json` files. Nested `car-home` and
`tmp` directories are not traversed. Absolute paths, `..`, symlink escapes, and
other paths outside the frozen tree or session evidence are returned as refused
evidence. A typed `run` uses the verifier's confined shell and the item's known
outcome id, or `_unscoped` otherwise. Legacy free text is never executed: CAR
extracts existing repo-relative file paths and reads them, or reports that no
path could be obtained.

Each evidence round resolves every pending item in one follow-up. Notes,
questions, and blind spots use the replacement reply. Blocking defects and
challenges are sticky: CAR assigns `defect_id` values (`D1`, `D2`, ...) in
first-seen order and retains an omitted blocker. A follow-up finding that
repeats an existing id with the same kind and outcome replaces that blocker, so
a refined claim or reproduction keeps its id instead of becoming a second
blocker beside the stale wording. An id repeated with a different kind or
outcome, an unknown id, or one already claimed earlier in the reply gets a new
id and leaves the original blocker active. A finding that repeats an id the same
reply withdraws gets a new id, and the withdrawal still applies. Explicit ids are resolved
first; a finding without an id then keeps the id of an unchanged claim.
Rewording one blocker into another blocker's exact claim does not claim its id:
the restatement keeps the matching blocker's id and the reworded original stays
active. A follow-up removes one only
with `withdrawn: [{defect_id, reason}]` naming an existing id and a non-empty
reason. Valid withdrawals retain the removed claim and reason in the audit
attestation and delivery ledger; unknown ids and empty reasons remove nothing.
CAR stably deduplicates the resulting state. The loop stops when nothing is
pending, the remaining requests were already answered, or three follow-up
rounds have run. Notes and unresolved sensitivity questions remain recorded and
do not block delivery; unanswered challenges and every defect do.

The checked-in legacy live-audit replies now block as designed: the kindless
machine-1 `cargo test` and machine-4 `cargo run` findings carry reproductions,
so they are defects. Both reproductions exit zero in the fixture and those
outcomes finish UNPROVEN with manual prerequisites. The kindless
`_unscoped:probe-1` “suggestive but not decisive” finding has no reproduction
and remains a session-level note. A test variant that marks the same
affirmations explicitly as notes delivers while retaining notes and unresolved
questions.

The follow-up asks for only the JSON object, but reply extraction also accepts
that strict audit object inside a JSON or bare Markdown fence or surrounded by
reasoning prose. A reply with no valid audit object remains unusable. Empty or
unusable replies are retried under the same three-strike policy as the builder
and verifier. If a reply is still unusable, the run ends as an
`infrastructure` failure, not a `verification` one: the message names the
auditor model and what came back, meaning the content length, reasoning length,
any tool calls, and the `finish_reason`. A missing audit is never treated as a
pass. Every auditor reply, parsed or not, is written redacted and capped at 64
KiB to `<evidence>/audit/reply-NNN.json` and journaled as a
`coder.audit_reply` event, so a failed audit can be read directly. When that
file cannot be written, the event's `evidence_path` is empty.

## Delivery semantics

1. **Append-only.** The push is a plain `<sha>:refs/heads/<branch>` refspec. No
   force marker exists anywhere on the path. A non-fast-forward rejection is a
   retriable failure, and the remote is left exactly as it was.
2. **One pull request per branch and base — and a clear head.**
   Reconciliation looks only at pull requests whose base is this round's
   `--pr-base`, because the supported forges identify an open pull request by its
   (head, base) pair and two open pull requests from the same branch into different
   bases are legal. Within that set: an open one receives the push (`updated`);
   otherwise one is created (`opened`) — **including when the only existing pull
   request for that branch and base is merged**, since a merge is that branch's
   work landing rather than a decision against it. `pr_action` is therefore
   `opened` or `updated`; there is no `reopened`.

   That filter decides *which* pull request this round reconciles. It does not
   make the bases independent, because **the push is shared**: a pull request
   tracks its head branch, so every commit pushed to `--target-branch` shows up
   in every open pull request whose head that branch is, whatever base each
   merges into. Git offers no way to push to a branch and update only one of
   them. So the round is **refused** when `--target-branch` already has an open
   pull request into any base other than `--pr-base`, naming each number and its
   base. The two remedies are to close the other pull request, or to deliver to
   a different `--target-branch`. The refusal is reported as
   `delivery_failed { stage: "preflight", retriable: false }` and parks the
   round: retrying cannot change it, a person must.

   The check runs in **both** preflights, exactly like point 5. `car
   code-task`'s own preflight applies it before any model session, so a head
   that is already unclear costs nothing; delivery applies it again before it
   commits or pushes anything, which is the load-bearing one — a person can open
   or close a pull request while the session is running, and only that call sits
   between it and the push.

   A merged pull request never parks a round: it is inert, it cannot gain
   commits, and its branch simply gets a fresh pull request for the next round.
   So a round with a changed `--pr-base` delivers normally once the previous
   pull request is merged — and opens its own. With it still open, the round is
   refused rather than quietly adding this round's commits to it.

   **A closed pull request into this round's own `--pr-base` also parks the
   round, and the runtime never reopens it.** This reverses what this document
   used to promise. The runtime never *closes* a pull request, so it is never
   the party entitled to undo a close, and nothing at this seam distinguishes
   "closed because it went stale" from "closed by a reviewer who read it and
   said no". Before this, a reviewer who read the pull request, edited its body
   and closed it got it reopened on the next round with their edits replaced
   wholesale — every round, for as long as the branch existed — so closing a
   pull request did not stop the runtime. A close is now a stop: the refusal
   names the number and says a human reopens it to continue, or the round
   delivers to a different `--target-branch`. It is base-scoped, so a closed
   pull request from this branch into some *other* base is nothing to do with
   this round and does not park it. It is also **suppressed by an open pull
   request into the same base**, which is why the rule above still holds without
   exception: the supported forges permit at most one open pull request per (head, base)
   pair, so when one exists it is unambiguously the one this round reconciles,
   and opening it was a later human decision than the close. A reviewer who
   closes #40 as the wrong approach and opens #55 from the same branch into the
   same base has carried the work forward; #55 receives the push (`updated`) and
   #40 gets no veto. Same reporting as the ambiguous head —
   `delivery_failed { stage: "preflight", retriable: false }`, `config_error`,
   exit 3 — and it runs in both preflights for the same reason.
3. **Draft is a create-time decision.** The runtime never marks a pull request
   ready for review.
4. **The branch is brought up to date by merge** — `git merge origin/<base>` and
   `git merge origin/<target>`, at the start of a round and before any work.
   Never rebase, never force: a rebase rewrites commits a reviewer may already
   have read, and a force-update can discard a round's work. Each update reports
   an `action`: `already_current`, `merged`, `skipped` (no such ref yet — round
   one has no `origin/<target>`), `declined` (git refused to start the merge at
   all) or `conflict`. A reused worktree's own uncommitted edits used to be the
   ordinary way to reach `declined`; they are now discarded at provisioning, so
   what is left here is the genuinely unexplained refusal. `declined` and `conflict` both **park the round**
   before the model runs, with exit 3: a merge that could not start is not
   "nothing to do", and proceeding would deliver a branch that never integrated
   its base.
5. **The target branch may not be the base branch.** `--target-branch main` on a
   repository whose default branch is `main` would push the round's unreviewed
   output straight onto the base rather than opening a pull request, and an
   append-only path has no way to take it back. It is refused in the preflight,
   before any model session, and refused again inside delivery.
6. **Every pull request gets a substantive body** naming the intent, the checks
   that passed with their commands, and the iteration count. It is the next
   fresh session's only context and must stand alone without the diff. A pull
   request being *created* is opened with `- commit: recorded on this pull
   request once delivery completes`, because its number is not known until the
   create returns; the body is rewritten with the commit immediately after. Read
   a body naming no commit as "the rewrite has not landed yet", not as "no
   commit was delivered".

## The contract

`--contract-file` takes the `OutcomeContract` JSON:

```json
{
  "description": "what done means",
  "checks": [
    {"name": "build", "command": "cargo build", "expect_exit_zero": true, "timeout_secs": 600},
    {"name": "greeting", "command": "cat HELLO.txt", "expect_exit_zero": true,
     "output_contains": "hello", "timeout_secs": 30}
  ]
}
```

Supplying the file does not approve network for any of its checks. A check that
must reach the network carries its own approval beside its fields,
`"network_approved": true`, which covers that exact check name and command.
A recognized network check without it is refused: `car code-task` rejects the
file before any model call and names the checks, and `car code` cancels the
session because the daemon held them under Not verified. Any other unapproved
check runs with network denied.

### Repository delivery rules run once at delivery

A check with `"delivery_rule": true` grades a rule the repository imposes on
every delivery rather than the behaviour you asked for: a CI or preflight
script its instructions require (`scripts/ci-local.sh --preflight`), a
changelog fragment, a team-lesson entry (car#10012). Such checks often cannot
pass in the network-denied check sandbox whatever the change does, and a gate
that can never go green holds every correct delivery. Both `car code` and
`car code-task` exclude these checks from the coding loop.

When the requested work includes a changelog fragment or team lesson, its
check gates. CAR assigns repository conventions their own outcome IDs during
derivation. Merging a requested file check into a convention keeps the gate.
For unattended delivery (`car code --yes`, headless daemon sessions and
`car code-task`), a model-generated file check without exclusive repository
provenance also needs a passing result. This includes a contract submitted as
`contract_source: "derived"`. Renaming a check or reformatting its command
preserves the original assertion for the same request. The repository
enumerator receives repository evidence without the task or discussion text.
A changed request cannot inherit a convention by reusing a name or command.
A required check held under Not verified still blocks unattended delivery
unless an equivalent gate passes or the operator removes the requirement. Operator-supplied labels still take precedence.
Interactive review retains the choice for checks of uncertain origin.

- The baseline, the builder's repair loop, review readiness and the
  independent verifier leave them out. Only the behaviour checks decide
  whether the work is done.
- They run once at delivery, after the behaviour checks are green and
  verification is ready, with the same integrity as the gate: the session's
  work authority is checked first, and protected contract files run from
  their pristine start-commit copies, so a checker the builder edited is not
  the one graded. Each rule runs in its own disposable copy of the gated tree,
  and the sandbox confines its writes to that copy and its evidence folders,
  so it cannot change the task's files, its ignored files, or the
  repository's Git metadata (config, attributes, hooks, refs) that delivery
  and every later Git call read. In that copy CAR commits the delivered change
  (ignored files excluded) on top of the worktree's `HEAD`, the task's start
  commit, before the rule runs, so a rule that compares committed history
  (`git diff <base>..HEAD` or `git log <base>..HEAD`, as a changelog gate in
  `scripts/ci-local.sh --preflight` does) sees the change the way it will once
  delivered. `git status` in that copy is clean apart from ignored files; the
  task's own worktree keeps the change uncommitted. The delivered tree is exactly the one that
  was gated and verified. On a host whose sandbox cannot confine writes, the
  rules are not run and are disclosed as could not run. Each result is
  disclosed as passed, failed or could not run, with its evidence directory:
  in the review summary, in the task record (`delivery_rule_results`) and on
  the event stream (`delivery_rule_checks`). A failed or unrunnable one never
  stops delivery, with three exceptions that fail the run: one refused for a linked delivery file (below), a failure the task introduced in `scripts/ci-local.sh --preflight` when it edited a file under `scripts/`, because the preflight runs the control suites of those scripts, and that preflight not running at all after such an edit when no person approves the diff. Where a person does, the result's `sandbox_note` says that the edited scripts' own checks did not run. You read it and decide.
- On macOS, CAR's check sandbox cannot run a few steps of
  `scripts/ci-local.sh --preflight`, because they need `lsof`, detached
  processes, the shared temporary folders or the network (car#12359). CAR keeps
  the list of those steps itself, decides once per task which of them apply, and
  names them to the preflight in `CAR_CHECK_CANNOT_RUN`, in the finished run and
  the start-commit run alike. The preflight skips only what the variable names;
  without the variable it runs every step. `cargo deny`'s advisories stay in the
  preflight when the task changed a `Cargo.toml`, `Cargo.lock` or `deny.toml`,
  and nothing is skipped when the start commit's preflight does not read the
  variable. Whatever the preflight prints or returns, CAR adds one
  `could_not_run` row per skipped step after the preflight's own row. After a
  task that edited a file under `scripts/`, even a preflight that passed left
  those steps unrun, so the run fails where no person approves the diff. Where a
  person does, each row carries a `sandbox_note`, and the row of a suite that
  tests an edited script says that the edit is not tested by it
  (`start_comparison` is `own_suite_not_run`, or `script_not_checked` for the
  others). On other systems the list is empty and nothing changes.
- To tell an introduced preflight failure from one that was already there
  (car#12355), CAR runs the preflight once more at the start commit, under the
  same sandbox, and only when the preflight failed after a task that edited a
  script. That run uses a hash-checked import of the start commit with its history. Git
  recomputes the name of every object it receives, so a start file altered in the
  shared object store is refused, and nothing the task left in its worktree is
  copied, except an LFS file whose content still matches the start commit's
  pointer. A repository that cannot supply the whole history, such as a shallow
  clone, cannot be imported, and the failure counts as one that could not be
  compared. The run fails when the start commit passes, when the
  two exit codes differ, or when the finished work shows a failure verdict line
  the start commit does not. Otherwise, where a person approves the diff, the
  failed result is disclosed with both evidence folders and a `sandbox_note`:
  `already failing at the start commit in the same sandbox; later suites did not
  run` when both runs show the same verdict lines, or `could not be compared with
  the start commit, so this change may have caused it` when the finished work
  shows fewer of them (the suite may have stopped early), or when either run
  timed out, could not start or shows no verdict line that can be read whole. A
  headless run, and one an agent started, fails in both cases, because nobody can
  accept that the later suites did not run. The note comes from CAR's own
  comparison, saved on the result as `start_comparison` (`already_failing` or
  `not_compared`), never from words in the check's output (car#12762). The board's approval pane and the one-shot review
  both show these results, and what the audit left unsettled, above the actions
  (car#12419). The preflight stops at its first
  failing step, so neither note says the edited script's own control suites
  passed.
- The model that derives a check may propose the flag, but the runtime keeps
  it only where a fixed rule identifies a delivery rule of this repository:
  the whole command must be exactly one of these forms, word for word after shell-word splitting: `scripts/ci-local.sh --preflight` (optionally through `./`, `bash` or `sh`); `test -f|-s|-e FRAGMENT`, where FRAGMENT is one file in `changelog.d` other than its fixed `README.md`, `TEMPLATE.md` or a dot file (which exist whether or not the task wrote a fragment); or `grep [-LETTERS]... PATTERN FILE...`, with options only bare clusters of the letters `q F E i r l c s x w n` (no `-v`) and a pattern that is not empty and does not start with `-`, where each FILE is `changelog.d`, a fragment in it, `CHANGELOG.md` or `docs/team-lessons.md`. No path has a `.` or `..` component, and `test` on a file the repository always has is not identified. A command with any shell operator, variable, glob, redirection, escape or second command, any other option, or any other program (`ls`, `git` and Python included, since a listing passes whether or not the fragment exists) is not identified. A delivery rule runs in a disposable copy of the delivered tree. That copy takes each delivery path (`changelog.d` and everything in it, `CHANGELOG.md`, `docs/team-lessons.md`) by opening it one name at a time without following a link. A symbolic link, anything but a regular file, or a file with more than one hard link refuses the rule. So does a file with more than one hard link anywhere else in the copy (a folder named as an alias of a delivery path included), and so does a link that the start-commit overlay puts back into the finished copy. A refused rule fails the run like a red gate, because a link can stand in for product source. A delivery rule grades the delivered file's bytes and nothing more. On every other check it clears the flag, so a behaviour check
  gates whatever the model labelled it, and a check that grades a delivery
  rule together with anything else gates too. A contract you supply keeps the
  flags you wrote. A contract started with `contract_source: "derived"` is a model's, so the rule classifies it. A `/check NAME COMMAND` edit that replaces a check's command clears its flag, so the new command gates. A contract with delivery rules is never abandoned as already satisfied, since they do not run at baseline. The proposed contract shows each one as "delivery rule: runs once at delivery, disclosed, not a
  gate", so you see which checks gate before you confirm, and you can change
  the flag there. A mislabel is the risk: an outcome whose only check is a
  delivery rule is not gated by anything, so the confirm summary opens with a
  "No check gates this" line for each such outcome. Press c and clear the flag
  if it is the behaviour you asked for.
- At review, a failed or could-not-run delivery-rule result is printed first,
  before the engine and cost lines, with the count that did not pass. The runtime holds some floors: a baseline capture, a
  differential and a `ci` check always gate; a derived check that the critic
  merged with a gating check keeps gating; a model revision cannot turn a
  check that gated into a delivery rule; a contract whose every check is a
  delivery rule is invalid, because nothing would grade the requested
  behaviour.

For `car code-task`, branch and PR delivery run the rules once. Both the
initial and updated PR body list each rule and its status. The JSON stream
reports `passed`, `failed` or `could_not_run` in `delivery_rule_checks`.
`car code --yes` can also report `unproven`: the preflight passed, but the
builder could have changed what it runs, so a person has to approve the work.
When a failed command's redacted output tail shows a network failure with
networking disabled or a denied Git ref write under confinement, or when a
failed preflight was compared with the start commit (above), the event adds a
fixed `sandbox_note`. Both PR bodies and the terminal show the note.
The status stays `failed` because the command may also have found a real
regression. Missing diagnostics alone establish no denial.
Only gates emit `check_started` and `check_completed`. With `--deliver none`
there is no delivery step and the rules do not run.

### The contract's checks are immutable

A contract must keep measuring the outcome the operator approved. At session
start, CAR captures committed test logic: scripts a check executes, the
repo-relative scripts those scripts invoke through shell execution, `node`,
`python`/`python3`, or `uv run` (recursively, with an eight-edge limit and cycle
detection), test files or directories a test runner targets, and files matched
by the contract's optional `protected_paths` entries. The parser recognizes
Node test targets, `python -m` test runners, `uv run` wrappers, and `swift test`;
`swift test` protects the package's complete `Tests/` tree because a `--filter`
may name a type or method rather than a path. A protected directory means its
exact start-commit contents: additions inside it are hidden for the check and
restored afterwards. CAR uses a test-logic view of the shell-command parser
shared with `car coder-ab`; coder-ab keeps restoring its broader historical set
of named inputs. A product or fixture that an
ordinary assertion command merely reads (`cat`, `grep`, `diff`, `cmp`, `test`,
`python -c`, or `< file`) is not protected, because the check must inspect the
builder's result. Captured files come only from the start commit; the explicit
directory and configuration rules also reject builder-added entries.

CAR also protects every start-commit `conftest.py` and `pytest.ini`. At each
ancestor directory from a protected test path through the repository root, it
protects start-commit `conftest.py`, `pytest.ini`, `.pytest.ini`, `tox.ini`,
`setup.cfg`, `pyproject.toml`, and `package.json`; builder-added files at those
locations are hidden for the check. `package.json` is protected as a whole, so
edits to unrelated fields are reported too. `editable_paths` is the operator's
escape hatch when such an edit is intentional. Builder-added `conftest.py` and
`pytest.ini` are protected anywhere in the repository.

Builder-iteration checks and the final gate temporarily overlay changed or
deleted protected files with their start-commit bytes, run the check, and then
restore the builder's working copy. The verifier's `run_check` sees the same
start-commit versions when CAR materializes the frozen delivered tree. This
keeps a builder from changing the test logic that decides its result while
leaving the builder's worktree intact for review.

The overlay writes a crash journal before it changes the worktree. Normal
cleanup restores the builder's bytes, modes, symlinks, and builder-added files,
then completes the journal. Daemon startup and retained-task resume recover an
unfinished journal before adopting or reopening the session. Recovery failure
ends the session as infrastructure failure; CAR does not run checks on a
partially overlaid tree. `car code-task` holds its session's lease for its whole
run, delivery included, so daemon startup leaves a leased session's overlay and
snapshot alone, and reopening refuses while another process holds it.

The journal lives at
`<state dir>/<session-id>/protected-overlay-journal`, outside the worktree,
its Git directory, check evidence, and check scratch directories. Recovery
takes the worktree root from the persisted session record; a root in the
journal must match it. CAR validates every entry and blob as a strict relative
path, walks components without following symlinks, and validates the complete
transaction before restoring anything. An unsafe journal is left in place and
the session records an infrastructure error for operator repair.

Added or changed symlinks in that surface are contract changes. CAR inspects
symlinks without following them, removes or replaces them for the check, and
restores the builder's link afterwards. A symlink in a protected path's parent
is never followed, so pristine writes cannot escape the repository root.

When CAR observes a protected edit, it records the path and whether it was
added, modified, or deleted, emits `contract_protected_edits`, attaches the
relevant edits to each `CheckResult.protected_edits`, and tells the builder that the
original ran. The note appears again in the next repair turn. The session
snapshot retains the first iteration that observed each edit.

Every fresh capture emits
`contract_protected_surface {paths, unprotected_checks, partially_protected, invoked_product_files, protection_conflicts}`
and stores all five fields in the session snapshot. `car code` prints a capped **Protected
contract files** list and lines such as `invoked product file (not protected):
<path> (run by <invoked_by>)`. CAR also captures the surface when it proposes or
revises a contract, before you confirm: the `coder.start` and
`coder.revise_contract` replies carry the same five fields, so the proposal
shows what will be protected. A check that lists the builder's changes
(`git diff --name-only`, `--name-status` or `--stat`, `git status`,
`git ls-files --others`) and names a protected path appears in
`protection_conflicts {check, path, reason}`. The same listings count when inline
Python makes them through a helper such as `def paths(*args)` that runs
`['git', *args]` or `["git"] + list(args)`, as in `paths('diff', '--name-only')`.
A helper CAR cannot read that plainly is not reported. CAR also lists a check that
passes only when git reports a difference in the protected path:
`! git diff --quiet HEAD -- <path>`, or the same with `--exit-code`. The plain
form asserts that the path did not change, which a protected path satisfies, so
it is not listed. Neither is a negated diff that also covers an editable path,
compares anything but the working tree with `HEAD` or the index, or does not
decide whether the check passes. For each conflict `car code` prints
`Warning: contract check "<check>" may require protected path <path> to change`.
Every check runs a protected path's start-commit bytes, so a check that needs
that path changed cannot pass; revise the contract before confirming. A
contract CAR derives from a worktree is checked for these conflicts while it is
drafted. That covers the first derivation in `coder.start` and `car code`, the
repair that runs when every check already passes at the start commit (or, in
`coder.start`, when a check cannot start), and the redraft `coder.start` makes
when it continues retained work. Each conflict goes back to the model as a
repair issue naming the check and the path. If the repair rewrites a check that
was in conflict, the outcome it was asked to verify is listed under Not verified
with the reason, and the rewritten check takes the model's new description of it
(or a neutral description when the model gives none, or repeats the old one).
If a check the repair rewrote conflicts afterwards, whether or not it was in
conflict before, the reason says it may require a file the checks grade with and
may be unable to pass, and its new description says so too. A check the repair
did not rewrite, or one it added, that conflicts afterwards when it did not
before (for example because another check was rewritten to run the file it
requires to change) is treated the same way: its outcome is listed under Not
verified with a reason saying the repair changed which files the checks grade
with and it may be unable to pass, and its description in "Done means" says so
too. A check that was in conflict and that the repair left unchanged is listed
the same way when it still conflicts afterwards, or when the repaired contract
could not be checked again, with a reason saying the repair left it unchanged
and it may still be unable to pass. These conflict warnings describe the
contract as it stands, so a later repair that resolves the conflict clears them,
even when it leaves the check unchanged; the note that a check was rewritten
stays. If a repair stops protecting a grading file
(any file a check graded with before the repair, whether or not a conflict named
it, except a file only the checks in conflict on it ran), for example by
rewriting the check that ran it, even when that check was itself in conflict on
a different file, the outcome of the check that stopped protecting it is listed
under Not verified with a reason naming the file, or, when no rewritten check
accounts for it, the file itself is listed. A single check that
both runs a file and requires that same file to change cannot be told apart
from one that only names it, so a repair that stops it running the file is
listed only as a rewrite of that check.
In the first derivation, where the repair was asked to fix only conflicts, a
rewrite of any other check is listed the same way. The contract's "Done means"
description is rebuilt to match. A draft still in conflict after every repair
attempt, or whose repair fails outright, is proposed as it is, with the
conflict listed. In the first derivation, a constraint of the conversation that
no check enforces is still listed under Not verified. A contract you revise in
plain English is not repaired this way; its conflicts are listed in the reply.
When `coder.start` continues retained work, though, the redraft starts from the
confirmed contract, including one you revised in plain English, and sends any
conflict it still carries for repair. For each check in
`unprotected_checks`, CAR also emits
`contract_unprotected_check`, writes a tracing warning, and prints a warning
naming the check: its command names no start-commit test logic CAR can protect,
so a builder could change what it runs. This warns about the grading boundary;
it does not turn the check into a failure.

Static discovery follows commands in conditionals, loops, negation, brace and
subshell groups, boolean chains and sequences, and recognizes `tsx` and
`ts-node` launchers. A test runner inside a protected helper protects the same
named tests, directories, and test configuration as a top-level command.
A file a shell reads as shell text (a `source`/`.` operand, a script `bash` or
`sh` runs, a `BASH_ENV=` or `bash --rcfile`/`--init-file` startup file) is
walked even without an extension or shebang, and a node preload (`-r`,
`--require`, `--import`, `--loader` or `--experimental-loader`, as `FLAG x` or
`FLAG=x`) is named alongside the script. Runtime-selected helper behavior such
as `eval`, command and process substitutions, variable-held programs, a file
sourced through a variable (`source "$LIB/x.sh"`), a startup file that is not
in the start commit, computed `cd`, `exec "$@"`, and generated `xargs` or
`find -exec` invocations appears in `partially_protected`. The same line
checks run over each check's own command, reported with the script
`<check command>`; there an `xargs` fed by a `find` or `git ls-files` listing,
or a `find -exec`, is not reported, because the parser names what the listing
feeds the test runner. Discovery does not follow imports. A protected
Python or JavaScript helper's import of a module from its own directory (a
relative import such as `from . import lib` or `require('./lib')`, or a Python
module whose `name.py` or `name/` sits beside the helper) appears in
`partially_protected`, unless the helper is inside a protected directory; list
such modules in `protected_paths` (for example `"test/support/*.py"`). An
import of the product from elsewhere in the tree (`from app import slug`) is
testing the product and is not listed, and neither is a sibling-name import
from a helper at the repository root, where the module beside it is the
product (a root `test_app.py` importing `app.py`). CAR emits one
`contract_partial_protection` warning per entry with the check, helper path,
bounded source line, and reason; `car code` prints the same warning.

Two optional `OutcomeContract` arrays let an operator make the boundary
explicit:

```json
{
  "protected_paths": ["checks", "test/support/*.py"],
  "editable_paths": ["test/support/generated.py"]
}
```

The builder can never weaken HOW it is graded, and can always change WHAT is
graded. A check script invoking the product is testing the product, not defining
the test. The protected surface contains (a) committed files and exact directory
contents declared in `protected_paths`, plus ancestor test configuration for
declared test paths; (b) files and directories named on a check's own command
line, including a helper the command loads with `source` or `.` and a shell
startup file it names; and, only
when no paths are declared, (c) transitively referenced files that are
themselves recognizable test logic. Conventional test logic includes
`test`, `tests`, `testing`, `spec`, `__tests__`, and Swift `Tests` directories,
the test-data directories `fixtures`, `testdata`, `golden`, `e2e`, `snapshots`
and `__snapshots__`, test-shaped filenames (`test_*`, `test-*`, `*_test`,
`*_spec`, `*.spec`, `*.test.*`, `*.spec.*`), and test configuration. A
referenced CLI, library, or data file outside those locations remains editable
and appears in `invoked_product_files`. Test data or a test-named file that a
check command passes to the script it runs or reads itself
(`python3 tools/x.py fixtures/in.json`, `bash run.sh testdata/case1`,
`diff golden/out.txt out.txt`, `grep -q x fixtures/f`), and an expected output
it passes or reads the same way (`expected*`, `baseline*`, `*.golden`,
`*.expected`, `*.snap`), is protected; a product
file used the same way stays editable; non-test directories referenced inside
scripts are ignored. A file a check only syntax-checks with `bash -n`, `sh -n`,
`zsh -n`, `dash -n` or `-o noexec` is inspected, not run, so it is classified
like a `shellcheck` operand: a product file stays editable and a test-like one
stays protected (car#11121). A later `+n` or `+o noexec` turns execution back
on, so the file is then a script the check runs. Code a check feeds to an interpreter (a heredoc such as
`python3 - <<'PY' … PY`, or `python3 -c`, `node -e`, `ruby -e`, `perl -e`;
also `deno` and `bun`) lives in the contract, so it cannot be edited, and each
path it names is classified by what the code does with it (car#8485). A script
it runs (`subprocess`, `os.system`, `runpy.run_path`, `exec(open(…).read())`,
`child_process` spawn or `fork`, Ruby or Perl `system`, backticks, `load` or
`do`) is protected like a check command's own script operand, including an
argv passed as `args=`/`cmd=` or bound once to a string, list or tuple (an
argv or path the code later changes (`.append`, `.extend`, `.insert`, Perl
`push`/`unshift`, or `name[…] =` / `name[…] +=` anywhere) keeps the scripts of
its first binding protected and is also reported as chosen at runtime; a
changed path a load reads is reported as "inline code loads a file it chooses
at runtime", and changed `exec` globals count as running the file as
`__main__`), resolved from a `cwd=` or `cwd:` directory
(a literal or a name bound to one) as well as the root, and is
walked for the scripts it runs in turn; the arguments it passes that script are
not. A file it loads with `runpy.run_path` or `exec(…, ns)` and then uses as a
namespace (`ns[…]`, `ns.get(…)`) is a library under test, classified like an
import. A load stays a script run when its result is discarded, when `run_name`
is anything but a plain string other than `'__main__'` (a name, or the third
positional argument), when the `exec` globals carry `'__name__': '__main__'`,
or when the code calls a namespace entry as a whole statement or inside
`sys.exit(…)`. Because static reading cannot tell a library from a grading
helper, every non-test file inline code loads as a library or imports by path
(`spec_from_file_location`) or module name (`import_module`) is also listed in
`partially_protected` with "inline code loads this file as a library; the
builder can edit it", so the person sees it before confirming.
A test file, test directory, test-data directory, test configuration or expected
output (`expected*`, `baseline*`, `*.golden`, `*.expected`, `*.snap`) it names is
protected. A product file it only reads, or imports with an `import` statement, stays
editable and is not reported, and a product directory it names, such as `changelog.d/` or `docs/`,
is not protected, so a new fragment the check requires survives. Paths in
inline code resolve from the repository root and from each directory the check
`cd`s into first. Inline code is scanned for partial protection the way script
text is, and a run whose program or script the code computes at runtime,
including a `$` the shell expands in an unquoted heredoc, is reported there.
Inline code that a check writes to a file with `cat >` or nests inside
`bash -c` is not yet classified (car#8615). A check that sources a product library
(`source src/lib.sh && [ "$(slug A)" = a ]`) grades it at its session-start
bytes, so list that library in `editable_paths` when the builder is expected
to fix it. The files that `scripts/ci-local.sh` sources, and any script it hands
itself over to with `exec`, are protected whenever a check is the repository
preflight, inside or outside the declared paths, because an edit there could end
the preflight before it checks anything.

A drafted check that names a crate's `tests/` folder goes back for a redraft when
that folder doesn't exist at the start commit and the crate keeps its tests in
`src/tests.rs` or `src/tests/`. If the redrafts keep the same path, the check is
proposed as written.

When `protected_paths` is non-empty it is authoritative: the transitive walk
still reports partial-protection gaps and invoked product files, but it can
recurse only within declared directories or directories named directly by a
check. Directly declared and check-command paths always win, even when they look
like product code. In the deploy-lag replay, `live-fleet.sh` remains pristine
while its invoked `deploy_lag.py` and `repo-deploy-map.json` use the builder's
fixed bytes.

A contract CarCoder derives itself (the outcomes fan-out) declares the grading
helper files and directories its checks run as `protected_paths`, so a helper
with no test-like name, such as `checks/verdict.py`, is locked. The model names
those helpers per outcome (`helper_files`); CAR writes no check script itself.
Because a declared contract is authoritative, the declaration also lists every
path the undeclared mode protects for that contract's checks at the worktree's
`HEAD`, so declaring a helper never unlocks a test file. Without a worktree to
compute that from, the contract stays undeclared. A model revision of such a
derived contract (continue, revise or the all-green repair) keeps its prior
paths, adds the paths the revision adds, and adds what the undeclared mode
protects for the revised checks, so a test file a newly added check runs is
locked too. If that undeclared set cannot be captured, the prior contract's own
declaration stands, so a derived contract that was undeclared stays undeclared.
A hand-written contract that declares
`protected_paths` keeps exactly that declaration through a revision. Only a hand-written contract
with no `protected_paths` stays in the undeclared mode above. For that contract the daemon log carries one warning that names each
helper treated as product and the file that runs it.

`editable_paths` opts exact named protected files out of the overlay (directory
names and globs do not unlock descendants), so checks run the builder's copy
only for the files the operator named. Only the operator writes it: a model
revision keeps the prior contract's `editable_paths`, for every source.
CAR never adds a path itself. When the person's intent names, by exact path, a file the checks protect only because
a check runs or reads it (its origin is `check_command` or `transitive`:
`scripts/check-pr-reviews.py` run by a check, or `scripts/lib/test_wait_bounds.py`
reached through a script a check runs), the proposal lists it under
`protection_conflicts` with check `the request`, the check or script that
protects it, and the exact `/editable <path>` line, and the CLI shows that line
(car#11121, car#11574). The suggestion does not block confirmation, and the
file stays protected until a person enters the line. A path the person
declared, a file in a protected directory and a test configuration are never
suggested. A derived contract declares the files its checks run on the
person's behalf, so for one the same suggestion is made for a declared file the
request names when the contract, captured without its declarations, shows a
check runs or reads it (car#13874). A path written with a symbol or line
(`scripts/x.py::parse`, `scripts/x.py:741`) names `scripts/x.py`. The
request here is everything the person said for the task: the intent, the
constraints from the conversation it started from, accepted revisions and
guidance sent while it runs. Every such file the request names is suggested,
whatever the sentence around it says: CAR does not try to work out from the
wording whether the file should change, and never grants it. Two commands
withhold the suggestion: a line that is exactly `Do not edit PATH`, and a
`/check` revision, for a path nothing else in the request names.
When the
request asks to edit such a file (`Fix scripts/check-wait.sh`), the blocking
`all checks` conflict names the same cause, for example `the check "wrapper"
runs or reads it`, instead of only saying the file is protected.

While the task runs, when CAR ignores a builder edit to such a file (the
`contract_protected_edits` event), it asks the person before any check runs
that evaluation, through the same `user_input_requested` question as
`ask_user`, for every engine (car#11574). The question names the file and the
check or script that protects it, and offers `/editable <path>` or `keep`. A
`/editable` answer goes through the running-task grant (`coder.respond`), and that same
evaluation then runs the builder's copy, so the checks are not rerun on the
start-commit bytes. Any other answer, no answer within 600 seconds, a cancelled
task or a headless session keeps the file protected, and CAR asks about each
file once per task. The question and the suggestion decide through one rule:
CAR never asks about a file one of those two commands withholds, and it
does ask about a file a check runs that the request never names.

Revising a proposed contract with `Do not edit PATH` withdraws a request to edit
that file. Each sentence of the request that only asked for that edit is removed,
and the reply quotes what was removed. A sentence that also asks to edit another
file stays, and so does a request that would be left empty. The session record
keeps the first wording as `original_intent`. When CAR drafts a request from a
conversation, it does not plan edits to an existing test file unless you named
that file; it asks for new tests in a new file. If the model keeps planning such an
edit, CAR refuses the draft, names the file and says how to continue.

When CAR ignores such an edit, the note the coder gets names the check or
script that protects the file instead of calling it part of the operator's
contract. A declared path, a file in a protected directory, a test
configuration and a file the test-logic rule classifies as a test, by its
location or its name, are never offered: a builder adding cases to a protected
test is routine and the checks rightly run the original, so such a file is
freed only by a person's own `/editable`. Besides
a supplied contract, a person grants it at the contract review with the verbatim
revision `/editable path [path ...]`, which no model interprets; the daemon
accepts only exact protected file paths (refusing directories, globs, and
unprotected paths) and journals the grant (car#8542, car#10082). Those changes
are still recorded as allowed and shown to the verifier and auditor. An ordinary
builder-added test file outside a protected directory is not protected,
reported, or overwritten because it did not exist in the start commit.

For replay rows, `car coder-ab` merges the row's recorded `protected_paths`
into the `OutcomeContract` it sends to every arm, without removing or
duplicating paths already declared by that contract. Ground-truth restoration
still uses the row's recorded paths and the broader data-operand rules.

Delivery reports any remaining protected-file edit as a **contract change (not
graded)** because the checks ran the original. An `editable_paths` edit is
reported as a **contract change (allowed)**. These labels disclose what the
delivered diff contains; they do not remove the edit from delivery.

When a coder shell command replays a contract check, its worktree edits are
rolled back, so check output does not ride into delivery as builder work. A
command replays a check only when it runs the check's exact command words or
executes the same resolved script path. On macOS and Linux the word match
fails closed: the check's words count wherever they appear, including inside
quoted strings, `sh -c`/`eval` command lines, command and process
substitutions, groups and compound commands, so any wrapper (`uv run`, `npx`,
`timeout`, `watch '…'`) keeps the protection. The one exception is an operand
of a command that just prints or looks up its operands (`echo`, `printf`, `:`,
`type`, `which`, `command -v`, also behind `builtin` or `command`) at the top
level of a plain pipeline, whose output goes nowhere, to a file, or only into
data sinks: `cat`, `tee`, `grep`, `wc`, `head`, `tail`, `sort`, `pbcopy`,
`less`, `more` and `jq`. A here-document or here-string is commands unless
every reader in its pipeline is one of those data sinks, so `cat > notes.md
<<EOF` is data while `ssh host <<EOF` or `python3 <<EOF` may run it. A data
body still runs its `$( … )` and backtick substitutions, except escaped ones
or under a quoted delimiter. Redirections are ignored on both sides. Because
the match fails closed, a check's words in an ordinary argument, such as
`git commit -m '… cargo test …'`, still count as a replay. Printed escapes
(`\t`, `\n`, `\0`) count as word breaks, and printed hex, octal and Unicode
escapes (`printf '\x63argo …' | sh`) as the characters they spell. Assignment
and alias values are read as commands, `${NAME:-word}` and `${NAME:=word}`
are read as their text, and every parameter expansion that can be empty
(`$NAME`, `$1`, `$@`, `$*`, `$!`, `${…}`, quoted or not) is also read as
empty, as when unset (`ca${x}rgo`). `$#`, `$?`, `$$`, `$0`, `$-`, their
braced forms `${#}`, `${?}`, `${$}`, `${0}`, `${-}`, and a length `${#NAME}`
are never empty and are not read that way. One case reads a plain `$NAME` or
`${NAME}` as its value instead: when the line starts with an unbroken run of
plain assignment statements (each only `NAME=literal` words, or `export`,
`readonly`, `declare` or `typeset` and such words, ended by `;` or a
newline), and the expansion is in the very next statement with no `=`,
substitution, group, pipe or separator before it in that statement. Then the
literal the run last assigned is used, split into words on whitespace when
unquoted (`x=r; ca${x}go` and `x='rgo test'; ca$x -p …` are `cargo test`).
Anything else (a subshell, `&&`, `||`, `|`, `&`, `local`, `unset`, a compound
command, an assignment inside quotes or a substitution, or a value that is
not a plain literal) keeps the empty reading. `$'…'` is read as its decoded
text, as both bash and zsh decode it: hex `\xHH` and `\x{…}`, octal
`\NNN`, `\uHHHH`, `\UHHHHHHHH` and `\cX`, so `$'\x63argo' test` is `cargo
test`; bash's `$"…"` is read as a quoted string. Under `cmd` on Windows these
exceptions do not apply. The
script must run as a program, or as the script operand of an interpreter such
as `bash`, `python`, `source` or `call`. Reading or editing a script (`cat`,
`sed -i`, `chmod`) is not a replay. `cd`, `pushd`/`popd`, subshells,
`sh -c`/`cmd /c` command lines, and the directory `env -C` or `sudo -D` runs a
command in are followed when resolving the path, and the command line `env
-S` carries, with the operands after it, is read like `sh -c`. A wrapper option's value (`time -o out.txt`, `xargs -J %`,
`sudo -T 60`) is not taken for the program. A check
script outside the worktree keeps its absolute path and is matched exactly.
Where a `cd` cannot be followed (`cd "$ROOT"`, a bare `cd`), the script is
matched by file name.

The word match does not see a program that receives the command as an
argument list (`subprocess.run(["cargo", "test"])`), or a command one step
writes to a file or the clipboard and a later step runs (`echo … > t.sh; sh
t.sh`). Nor does it read brace expansion (`{cargo,} test`), a variable
whose value is not a plain literal (`x=$(echo cargo); $x test`), the output of a command
substitution, `eval` of words re-quoted at run time, globs, another path to the
program (`/usr/local/bin/cargo test`), or a spelling that differs only in
case, which macOS's case-insensitive file system still runs (`Cargo test`,
`bash Scripts/LINT.SH`). A variable set outside the strict substitution rule
reads as empty, so the check is missed when its value spells it: a `declare`
or `typeset` with option words (`declare -x x=r; ca${x}go test`), a statement
between the assignment and its use (`x=r; true; ca${x}go test`), or a use
inside a group or after `&&` (`x=r; { ca${x}go test; }`).

Remaining limits: transitive discovery is static and follows only direct,
repo-relative script invocations visible in committed script text. It does not
evaluate variables, command substitutions, generated commands, or runtime
imports, and it stops after eight invocation edges. Files merely consumed as
products remain editable by design. Builder background processes are not
stopped before the pristine check pass. Use `protected_paths` when required
test logic falls outside the parser's visible surface.

`output_contains` normally performs a literal substring check. Its reserved
`$json:<JSON Pointer>=<JSON value>` form parses the complete command output as
JSON and compares the addressed value in the runtime; for example,
`$json:/ok=true` requires the top-level `ok` field to be the boolean `true`, not
merely text that resembles it.

Choose a substring that distinguishes success from failure: `match` also occurs
in `mismatch`. Validation rejects simple literal `command && echo success ||
echo failure` checks when both branches exit zero and satisfy the same substring
assertion (or no output assertion is present). Keep the comparison's exit status,
or use an assertion that distinguishes its results. This lint recognizes a
limited literal shell form; checks still need review for task coverage.

`$exact:<text>` requires the complete captured UTF-8 output to equal `<text>`
without trimming. For example, this checks both lines and the final newline
without generating a shell comparison program:

```json
{"name":"readme_text","command":"cat -- README.md","expect_exit_zero":true,
 "output_contains":"$exact:# Example\nWelcome to CAR.\n"}
```

Use a read command supported by the check's platform (`cat` in this POSIX
example). Expected text is limited to 64 KiB. The local shell capture must be
complete and lossless; truncated, invalid-UTF-8, or unattested remote-substrate
output cannot pass this assertion. Stdout and stderr use the existing combined
capture format, so diagnostic text also prevents equality. Exit and timeout
requirements still apply. Binary data and larger files need the repository's
own tests or a bounded digest check. This reserved form requires a runtime that
supports exact output; older runtimes interpret it as an ordinary substring.

There is **no maximum check count** — a 95-check contract is legal, and every
check runs and is reported. Two controls do bind:

- **Duration.** `timeout_secs` is an optional explicit cap for that check. The
  global `--max-check-timeout-secs` / `max_check_timeout_secs` ceiling is also
  optional and unbounded by default. With neither set, only silence stops a
  check: no output for `silence_window_secs` (default `900`, `0` disables, minimum `30`) kills
  it and records a red result. CPU use keeps a quiet check alive only while
  the check also writes files, so a check stuck in a CPU loop that writes
  nothing is stopped by the same window. The `600` in the example is therefore that
  check's own explicit cap, not a default. Time spent waiting for the
  protected Cargo home's lock comes out of that limit (or out of the ceiling
  when the check sets none); preparing its tree does not. A check that times
  out under a limit the lock wait or the session clock cut below its own
  reports `deadline_clamped: true` and is not a verdict on the work; one that
  times out on its full own limit is a real red.
- **Credentials.** Every check starts with inherited credential names scrubbed.
  A check receives a value only when it declares the uppercase environment
  name and an operator approves that declaration for its exact name and
  command. `allow_credentials: true` only removes
  `DenyCredentialAccess` from command inspection. The model shell remains
  scrubbed and has no injection path. See
  [The property that matters](#the-property-that-matters).

Before the loop starts, the contract is evaluated once against the *unmodified*
worktree. For a model-derived contract with fan-out outcomes, an all-green first
baseline is sent through one contract-repair round with the observed results and
the instruction: "These checks already pass on the untouched repository; write
checks that fail until the requested change is made." The repaired contract is
then baselined under the same sandbox, approval, timeout, and silence settings.
If every ordinary derived check is still green and no outcome is held or Not
verified, the run ends `abandoned` with `failure_class: "already_satisfied"`
and exit 2. Its message names every passing
check, backticked and comma-separated, uses `passes` for one or `pass` for
several, and ends `on the untouched code. Nothing to change.` If the repair
produces a red check, the run continues. The round emits `outcomes_step` entries
with `step: "baseline_repair"` and `started`/`finished` phases; this terminal
result uses `detail: "already_satisfied"`. Supplied contracts keep their
existing behavior and are not repaired. An exit-zero-only check that already
exits zero counts as a passing baseline check. If a held or Not verified outcome
remains beside the green runnable checks, the task stops before the work loop as
`needs_review`/`finding_needs_review` and keeps the unresolved outcome visible.

In a daemon `car code` session (not the in-process `car code-task` runner), a
derived check whose baseline fails because an outside tool or the check
environment refused it, rather than an assertion about the code, cannot grade a
change: it fails the same way before and after any edit. CAR decides this from
the command, exit code and output the baseline captured, never from a model's
opinion, and only from a diagnostic line an outside tool printed:
- a line that starts with the name of a system tool the command runs directly
  (`gh`, `ps`, `grep`, `sed`, `awk`, `find`, `xargs`, `cp`, `mv`, `ln`, `rm`,
  `mkdir`, `chmod`, `tar`, `curl`, `jq` or `sort`, as a bare name or from
  `/bin`, `/usr/bin`, `/usr/local/bin` or `/opt/homebrew/bin`), such as
  `cp: b.txt: Operation not permitted`; or
- a `fatal:`, `error:` or `usage:` line when every program the command runs is
  a read-only `git` subcommand (`log`, `show`, `diff`, `rev-parse`, `fetch` and
  the like) or `cargo deny`, `cargo audit`, `cargo fmt` or `cargo machete`, with
  no option before the subcommand (a command substitution counts as a program
  the command runs).

Such a line counts when it names a remote, branch or tag ref the start-commit
checkout cannot have (`origin/…`, `refs/remotes/…`, `refs/heads/…` or
`refs/tags/…` in a `git` diagnostic such as `bad revision` or `unknown
revision`, with git's own exit 128; the baseline runs in a checkout that
imports no other branch or tag, so such a ref is missing there even when your
repository has it, except `origin/<base>`, which points at the commit recorded
when the session started), reports an operation the sandbox refuses (`Operation not
permitted`; when the command runs only `git`, only with git's exit 128), or is a usage error with that program's own usage exit (2 or 64
for a listed tool or cargo subcommand, 129 for git) and a `usage:` line or an
unrecognized, unknown, invalid, illegal or unexpected option or argument.

Two baseline failures also hold a check that runs through a wrapper or a
script, such as `scripts/ci-local.sh --preflight` (car#9128). The baseline
checkout imports the start commit and the base branch, with no other
remote-tracking ref (see "Every check grades the same repository" below), and
runs with its network sandboxed, so these fail there at the start commit. They are
recognised by the shape of the output alone, which can be wrong: a script can
end on a tolerated `curl … || true` after a real failure, a task can be to make
a script work offline, and a fixture repository can lack an `origin/…` ref
because of the code. So a held check is not dropped: it runs once more on the
finished work (see "A held check runs again on the finished work" below), and
gates the delivery if it passes there.
- **A missing remote-tracking ref.** The command exits with git's 128 and the
  last line of its output is git's own `fatal:` missing-ref diagnostic (`Not a
  valid object name`, `bad revision`, `unknown revision` or `couldn't find
  remote ref`) naming an `origin/…` or `refs/remotes/…` ref, for example
  `fatal: Not a valid object name origin/release`. A missing `refs/heads/…` or
  `refs/tags/…` ref is not held this way, because a fixture repository can lack
  it because of the code. Not when any segment of the command starts a program
  named `git` from inside the repository, points git at another repository
  (`git -C`, `--git-dir`, `--work-tree`), or sets or exports a `GIT_*`
  variable, seen through `timeout`, `env`, `nice`, `command`, `exec`, `nohup`,
  `time`, `stdbuf` and `sh`/`bash`/`zsh -c '…'`. This list is not extended
  further: a shape it misses is caught by the run on the finished work, not by
  another pattern.
- **No network.** The check ran with its network sandboxed and the last line of
  its output is a no-network diagnostic from an outside tool, worded the way
  that tool words it, or a link checker's line:
  - `curl: (6) Could not resolve host: …` or `curl: (7) Failed to connect to …`
    (curl's own error prefix);
  - `fatal: unable to access '<url>': …` with a resolve or connect failure
    (git's HTTP transport: `fetch`, `clone`, `ls-remote`, and `cargo deny`'s
    advisory fetch);
  - `ssh: Could not resolve hostname …` (ssh, as git's SSH transport);
  - `[6] …` or `[7] …` with a resolve or connect failure (cargo's rendering of
    a registry or git fetch error);
  - `000  <url>` (the status a link checker built on `curl -w
    '%{http_code}'` prints when it cannot connect).

  The line must name a host, and none that is loopback (`localhost`, `127.…`,
  `::1` or `[::1]`, `::ffff:127.…`, `0.0.0.0`): a local server that did not
  start is a real failure. npm is not on the list, because its last line is
  the path of its debug log, not the network error. A line the repository's
  own program prints in its own words (for example `dns error: … nodename nor
  servname provided` from `cargo run` or `./target/debug/tool`) is never
  classified. A script or program that forwards curl's or git's own line is,
  so when the task is to make it work offline, the check is held at the start
  and gates once it passes on the finished work. Not held either
  when the line is a warning, when a 4xx or 5xx status appears beside a URL
  anywhere in the output, or when the output shows a failing test or assertion.
  A bare `FAILED` summary line, such as a link checker's `==> FAILED. 25
  link(s) do not resolve`, does not count as a failing test here; `test
  result: FAILED`, a pytest `FAILED path::test` line, `AssertionError`,
  `panicked at`, a Python traceback, Go's `--- FAIL` and a TAP `not ok` do. A
  harness's own `FAIL:` line is not recognised, which is one reason the held
  check runs again on the finished work. The reason reads `the check sandbox
  has no network:` followed by the line.

A repository script's own wording of a missing ref (for example `origin/main
is unavailable`, exit 2) is not git's diagnostic and stays a gate; such a check
can still turn green in the worktree. Both are decided from the last 4 KiB of
output the baseline kept, so a 4xx status printed only before that tail is not
seen; a link checker that lists its failures again in a closing summary is
read correctly.

Anything else is never classified, whether it runs directly or through a
wrapper such as `timeout`: an interpreter, a script, a test runner, `cargo run`
or `cargo test`, a program inside the repository, or any program not on the
list. A check of a new option on the repository's own program is the
requested behavior's red baseline and stays a gate, and so does a failure the
list does not name: a red check stays red. Output that also shows a failing
test or assertion (`AssertionError`, `FAILED`, `test result: FAILED`,
`panicked at`, a Python traceback, a TAP `not ok`) is never classified either,
except as described above for the bare `FAILED` summary of a link checker.

A refused operation (`Operation not permitted`) also counts on a `ps:` line
when a script the check runs called `ps`, not when only `git` or `cargo` ran
and printed that text (for example `ps: sysctl: Operation
not permitted` from a repository script): the sandbox refuses it whatever the
code does. A `mkdir:`, `cp:` or other tool line a script printed stays graded,
because where a script writes can be the bug. If your task is
to stop calling that tool, the confirm screen names the held check, so revise
it there.

A classified check is first part of the one baseline reassessment, with
feedback asking to keep it, or replace it with a check that grades the same
behavior and runs here. A reassessment that removes such a check does not drop
it: it stays under Not verified. A check still failing that way afterwards is
moved out of the contract to `Not verified by this contract`, with the
diagnostic line and exit code as its reason, and the confirm screen lists it
there (car#8540).

**A drafted check that calls a script wrongly is redrafted once, then marked**
(car#10861). When a check CAR drafted runs one repository script and that script
rejects the call, the baseline reassessment asks for the call to be corrected.
If the check is still called that way, the contract description ends with
`CHECKS CALLED WRONGLY —` and, for each one, "This check did not run:
`scripts/x.py` rejected how it was called. Keep it only if the work adds this way
of calling it." The check is never held or passed for this reason: it stays red
and gates the delivery. All of these must be true:

- the check exits 2 or 64 without timing out, and prints a `usage:` line naming
  the script, with no failing test or traceback. A shell script that hands its
  own arguments, unchanged, to another file in the repository (`"$@"` and
  nothing else after the file) may print that file's `usage:` line instead. CAR
  reads both from the start commit. This does not apply when the request names
  either file, or when the check passed the script no arguments;
- its command is only the script, run directly or as `python3 scripts/x.py` or
  `bash scripts/x.sh`, with no pipe, `&&`, redirection, variable or wildcard;
- the script exists at the start commit;
- the request does not name the option the script rejected.

The checks in a supplied contract and your own `/check` commands are never
redrafted or marked for this.

**CAR says when nothing tests the main thing you asked for** (car#10861). The
same model review that looks for missing outcomes also names your main change
and the checks that test it. If none of the checks that decide the delivery is
one of them, one line appears above the checks and in the outcomes file:
"Nothing here tests the main thing you asked for: *reject short waits in nested
test modules*." When CAR knows why, it adds the reason, such as "CAR refused the
check it drafted." If a check was added or rewritten after the review, CAR
cannot say that nothing tests your change. When it refused the main check, it says that
instead: "CAR refused the check it drafted for the main thing you asked for: …"
The line never blocks the task, and you can press `c` to ask
for a check. It covers only the main change, not every part of a request.

No line does not mean the change is well tested. The review reads each check's
command and description, not the tests it runs. For example, one task's check ran
an existing test module and its description promised new regression tests. The
review counted it, although nothing made sure those tests would be written. There
is also no line when the review gave no usable answer, when you continue a task
with a new request, or when a check that decides the delivery was added or rewritten
after the review, by CAR or by you, and CAR refused no main check.
Read the checks before you confirm.

**A held check runs again on the finished work** (car#9128). When every bound
check is green, and before the delivery choice, each check held for its
environment runs once more, the way the independent verifier's `run_check`
runs a check: in a fresh copy frozen from the finished work through the
trusted start-commit import, with the check's own session-start files
restored, never in the coder's worktree. The coder's refs, `.git/config` and
`GIT_*` state do not reach that run, so a pass there is one the verifier
reproduces. It runs once per green finish, never on every iteration. A check
that exits 0 there moves back into the contract and its outcome back among the
verified ones: it gates the delivery like any other check, and the independent
verifier sees it. Anything else (a non-zero exit, a timeout, a copy that could
not be made, or a different failure, for example the preflight getting past
the ref and stopping on `Operation not permitted`) leaves it under Not
verified, with that run's last line added to its reason (terminal escapes
and control characters removed and capped at 240 characters, as the baseline
diagnostic is); a changed diagnostic
never makes it a gate. A check whose own files the work changed is not
promoted on a pass, because that pass is not evidence. Its own files are
those it names, the scripts they run, and every file the check's protected
surface captures for it alone, including test files named only inside inline
code (`python3 -c`, `node -e`). The reason names those files, cleaned the same
way, at most five of them. After a promotion the verifier's frozen copy, and
any later refresh of the review, restore the promoted check's own
session-start files too, so they grade the same bytes the re-run passed on. A held check that
reaches the network, a baseline capture and a differential check are not run
again. What the re-run recovers is a check the work itself fixes, such
as a script made to work offline or a fixture repository given the ref it
lacked. What remains: an environment-shaped defect the coder leaves unfixed
ships disclosed under Not verified, as any held check already could
(car#8576). The same applies after a plain-English revision of a
derived contract, and the revision's message names each check it held. It never
applies to a supplied contract, an agent project, or a check set with `/check`:
a `/check` check keeps its command for the rest of the session, through later
revisions, and is never sent back for repair. If every draft of a plain-English
revision still has a command CAR refuses, the last draft is taken only when it
does what you asked, removes, changes or adds no other check, and keeps
checking every earlier requirement that was checked before. Otherwise your
checks stay as they were and the message says why (car#10861). If every check is held, confirm
asks you to revise the contract to add a check that can run here. A derived
check that could not start at all (exit 126 or 127, a missing interpreter
module, such as a `mapfile` builtin under the bash 3.2 that `/bin/sh` is on
macOS) first goes through the one baseline reassessment; a check that still
could not start after it, or one in a supplied contract, stops the task as
unable to run (car#10013). If reassessment removes a check that exited 127
and leaves other runnable checks, the task continues with those checks. The
removed outcome appears under **Not verified** with the reason “its check
was removed when the contract was revised” (`REMOVED_WHEN_REVISED`). It
does not count as a pass.

**Every check grades the same repository** (car#9147, car#9593). A check
sees the same refs and the same shape of work at baseline, in the loop, in the
held re-run and in the independent verifier's `run_check`. Only the loop, and the
held re-run of a check that was held after a second run at the start commit, have
the repository's full history (car#12896). Every other copy holds only the
history a comparison with the base branch needs.
- `HEAD` is the session's start commit, and `refs/remotes/origin/<base>`
  points at the commit it had in your checkout when the session started
  (car#10641). `<base>` and its commit are recorded once, with the start commit,
  from your checkout and never from the coder's worktree: the target of
  `origin/HEAD`, else `main`, else `master`, the first that exists as
  `refs/remotes/origin/<name>`. So `git merge-base origin/main HEAD`, `git diff
  origin/main` and `git diff origin/main...HEAD` give the same answer in every
  place a check runs, also when you start on a feature branch, with unpushed
  commits, or after a fetch without a pull. When the recorded commit is not the
  start commit, the session records a line that says so at the start.
- A copy holds the start commit, the recorded base commit, and the history of
  each back to where they split. The commits at the split have no parents there,
  as in a shallow clone, so nothing older can be read. No tag, other branch or
  remote is copied. A branch that merged the base more than once splits at more
  than one commit, and each of those is included.
- CAR never fetches for you. A fetch during a session does not change the
  recorded commit, but it moves `origin/<base>` in the loop, whose worktree
  shares your repository's refs. A check that uses `git diff origin/<base>`
  directly can then answer differently in the loop.
- CAR works out where the history splits once, when it records the commit, and
  every copy uses that answer. It ignores your repository's commit-graph file,
  which a coder could rewrite, and refuses a copy whose history ends at the
  start or base commit when that is not where the two split.
- Reopening a retained task keeps the commit the first session recorded,
  because its coder could have moved `origin/<base>` since. If CAR can no
  longer work out where that commit and the work split, it refuses to reopen the
  task. If you merged newer base commits into the work in between, a check can
  list those changes as part of the work.
- A coder in an earlier session can move `origin/<base>` in your repository
  before a new session starts, and CAR does not notice. If that could have
  happened, run `git fetch` first.
- `origin/<base>` points at the start commit, as it did before, when the two
  commits cannot be compared: a shallow or partial clone, or a base that shares
  no history with the start commit. This is decided once, at the start: the
  session records a line that says so, and CAR logs the reason. A session saved
  before this change does the same. A checkout with no such branch has no
  `origin/<base>` in any copy, and reopening the task keeps it that way, even
  when the repository has gained one since (car#16361). A task saved by an older
  CAR without a base branch did not record why. When you reopen it, its checks
  see none either, and the session records a line that says so.
- A task does not start when Git cannot read the base branch or the history it is
  compared with, for example because an object is missing. The error says what
  Git could not read. That is not treated as a checkout without a base branch.
- If your repository loses the recorded commit during a session, the checks
  that need it cannot run, and the work is not delivered. CAR never falls back
  to the start commit then, because a coder could delete the commit to make its
  own change look smaller. Bring the commit back, or start a new task.
- To replay an old issue from an ordinary checkout or worktree, point
  `origin/<base>` at the old start commit yourself first. Otherwise the copies
  contain newer commits, which can include the real fix.
- The work is uncommitted on top of the start commit, the shape of the coder's
  worktree. The work's new files are marked intent-to-add (`git add -N`)
  before checks run, so `git diff <base>` and `git diff --diff-filter=A`
  list them, and `git ls-files --others` and `git clean --dry-run` do not. In
  the loop, a check that finds new files only through one of those two runs
  without the marks, so it still sees a stray file. A check that also uses
  `git diff` or `git status`, mentions `clean` in any other way, or lists the
  files inside a script or an inline program runs with the marks and cannot see
  new files as untracked, so a stray file can pass it. CAR reads only the
  check's command: if the command lists untracked files itself and also runs a
  script that deletes files with `git clean`, the work's new files are not
  protected from that script.
  The verifier's copies always carry the marks.
- **Your index is put back.** In the loop the marks go into the coder's
  worktree index only while checks run, after the pristine contract files are
  restored, so a protected file the work added is hidden and never marked.
  CAR saves the index first and puts the same bytes back when the evaluation
  ends or is cancelled. If the daemon is killed, it does so when it next
  starts; until then the marks stay. If you or a check staged something
  meanwhile, that is kept and only CAR's marks are removed. If git cannot
  remove the marks after a few tries (for example, another process holds
  `index.lock`), the session says which files are still marked and how to
  clear them; after a cancel, that goes only to the daemon log. CAR tries
  again before the next check run.
- If the saved index cannot be read or belongs to another worktree, CAR changes
  nothing and refuses the session's checks. The message names the folder to
  remove once you have looked at your index.
- If new files cannot be marked, the check does not run and is reported as an
  infrastructure failure, not as a verdict on the work.
- `export-ignore` and `export-subst` in `.gitattributes` are for release
  archives. They do not change the files in the frozen copies.
- In the frozen copies (the held re-run and the verifier) `start` is your real
  start commit when its files are the same there. Where they differ, `start` is
  one new commit whose parent is the real start commit, so a count of the
  commits since `origin/<base>` is one higher there. The usual difference is a
  Git LFS file you did not change: where the session base holds an LFS
  pointer and your checkout holds the object it names (same sha256 and size),
  the start commit holds that object, so the file is not a change between
  `start` and `delivered`, and every check reads the bytes your checkout has.
  In a check's own repository, whose `HEAD` is the session base, CAR adds a
  repository-local LFS clean filter that maps exactly those objects back to
  their pointers, so `git status` and `git diff` show no change for such a
  file, and any other bytes, such as a check rebuilding the file, show as a
  change. A whole-tree diff against the
  real session base in the verifier's copy (below) still shows such a file as
  pointer against object; a diff against `start` does not. The verifier's
  copy also holds the real session base commit, as `refs/car/source-base`,
  so a shell probe that names it (`git diff <base> -- <path>`, `git show
  <base>:<path>`, or its abbreviated id) resolves it as a check run does. The check's
  repository index carries no file stat data, so its first `git status` or
  `git diff` rehashes every file, and it holds its own copy of the start
  commit's objects, so each verifier check run costs that much more disk until
  the run's directory is removed.

**A refused process start is held, not graded** (car#9147, car#10641). macOS
refuses to start a setuid or setgid program, such as `/bin/ps`, from any
sandboxed process. When that is the only reason a check fails at the start
commit, CAR holds it under Not verified and runs it again on the finished work
like any held check.

- **What counts as a refusal.** Node's and Bun's `spawn ... EPERM`, Python's
  `PermissionError: [Errno 1] Operation not permitted: '/bin/ps'` (also through
  `unittest` and `pytest`), and Go's `fork/exec /bin/ps: operation not
  permitted`. The line must name a root-owned setuid or setgid file on this
  Mac. A check's output alone never proves a refusal.
- **What it must explain.** Every failed test and every traceback. One
  unexplained failure keeps the check graded, and so does a crash or `error:`
  line that is not a refusal, or test totals that count more failures than the
  refusals explain. A plain sentence with no error word is not recognised as a
  failure.
- **What stays graded.** A failure on one stream with its refusal on the other,
  a refusal with no failed test, and Rust's `Operation not permitted (os error
  1)`, which does not name the program.
- **Decided once.** CAR reads the whole `stdout.txt` and `stderr.txt` when the
  start-commit run ends and saves the answer with the result, so removing the
  evidence later cannot change it. A stream that is missing, unreadable, longer
  than 16 MiB, or withheld by the evidence writer leaves the check graded.

The reason reads `the check sandbox refused to start a process:` followed by
the line and the exit code. A program can still print a perfect copy of a
refusal that names `/bin/ps`. Its check is then held and run again, and is
never counted as passed.

**`ps` runs inside the check sandbox** (car#11018). macOS refuses to start a
setuid program, such as `/bin/ps`, from any sandboxed process, so a script
that hides `ps`'s error and reads its empty output (a sweep that asks whether
a lease holder is alive) failed at baseline and on the finished work alike.
CAR puts an ad-hoc signed copy of `/bin/ps` without the setuid bit first on a
sandboxed command's `PATH`, beside its other sandbox tool shims, and makes it
again when `/bin/ps` changes. It reads only what an unprivileged program in
the sandbox can already read. A command that names `/bin/ps` by its full path
still gets the refusal, which the rule above covers. If `codesign` is missing
or refuses, CAR logs a warning and `ps` stays refused.

**A check no correct edit can satisfy is held, not graded** (car#11015). A
derived check whose baseline failure is an assertion its own inline Python
script raised before printing anything else (one traceback, every frame in
`<stdin>` or `<string>`, ending in `AssertionError`) goes to one model review
before the contract review, in preparation and after a `coder.revise_contract`
re-baseline. The review sees the check's command, its output, the script line
that failed, and the lines of the files the command names that share its
identifiers. It answers, per check, whether some edit that correctly makes the
requested change could make it pass. A check it answers no for, with a
reason, is held under Not verified with the reason `its check fails at the
start commit for a reason no edit that makes the requested change can remove`
followed by the review's reason, and runs again on the finished work like an
environment hold: it gates the delivery only if it passes there. Typical cases
are an assertion about the start commit itself (`git show <commit>:<path>`)
and a pattern that omits syntax the code needs (`label ==` where the code has
`*label ==`). Every other failure keeps gating: a test runner's failure, a
traceback from a repository file, a non-assertion exception, any output before
the traceback, a check the review answers yes or unsure for, a reply that does
not parse, and the operator's verbatim `/check` commands. Supplied contracts
are never reviewed. A hold never leaves the contract with nothing to turn from
red to green: when every check that fails at the start commit is one the review
answered no for, those checks keep gating, and the contract description ends
with `CHECKS NO EDIT CAN PASS —` naming each with the review's reason, so the
person revises or drops them at the contract review.

**A drafted check that may never pass is named before you confirm** (car#15515).
At the same point, one more model review looks at the first 16 checks CAR
drafted, passing or failing at the start commit, except the inline assertions
reviewed above and your own `/check` commands. It sees each check's command and
result and the lines of the files it names, and looks for three problems: the
check builds input that the code ignores or rejects for an unrelated reason
(a 41-character commit id), it forbids an edit the task or another check needs,
or it depends on something outside the repository, such as a tool installed on
this machine. The contract description then ends with `CHECKS THAT MAY NEVER
PASS —` and one line per check with the reason. The check still gates: this
review never holds, drops or passes one. After a `/check` revision the lines
stay for the checks you didn't change. After any other revision the review runs
again; if it gives no answer, the earlier lines stay. A supplied contract is
not reviewed.

**A check that fails a repair round with the failure verdict lines it showed at
the start commit asks the person** (car#11550). After a repair round (round 2 or
later, native and external engines alike), when every red gating check exits
with the code it exited with at baseline and prints the same failure verdict
lines (the verdict lines above, read from the full `stdout.txt` and
`stderr.txt` evidence, the same lines the same number of times), the loop asks
the person about each such check once. The detail a verdict line points at is
compared too: the message and the `left:` and `right:` lines after a Rust
`panicked at` line, and the indented lines under a Go `--- FAIL` line, so an
assertion that now fails with a different value is a different failure. A
round in which the builder ended in an error and changed nothing in the
worktree asks nothing. A differential, a baseline capture and a check that
reaches the network are never offered a hold. Before comparing, CAR replaces
what differs between two runs of an unchanged failure: the checkout folder
each run used, absolute temporary paths under `/tmp`, `/var/tmp` and
`/var/folders`, the builder's private temporary folder, the evidence round
number, timestamps (with or without seconds), the thread id Rust
prints in `thread 'name' (id) panicked`, and runs of whitespace. On a line
that compares nothing it also replaces clock times, process ids after `pid`,
`process id` or `process:`, memory addresses, durations and ephemeral port
numbers (32768 and up, after `port`). A line that
compares (`exceeds`, `budget`, `limit`, `threshold`, `want`, `expected`, `got`,
`==`, `!=`, `>`, `<` and the like) keeps those values, because there the value
is the failure. Other ports, counts and messages are compared as printed. A check
with no verdict line, a timeout, or evidence that cannot be read whole is never
treated as unchanged and keeps gating. The question shows the failure lines
from the start commit and from the round, both evidence folders, and two
answers: `hold` moves the check under Not verified with the reason `its check
stopped gating at a hold answer after it failed a repair round with the failure
verdict lines it showed at the start commit, so it is run once more on the
finished work, gates if it passes there, and gates again if it fails there
differently`, followed by who answered and its failure line; `gate` keeps it
gating, and the loop goes on as before. On the last repair round the question
says instead that keeping it gating ends the task with it red. Who answered is
`the person` for a client holding the host credential, `agent <id>` for a
client bound to an agent, and `a session owner CAR could not identify`
otherwise. Nothing passes on its own: no answer within 10 minutes, any other
answer, a cancelled session, a handed-over contract that locks the check, and
a hold that would leave no check to run all keep it gating. A headless session
is never asked, so it behaves as it did before. When the check is the only one
that failed at the start commit, the question says that holding it leaves no
check that shows the change works. Until the person holds a check, the
builder's repair feedback for it is unchanged, repeated-failure warning
included; after a hold, the native builder's feedback names the held checks
and tells it not to work on them. A held check stays held when an external
engine falls back to the native one. When a held check fails on the finished
work, CAR compares that failure with the one that was held, the same way, even
when the work edited the check's own files: if the failure changed (other
verdict lines, another exit code, a timeout, or output it cannot read), or the
check could not run on a frozen copy of the finished work at all, the check
goes back into the contract and gates, the task fails with it red, and the plan
shows why; if it fails the same way, it stays under Not verified with its last
line, like any held check. A task that fails before its delivery rules ran ends its reason with
`delivery rules never ran:` and their names.

**A check that failed differently at the start commit, and keeps failing, runs
there once more with the repository's history** (car#12896). The baseline runs in
a repository that holds only the start commit, while the rounds run in the coder's
worktree, which has your repository's history. A check that reads an older commit
can therefore stop early at baseline and show a different failure there. CAR
cannot tell which checks read history, so it runs any such check once more, in a
hash-checked import of the start commit with all of its ancestors, and compares that run
too. If it shows the round's failure, the person gets the same question, which
says the lines come from a second run made just then, after the coder's work. If
it passes, fails differently or cannot run, the check keeps gating. The second
run is made at most once per check each time the repair loop starts, and only
when its answer could hold the check:
- every other red gating check is unchanged since the start commit or can run
  again too;
- the failure is the one the previous round showed, or no round follows;
- the check failed at the start commit. One that passed there is not run again,
  because the change broke it, except as the next paragraph describes;
- the session is not headless, and the person could hold the check.

The cost falls on ordinary red checks too, because CAR cannot know beforehand that
the history makes no difference: one more run of the check and a temporary copy
of the repository's history. The history is read out of your repository once per
task and start commit (for CAR's own repository, about 500 MB and 13 seconds).
CAR keeps that copy while the task works, and later checks that need the history
take it from there, each into its own repository and through the same hash check.
The kept copy is removed when the task waits for your approval or for CI, or
ends; if the task needs the history again after that wait, it is read once more.

The import takes nothing the coder can change: Git recomputes the name of every
object it receives, so an altered commit or file is refused. An LFS file you did
not change holds its content, as in the rounds. A shallow or partial clone cannot
supply the whole history, so nothing is run again there and the check keeps
gating.

A check held after that second run has the history when it runs on the finished
work too, or it would stop early again and undo the hold. That costs a temporary
copy of the history in each such check's own repository, taken from the copy the
task already keeps. No other held check gets the history. If such a check fails
there the way it did when it was held, it stays under Not verified. If it
passes, it stays there too: the
independent verifier runs checks without the history and could not confirm the
pass, and the reason says so. If the history cannot be copied, the check runs
without it, and its failure says that. The baseline itself and the independent
verifier's checks still hold no commit older than the point where the start
commit and `origin/<base>` split.

**A drafted check may not write refs in the repository it grades** (car#10015). CAR
refuses a drafted or model-revised check that creates, moves or deletes a branch,
a tag or any other ref there, as `git update-ref` and `git commit` do, and says so to the
model, which can try again. So a check that is held because `origin/main` is missing
can't be made to run by forging that ref. A check may still use refs in a repository
of its own, made with `git init` in a temporary folder. CAR reads the command text,
so this does not refuse a script that writes a ref, or a check you supply yourself.
On macOS the sandbox does: the write fails when the check runs (car#10090).

**Failing tests that the start commit's run never reached run there too**
(car#14957). A check such as `scripts/smart-test.sh --base origin/main` picks its
tests from the change, so at baseline it covers little and can pass. If it is red
later and every failing Rust test it names is one the baseline run did not reach,
CAR runs just those tests at the start commit, with `cargo test … -- --exact`, in
the packages and targets cargo named. The conditions above apply here too: once
per check, never in a headless session, and only when the answer could hold the
check. If the tests fail there with the same lines, the person gets the same
question, which names the tests. If they pass, fail differently or don't exist
there, the check keeps gating, and the plan says so. It also keeps gating, with
the reason in the plan, when CAR cannot run them: cargo did not name the targets,
there are more than 20 failing tests, or no single `Cargo.lock` in the repository
root or one folder below it lists the packages. If the baseline run reached any of
the failing tests, nothing is run again, because the change broke that test. Only
output from `cargo test` is read; other test runners behave as before.

**A builder that reports it is blocked gets the same question** (car#12344). A
native builder that calls `report_blocked` ends its run, so when every red
gating check is unchanged since the start commit, the person is asked hold or
gate then, in any round, and the question carries the builder's reason. No
repair has to have been tried, so only the person can hold a check here: a hold
from an agent, or from a client CAR cannot identify, keeps it gating. A
changed or unreadable failure is not asked about and fails the task. Before
that, a report that blames only a delivery-rule check or the environment while
a gating check it does not name is still red goes back to the builder once,
naming the red gating checks: a delivery rule is disclosed at delivery and is
never a reason to stop.

A report that blames only gating checks that passed at the start commit, with
the command they have now, also goes back to the builder once. It is told that
those checks passed before its change, and to look for a change that keeps them
passing or to say which requested behaviour contradicts which assertion. A
second such report ends the run, because a test can assert the very behaviour
the request changes. If any check it names was red or did not run at the start
commit, or has a different command now, the report ends the run as before. A
builder that gives up in its closing text without calling the tool gets the
same one continuation when every red gating check passed at the start commit.

A check can pass at the start commit without running the tests that fail now,
for example when its command picks tests from the diff. It then counts as passed
there only if CAR ran those same tests at the start commit and each one passed.
If they failed there, were not run, or do not exist there, the report is
accepted. A headless run never makes that extra run, so there the report is
always accepted.

**A reviewer's reproducer that fails the same way at the start commit asks the
person too** (car#12348). A verifier FAIL or an audit defect goes to the builder for a
repair round first. When its command still fails on the repaired work, CAR runs
it once on a fresh copy of the start commit under the same sandbox. If it exits
with the same code and prints the same failure verdict lines there, the person is
asked hold or gate where the run would otherwise end. The question says that only
the exit code and those lines were compared, so the cause may still differ.
Nobody is asked when no outcome has passed, because a hold would then deliver work nothing vouches for.
`hold` stops that exact
failure of that command, for that outcome, from blocking for the rest of the
session. Another outcome or another command that fails with the same lines is a
new question. Only the person can hold: an answer sent by an agent, or by a
client CAR cannot identify, keeps the failure blocking. The outcome is recorded as
not covered, never as passed, even if the verifier later passes it on other
probes, and the audit's `unresolved` items name the
claim, the command and both evidence folders. If a later audit makes another
claim about the same held failure, that claim is listed there too. `gate`, no answer, a headless
session, a reproducer with no verdict line (a bare `grep -q`), a run that could
not be made at the start commit, and a failure with any other line all keep it
blocking.

**A verifier check that only lacked a download asks the person too** (car#12413).
The verifier reruns a contract check with a private home folder and no network.
It now finds the ONNX Runtime your machine already holds, read-only, and the
probe's `caches` evidence says `onnxruntime\tseeded` or `absent`. When a check that
passed in the coder's worktree still stops in the verifier's copy, because a cargo
build script was refused a download, the person is asked hold or gate at once,
since no edit can fix it. `hold` records the outcome as not covered, never as
passed. In each later audit round, a failure the person held is listed as
unresolved only if it still fails the same way in that round. If it now passes
the list drops it and the session says so; if it fails differently or could not
be run again, the list says its state is unknown (car#12764). The question is not asked when the output shows any other error or failed
test, when no outcome has passed, or in a headless session: the failure blocks.

**What the person answers reaches everyone who judges the work** (car#12342).
The person's answer to a question the task asked, a declined edit of a protected
file included, is shown to the verifier and the auditor too, and an external
engine's next round carries it. It is kept in its own section
(`answered_questions` in the session record), apart from guidance the person
typed. The question is quoted as the builder's words, and the section says an
answer cannot waive an outcome or a check. An answer from an agent reaches only
the builder, marked as not the person's preference. No answer grants edit access
or is read as a request to edit the files it names. An answer to a
question about a password, key, token, sign-in or other credential is not
recorded. The answer itself is checked too: a secret CAR recognizes in it is
masked in the recorded copy. Either way the session tells the person
(car#12763). A secret with no recognizable shape, in an answer to a question that
does not ask for one, is not caught. The
verifier and the auditor are also told which files the contract protects, and
that the same coverage in a new file satisfies a request for coverage in one of
them.

**An answer to the coder never changes a check** (car#11015). The contract is
fixed while the task runs. Every `ask_user` question shows the person "Your
answer guides the coder. It does not change this task's checks: they stay as
you confirmed them.", and the answer reaches the model with a note that no
check changed and that a check no correct edit can satisfy is reported with
`report_blocked`, naming the check and the correction it needs. A question
that names a protected file shows the `/editable <path>` answer instead, with
a line saying that `/editable` keeps every check's command and expectation and
that the checks then run the coder's copy of the files it names. After such a
grant the model hears exactly that, with no `report_blocked` advice.

**An external engine asks through the same question** (car#13874). An
`external:<cli>` engine (Codex, Claude Code, Gemini and the rest) has no
`ask_user` tool, so in an attended session its task tells it to put a question
for the person on its own line starting `QUESTION FOR THE PERSON:`, end its
turn and stop. CAR reads that line from the engine's streamed messages and its
final message, and ignores one inside a fenced code block. When the round's
checks are red, it asks the person, naming the engine that asks, through the
same `user_input_requested` question, with the same 600-second wait,
`/editable` offer and answer path (`coder.respond`). A green round is never
held for a question: a `plan_text` event shows what the engine left open. Prose
that only ends in a question mark is not one. The answer reaches the engine's
next round, and a round whose question was answered does not use up a repair
round; a run asks at most three such questions. A headless session's task says
instead that nobody can answer. If its engine asks anyway, after a timeout or
past that limit, CAR names the question in a `plan_text` event and tells the
next round to take the most conservative choice that needs no answer.

**Codex may not be able to run every check** (car#15071). Codex's own sandbox
refuses local network ports unless the person's Codex settings allow them, so a
test that binds `127.0.0.1` can fail there and pass in CAR's check sandbox. An
`external:codex` task says so: Codex leaves the code and the test alone, runs
what it can and names what it couldn't run. CAR runs every check after its turn.
CAR doesn't open the ports itself, because Codex's setting for that would also
let the engine reach CAR's daemon, which the check sandbox blocks.

A plain-English revision is drafted with each current check's baseline result as
data: its name, whether it passed before any change, its exit code, and the
diagnostic line when it failed from its command or environment, so "drop the
checks that fail before any change" names checks the model can find. It also
carries up to four tracked files that mention at least two of the request's and
task's distinctive plain words (a lexical match, skipping words too common to
narrow the search), so a behavior described without code names reaches the code
that implements it. When the
drafting model answers a revision with every check unchanged, CAR asks it again,
up to the attempt budget, and reports the revision as not applied only after
that. The model may answer with `unable` and a one-sentence reason; that answer
is asked again once, and the reason, not generic text, is what the rejection
message shows. When an answer removes checks, the coverage review is shown
which checks it removed and decides whether your request asked for each one:
a removal never satisfies a request to add or change a check. A revision whose
every removal you asked for is applied without being sent back to restore them;
the outcome each removed check verified moves to `Not verified by this contract`
as `its check was removed at your request`, and an agreed requirement that no
remaining check verifies is listed there too. A removal nobody asked for is sent
back with the instruction to keep every existing check, and if one survives the
attempt budget its outcome reads `its check was removed when the contract was
revised` (car#8540).

D-92 treats a model-derived request as thin only when its completed enumerator-
plus-critic fan-out authored zero outcomes before filtering/repair, or the whole trimmed
request is a conservative case-insensitive no-op such as `fix it`, `make it
better`, `do something`, or `improve`. Held network checks and all other Not
verified outcomes still count as specificity evidence, even when no runnable
check remains. A held-only run stops before the work loop with
`status: "needs_review"`, `failure_class: "finding_needs_review"`, and exit 3;
it is specific, but cannot execute until a caller approves or supplies a check.
No request can be refused as thin while an outcome is listed under Not verified.

Outcome prose that promises specific printed or displayed text must have an
`output_contains` assertion or a grep/test/diff-style output assertion in its
command. The normal contract repair loop receives `check <name> must assert the
output its outcome claims`; if repair still omits the assertion, that outcome
moves to Not verified. A check the runtime would refuse to run is handled the
same way: every repair reply, in derivation, the all-green repair and the
baseline reassessment, is checked against the runtime's admission rules again,
and a reply that still has a refused check is sent back with the refusal for the
rest of the attempt budget. Only a check still refused after that moves to Not
verified (car#10014). Internal repair and reassessment prompts use neutral
fallback outcome prose and prompt-marker linting prevents them from appearing
in the outcomes file.

The refusal stands down when the tree **already carries work**, reported as
`carries_prior_work` on `contract_baseline`. That is `workspace_reused || HEAD is
ahead of the base` — the second half matters, and keying on reuse alone was the
bug: a freshly cut round-N+1 workspace is cut from the *delivery branch*, so it
already contains round N's committed work and passes at baseline with
`workspace_reused: false`. Under `--keep-workspace` a delivered round always
reaps its workspace (`kept` requires a non-zero exit), so the fresh cut is the
design's own happy path, not an edge case.

## Workspace lifecycle

`--workspace-dir` is a stable per-goal path. It is reused when it is already a
git worktree **of this repository** — ownership is the `.git` file's `gitdir`
pointer, not merely the presence of a `.git`, so an unrelated clone is refused
rather than deleted. `--keep-workspace` holds the tree on any non-zero exit — including a green
contract whose push failed, and a verify-only (`--deliver none`) run, where the
worktree is the only place the work exists.

A workspace the **caller** created and handed over is borrowed: it is adopted
as-is and never deleted, on any exit code, because the caller still needs it to
find the work. It must be clean the first time it is handed over — a worktree
with uncommitted changes in it is somebody's live work and is refused — and from
then on this command tracks that it adopted it. A round that ends before the
delivery commit (any red round, and a green `--deliver none` round) leaves its
own uncommitted edits behind, so the next round on that same path discards them
(`git reset --hard HEAD` plus `git clean -fd`, leaving ignored files and every
commit alone) and runs. Without that, the first red round left a directory only a
human could clear, and every round after it exited 3.

**The same discard runs on a workspace this command owns**, and for the same
reason. `--keep-workspace` plus a red round leaves the tree dirty; the base merge
cannot *start* in a dirty tree, which reports as `declined` and parks — exit 3
before a single model call, on every subsequent round. Commits survive the
discard, so a green round whose push failed still re-delivers its work rather
than redoing it.

That licence to discard is **released as soon as a run ends with the workspace
clean** — which is what a green delivery leaves, having committed everything.
Nothing of this command's is then left to discard, so the directory is handed
back unclaimed and anything that appears in it afterwards is treated as somebody
else's: a later run refuses rather than resetting it. Cleanliness is judged with
`status.showUntrackedFiles` pinned, so a repository or global `no` cannot hide a
tree that holds nothing but new files.

`SIGTERM`/`SIGINT` cancel the run between turns, so a budget-kill leaves through
the ordinary terminal path instead of leaking a checkout and a worktree
registration in the user's repository.

A copy of build caches that is still running when the run is cancelled is stopped,
and what it had written is removed. The command waits up to 10 seconds for that
before it exits. Anything left after that is removed by a later session cleanup.

A signal during the final contract re-run, independent verification or the
delivery-rule checks stops that step at once and ends the run with
`cancelled by signal before delivery`. No branch is created or pushed and no
pull request is opened. `--deliver pr` looks for a signal once more after the
work is committed in the worktree, right before `git push`; a run stopped there
emits `delivery_started` and `delivery_failed` first. Once the push has begun, a
signal to CAR alone no longer cancels: delivery finishes and is reported as it
happened. Ctrl-C at a terminal also reaches the running `git` or `gh`, so it can
interrupt the push or the pull request request itself. The run then reports
`delivery_failed`, and the branch may already be on the remote. A second signal
exits immediately with code 130 and reports nothing.

An `/editable` offer does not grant permission: only the person's explicit grant
for the exact path changes protection. An existing pending question prevents a
new editable offer from parking. Cancelling or expiring an offer preserves other
questions. Offers are skipped during review and isolated delivery-rule checks;
waiting for an editable answer is bounded by the verification deadline.

{% endraw %}
