{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### coder

The built-in coding agent. The user states an intent; the daemon turns it
into a **verifiable outcome contract** (shell commands that must pass),
provisions a throwaway **git worktree** of the repo (under `~/.car/coder/`,
never inside the user's checkout), and works until the contract is green —
natively (CAR inference + policy-gated tools) or by delegating to a detected
external CLI (Claude Code / Codex / Gemini) — either as a single session or
through **foreman** (the verified parallel orchestrator, see the `foreman`
namespace above): decompose, farm subtasks to the CLI in parallel worktrees,
gate each patch + the integrated union, then land the verified union in the
session worktree. Auto routing is foreman-first for broad tasks; the fallback
ladder is foreman → single-session external → native (foreman declines
cleanly on `prefer_single_session`, an invalid plan, or a rejected gate; a
red contract after foreman's union falls to the native loop, which repairs
*on top of* the applied work). When a gate rejected foreman's work, the engine
that takes over is told what was rejected and why. CarCoder marks those
rejections resolved for later runs once approved work reaches the checkout or
result branch, or self-heal delivers its pull request. Whichever engine ran, **CAR re-evaluates the
contract itself** before asking for merge approval. Approved results are
published as a `car/coder/<short-id>` branch in the user's repo; the user's
checkout, index, and refs are otherwise untouched. Session snapshots persist
at `~/.car/coder/<session_id>.json`; an audit event journal sits alongside as
`<session_id>.events.jsonl`.

**Security model** — read before extending. The native engine's `shell` tool
executes on the **host** with the daemon's privileges and (deliberately) the
real toolchain + network. An inspector chain (native engine only — the
governed assistant in `assistant/governance.rs` keeps its own, wider chain)
denies the unambiguous footguns (`git push`/remote mutation, history rewrite,
`sudo`/`doas`/service managers, destructive ops and writes outside the
worktree, credential-path reads) and every route that would publish the work
around the merge gate: the forge CLIs (`gh`, `glab`, `hub`) are reduced to a
read-only allowlist — `pr view`/`list`/`diff`/`checks`, `run view`/`list`,
`issue list`, `gh api` GET, `auth status` — so `gh pr create`, `gh pr merge`,
`gh release create` and `gh auth token` come back as denials, and
`npm`/`cargo publish`, `gem push`, `twine upload`, `docker push`/`login` are
denied alongside them. The executor pins the working directory to the worktree — but this is policy
hardening, **not a sandbox**: a model can still e.g. pipe curl to sh inside
the worktree. The hard stops are the two human gates: `coder.confirm_contract`
before any work starts and `coder.approve_merge` before anything reaches the
repo. For the **external** and **foreman** engines, the coder threads the
daemon's bound MCP URL into the delegated CLI: its **CAR-namespace** tool calls
(`memory_*`, `verify`, `skill_*`) route back through the daemon's policy +
shared memgine — gated and audited — exactly like a direct `agents.invoke_external`
call. The residual limitation is narrower than before: the CLI's own **built-in**
tools (Edit, Bash, …) still run with the CLI's permissions inside the worktree
(a coder run does not attach the `car policy-check-hook` that
`agents.invoke_external` gives Claude Code), so the pinned cwd, the independent
contract re-evaluation, and the merge gate remain the containment for those.
When the daemon has no MCP listener (`--mcp-bind disabled`), CAR-namespace
calls degrade to ungoverned and delegation continues unchanged. Adapter caveat:
MCP injection currently covers the **claude-code** and **codex** adapters; the
**gemini** adapter does not yet support `--mcp-config`, so a Gemini-backed
external/foreman session runs with the CLI's built-in tools only and no
CAR-namespace tools — contained by the same pinned cwd + contract re-eval +
merge gate as the built-in tools.

State machine: `created → contract_proposed → contract_confirmed → running →
verifying → [awaiting_ci →] needs_approval → merged`, with `verifying → running`
for a repair round and `failed` / `abandoned` reachable from any non-terminal
state (`coder.cancel` → `abandoned`). A contract with `kind: "ci"` checks enters
`awaiting_ci` after local verification and audit succeed: the runtime pushes
`car/coder/<short-id>`, opens or updates a draft PR, polls `ci_for_sha` on that
exact head SHA with no short bound until every named CI check settles (or
`coder.cancel` stops it), regrades `Pass` only on `green` (`skipped` stays not
verified, never passes), and enters `needs_approval` only once all named CI
checks pass. A check whose newest run was cancelled has no result: it stays
`pending`, and when only such checks are left CAR waits up to 30 minutes for a
newer run, then ends the session as `failed` with the check named, leaving the
pull request, its branch and the worktree as they are. It ends the same way when
the pull request points at another commit (someone pushed to it or updated its
branch) and the delivered commit isn't back within 10 minutes;
`pending_ci.observation_error` names the new commit and the time CAR stops
waiting. Across a daemon restart mid-wait, `awaiting_ci` is preserved with
its `pending_ci` receipt so polling resumes on the same `(pr_number, head_sha)`.

A `kind: "ci"` check pushes the work before anyone approves it, so CAR refuses
one on a task that started from a checkout with uncommitted changes
(`inputs_snapshot` is set). `coder.confirm_contract` returns an error that names
the checks, and the session stays `contract_proposed`. A CI check that reaches
delivery another way fails the session as `delivery_failed` before any push,
with the worktree kept. To go on, commit or stash those changes and start the
task again, or confirm a contract without the CI check. `coder.approve_merge`
also refuses to publish a CI-tested commit that was built on those changes.

Independent verification begins only after the runtime's contract checks are
green. Each round creates a frozen copy and a fresh verifier conversation. The
verifier can probe that copy and submit one `PASS`, `FAIL`, or `UNPROVEN` grade
per stable outcome id. `PASS` requires recorded command evidence; Page outcomes
also require an Interceptor macOS walk and an image the verifier opened, while
Artifact outcomes require a complete read of the produced document. With a
contract, an outcome is drafted and graded as an Artifact only when its one
approved check names that document at a single literal path (`grep`, `rg`,
`cat`, `head`, `tail` or `wc` on one file; a single-quoted pattern may hold any
character, and `grep` also takes `-E` and `-P`); otherwise drafting moves it to
the Machine group and grading treats it as a Machine outcome backed by that
check, so its `PASS` cites a passing `run_check` probe. `FAIL`
requires a probe whose observed exit code misses its expectation. `UNPROVEN`
requires a typed network, credential, tool, Interceptor-session, or manual
prerequisite. A prerequisite whose descriptive fields are all blank counts as
absent on `PASS` and `FAIL`; `UNPROVEN` still requires a real prerequisite, and
the payload-free `InterceptorSession` variant remains real.

A `PASS` of an outcome that an approved contract check backs must cite a passing
`run_check` probe of that check where `run_check` can run (verifier isolation
and write confinement both hold); a shell probe alone is refused. Any other
`PASS` needs at least one cited probe that exited zero, so a probe that exited
non-zero backs a `PASS` only beside one that did. Where `run_check` cannot run,
a check-backed `PASS` that meets that exit-zero rule is recorded by the runtime
as `NOT_COVERED` instead: not a `PASS`, not a refusal. One that does not is
refused. `NOT_COVERED` is set by the runtime only; a grade that sends it is
refused. An auditor's challenge on a `NOT_COVERED` outcome is re-verified as
one on a `PASS` is. It does not block delivery, and the grade result carries
`not_covered_reason` (`verifier isolation is unavailable on this machine, so a
check cannot be kept out of the verifier shell's reach`, or `this platform
cannot confine the verifier shell's writes, so a check cannot be kept from
running verifier-planted code`). `coder.get` shows the grade's verdict as
`NOT_COVERED`.

An Agent project (a session started for a `kind: "agent"` project) has no
shell contract: its one check, `agent_scenarios_pass`, stands for the build's
in-daemon run of the generated agent's own scenarios, and its `command` is the
placeholder `(in-daemon scenario evaluation)`. For that check, `run_check`
never starts a shell. Behind the same isolation and write-confinement
requirements as any `run_check`, it materializes the graded tree, loads its
`agent.json`, and re-runs those scenarios with the same evaluator
`declagents.run_scenarios` uses, served by the session's own inference and with
the agent's tools available as they were during the build (so a tool with an
outside effect runs again). A tool call that needs approval asks the session's
approval channel, as the build's run did, so the operator can be asked again
while the session is verifying; a headless session denies it, and a prompt
whose run hits its time limit is withdrawn. The probe records exit code 0 when every scenario
passes and 1 when any fails or `agent.json` is missing or invalid. The probe
evidence keeps the whole redacted report; the verifier and the audit see its
last 4 KiB, as for any check. A FAIL reproducer replays through the same path.
A scenario run interrupted by any inference error, retryable or not, proves
nothing about the agent: whether it happens while grading, while replaying an
earlier reproducer, or in a run the audit requested, the round ends as an
infrastructure failure rather than a verdict. The re-run is bounded like the
check (`max_agent_build_wall_secs`, where `0` leaves only the session deadline
and the operator ceiling). Each completed inference call counts as session
progress, and so does the output and process activity of the agent's own tool
calls, under the same silence window as the build's, so the session's silence
watchdog still stops a call that never returns without stopping a command that
keeps working. The verifier's and the audit's `shell` treat that placeholder the same
way: naming it there re-runs the scenarios, bounded by a time limit that shell
call names (otherwise by the check's own, so a replay gets what the first run
got), instead of starting a shell, so an audit reproduction that copies
the probe's command gets the real result rather than exit 127. Like every
`run_check` tree, the copy the scenarios run in is an export of the graded tree
with no `.git`, as is the scratch directory a registered agent runs in. An agent whose `agent.json` names a `working_folder` (a Build an Agent folder agent) instead runs each scenario in its own fresh copy of that folder, with the folder agent's tools, as its build and `declagents.run_scenarios` do. A check an operator added to an Agent project's contract with a real
command runs as that command, like any other check.

Every verifier `shell` probe carries a required `outcome_id` (or the literal
`"_unscoped"` for exploration no grade may cite), and a grade cites only probes
recorded under its own outcome. The verifier's shell has no credentials, no
keychain, and a throwaway HOME, and it may write only its working copy and
its evidence store: it cannot write the shared cargo target directory, the
system temporary directories, or anything else, so it cannot re-run a build
the way the builder's checks ran it. A probe that starts a CAR fleet job
(`car fleet test`, `build`, `check` or `clippy`) is refused before it runs,
because the shell cannot reach the fleet; the refusal sends the verifier to
`run_check` where that can run, and does not end the round. Only the plain
spelling is recognized: a quoted word (`car "fleet" test`), a path to `car` or
a job started inside a script file still runs, and fails. Contract checks are
graded through `run_check {outcome_id, check}` instead. It runs one contract check, by name:
any check a frozen outcome names that declares no credential, and any check
whose every declared credential the operator approved (supplied contract or
`coder.confirm` `approved_credentials`), with only that approved credential
injected. The verifier input lists those names as `approved_checks` and maps
each outcome to the check that backs it as `outcome_checks` (outcome id to
check name); the verifier is instructed to call `run_check` first for every
outcome in `outcome_checks` and grade from its result, using its shell only
for further independent probes and for outcomes no check backs. The runtime
enforces the mapping: `run_check` refuses any other check for that outcome,
and refuses an outcome whose own check is not approved. It never runs the verifier's working copy: each call
materializes a fresh checkout of the graded tree id from a runtime-owned
repository the verifier's shell cannot reach, re-hashes what landed on disk and
refuses unless it is that tree id, and runs it with a
throwaway HOME and the same real-home credential-store denies as the
verifier's shell. In a repository the operator trusts (the session's pinned
`coder-trust.toml` decision), `run_check` instead runs with the credential
posture the builder's contract checks get in that repository: the real HOME,
the macOS keychain and securityd, the real `~/.azure` and `gh` config, and
git's credential helper. On macOS that posture also includes ordinary
dependency network access, so a check that needs a signed-in `az` or `gh`
session or an uncached package can pass in an unattended run. Linux does not
turn repository trust into a network grant: builder shells remain in a private
network namespace so the daemon's host-loopback ports stay unreachable, and
`run_check` remains unavailable there as described below. A trusted check may
also write the Azure CLI's config directory (`AZURE_CONFIG_DIR`, else
`~/.azure`), which `az` rewrites on every call. There, a contract check that
declares no credential is also runnable when a frozen outcome names it. Every
other property below still holds in a trusted repository, the private
TMPDIR and CAR_HOME included (they are per-run directories whichever HOME the
check uses). On macOS they live in a short random mode-0700 directory under
canonical `/tmp` (`/private/tmp`), and `run_check` refuses before launch if the
CAR_HOME or TMPDIR socket path would exceed the platform's `sun_path` limit.
The verifier's own shell never gains that posture: the real
`~/.azure` and any `AZURE_CONFIG_DIR` are among the stores it cannot read. On macOS the verifier's shell may write only to its working
copy and its evidence store (which holds its throwaway HOME and a private
TMPDIR); Seatbelt denies every other write, the real HOME, shared `/tmp` and
caches included, so nothing it writes can land on a check's PATH. The check's
checkout is writable, as the builder's worktree is, so a check that writes into
its own tree (`npm pack`'s prepack, generated sources) behaves the same; only
that `run_check` may write it, and each call gets a new one. `run_check` may
write a fresh check-private Cargo target copied from the repository-keyed
trusted baseline target store. Its Cargo home is a stable repository-keyed path
under the daemon state root. The baseline publisher and every `run_check` take
that path's exclusive lock for the whole protected run, remove the previous
materialization, and seed it without credential files from the pristine
operator Cargo home. Protected checks for one repository therefore serialize,
cannot observe one another's Cargo-home writes, and retain the registry source
pathname Cargo needs to reuse trusted target fingerprints. A lock wait that
exhausts the check's own budget is an infrastructure failure, not a red check.
A shorter lock wait comes out of the limit the check runs under (its
`timeout_secs`, else `max_check_timeout_secs`); seeding the home and copying the
tree do not. A check that then times out under that reduced limit is starved,
not judged: a baseline result reports `deadline_clamped: true`, and a
`run_check` result carries `"deadline_clamped": true`. One that times out on its
full own limit is a real red.
Builder children are always write-denied the stable Cargo-home path; only the
protected check process receives the exact temporary carve-out. On Linux hosts
without CoW, the existing cold empty or full-copy behavior remains, now at the
stable path. The verifier's shell can write
neither Cargo location and cannot read the target or protected Cargo home.
Each `run_check` tree also gets the resolved SwiftPM dependency state
(`.build/repositories`, `checkouts`, `artifacts`, `registry`,
`workspace-state.json`) of every remotely pinned package, cloned from the
operator's checkout and relocated, because the check has no network to fetch
it. When a check fails, a package whose pins that checkout cannot satisfy is listed
in the result's `dependency_preparation` array with the `swift package resolve` fix; see
`docs/car-code-task.md`.
`run_check` never reads a `.cargo/config.toml` inside the graded tree to decide
what it may write. It gets a private TMPDIR and CAR_HOME outside every verifier-writable directory,
and points `npm_config_cache`, `npm_config_logs_dir`, `PIP_CACHE_DIR`, and
`XDG_CACHE_HOME` into that private directory. It grants no write to HOME for
those caches; the existing Seatbelt write roots and read rules are unchanged.
It refuses if the PATH it will actually receive (the daemon's plus the
user's login-shell entries) has an empty, relative, or verifier-writable
entry. Hardlinks out of the working copy are refused by the same write
confinement. It
needs verifier isolation and that write confinement; where either is missing
(Windows today, or a machine whose sandbox is unavailable) `run_check` refuses,
so the verifier is not offered it: its tool list leaves `run_check` out, the
input carries no `approved_checks`, and it grades check-backed outcomes from
its own `shell` probes, which record a `PASS` as `NOT_COVERED`. The builder's
shell is unaffected.
Any other name is refused. The run is recorded as a probe with
`check: "<name>"` and `passed`: whether the run met the check's own
assertions (`expect_exit_zero`, `output_contains`, no timeout), judged on the
unredacted output exactly as the builder's contract gate judges it, while only
redacted output is stored or shown. A `differential` check's comparison is
judged at the builder's gate only. A PASS may cite a check probe only when
`passed` is true; replay re-runs such a probe through `run_check`. Two limits
are inherent to operator-approved checks and are not new here: the check's
script comes from the delivered tree, so the builder wrote it; and redaction
replaces the exact credential value, so output that transforms the value
(reversed, encoded, split) is not caught. Approve a credential only for a
check whose script you trust.

An outcome the verifier leaves ungraded is recorded `UNPROVEN` with
`no_verdict: true`, no prerequisite, and a running `missed_verdicts` count.
It is re-verified in the next round (at once, in a fresh round, when nothing
else is red). An outcome left ungraded in any two rounds in total, consecutive
or not, ends the session as `failure_kind: "verification"` with a reason
naming `verifier gave no verdict for <ids>`. A verifier round has no turn
budget: it ends when every outcome is graded, when the verifier stops calling
tools, or after 30 consecutive turns that grade no outcome for the first
time (the builder's no-progress limit); new probes, re-grades, and flipped
verdicts do not count as progress.

If the runtime cannot build the frozen copy it grades from (a directory, git,
or tar step fails, including writing the copy, or Git failing to start or
being killed while it reads the worktree: any Git exit other than its own
error codes 128 and 129, which on Windows includes the exit code 1 a killed
process reports), or cannot set up the verifier that
grades it, re-hash it, or diff it, the session ends as
`failure_kind: "infrastructure"` with a reason beginning `verifier
infrastructure failure` — the delivered tree was not graded, so this is not a
verdict on the code, and the workspace is kept. Delivered inputs that cannot
be frozen as given (a nested Git repository; a symlink that leaves the
worktree, points nowhere, loops, runs through a file, or crosses a directory
it cannot search; an unsupported file type; an invalid delivered path; a file
or directory whose permissions deny reading it; a delivered Git index Git
cannot read; or a worktree `.git` link Git rejects) still end as
`failure_kind: "verification"`. The builder can change each of those, so a
fault in any of them stays a verdict rather than moving the run out of the
scored results. For the same reason the worktree's Git common directory is
recorded when the worktree is provisioned, before any builder turn, and the
frozen copy takes its start tree from there rather than through the
worktree's `.git` link.

A red round returns the session to `running` with outcome-scoped repair text.
The native loop receives it once as opening feedback, including after an
external fallback. Each external invocation gets it appended to the task.
The Foreman planner receives the same text verbatim. Workers receive the
subtask prompts the planner writes, which may summarize or omit that text.
Agent-project builds receive the original task without this repair text.
Before round 2 or later, CAR replays every prior FAIL reproducer in the new
frozen copy; one that still fails ends the session as `failure_kind:
"verification"` without starting the next verifier. A builder may answer a
prior UNPROVEN outcome with the native-only `cannot_show_here {outcome_id}`
tool. CAR tests a satisfiable prerequisite itself; a newly runnable probe that
still fails becomes a FAIL for the next repair round. A declared outcome also
gets one fresh verification pass. If it is raised UNPROVEN again, the existing
headless stuck stop ends the session instead of cycling through the builder.
A daemon session (interactive, or headless through `car code --yes` or the
SDK's `headless: true`) adds up every `cannot_show_here` declaration from the
builder's runs, so a builder that declares one outcome per request still
reaches that fresh pass. A graded round settles the declarations, except that when the rule below gives
another round, every declared outcome graded UNPROVEN with the same
prerequisite kind stays declared for that round, and the builder is not asked
to declare it again (when the prerequisite kind changes, that outcome's earlier
declaration is cleared as described below).

An external or foreman engine (`external:<cli>`, `foreman:<cli>`) has no
`cannot_show_here` tool. When the builder run that just finished was such an
engine, CAR declares for it every outcome the round before graded UNPROVEN
(other than an UNPROVEN on a `kind: "ci"` check) instead of asking it to
declare. Its session then gets the same fresh pass, prerequisite checks,
earned round and limit as a native session, and the stop reason says that CAR
made the declaration for that engine. A run that fell back to the native loop
declares for itself.

Here an open outcome is one that is not PASS, NOT_COVERED, confirmed by the
person (see below), or an UNPROVEN grade on a `kind: "ci"` check. The rule below applies to a graded round in
which every open outcome is a declared outcome graded UNPROVEN. A FAIL, a
missing verdict or an undeclared UNPROVEN beside them gives the builder
another round instead, and that round does not count toward the limit below.

For a declared outcome graded UNPROVEN with the same prerequisite kind as the
round before, CAR checks whatever it can check itself:

- A Manual prerequisite: nothing can satisfy it. Where a person approves the
  run, CAR has already asked them, as described next.
- A NetworkApproval prerequisite: whether the session's confirmed contract
  approves network access for that check (contract approvals are fixed at
  confirmation and are not granted mid-run).
- A Credential prerequisite: whether the session's confirmed contract approves
  that credential and a live secret value is currently resolvable for it. An
  approved credential whose secret is missing is treated as unsatisfied; adding
  the secret later satisfies the recheck and earns one round.
- A Tool prerequisite: whether the binary is on the daemon's PATH.

An unsatisfied prerequisite stops the session. The first time the check finds
an outcome's prerequisite satisfied, CAR runs another round (including when
that happens on the 3rd qualifying round before the cap below), so a tool
installed or secret added after the declaration gets the round that can use it.
If a later round grades that outcome UNPROVEN with the same prerequisite and it
is still satisfied, the verifier had it and did not use it, and the session
stops.

An InterceptorSession prerequisite is not checked here, so it gets another
round. When a declared outcome's prerequisite kind changes since the round
before, CAR clears the builder's earlier declaration for that outcome, notifies
the builder of the new prerequisite kind in verification feedback, and gives
another round so the builder can address it or declare against the new
prerequisite. These rounds are bounded: once a declared outcome has been graded
UNPROVEN in 3 qualifying rounds without another open outcome (unless the 3rd
round's prerequisite is newly satisfied and has not yet used its earned round),
whatever its prerequisite and whatever the builder changed in the tree, the
session stops. A round that grades the outcome anything else starts its count
again.

While any declared outcome still earns another round, the session runs it.
Otherwise it ends as `failure_kind: "verification"`. The reason names each
outcome, its prerequisite and what was checked, or how many rounds it stayed
UNPROVEN. It also names the outcomes graded PASS (and NOT_COVERED) in that
round, says nothing was delivered, and gives the worktree path; the worktree
is kept.

Before a session a person approves would stop on Manual prerequisites, CAR asks
that person. It asks once per outcome, through a `user_input_requested` event
with a `request_id`, and only when every open outcome in the round is UNPROVEN
with a Manual prerequisite, was graded the same way the round before, and was
declared (or confirmed in that earlier round). The question gives the outcome,
the prerequisite text and the delivered tree. `confirm` in `coder.respond` from
a host connection records the outcome in `verification.person_confirmed`. Any
other answer, no answer, or `confirm` from an agent or an unidentified
connection leaves the session to stop as above. CAR never asks when a FAIL or
another prerequisite kind is open, when the audit challenged the outcome or a
protected finding is what left it UNPROVEN, in a headless session, in a session
an agent started, or in a Build an Agent session.

A confirmed outcome keeps its UNPROVEN grade; it is never recorded as PASS. The
confirmation counts only for that outcome, prerequisite text and delivered
tree, so any later change needs a new one. `coder.approve_merge` with
`delivery: "branch"` is refused when the confirmed work includes the
checkout's uncommitted changes, which a branch leaves out; `"checkout"` still
works while the checkout's files are as they were when the task started. A prerequisite too long to show whole, or that holds a redacted secret,
is not offered. The audit below still runs, is told
which outcomes the person confirmed, and can still refuse the work: a defect
blocks as usual, and a challenge to a confirmed outcome is handled like a
challenge to a PASS. Each confirmation is listed in the audit's `unresolved`
items and as a `CAR-Person-Confirmed:` line in the delivered commit message or
pull request.

Two backstops also end the session as `failure_kind: "verification"`, with
the same kept-worktree tail in the reason:

- A round grades the same delivered tree with the same verdicts and
  prerequisite kinds as the round before it, a FAIL included. Manual
  prerequisite wording is not compared, because each round's verifier writes
  it afresh.
- The builder runs again after a request to declare and still does not answer
  it. Only a native builder is asked; CAR declares for an external or foreman
  engine as described above.

Rounds with no open outcome continue to a read-only audit. Its serving model must attest a
vendor different from every writer's actually served vendor (each model in
`authored_by`, plus an external CLI whose edits the native loop repaired),
recorded as `verification.audit.builder_families`, and it is never an
Anthropic model. Each finding has `kind: "defect" | "challenge" | "note"`.
For legacy replies, missing `kind` plus a non-empty trimmed `reproduction`
means `defect`; otherwise it means `note`. Explicit notes never execute a
reproduction. A known outcome id remains scoped, and a recorded scoped probe id
maps to its outcome. Missing, unknown, and unscoped ids instead use the reserved
`_audit_session` grade, preserving the original id in the claim. Defect
reproductions run only through the confined verifier shell (`_unscoped` for a
session defect): non-zero makes the affected grade FAIL, while zero, a tool
error, or no reproduction makes it UNPROVEN with a Manual prerequisite.

A challenge says a PASS lacks proof. A session challenge applies to every PASS
outcome. Each challenged outcome gets at most one fresh verifier round, whose
runtime-owned input carries `audit_challenges: [{outcome_id, reason}]`; PASS is
accepted only when it cites a probe recorded in that round. Otherwise the
runtime makes it UNPROVEN with the reason as a Manual prerequisite. A repeated
challenge after that recorded round goes directly to UNPROVEN and the normal
builder repair/stuck-stop path. Challenges on already FAIL or UNPROVEN outcomes
are recorded without opening another round.

An audit question may carry `outcome_id` and has
`what_would_decide: {read: string[], run?: string}`. Reads stay inside the
frozen tree or the allowlisted probe-evidence layout, and typed runs use the
confined verifier shell. Legacy free text is accepted for persisted sessions,
but is never executed; existing repo-relative file paths are extracted and
read. One follow-up resolves all current questions. Notes, questions, and blind
spots use the replacement reply, but defects and challenges are sticky. CAR
assigns each blocker a stable `defect_id`; omission does not remove it. Only
`withdrawn: [{defect_id, reason}]` with an existing id and non-empty reason
removes one, and the attestation records `{defect_id, claim, reason}`. Invalid
withdrawals remove nothing. Follow-ups are stably deduplicated and stop when no
question remains, no request is new, or three rounds have run.

`coder.get` exposes the current `verification: {round, grades, probes,
isolation, audit?, not_checked?, kept_on_this_mac?, challenge_reverifications,
protected_findings?, person_confirmed?}` receipt, including
notes, withdrawals, remaining unresolved questions, and each challenge
outcome/reason with the round that re-verified it. `protected_findings:
[{outcome_id, claim, reproduction, files}]` lists the audit defects that only
inspect protected files and that nobody has held; delivery is refused while it
has any, whatever the grades say, and it is absent when empty.
`person_confirmed: [{outcome_id, prerequisite, tree_id, answered_by}]` lists
the outcomes the person confirmed themselves; an entry counts only with
`answered_by: "host"` and the receipt's own tree and prerequisite text, and it
is absent when empty. `not_checked` is set, with
no `audit`, only on a Build an Agent session that had no auditor (see
`auditor_model`), or whose builder draft has `local_only: true`. For the
latter, `kept_on_this_mac: true` is also set and there are no `grades`: the
delivered tree is frozen as usual, but no verifier or auditor model is
called; with the build's own spec writing, repair and test cases also routed
only to models on this Mac (see `declagents.invoke`), nothing the agent's test
cases read leaves the Mac. The agent's own test cases, which the build
requires to pass, are its only check. `coder.approve_merge`, checkout delivery, branch delivery,
and headless PR publication re-check that every grade is PASS (or NOT_COVERED, or confirmed by the
person for the graded tree), isolation is
sandboxed, and either the audit has neither defects nor unanswered challenges
and its vendor is none of `verification.audit.builder_families` (every writer's
vendor; an attestation saved before that field existed is checked against
`builder_family`), or, for a Build an Agent session
only, there is no audit and `not_checked` is set (with `kept_on_this_mac`,
there are no grades to re-check). Notes, valid withdrawals,
and unresolved sensitivity questions remain recorded but do not block delivery.

The legacy live fixture intentionally no longer delivers: its kindless
machine-1 and machine-4 reproductions exit zero, so both outcomes are UNPROVEN.
Its kindless `_unscoped:probe-1` finding has no reproduction and remains a
session note. Relabeling the affirmations as explicit notes delivers and keeps
the notes and unresolved question on the receipt.

There is a second, non-failure terminal: **`reported`**. It means the session
concluded that *no code should change* and the runtime accepted that — a correct
outcome with no diff, rather than a loss. Reaching it requires a contract the
session's own model did not author (operator-supplied, human-confirmed, or
runtime-generated) whose every check already passed against the untouched
worktree. A conclusion that needs human judgement instead parks at
`needs_approval` and is never auto-promoted.

**The daemon does not yet produce `reported` itself** — only `car code-task`
does. It still appears on this surface, because a CLI-run session persists its
snapshot under the same `~/.car/coder` state root the daemon merges into
`coder.list`, so a client must already tolerate the value. The daemon-side gate
for accepting or rejecting a parked finding is not implemented; until it lands,
a `needs_approval` session on this wire is always a merge gate. The worktree is removed on
terminal transitions (unless `keep_workspace_on_failure` is set — see below —
in which case a `failed` session's worktree is retained for postmortem).

**Operator config (`~/.car/coder.toml`)** — an optional, tolerant TOML file the
operator can drop next to the coder state dir to tune a handful of knobs. A missing
file, a missing `[coder]` table, or any missing key falls back to the documented
default; empty and zero values follow each key's semantics below. A malformed
file is logged and treated as absent (the daemon never fails to boot over it).
`CAR_CODER_CONFIG` overrides the path (for
tests/embedders), mirroring `CAR_CODER_STATE_DIR`.

```toml
[coder]
engine_preference = ["claude-code", "codex", "gemini"]  # external/foreman delegation order
keep_workspace_on_failure = false                        # keep the worktree for postmortem
default_max_iterations = 0                               # 0 = 30 native rounds; positive values are explicit caps
model = "parslee/reasoning"                              # session model pin; coder.start's `model` overrides
verifier_model = "parslee/reasoning"                     # omitted = the builder model
auditor_model = "auto"                                   # Kimi K3 via OpenRouter first, Parslee last; never Anthropic
max_session_wall_secs = 0                                # 0 = unlimited; positive values are explicit caps
max_agent_build_wall_secs = 600                          # Agent-build ceiling; 0 keeps contract value
max_check_timeout_secs = 0                               # 0/unset = no per-check ceiling
silence_window_secs = 900                                # 0 disables; 1-29 raised to 30
no_progress_turn_limit = 30                              # 0 disables only the turn limit
max_replay_events = 2000                                 # reconnect replay per live session; 0 = unlimited
max_sessions = 200                                       # session-snapshot retention; 0 = unlimited
max_session_age_days = 30                                # 0 = unlimited
max_shared_cache_age_days = 30                           # baseline targets (30d) + protected Cargo homes (capped at 7d); 0 = unlimited
max_protected_cargo_homes = 4                            # protected Cargo home count cap; 0 = unlimited
max_failed_worktree_age_days = 7                         # failed/abandoned worktree postmortem retention (7d); 0 = unlimited
```

- `engine_preference` — the order in which a *ready* external CLI is chosen for
  `auto` / `external` / `foreman` routing; the first ready entry wins (a ready
  CLI outside the list still beats nothing). An empty list falls back to the
  built-in `["claude-code", "codex", "gemini"]`. One detected adapter is never
  eligible here, in the list or through the outside-the-list fallback:
  `mini-swe-agent` is the `coder-ab` measurement baseline, so only an explicit
  `engine: "external:mini-swe-agent"` reaches it. Routing a real task to a
  control arm is choosing the control as the product.
- `keep_workspace_on_failure` — when `true`, a session ending `failed` keeps its
  throwaway git worktree on disk (the RAII reap is suppressed) and emits a
  `coder.event` error noting the retained path; `coder.get` still reports
  `workspace_path`. Default `false` (reap, same as every other terminal state).
- `default_max_iterations` — the iteration cap `coder.start` uses when the
  request omits `max_iterations`. Zero (the default) allows 30 rounds
  per native loop invocation, including a native fallback. A positive value
  supplies the cap instead. A capped run that reaches it ends with
  `failure_kind: "budget_exhausted"`, and its reason names the iterations used
  and the cap.
- `model` — pins the session's inference model; `coder.start`'s `model` param
  overrides it, and a blank value here is "unset", not "pin blank". Unset =
  adaptive routing. A pin sets `strict_model`, so a pinned session does not
  degrade to another model on an outage — it fails, which is what keeps a
  paired A/B honest. The pin applies to whichever engine runs the session (the
  native loop reasons on it; an `external:<agent_id>` session forwards it to
  the CLI) — foreman is the exception, since its farmed workers run their own
  configured backbones. Nothing validates the value against CAR's catalog,
  deliberately: on the external rung it belongs to the CLI's namespace.
  **Heal reads this key**: `coder_model` under `[heal]` in `config.toml` is passed
  as `coder.start`'s request pin, so leaving that unset makes THIS the model
  heal's coder runs on, and heal's assembly check refuses the configuration if
  it resolves to a review seat.
- `verifier_model` — pins each fresh independent-verifier round. When omitted,
  the verifier uses the builder model but receives an empty conversation and
  only the frozen intent, outcomes, and verifier tools. It never receives the
  builder plan, tool-call ids, repository instructions, or diff narrative. An
  Agent project's verifier is never pinned to the model that wrote its spec:
  when omitted it uses the session's `model`, else routes automatically.
  Whichever it is, the verifier, like every other model call a coder session
  makes, runs only on a model that is usable now: a remote model with its
  credential, or a local model that is already installed. Automatic routing
  never picks a model it would have to download, and a pinned model that is
  not installed is refused. With none, the session fails at once, with an
  error naming the model it would have used and the
  `car models pull <name>` command that installs it; nothing is downloaded
  (car#3718; the requests carry `IntentHint.never_download`).
- `auditor_model` — selects the read-only cross-vendor auditor. `"auto"` tries
  Kimi K3 through OpenRouter (`openrouter/moonshotai/kimi-k3`, vendor
  `moonshot`) first, then Google, then any other non-OpenAI OpenRouter family,
  then a Parslee route: `parslee/openrouter/frontier-general` (GPT-5.4),
  `frontier-multimodal` (Gemini 3.1 Pro), `open-multimodal` (Kimi K2.5),
  `open-reasoning` (DeepSeek V3.2), then any other curated
  `parslee/openrouter/*` alias. Parslee comes last so a personal key keeps the
  auditor it had, while a signed-in operator with no key still gets one: an
  Anthropic builder is audited by GPT-5.4, an OpenAI builder by Gemini 3.1 Pro.
  **`"auto"` never selects a local auditor** (MLX, Apple Foundation, or any
  other on-device model) under any key configuration, judged by the model's
  source rather than its id, so a downloaded model registered under a name like
  `google/my-gemma` is still never picked; a local auditor runs only when
  `auditor_model` names it explicitly. **Anthropic models are never
  eligible**, in any form — an `anthropic/*` API key, an
  `openrouter/anthropic/*` model, a Parslee alias that resolves to Claude, or
  the `claude` CLI and Claude subscription: `"auto"` skips them, an explicit
  `auditor_model` naming one is refused with an error that says so, and a
  response served by one is refused. API-backed candidates require their key
  in the daemon process's environment, so `OPENROUTER_API_KEY` must be visible
  to the daemon for the preferred auditor (a key saved only in the macOS
  keychain does not count). Under `"auto"`, a `parslee/openrouter/*` route the
  gateway answers with "no upstream configured" (HTTP 503) rules out every
  `parslee/openrouter/*` candidate and the next candidate is tried when one
  remains; today every personal-key candidate ranks ahead of every Parslee
  route, so in practice none does. The next candidate is also tried when
  OpenRouter reports that the provider behind the chosen model refused it
  (`openrouter_refusal` `model_provider`): the key works, and only that model
  is refused. The next one uses a key you already configured or, last in the
  list, a Parslee route. Parslee charges that usage to the signed-in
  organization's shared dollar balance. CAR applies the same spend check
  and does not ask again for the new model. A spent key limit or budget, a rejected key, a
  content refusal, a 403 without a known cause and a refusal by CAR's own spend
  check end the audit with that cause, and no other model is charged. A content
  refusal is not sent again. Each candidate's opening call is made once,
  under the usual retry policy for a retryable failure (up to three attempts).
  An explicit `auditor_model` is never replaced. **When `"auto"` has no
  auditor** — nothing eligible, or every eligible one unserved — a Build an
  Agent session (an Agent project) is not failed: if every outcome passed, it
  reaches `needs_approval` with `verification.not_checked` set to "No second AI
  model was available to review it." and no `verification.audit`, and approval
  registers the agent with `verification: { status: "not_checked", reason }`
  (see `declagents.get`). The same holds under `"auto"` when no auditor can
  be chosen because the builder's vendor is unknown (the model that wrote the
  spec is not in the catalog, its row has no known vendor, or no model was
  recorded at all), with `verification.not_checked` set to "The AI model that
  built it couldn't be identified, so CAR couldn't choose a model from a
  different company to review it." An Agent project's builder is the model
  the router served for the spec that passed, whether or not a model was
  chosen, and `authored_by` lists every model that wrote or repaired the
  spec. When the model that wrote the passing spec reported no name and an
  earlier attempt's did, `authored_by` keeps the earlier writer and ends with
  `unknown-builder`, so that writer's vendor is still excluded and the
  unknown one is treated as an unplaceable builder; when no attempt's writer
  reported a name, the build records no builder. Any other session whose builder cannot
  be placed, including a Build an Agent session with an explicit
  `auditor_model`, ends at the start of verification, before any outcome is
  graded, with `failure_kind: "verification"` and a plain error saying CAR
  could not tell which model did the work or which company makes it. A Build an Agent session whose builder draft has
  `local_only: true` never looks for an auditor or calls the verifier: it
  reaches `needs_approval` with `verification.not_checked` set to "It keeps
  everything on this Mac, so no AI model outside it reviewed the build.",
  `verification.kept_on_this_mac: true` and no `audit`, and registers the
  agent with that reason. Such a build is refused before any model call, ending
  with `failure_kind: "configuration"` and an error that names the
  keep-on-this-Mac setting and ends `Install a model on this Mac, pick one, or
  edit the agent to turn off "Keep everything this agent reads on this Mac".`,
  when the model chosen to build it or the agent's saved model is not on this
  Mac, or when no model on this Mac can build it. A `coder.projects.create`
  edit sent without `builder_draft` keeps the agent's stored draft, so the
  setting survives a rebuild. If that draft lists no `connector_tools`, the
  edit keeps the connector tools the agent has now, unless someone shared the
  agent with this person. A builder draft's `denied_access` lists what the
  person set to "Don't allow": `"files"` (making and changing files, which
  covers the spreadsheet and Word tools) or `"office"` (those tools only). The
  build is not offered those tools, and a build naming anything else in
  `denied_access` is refused. A builder draft's `picked_files` lists files
  outside the agent's folder the person picked for it: at most 20 full paths
  ending in `.xlsx`, `.csv`, `.docx`, `.pptx`, `.txt` or `.md`, and a build
  with any other entry is refused. `read_office_file` reads them,
  `append_spreadsheet_row` adds rows to the `.xlsx` and `.csv` ones, and
  `fill_word_template` can use a `.docx` one as its template, each by exactly
  that path. No tool replaces, renames or deletes one, and `read_file` and
  `write_file` still reach only the agent's folder. Test runs and the final
  check use a copy of each file. `rolling_files` lists spreadsheets the
  person starts again each month or year, counted in the same 20. `folder` is
  a full path. `pattern` is an `.xlsx` or `.csv` name that must hold `{Year}`
  (2026) and, for a monthly file, `{Month}` (November), `{Mon}` (Nov) or
  `{MM}` (11). `when_missing` says what a run does when this period's file
  isn't there yet: `copy_headers` starts it with the latest earlier file's
  column headers, `template` starts it as a copy of the file at the full path
  in `template`, which must be the same kind, and `stop` ends the run. The draft's `access` and `privacy` text is a
  note CAR does not enforce. Any other session fails with a reason naming what
  is missing. When nothing is eligible it ends with `failure_kind:
  "configuration"`, naming `OPENROUTER_API_KEY` stored with `car keys set openrouter`
  and a Parslee sign-in (`car auth login`) as the no-key alternative, or that a
  key from the builder's own vendor cannot audit it; scorers count it, as they
  counted the earlier `verification` ending. When every eligible auditor was a
  Parslee route the gateway does not serve, it ends with `failure_kind:
  "inference_unavailable"` naming that gateway, which scorers exclude, as they
  excluded the earlier `infrastructure` ending. Either way self-heal gives the
  item its failure backoff, because the failure followed a full build, and
  its comment says the contract passed but no independent auditor was
  available. A
  headless `car code-task` run books both as `config_error`. **A Parslee route's vendor is
  its upstream, as the curated catalog records it**, never the Parslee
  aggregator: that upstream must differ from every writer's vendor and must not be
  Anthropic. Its credential is the operator's Parslee sign-in, judged the way
  the inference registry judges it (signed in, the gateway serving OpenRouter
  routes, the credential not rejected), not an environment key; the token
  itself is read only when the audit call is made. The capability routes
  `parslee/reasoning`, `parslee/advisor` and `parslee/fast` are routed by the
  gateway as it sees fit and have no recorded upstream, so they are refused
  with an error saying the catalog does not record their upstream vendor.
  A Parslee route's attestation rests on that curated alias-to-upstream
  mapping: CAR sees which alias served, not what the gateway ran behind it. On
  the builder side, a builder on a curated alias is placed by the same
  recorded upstream, and a builder on a capability route is placed as OpenAI
  by assumption (what those routes have served), not by a catalog record.
  ChatGPT/Claude subscriptions, `openai-codex/*`, CLI transports and any
  non-Parslee OAuth transport are never eligible. **The builder's vendor is
  every vendor that wrote the change**: each model in `authored_by` counts,
  not only the last, so a change one vendor wrote and another repaired is
  audited by neither, and a writer the catalog cannot place is refused as an
  unplaceable builder is. Delivery requires the served model's vendor, not
  merely its requested alias, to be none of them. `verification.audit`
  records the last writer's vendor as `builder_family` and every writer's
  vendor as `builder_families`; an attestation persisted before
  `builder_families` existed lacks it and is checked against `builder_family`.
  When every configured auditor comes from a writer's vendor, the refusal
  names each of those vendors. For an `external:<agent_id>` or `foreman:<agent_id>`
  session with an empty `authored_by`, the builder's vendor comes from what the
  CLI ran: models its stream reported (Claude Code's `system`/`init` `model`
  and assistant `message.model`, `<synthetic>` skipped), else the session's
  `model` pin for a single-session external run, else the CLI's own vendor
  (`claude-code` Anthropic, `codex` OpenAI, `gemini` Google). That last rung
  applies only when the CLI ran without its user's configuration
  (`isolate_external_network`, or an org-bound session): Codex reports no model and
  its `config.toml` can route it to any provider, so an unpinned, un-isolated
  Codex session is refused. A reported model absent from the catalog is placed
  by its name (`claude-opus-5-5`); Bedrock/Vertex-style ids such as
  `us.anthropic.claude-…` are not placed and are refused. Evidence that cannot
  be placed, spans two vendors, or contradicts the CLI's vendor is refused, as
  is an unknown CLI that reported nothing, and a distributed foreman run, whose
  fleet workers' streams this host never sees. Those models are not added to
  `authored_by`. When foreman's verified union is red and the native loop
  repairs on top of it, or an external CLI ran at least one round before its
  engine became unavailable and the native loop took over, that CLI is
  recorded on the session as a co-writer: its vendor, placed by the same rules
  and refused the same way when it cannot be placed, is excluded beside every
  native writer's. A later hand-over folds into that record rather than
  replacing it. When the CLI served a later round after the native loop wrote
  an earlier one (`engine_ran` is the CLI and `authored_by` is non-empty), its
  vendor is excluded beside the native writers' too.
- `max_session_wall_secs` / `max_agent_build_wall_secs` — end-to-end wall
  clocks. The ordinary coder fallback ladder defaults to `0` (unlimited); a
  positive value is an explicit cap whose `budget_exhausted` reason names the
  elapsed time and cap. An Agent-project build defaults to a 600-second
  operator ceiling for each build attempt, across its credential discovery,
  spec generation, check and scenarios; a repair after a failed check starts a
  new attempt with its own 600 seconds. A confirmed contract may lower that Agent-build deadline, but it
  cannot remove or raise a positive ceiling. An Agent-build value of `0` is the
  operator's explicit choice to keep the contract's positive timeout, with a
  missing or zero contract timeout meaning unlimited; ordinary-session `0`
  remains unlimited. The synthesized `agent_scenarios_pass.timeout_secs` is
  the configured Agent-project value at synthesis time. The ceiling is read
  again when the build starts, so if the operator lowers it between synthesis
  and confirmation, the enforced deadline is the lower current ceiling, not
  what the card showed (raising it later has no effect on a card that already
  carries the lower value). At expiry the session ends as `failed` with
  `failure_kind: "budget_exhausted"`, a failed timed-out
  `agent_scenarios_pass` result, and retry/config guidance, and the build's
  in-flight model call is dropped. That stops the work on the default paths:
  on-device generation in the inference worker is killed with its worker
  process, and a remote request is cancelled. The in-process fallback (worker
  disabled with `CAR_NO_INFERENCE_WORKER=1`, or unable to start) and
  FoundationModels cannot be interrupted mid-decode, so that generation
  finishes in the background: in-process MLX within
  `CAR_LOCAL_DECODE_TIMEOUT_SECS` (300 seconds by default) plus prefill;
  in-process Candle, off Apple Silicon, is bounded only by `max_tokens`; and
  FoundationModels whenever the framework call returns.
  Independent verification runs on the same clock, for an Agent-project build
  and for an ordinary session with a positive cap. When the deadline passes
  during verification, it is stopped the way a cancel stops it: the in-flight
  verifier or auditor model call is dropped (with the same in-process residual),
  a running check's process tree is killed, and a scenario re-run is dropped
  with its pending approval prompt withdrawn. A blocking copy already preparing
  a check's tree (seeding its caches or writing the graded tree) is not
  interrupted: it finishes on its own thread, writing only under the session's
  coder cache directory, as it does when a cancel lands at that moment. The
  session then ends as `failed` with `failure_kind: "budget_exhausted"` and a
  `budget_exhausted` event, and its workspace is kept. An Agent-project
  build's reason says that checking the agent ran out of time and names the
  limit each build attempt shares with its check (the session loop starts a
  new deadline for a repair after a failed check); any other session's reason
  says verification ran out of time, names the cap, and says there is no
  verdict on the code. Verification that finishes before the deadline keeps
  its decision; one that finishes after it, or starts after it, is reported
  timed out.
- `max_check_timeout_secs` — optional operator ceiling for one outcome-contract
  check. Unset or `0` means no ceiling. A check's own `timeout_secs`, when
  present, is still honored; when both exist, the lower explicit cap wins.
- `silence_window_secs` — maximum time without runtime-owned progress. Default
  `900`; `0` disables it; `1`-`29` is raised to the `30` second floor with a
  logged warning (sandboxed start-up can take about 5 s under load). It is the ordinary coder's only default time-based
  stop. For external and foreman engines, a streamed CLI line is output but is
  not progress; a change in that CLI worker's pinned worktree is progress (the
  runtime checks the same Git status-plus-diff fingerprint used by the native
  loop, at most once every five seconds). Streamed output inside the silence
  window that just elapsed, without a worktree change, ends with
  `failure_kind: "no_progress"`. No output inside that window remains
  `failure_kind: "stalled"`, even if an older line preceded it. On macOS and
  Linux, a silent command that Claude Code or Codex runs gets up to two more
  windows while it keeps using CPU, and any change starts that count again; the
  engine's own CPU never counts. A contract check,
  or a command the native builder runs through its `shell` tool, that
  produces no output for the window is killed and returns `timed_out: true`
  with an output line naming the silence window. The builder's `shell` has no
  default wall-clock limit and no ceiling: a command that keeps printing runs
  until it exits, and a `timeout_secs` the model passes explicitly is honored as
  given. `0` disables both watchdog outcomes.
- `no_progress_turn_limit` — consecutive agent turns that may leave the
  worktree unchanged. Default `30`; `0` disables it. A turn counts as a change
  only when it reaches a worktree state the session has not produced before,
  so flipping a file between two contents is not progress, within one iteration
  or across many. Known limit: a builder that writes a genuinely new state every
  turn (a new random file each time) counts as progressing, and each changed
  worktree also counts as activity to the silence watchdog. The native
  iteration cap still applies across completed rounds. Reaching the turn limit triggers grading.
  If the gates are still red, the session ends with `failure_kind: "no_progress"`. This turn-based limit applies
  to the native loop; external and foreman engines use the one-silence-window
  output-without-worktree-change rule above.
  Separately, an unchanged native candidate with identical failing check
  names, commands, exit codes and failure lines stops after three consecutive
  rounds without a successful tool or six rounds even with successful tools.
  Without a line that reports a failure, the output tail is compared. Detail
  that changes on every run, such as elapsed times, thread ids and temporary
  folder names, is ignored.
  A timeout, absent exit status, unknown worktree state, changed failure
  or new operator guidance during the round breaks this streak. Each round
  evaluates the gates before this decision. After 30 tool turns with unknown
  worktree state in a round without a confirmed new state, the loop grades
  the candidate even if the unchanged-turn limit is disabled.

The standalone `car code-task` command accepts `--silence-window-secs` with the
same default and zero semantics. In `--json` mode, `check_started` carries
`index`, `total`, and `progress: "check i/N"`; terminal `run_end.failure_class`
may be `stalled` or `no_progress`. Human mode prints `check i/N: name`.

- `max_replay_events` (car#1311) — the per-live-session in-memory reconnect
  window. Default `2000`; `0` disables the cap. It is read when a session starts,
  so changing the file affects new sessions. This does not change sequence
  numbers or the durable event journal: trimming removes only the oldest events
  available for immediate WebSocket replay, and `coder.subscribe.events_skipped`
  names the resulting gap.
- `max_shared_cache_age_days` — age retention for repository-shared build
  caches under `coder/baseline-targets/` and `coder/protected-cargo-homes/`.
  The default is `30`; `0` disables age-based eviction. Protected Cargo homes
  cap their age at `7` days whenever this setting is non-zero, because they are
  rebuilt cheaply from the shared Cargo cache on the next run. A successful
  baseline-target seed refreshes its store age, while protected Cargo-home
  materialization naturally refreshes its directory, so the limit measures last
  successful use rather than creation. The sweep runs at daemon boot and joins
  the at-most-hourly coder retention sweep thereafter. It takes each store's
  nonblocking exclusive reader/writer lock and skips a live cache. GC removes
  the cached payload but keeps the store directory and lock file: unlinking an
  open lock would let a second process lock a new inode while the original user
  still holds the old one. Empty lock-only shells are not counted as populated
  stores.
- `max_protected_cargo_homes` — maximum number of populated protected Cargo
  homes kept under `coder/protected-cargo-homes/`. The default is `4`; `0`
  disables the count cap. Stores with an active `run.lock` or referenced by a
  live or recent coder task are always kept; unreferenced stores above the cap
  are evicted oldest-first while keeping `run.lock` in place. Under disk
  pressure (`car machine reclaim --pressure` and `scripts/sweep-build-output.sh
  --floor-pressure --reclaim`), every idle unreferenced protected Cargo home
  past `--pressure-idle-secs` (default `600`) has its payload cleared.
- `max_failed_worktree_age_days` — age ceiling, in days, for retaining failed
  or abandoned coder worktrees under `coder/worktrees/` (including
  `keep_workspace_on_failure` postmortem trees). The default is `7`; `0` keeps
  them indefinitely. Live sessions, sessions without `execution_stopped`,
  active `.lease` holders, `workspace_borrowed`, `keep_workspace_on_cancel`,
  `review_restored`, worktrees referenced by another session (`resumed_from` or
  overlapping paths), `.car-keep` trees, git-locked worktrees, and worktrees
  with a live process inside are always kept. Before removing an aged
  failed/abandoned worktree, retention persists a `WorktreeRemovalReceipt`
  (`session_id`, `worktree_path`, `branch`, `head_sha`, `dirty`, `bytes`,
  `removed_at`, `reason`) to both the session snapshot and
  `coder/worktree-reclaim-receipts.jsonl`, which `car doctor` surfaces
  read-only alongside the per-reason breakdown. Under disk pressure
  (`car machine reclaim --pressure`), whole trees are never removed inside the
  age bound; only verified idle Cargo `target/` and `car-rs/target/` roots
  inside eligible failed/abandoned worktrees are stripped while preserving all
  uncommitted code.
- Builder Cargo homes (car#3396) — every builder run gets a private Cargo home
  and builder state under `~/.cache/car-coder/<id>` (`$XDG_CACHE_HOME/car-coder`
  when that is set). There is no setting for this. A coder session keeps its
  home across turns and removes it when the session finishes. A multiplayer
  contract run (`<item>-submit-<pid>-<n>` or `<item>-check-<pid>-<n>`) removes
  its home when the run ends, pass or fail. At daemon boot, after orphan
  adoption and before snapshot retention, a sweep removes the ones a crash left
  behind, under two rules only: a coder session id whose snapshot in this
  state dir is terminal and whose lease no process holds, and a contract-run
  label whose process is gone. Everything else is kept, including a session id
  with no snapshot here. That covers a second daemon with its own `CAR_HOME`,
  which shares the cache but not the state dir. The sweep runs before retention
  because retention unlinks the snapshots it decides by. Snapshot retention
  (below), at boot and in the live sweep, also removes each collected session's
  home before its snapshot, and keeps the snapshot for the next sweep when the
  home cannot be removed or the cache exists but cannot be resolved (a symlink
  whose target is missing, at the cache or any directory above it). One case
  cannot be told apart: an `XDG_CACHE_HOME` that names a path inside an
  unmounted volume with no symlink on the way, or a symlink pointing straight
  at a mount point that is empty while unmounted, looks exactly like a cache
  that was never created, so retention collects those sessions and their homes
  stay on the volume. A cache relocated behind a symlink is resolved once
  and then removed through it. A nonzero boot removal is logged at `info`.
- `max_sessions` / `max_session_age_days` (car#1310) — retention for the coder
  state dir, GC'd at daemon boot (after the builder Cargo home sweep, which
  runs after orphan adoption; beside the
  equivalent `[runs]` pass for run traces) **and thereafter amortized onto
  `coder.start`, at most hourly** (car#1346's sibling, car#1339). Boot-only
  meant the effective bound was `max_sessions` plus everything created since
  the last start, and on a daemon that supervises agents for weeks the age cap
  never fired between restarts at all.

  The mid-lifetime sweep differs from boot's in two ways. It skips any id the
  in-memory session registry still holds — deleting a snapshot under a live
  entry does not free anything, it pins that entry in memory forever, because
  the in-memory prune reads a missing snapshot as "keep the entry rather than
  lose the session". And it does **not** sweep orphan journals: a CONCURRENT
  `coder.start` registers itself after the sweep has read the live set, then
  emits its first event — which is what opens the journal — so it has a
  journal, no snapshot yet, and no entry in the set the sweep is holding. A
  snapshot caught in that race is saved by carrying a non-terminal state; a
  journal carries no state at all, so nothing can exempt it. At boot this
  daemon's registry is empty, so the registry filter does not apply and orphan
  journals are swept — except that a journal or outcomes file whose session
  lease another process holds (a second daemon, or a `car code-task` that has
  not persisted its first snapshot yet) is kept.

  Because registered sessions are filtered out before the count cap ranks
  anything, the mid-lifetime bound is `max_sessions` plus whatever is still
  registered, not `max_sessions` flat. `car code-task` writes into the same
  directory from its own process, where there is no registry to consult. So
  every daemon sweep, boot and live, skips any snapshot updated within the last
  two hours before either cap ranks it, and skips any session whose lease
  another process holds — `car code-task` holds its session's lease for its
  whole run, delivery included.

  Defaults `200` and `30`. A
  nonzero collection is logged at `info` with both caps, because this policy is
  new and applies retroactively — the first boot after an upgrade can delete
  years of snapshots under caps the operator never chose.

  **`0` disables a cap**, here and in `config.toml`'s `[runs]`. The two used to
  disagree — run-trace retention read `0` literally, so `max_per_agent = 0` or
  `max_age_days = 0` deleted every collectable run instead of keeping it — which
  made carrying what you learned from one file to the other a silent data loss.
  car#1338 settled it in favour of "no cap", the meaning `max_session_wall_secs`
  already had.

  Nothing pruned this directory before, so `<id>.json` and the larger
  `<id>.events.jsonl` beside it accumulated for the life of the installation —
  and `coder.list` pays a read, a parse and a `stat` for every session ever run
  on every call. The journal is unlinked first and the collection counted on the
  snapshot: only `*.json` is enumerated, so a journal whose snapshot went first
  and whose own unlink then failed would be stranded permanently. A separate
  boot-only pass sweeps journals already stranded that way — a `coder.start`
  opens the sink's journal before anything persists a snapshot, so a start that
  dies in between leaves one nothing else can reach. The same pass removes an
  old (over two hours), unheld, bare `<id>.lease` with no snapshot, journal or
  outcomes file beside it — what a run killed between taking its lease and its
  first write leaves behind.

  Four exemptions, all about not destroying CAR's only record of something that
  still exists or is still in use. A session that is not terminal is never collected — the same
  rule run-trace retention applies to an in-progress run, and it covers
  `needs_approval`, which is deliberately non-terminal because a change waiting
  on a human is not garbage however old it is. And a session whose `worktree` is
  still a directory is never collected: the snapshot is the only thing that
  names it, so dropping it would turn a worktree an operator kept
  (`keep_workspace_on_failure`) into an unattributable leak. Adoption now reaps a
  CRASH orphan's worktree when rewriting it to `failed`, which is what a live
  terminal transition would have done — otherwise every daemon crash would add a
  permanently exempt snapshot, journal and git checkout. A session whose lease
  another process holds is never collected, terminal or not: its owner may
  still be delivering it. And a terminal snapshot updated within the last two
  hours is never collected, which protects an owner that took no lease.

  **`max_sessions` bounds what retention manages, not the directory.** The count
  cap ranks only collectable sessions, so an exempt one — including one inside
  the two-hour floor — neither dies nor consumes a keeper slot — an install running `keep_workspace_on_failure` holds every
  failed session's snapshot, journal and worktree on top of the cap, by its own
  request, and a preserved `needs_approval` orphan is permanent by construction.

  It also bounds what is RETAINED, not what one call reads: `coder.list` still
  returns every retained session, so retention caps that cost at O(retained)
  rather than removing it, and `max_sessions = 0` does not bound it at all. (The
  run store answered its read arm separately, with a paged summary index.)
  Bounding this response is a wire change with its own paging question and is not
  folded in here. Note the board's 4 s poll is `coder.watch { renew: true }`,
  which builds no summaries — the whole-directory scan fires on connect and on
  resync, not on the poll.

#### `coder.start`

While preparation is in progress, live `created` summaries expose optional
`preparation_status` text. It reports the current drafting or coverage-review
stage, repository-rule checking, or the baseline check being run. Repository
conventions report `Checking repository rules`, then `Retrying repository rules`
on an actual retry, including retries that keep the same model. These fixed
labels never include raw inference purpose or model output. It is absent/null
for persisted or non-preparing tasks; clients must not interpret it as a
percentage or an ETA.
The runtime emits `preparation_started` events with `stage` and optional `model`
fields before drafting/review and repository-rule inference, including retries.
Baseline execution emits
`baseline_check_started` with a check `name` and `baseline_check_finished` with
`name`, `passed`, and `duration_ms` (matching the `CheckResult` wall time),
distinct from work-verification `check_started`/`check_completed` events. All
preparation and baseline event types notify board watchers. Older daemons may
omit this field; clients should retain a generic preparation message.

For native raw-repository and app tasks, the effective model pin also applies
to every initial contract-derivation lane and `coder.revise_contract`. Those calls use strict
selection, and an unparseable-reply retry re-asks the pinned model instead of
rotating away from it. An external
engine's model name is not forwarded to CAR's planning router because it belongs
to the external CLI's namespace. A saved `coder.discuss.start` model choice
also controls conversation replies and supplies the default for linked native tasks.

- **Build images** — Supply up to 20 inline image blocks using standard base64 and
  the Chat media types `image/png`, `image/jpeg`, `image/gif`, or `image/webp`.
  Each image may contain up to 5 MiB of image bytes before base64 encoding, with
  11 MiB combined. Omit `images` or send an empty array for a text-only start.
  App contract drafting and native builds use the images as model context.
  Agent projects keep their synthetic scenario contract and use the images to draft
  the agent spec. A native model pin must support vision. With images, `engine`
  `auto` (or omitted) runs the native engine. Explicitly selected external
  adapters with image support and local Foreman workers receive paths to
  temporary image files.
  Foreman planning also uses the images as model context. Distributed Foreman
  runs and adapters without image support refuse starts with attachments.
  Files stay outside the Git worktree. CAR removes them after the live run.
  Image data is absent from saved sessions, contracts, and specs. If the daemon
  restarts before approval, start again with the original images. Clients can
  check for `images` on the `coder.start` row in `capabilities.list` before
  sending image input.

- **Params**: `{ repo?: string, project?: string, intent: string, images?: {type: "image_base64", data: string, media_type: string}[], contract?: OutcomeContract, contract_source?: "supplied"|"derived", subscribe?: boolean, headless?: boolean, engine?: "auto"|"native"|"external[:<agent_id>]"|"foreman[:<agent_id>]", max_iterations?: number, distributed?: boolean, browser?: boolean, lattice?: { project: string, capabilities: string[], display_name?: string }, isolate_external_network?: boolean, external_api_key_credential?: boolean, workers?: string[], repair_invokes?: number, transient_retries?: number, model?: string, fallback_models?: string[], discussion_id?: string, base?: string, trust_source_repo?: string, benchmark?: boolean, organization_id?: string, personal?: boolean, chat_session_id?: string, mcp_tools?: string[], accept_partial_protection?: boolean, client_request_id?: string }` — **exactly one of `repo` (a raw git path) or `project` (a managed-project slug)**. `contract_source` defaults to `"supplied"`; `"derived"` requires `contract` and records the caller-provided contract as model-derived, so its checks start with network denied and no approved credentials and receive the same headless holding behavior as daemon derivation. A check object in a `"supplied"` start contract may add `network_approved: true`, which approves network for that exact check name and command when a person starts the run; supplying the contract approves none of its network checks by itself (it is ignored under `"derived"`). An agent without the host role is refused if it sends that flag on a supplied contract: only a person can approve network access. Unknown values and `"derived"` without `contract` are invalid params. `subscribe` defaults to `false`; when true, the daemon registers the calling connection for the new session before derivation starts, so `outcomes_step`, `outcome_dropped`, and `outcomes_written` notifications can arrive while the start RPC is pending. Those notifications carry the new `session_id`, letting the caller reconnect if the eventual response is lost. A later `coder.subscribe` on that same connection is idempotent and does not replay those events. `accept_partial_protection` (default `false`) says the caller will accept partial protections when it confirms, so CAR skips the check rewrite described under [`coder.confirm_contract`](#coderconfirm_contract); it accepts nothing itself. `headless` defaults to `false`. When true, no person is available at the terminal: an action the existing policy allows still runs without entering the approval gate, an approval-required action is denied immediately with a headless explanation, and `ask_user` returns an immediate error. If its connection closes after the session id was published but before contract confirmation, the daemon keeps the session detached for its `silence_window_secs` (900 seconds by default; `0` disables expiry). `coder.subscribe { reattach_headless_start: true }` on a new authenticated connection reclaims the starter role and receives a pending start result. While detached, the daemon stops the baseline check that is running (its process group is killed) and starts no further baseline check; reattaching resumes the baseline, rerunning the stopped check. With `silence_window_secs = 0` nothing is held. If no client returns, the existing disconnect reason cancels the session when that window expires. A disconnect before the session id is published still cancels because the caller has no resumable identity. While another client is subscribed when the window expires, the session is not cancelled; the daemon checks again each window and cancels it within one window of the last subscriber leaving (a subscription left by a connection that has since closed does not count). Confirmation ends starter ownership; non-headless sessions are unchanged. Neither path emits `UserInputRequested` or waits for the 600-second answer window. A `project` session delivers to the project's `main` on approve (no `car/coder/<id>` branch); an `agent`-kind project synthesizes a scenario contract and runs the coder→agent build loop. `contract` is not valid for an Agent project because its synthetic scenario contract is the build definition. For an Agent project, the request's own `model` (not a `~/.car/coder.toml` default, so a host offering "Automatic" gets automatic routing) pins spec generation and every scenario run, and `coder.list` rows carry it as `requested_model` so a host can tell which model a live build was started with; if that model does not answer, the build stops at once with a `configuration` failure reading "<model> isn't available right now. Pick another model and try again." instead of retrying until the deadline. Unpinned, spec generation and scenario runs route with `require_ready`, so they never pick a model whose weights would have to be downloaded first while a ready one exists. An agent build from a project with a `builder_draft` produces an agent that keeps a working folder (see `declagents.invoke`): it is offered `append_spreadsheet_row`, `fill_word_template` and `file_document` (copies a document in the folder to a new name, keeping its extension, after checking the name against the spec's `naming_rule` (see `declagents.get`); it never replaces a different file, and the same file already under that name is reported `already_filed`), plus `mail_inbox`, `mail_search`, `mail_message_body` and `mail_save_attachments` when the draft's `mail_access` is true (never a Mail write; `mail_save_attachments` saves a listed message's attachments into the folder under `Mail attachments/<per-message folder>/<per-attachment folder>/`, keeps each file's downloaded-from-the-internet mark, never replaces a file, and reports an attachment saved before as `already_saved`); it is not offered the Parslee platform tools (they write to a connected drive, not the folder), the shell, or a goal check; the build makes the folder first, on every path, and a folder that cannot be made or saved in fails the build at once with a `configuration` failure; and every scenario of every attempt runs in its own fresh throwaway copy of the folder, so nothing an earlier test case or a failed attempt wrote can let a later one pass; a folder too big or too deep to copy whole (more than 1,000 files, folders and links, 64 MB or 16 levels) fails the build with a message saying so, and a test case whose spreadsheet or Word tool failed without a later success fails whatever its answer says. Its initial `agent_scenarios_pass.timeout_secs` comes from `[coder] max_agent_build_wall_secs` (600 by default). A confirmed card may shorten the Agent-build deadline but cannot remove or extend it past a positive configured ceiling; a configured `0` instead keeps a positive contract timeout and treats a missing or zero contract timeout as unlimited. The effective value enforces one deadline across generation, repair, and scenarios. (`engine` defaults to `auto`; `max_iterations` defaults to `~/.car/coder.toml`'s `default_max_iterations`, then `0`, meaning 30 rounds for the native loop.) `model` pins the inference model for this session (e.g. `"parslee/reasoning"` for gpt-5.5), overriding `~/.car/coder.toml`'s `model`; blank/omitted = the config default, then adaptive routing. The pin applies to **whichever engine runs the session**: the native loop reasons on it, and an `external:<agent_id>` session passes it to the CLI (`codex -m`, `claude --model`, `gemini -m`). It previously reached only the native loop, so `--engine external:codex --model X` silently ran codex on its own configured default — which left the paired A/B's "both arms on the same backbone" invariant an unverified assumption rather than something the runtime enforced. The pin reaches the daemon-run coder over the wire, so a paired A/B (`car coder-ab`) can put both arms on one backbone without the daemon needing the pin in its own environment. `repair_invokes` and `transient_retries` tune the **external** engine's two budgets, both defaulting to the engine's own values: `repair_invokes` is the *hypothesis* budget (fresh repair invocations after a red pass — recurrence escalation needs >= 2 to reach the model at all, since round 1 establishes a failure signature, round 2 is the first that can repeat it, and round 3 the first that can be told), while `transient_retries` is the *availability* budget (re-invocations after the CLI process itself died mid-run). They are deliberately separate counters: sharing one lets a single flaky timeout consume a replan the coder needed for an actual hypothesis. `browser` defaults to `false`. With `engine: "auto"`, true selects the native coder loop; an explicitly external or foreman engine is refused because it cannot receive CAR's in-process tools. When true, the native coder loop receives the assistant's lazy Chromium tools (`browse_navigate`, `browse_click`, `browse_type`, `browse_scroll`, `browse_keypress`, `browse_wait`, `browse_observe`, `browser_await_answer`, `browser_await_signin`, `browser_record_start`, `browser_record_stop`). The option is a session-scoped approval for those exact full-access names, but it does not override an Agent Permissions `Deny` or any built-in/project policy rule. Every attempted call is recorded as the ordinary `tool_call` / `tool_result` pair. Each coder browser owns a fresh isolated profile, independent of assistant and standing-session profiles and of `CAR_BROWSER_PROFILE_DIR`. Cookies and sign-ins do not persist across coder sessions; the profile is deleted when its browser is dropped. When false or omitted, the browser tools are neither attached nor advertised. `lattice` joins the run to the CAR Lattice (see `lattice.join`) for as long as it executes: the daemon opens an `mcp:<peer-id>` peer identity for the run, declares the given project and capabilities with runtime `car-coder` (display name `mcp-<prefix>`, like any MCP session, unless supplied; the runtime is shown to the operator only), and offers the native loop the tools `lattice_wait` (at most 120 s per call), `lattice_find`, `lattice_nodes`, `peer_message`, `peer_inbox`, `lattice_claim`, `lattice_release`, and `lattice_claims` at the `read_only` tier, so the coder can be found by capability, answer questions, request reviews, and claim work beside Claude Code, Codex, and CAR agents. A verification round keeps the same identity. When the run ends the identity is closed, which drops its profile and unread inbox and releases its claims. Like `browser`, `lattice` makes `auto` select the native loop and refuses an explicitly external or foreman engine, which cannot receive the tools — run that CLI against the daemon's `/mcp` endpoint to make it a node instead. An invalid declaration fails `coder.start`. A join that fails at run time (for example, a `display_name` that collides with an agent that attached after the start) is logged by the daemon and the run continues without peer tools; it is not reported on the session event stream. The identity is released however the run ends — completion, `coder.cancel`, a watchdog abort, or a panic — and the peer tools refuse to act once it has. Omitted keeps the run invisible to nodes. `isolate_external_network` defaults to `false`; when true, an `external:<agent_id>` engine runs with no route off the machine — no web search or fetch tool, no browser, computer-use or app connectors, no MCP servers (CAR's own endpoint included), and a shell without network — via `agents.invoke_external`'s `isolate_network`. Codex and Claude Code support it; an engine that cannot guarantee it (Gemini, mini-swe-agent) refuses with a setup failure rather than running with the web. `car coder-ab` sets it for the external arm unless `--allow-external-web` is passed. `external_api_key_credential` defaults to `false`: an external Claude Code or Codex run then uses the CLI's own login, and `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `OPENAI_API_KEY` (and `CODEX_API_KEY` for a non-isolated Codex run) are removed from its environment; `true` declares that it authenticates with an API key, which `agents.invoke_external`'s `api_key_credential` hands it — the single external session and every foreman farm-out worker alike (`car code --external-api-key-credential`; `car coder-ab --external-api-key-credential` for its external arm). An isolated session's foreman farm-out runs every worker CLI with the session's isolation, as its single external session would; a `distributed` isolated request is refused, because a fleet peer's CLI cannot be isolated from this machine. `trust_source_repo` is an operator-authored GitHub URL or `owner/name` used only by replay clients; omit it for live sessions, which are trusted only from the canonical `repo` or resolved `project` path. `benchmark: true` (default `false`) marks the session as a benchmark run rather than a person's own work; `car coder-ab` sends it. The mark is saved with the session and returned by `coder.get` and every `session_summary`. It is for display only: it changes no permission, check, spend or cleanup rule, and a marked session that needs an answer still reports `needs_you`. `organization_id` runs the session in one organization a signed-in login holds and `personal: true` runs org-less work; passing both is invalid params. Omitted, the session binds the repository's `.car/config.toml` `[organization] id` (or personal work for `[organization] personal = true`, or the org its `origin` owner is mapped to; see `auth.resolve_context`), else the person's default org (`auth.default_context.*`), else runs personal (`car_context::resolve`). A default that cannot be used refuses the start and names the fix (`personal: true`): a `distributed` run (fleet workers do not carry an organization yet), a default no signed-in login holds any more, or a membership check that fails (offline, revoked). Nothing falls back to personal silently. An org-bound session (one bound to a work context, not to an agent) may use the native engine or an external CLI that can run without its user's own configuration, which is Codex: a bound external session always runs with `agents.invoke_external`'s `isolate_config`, so the CLI loads none of its user's MCP servers, plugins, app connectors, settings or memory (which would carry org work into personal state) but keeps the web; `isolate_external_network` still removes the web when asked for. It is also given no CAR MCP endpoint, because that endpoint serves the personal memgine. Codex runs isolated (either way) only with a login an isolated home can carry (`CODEX_API_KEY`, or a file-stored `auth.json`); without one, a run naming Codex refuses at start with that remedy and `auto` runs native. Under `auto` an org-bound session that resolves to another external CLI runs Codex instead, or the native engine when no such Codex is available; bare `external` takes Codex or refuses; one that names `external:claude-code`, Gemini or mini-swe-agent refuses, naming `external:codex`, the native engine and `personal: true` — unless `isolate_external_network` was asked for, which runs Claude Code fully isolated as before. An org-bound `foreman:<agent_id>` follows the same rules for its worker CLI and stays a foreman run: its workers run with `isolate_config`, a CLI that cannot refuses naming `foreman:codex`, and `auto` takes `foreman:codex` or the native engine. Each of these engine refusals keeps its message and code `-32603` and adds `data.engine_refusal: { engine, message, alternatives }` to the JSON-RPC error, where `engine` is the refused engine and `alternatives` lists the engines the message names in wire form (`external:codex` or `foreman:codex`, then `native`; only `native` when Codex is not ready; none when no Codex login can be carried), so a client offers them without reading the message. `coder.discuss.start { engine }` predicts the same refusal when a conversation opens. `distributed` with a named or declared org is refused. A repository's org is a hard constraint: naming another org or `personal` there fails the start, as does naming an org in a repository declared personal or starting in one whose personal declaration is refused, with a message naming the fix, as do an org no signed-in login holds and an unreadable repository declaration. Credentials are read only when an org is named or a default org is set. The decision runs before any repository, memory or provider work, and an org-bound session carries its context through inference, admission and recovery (`work_context` in the reply and on `coder.get`). Work that already has an owner keeps it, and passing `organization_id` or `personal` for it is refused: a conversation's retained task keeps the context in its own task snapshot (even in a repository that has since declared an org), a conversation keeps the context it recorded when it opened (subject to the repository's org), and a caller attached as an agent bound to a context keeps that context. A conversation saved before ownership was recorded binds nothing, so its runs resolve as above. An agent with no organization of its own runs personal work, never the person's default org, and naming an org is refused. Under a `PARSLEE_ACCESS_TOKEN` environment bearer, a named org or a declaring repository is refused rather than run personal.
- **Returns**: `{ session_id, state: "contract_proposed", engine, requested_engine, engine_ran, worktree, base, contract: { description, allow_credentials?, protected_paths?: string[], editable_paths?: string[], approved_read_symlinks?: string[], checks: [{ name, command, credentials?, expect_exit_zero, output_contains?, timeout_secs?, baseline?, differential?, kind?: "command" | "ci", requires_console?, delivery_rule? }] }, outcomes_path: string, outcome_groups: [{ group: "page" | "artifact" | "machine", outcomes: [{ id: string, text: string, check: string, network_approved: boolean, approved_credentials?: string[] }] }], outcome_count: number, dropped_outcomes: [{ kept: string, dropped: string, group: "page" | "artifact" | "machine", reason: string }], baseline, baseline_gates_nothing, journal_path, model, browser, repo_trust: RepoTrust, protected_surface?, unprotected_checks, partially_protected, invoked_product_files, protection_conflicts, approval_digest, main_behaviour_warning?: string }` — `protected_surface` through `protection_conflicts` preview the `contract_protected_surface` the proposed contract would capture, before it is confirmed, and `approval_digest` identifies what the person reviews (see [`coder.confirm_contract`](#coderconfirm_contract)); `protection_conflicts: [{check, path, reason}]` names each protected path that a check also lists the builder's changes for (car#8485); an entry whose `check` is `"the request"` is a suggestion, not a conflict: the intent names that file by exact path and the checks protect it only because a check runs or reads it (its origin is `check_command` or `transitive`, never a declared path, a protected directory or a test configuration), so `reason` says which check or script protects it and gives the exact `/editable <path>` line a person may enter. It does not block confirmation and grants nothing (car#11121, car#11574). `id` is stable for the frozen outcome and defaults to an empty string when an older record is read. `credentials` declares uppercase environment names a check needs; declaration grants nothing. A supplied contract is operator-authored and approves its declarations. Model-derived and model-revised outcomes keep `approved_credentials` empty. Every local check and coder-model shell scrubs inherited credential names; only an exact approved check receives resolved values, from the secret store only. The model shell has no injection path. `allow_credentials` defaults to `false` and only removes `DenyCredentialAccess` from check command inspection; it does not grant an environment credential. `protected_paths` adds committed files, directories, or globs to the start-commit check surface; check commands add the committed test-logic paths they name through the same parser used by `car coder-ab`. Files a check command names through `source`/`.`, `BASH_ENV=`, bash `--rcfile`/`--init-file`, or a node `-r`/`--require`/`--import`/`--loader`/`--experimental-loader` preload are protected even when they are not test logic; list a sourced product library in `editable_paths` for the builder's edits to it to count. `editable_paths` opts matching protected files into builder edits: checks run the builder's copy, but the change remains recorded as allowed. `approved_read_symlinks` is a human-only list of exact repo-relative git-tracked symlinks that the builder and verifier may read through (never write through); each target is pinned at confirmation time against mid-run retargeting and unconditionally denied if it overlaps any credential store or `$CAR_HOME`. Files absent from the start commit are outside both lists' captured surface. A check's optional `timeout_secs` is an explicit wall-clock cap; absent means it runs until it exits, unless the silence watchdog kills it for producing no output. `baseline: true` marks a capture-only check, run once at session start with its output kept as a before-value; `differential: { baseline: "<capture name>", expect: "changed" | "unchanged" | { "delta_within": { "min"?, "max"? } } }` makes the runtime compare the check's output against that capture at every later evaluation (car#1067). `kind: "ci"` (default `"command"`) names a required CI check on the delivered head, by the check's `name`, with no command and no credentials, baseline, differential, `output_contains` or `requires_console`. CAR cannot grade a `ci` check yet, so a contract that contains one is refused as invalid with a sentence saying so (car#3854). `requires_console: true` marks a check that drives the macOS interactive console: the runtime reads the console state itself before running it, and while the screen is locked, no user session owns the console, or the platform has none, the check is not run and the result is an infrastructure failure, never a product failure; the native builder loop leaves such a check out of its repair feedback, and when every other check passed it ends the session waiting on the console, failure kind `infrastructure`, instead of retrying (car#2192). `delivery_rule: true` marks a check that grades a repository delivery rule (a CI or preflight script the repository's instructions require, a changelog fragment, a team lesson) rather than the requested behaviour (car#10012). It is not a loop gate: the baseline, the builder loop, the review recheck's gate and the independent verifier leave it out. It runs once at delivery, after the gate is green (in `coder.refresh_review`, after the recheck's gate is green), under the gate's work-authority check, in a disposable copy of the gated tree with protected contract files at their pristine start-commit contents. The sandbox confines its writes to that copy and its evidence folders, so it cannot change the delivered tree or the repository's Git metadata (the runtime itself, as for every check evaluation, briefly marks new task files intent-to-add in the live worktree's index and releases them); on a host that cannot confine writes it is not run and is reported as could not run. Its result is disclosed as `delivery_rule_results` on `coder.get`, `delivery_rule_checks` on the summary row and a `delivery_rule_checks` event; a failed or unrunnable one never stops delivery, but one refused for a linked delivery file fails the run. A model may propose the flag, but the runtime keeps it only on a check a fixed rule identifies, and clears it on every other model-derived or model-revised check (derivation, revision, the all-green reassessment and critic merges alike). To be identified, the whole command must be exactly one of these forms, word for word after shell-word splitting: `scripts/ci-local.sh --preflight` (optionally through `./`, `bash` or `sh`); `test -f|-s|-e FRAGMENT`, where FRAGMENT is one file in `changelog.d`; or `grep [-LETTERS]... PATTERN FILE...`, with options only bare clusters of the letters `q F E i r l c s x w n` (no `-v`) and a pattern that is not empty and does not start with `-`, where each FILE is `changelog.d`, a fragment in it, `CHANGELOG.md` or `docs/team-lessons.md`. No path has a `.` or `..` component, and `test` on a file the repository always has is not identified. A command with any shell operator, variable, glob, redirection, escape or second command, any other option, or any other program (`ls`, `git` and Python included, since a listing passes whether or not the fragment exists) is not identified. A delivery rule runs in a disposable copy of the delivered tree. That copy takes each delivery path (`changelog.d` and everything in it, `CHANGELOG.md`, `docs/team-lessons.md`) by opening it one name at a time without following a link. A symbolic link, anything but a regular file, or a file with more than one hard link refuses the rule, and so does a link that the start-commit overlay puts back into the finished copy. A refused rule fails the run like a red gate, because a link can stand in for product source. A delivery rule grades the delivered file's bytes and nothing more. These are the CAR repository's delivery conventions; another repository's delivery checks gate as before. A supplied contract keeps the flags its author wrote. A contract started with `contract_source: "derived"` is a model's, so the rule classifies it. A `/check NAME COMMAND` edit that replaces a check's command clears its flag, so the new command gates. A contract with delivery rules is never abandoned as already satisfied, since they do not run at baseline. The proposed contract shows the flag, so the operator can change it at confirmation. A baseline capture, a differential and a `ci` check cannot carry it; a derived check merged with a gate keeps gating; a model revision cannot turn an existing gate into a delivery rule; a contract whose every check is a delivery rule is invalid. `car code-task` follows the same split and discloses results in its PR body. Delivery rules emit no ordinary `check_started` or `check_completed` events, including on review refresh. These fields are additive with defaults; empty path and credential collections and false `allow_credentials` are omitted when serialized. — `journal_path` is the `car_eventlog` JSONL this session journals its actions to (subject to the coder state dir's retention — see `max_session_age_days` above; consume it before the session ages out) (per-tool `action_id`, `ActionFailed`/`TurnCompleted`/…), so a caller (e.g. `car coder-ab`) can attribute the run's failure mechanisms via `harness_adapt::diagnose` without guessing the state dir. `browser` echoes the effective opt-in. `model` is the **effective** native-loop pin (the per-session request, else the config, else `null` = adaptive routing). `requested_engine` echoes the requested engine before resolution; `engine_ran` is always `null` in this initial reply.
- **`client_request_id`** lets a client repeat a start whose answer it lost without
  starting a second task. Send your own id, for example a UUID: 1 to 128 letters,
  digits, `-`, `_`, `.` or `:`. Anything else, or an empty id, is refused.
  - **Same id, same request:** starts nothing and returns the task the first call
    made. If that start is still preparing, the call waits for it. The reply is
    what [`coder.get`](#coderget) returns, plus `session_id` and `already_started: true`,
    which a new start leaves out. `state` can be any state, including `failed` or `abandoned` for a task that was cancelled or
    whose start failed. With `subscribe: true` a task still in memory sends its events to
    this connection from `next_seq`; `coder.subscribe` replays earlier ones.
  - **Same id, different request:** refused, and nothing starts. CAR compares what
    was sent, not what it worked out from it, so a branch or default model that
    has changed since does not matter. `subscribe` and `null` fields are ignored.
  - **Refused before a task existed:** the id is free, and sending it again is a
    new attempt. Once a task exists, start again with a new id.
  - **Who shares ids:** each supervised agent has its own. The host and clients
    not bound to an agent share one set, so a reconnect does not change it. A
    caller working in another work context than the task's is refused.
  - **How long it lasts:** as long as CAR keeps the task, including across a daemon
    restart. After CAR removes an old task, its id starts a new one.
  - **Headless starts:** a headless task is cancelled when the client that started
    it disconnects, so a repeat after that returns the cancelled task.
  - The first reply, `coder.get` and `session_summary` rows carry
    `client_request_id`, and leave it out for a task started without one.
    `coder.get` also shows `start_request_sha256`, the hash CAR compares.
  - An older daemon ignores the field and starts a second task. Check for
    `client_request_id` on the `coder.start` row in `capabilities.list` first.
- Provisions the worktree, resolves the engine (auto = complexity assessment + detected-CLI preference, default claude-code → codex → gemini but overridable via `~/.car/coder.toml`'s `engine_preference`, delegating foreman-first for broad tasks), and derives the contract with a bounded model repair loop. Contract derivation has no fixed 120-second timeout; the silence watchdog stops a derivation that makes no runtime-owned progress. Foreman's gates split regression vs goal (#275): each subtask worktree runs a build-system regression check detected from the repo (`cargo check` / `go build ./...` / `swift build`; unknown build systems decline to single-session), while the integrated union runs the contract's plain exit-zero checks as the goal leg (`sh -lc "<check> && …"`). Output-substring checks are enforced only by the coder's final contract evaluation. When a check rejects a Foreman worker's result or the combined result, CAR keeps what it found, and a worker in a later coding run on the same repository that is given one of those files receives up to three such findings after its prompt (last 14 days, none older than the last accepted change to those files). Synchronous — expect seconds while the model drafts the contract.
- **`mcp_tools`** scopes the MCP run credential the session hands its external CLI, or every local Foreman worker, to the named tools (car#4113), exactly as `agents.invoke_external`'s `mcp_tools` does: `tools/list` shows only those tools, any other `tools/call` and every `resources/*`, `prompts/*` and `completion/complete` is `403` before it runs, and each refusal is recorded in `mcp-tool-scope-refusals.jsonl` (see `agents.invoke_external`; at most 64 rows per credential). Only the `coder.start` that creates the session sets it, and nothing later can change it. A `coder.start` that reopens a retained task keeps that task's scope: a new `mcp_tools` can only narrow it (the intersection is used), and omitting it keeps the prior one. `[]` allows no tool; omitted leaves the credential unscoped. The start is refused before anything is provisioned on a daemon started with `--no-auth`, for a name the daemon's MCP endpoint does not serve, for a session that gets no MCP endpoint (organization-bound, or no MCP listener), when the engine resolves to `native`, which uses no MCP credential, and when it names or resolves to a CLI that takes no per-run MCP config (`gemini`, `antigravity`, `mini-swe-agent`), which could not apply the scope (on the requested engine, and again on the one `auto` or an unnamed `foreman` resolves to). If the scoped credential cannot be minted when the run starts, the run fails with an environment-setup failure rather than handing its CLI a wider credential or none. The CLI and every local Foreman worker are launched without the daemon-wide credential environment and marked `CAR_TOOL_SCOPED_RUN=1`, as for `agents.invoke_external`'s `mcp_tools`. A `distributed` start with `mcp_tools` is refused: a fleet peer launches its own workers, which would get neither the credential nor the withholding. A Foreman or external run that falls back to the native loop makes no MCP calls; distributed Foreman workers on other instances never receive the credential.
- **Repository trust result:** the start result and every serialized session
  record (`coder.get` and each `coder.list` row) include
  `repo_trust: { trusted: boolean, basis: "repository_path"|"github_owner"|"github_repo"|"none"|"config_unreadable", key: string|null, subject: string|null, reason: string, sandbox_gap: string|null }`.
  Older session JSON defaults this object to untrusted. The daemon pins it at
  start; resume never re-evaluates it.
- **Who may run an outside engine (car#2445):** `external` and `foreman`
  start an outside coding CLI on the person's subscription. A connection bound
  to a supervised agent may ask for one only while answering a chat a host
  started with that agent, the rule `agents.invoke_external` uses: it passes
  that turn's `session_id` as `chat_session_id`, and the connection must be
  the agent's current attachment. Otherwise the start is refused with `-32003`,
  `data.reason: "outside_engine_needs_host_chat"`, and `auto` (which can resolve to Foreman) runs on the `native`
  engine instead. The outside CLI starts only at `coder.confirm_contract`, so
  the turn is checked again there: the agent can confirm such a run only while
  that turn is still running and from the same connection, and a run restored
  after a daemon restart cannot be confirmed by the agent at all. A host may
  still confirm it. A run that has started is not stopped when the turn ends.
  `native` is open to every caller. Such a connection may never run the
  `foreman` engine on a `contract` it supplied, inside a host's chat or not:
  Foreman's gates run those checks without the approval the agent's own
  `shell` calls go through, so the start is refused with an error naming the
  `native` engine, and `auto` with a supplied contract runs native. A supplied
  contract on `native` runs in the check sandbox as before. The same holds at
  `coder.confirm_contract`: an agent confirming a Foreman run (including
  `auto` resolved to Foreman) with an edited `contract` is refused; a host may
  confirm with one. Hosts and
  connections not bound to an agent ignore `chat_session_id` and keep every
  engine.
- The generic handler wall clock applies only until `coder.start` registers the
  session. Derivation and baseline checks are then silence-supervised, so
  healthy work may run past `CAR_HANDLER_TIMEOUT`. A terminal session whose
  response waiter remains stuck is abandoned with `-32004` after a two-second
  grace. `silence_window_secs = 0` leaves non-terminal waits unbounded but does
  not suppress terminal notification.
- **Already-satisfied result.** A model-derived contract that has authored
  outcomes but whose ordinary checks still all pass after the one baseline
  repair, with nothing held or listed under Not verified, does not return the
  success shape above. `coder.start` returns an
  error such as ``The repository already does this:
  `readme_documents_name_usage` passes on the untouched code. Nothing to
  change.`` The persisted session is `abandoned` with
  `failure_kind: "already_satisfied"`; every passing ordinary check is named.
  If any outcome is held or Not verified, the session instead returns the
  normal `contract_proposed` summary with that outcome visible, even when every
  runnable check passes before and after repair.
- `outcomes_path` names the private `<state_dir>/<session_id>.outcomes.md`
  review artifact. `outcome_groups` is the merged outcome list by user group:
  `text` is the user-visible outcome, `check` names its one contract check, and
  `network_approved` records whether an operator approved a network-reaching
  check; `approved_credentials` contains only declared names approved for the
  exact check. `outcome_count` is the sum of those outcomes. `dropped_outcomes`
  records each duplicate or contradiction removed by the merge, including what
  was kept and why the other outcome was dropped.
- A supplied `contract` is validated before a session or worktree is created.
  Validation problems are returned together. A valid supplied contract skips
  every derivation lane (`contract_derivation` is absent) and is recorded with
  `outcomes.source: "supplied"`. Supplying a contract does not approve its
  network checks: a check is network-approved (`network_approved: true` in its
  outcome) only when its own check object carried `network_approved: true`,
  and a recognized network check without that flag is held under Not verified
  like a derived one, where `coder.confirm_contract` can approve it. The other
  source of network for a check is repository trust: on macOS, a repository
  the operator trusts (the session's pinned `coder-trust.toml` decision) gives
  every builder shell and contract check dependency network, whatever the
  per-check flags say; Linux does not turn trust into a network grant. Its
  declared credentials are approved when a person supplies it. A connection
  bound to an agent without the host role is refused if the contract sets
  `allow_credentials`, or if a check declares `credentials` or sets
  `network_approved: true` and `contract_source` is not `derived`. Only a
  person can approve these. An agent can start without `network_approved`:
  the checks that need the network are held until a person approves them, as
  described under [`coder.confirm_contract`](#coderconfirm_contract). If every
  check needs the network, a person has to start the run. The same connection
  is also refused if the contract lists `editable_paths`, whatever the source:
  only a person can make a protected file editable.
  CAR still runs the ordinary session-start baseline and
  reports `baseline_gates_nothing`; it does not ask a model to reassess an
  all-green supplied contract, because caller-owned checks run verbatim.
  Callers replaying a model-derived contract set `contract_source: "derived"`;
  validation stays identical, but the stored source is `fan_out`, network starts
  denied, and credentials remain unapproved. This is intended for headless
  evaluation parity, not for changing an operator-supplied contract's default.
- The outcomes file is written when the contract is proposed. Its sections are
  `Outcomes`, the intent, an optional line saying that no check tests the main
  change (`main_behaviour` below), `Who uses this and how it is confirmed`, the populated
  Page/Artifact/Machine groups in that order, optional `Not verified by this
  contract`, and `Not in this version`. Every included outcome maps to exactly
  one check, and every check maps to exactly one outcome. Outcomes without an
  executable check appear under `Not verified by this contract`; deliberately
  deferred work appears under `Not in this version`. A proposed-contract
  revision reconciles and rewrites the file before confirmation; after
  `contract_confirmed`, its bytes never change. The early network classifier
  holds recognized network command words and URL schemes, including nested
  shell commands, but deliberately leaves interpreter source and redirected
  interpreter input to OS sandbox enforcement on Linux and macOS. Windows has no
  such sandbox, so there a check is held as a network check until approved
  unless every command it runs under `cmd /C` is a known-local program (a file
  or text utility, a read-only Git command, a version probe, or `cargo`, `go`
  or a C compiler); Python, Node, PowerShell, test runners, package scripts,
  wrappers such as `call`, `start` and `cmd /c`, and scripts are held. An
  unapproved recognized check
  is recorded under Not verified and omitted from baseline and execution; it
  does not abort `coder.start`, revision, or restart adoption. If every check is
  held, the session stays `contract_proposed` and unchanged confirmation is
  refused until the operator approves a held check or adds an executable one;
  when no held check can be approved (every one is held because an outside tool
  could not run it in the checkout), the refusal asks for a revision that adds
  a check that can run there.
  A supplied contract is held the same way: when the runtime denies every one
  of its checks (policy, unapproved network), `coder.start` fails with
  `no check is left to run`, naming the held checks, because a contract with
  nothing left to run never passes. An
  outcome that promises specific printed or displayed text must pair with
  `output_contains` or a grep/test/diff-style output assertion in its command.
  Contract repair is asked to add that assertion; an unfixed outcome moves to
  Not verified instead of reaching the summary as verified. Internal repair
  prompt text is never used as fallback outcome prose.
  An
  enumerator or critic call that
  stays silent past the session's `silence_window_secs` counts as a failed
  attempt; `0` disables that per-call limit. The completeness critic gets one
  retry (on another model when its reply was unparseable). If the retry fails
  too, derivation stops and the session fails with `failure_kind:
  "infrastructure"` instead of proposing a contract that never had its
  completeness review.
- **Thin-intent refusal (D-92).** A model-derived request is thin only when a
  completed enumerator-plus-critic fan-out authored zero outcomes before filtering/repair, or
  when the whole trimmed request is one of the small case-insensitive no-op
  forms (`fix it`, `make it better`, `do something`, `improve`, plus empty or
  near-empty equivalents). Any authored outcome is specificity evidence even
  when its check is held for network approval or shown under Not verified; a
  held-only contract therefore remains reviewable instead of being abandoned,
  but it cannot be confirmed unchanged with no executable check. The thin
  refusal is also disabled whenever any outcome is already under Not verified.
  Supplied contracts and Agent projects do not use this rule.
- The `car code` terminal client calls `coder.start`, then `coder.get` for the
  full outcomes record: `groups`, `not_verified` entries with their complete
  `check`, `dropped`, and `network_approved`. It shows a bounded summary and a
  single-key menu: `y` starts, `l` lists everything, `c` revises in plain
  English, `a` approves the exact held network checks, and `n` cancels.
  `car code --yes` prints the summary without prompting.
  `outcomes.main_behaviour` (additive, car#10861) is the completeness critic's
  reading of the main change: `request` is that change in a few of the person's
  words, untrusted text to show with hidden characters marked; `tested_by` names
  the checks the critic said test it, including held ones; `other_checks` names
  the rest it read. Warn when every gating check (not `baseline`, not
  `delivery_rule`) is in `other_checks`. A gating check in neither list was added
  or rewritten later, by CAR or by a person, and never judged: say only that CAR
  refused the check it drafted, when a `tested_by` check is under `not_verified`
  for that reason, and otherwise do not warn. The field is absent when the critic
  gave no usable answer, and when a continued task has a new request. Neither
  absence nor silence means the change is well tested.
  `main_behaviour_warning` (additive, car#15800) is that warning as one finished
  sentence, with hidden characters already marked. While a contract is proposed,
  `coder.get` and every reply that returns a new proposal carry it as a
  top-level string. It is omitted when there is nothing to say, after the
  contract is confirmed, and by an older daemon. Show it beside the approve
  action instead of deriving it again. It never blocks approval. Agent projects
  use one fixed scenario check and never carry it. A thin intent prints
  the daemon's refusal on stderr and exits 3; an already-satisfied intent prints
  the daemon's message on stderr and exits 2.
- **`distributed`** (car#1243, default `false`) farms this session's subtasks
  across every reachable CAR instance that can serve the repository, instead of
  this machine alone. It applies to the **`foreman` engine only** — nothing else
  decomposes a goal into independent subtasks, and a subtask is the unit a peer
  can be handed. Asked for on any other engine, the session runs locally and
  emits a `foreman: "not_distributed"` event naming the engine that ran, rather
  than silently ignoring the flag: a run that quietly drops it is
  indistinguishable from one that distributed and found no peers.
  - Off by default and never inferred by `auto`, because distribution spends
    agent quota on other people's machines.
  - The merge-verify **decision** does not move. A peer edits its own worktree
    and returns a patch; this host applies it, runs the union gate against the
    session's `OutcomeContract`, and decides, and delivery stays here too. A
    peer cannot widen what is accepted.
  - It **can** cause code to run here, and that is inherent to gating a patch
    rather than new in this change: verifying a peer's patch executes the
    repository's own build and test commands locally, so a `build.rs`, a
    proc-macro, or a test harness in that patch runs on the orchestrating host
    before any human sees a diff. Enrol only peers you would let run code on
    this machine — which is what enrolment already means (`fleet::serve` is an
    operator grant, limited to named repositories, audited per dispatch).
  - It offloads the **coding CLI**, not the build. Every subtask's regression
    check and the union contract run here, so a machine that cannot build this
    repository is not made able to by distributing it.
  - `workers` restricts placement to named instances, mirroring
    `foreman.run { workers }`; omitted means every instance that can serve the
    repository.
  - The pool is assembled inside the spawned run task, not at `coder.confirm`
    — it is a network round-trip per peer, and doing it at confirm made
    `coder.confirm_contract` block on the inventory timeout while the session
    was already `Running` with no task handle. A `foreman: "pool"` event
    reports which instances joined and `degraded` names why any were left out.
    An unreachable peer slows a run; it never refuses one, since the pool
    always contains this host.

    `pool_workers` on the session is that membership, PERSISTED (car#1346).
    The event reaches only a subscriber that was attached when it fired, and
    `workers` above is the operator's restriction filter rather than what the
    filter resolved to — so before this there was no durable record of which
    machines a run actually went to. It is written before any subtask runs,
    which is what lets it answer that question for a run that was cancelled,
    crashed, or is still going.
  - **Where each subtask actually ran** is recorded (car#1322), as TWO records
    that answer two different questions.

    `placements` on the session is the DIAGNOSTIC ledger: every subtask a worker
    was handed, as
    `{ subtask_id, worker, remote, failed_attempts: [{ worker, error }] }` — the
    same shape `foreman.run` reports, from the same type. Failed attempts belong
    here rather than in a run-level degradation note: a subtask that failed on
    one peer and succeeded on another produced a patch whose author is not the
    machine the plan first chose.

    `integrated_subtasks` is what actually LANDED in the worktree —
    `{ subtask_id, files }`, the files read off each applied patch by the gate's
    own parser. **Only this may back a claim about the delivered commit.** A
    placement is recorded when a worker RETURNS, which is before the per-patch
    gate rules on what it produced, so a fully populated ledger is compatible
    with zero fleet-authored hunks: `NothingAccepted` and `IntegrationRejected`
    both fall all the way back to a locally-authored diff. Crediting a peer there
    would be a false attribution — worse than the missing one this closes.
    `repaired_locally` covers the milder version, where foreman's union was
    integrated and the native loop then repaired on top of it.

    All three are on `coder.get`, and a `foreman: "placements"` event carries the
    ledger plus the integrated count live.

    A `foreman: "gate"` event narrates each per-patch merge verdict live —
    `decision: "accepted" | "rejected"` plus the gate's own evidence (`subtask`,
    `build_test`, containment and semantic-conflict counts, and `reasons` on a
    rejection).

    Runtime policies registered on the client session apply to this delivery
    gate exactly as they do to `foreman.run`. In particular, a
    `deny_tool = ["foreman.integrate"]` rule rejects every proposed patch before
    its build check and prevents it from reaching the delivery worktree. The
    gate writes `gate_accepted` / `gate_rejected` directly into that client
    session's runtime audit journal (car#1321); the delivery loop also projects
    those rows into the coder run's `<id>.events.jsonl` so the run remains
    independently reviewable after its originating connection is gone. Each
    invocation stamps a unique `gate_audit_scope` on its primary gate records;
    the coder projection accepts only that scope, so concurrent runs sharing a
    client session cannot copy each other's verdicts even with reused subtask IDs.

    **The journal records are not derived from the event.** Do not read the two
    as one thing with two spellings. Events on this stream include everything a
    supervised coding CLI writes to stdout, so a `foreman: "gate"` event is
    narration and a client should treat it as such; the journal rows originate
    in the merge gate using the session's shared runtime log, then the coder
    journal projection is written directly by the foreman loop. That is what
    makes them audit records for patches authored on machines this host does not
    control (car#1243).

    The journaled kind is binary while the gate's verdict is not: an
    inconclusive gate (verify timed out, or not configured) is not an
    acceptance, so it journals as `gate_rejected` carrying
    `outcome: "inconclusive"`. Read `outcome`, not just the kind, to tell "we
    checked and it failed" from "we could not check". The `foreman: "placements"`
    event also carries
    `quarantined: [string]` — peers dropped for the rest of the run, the same
    set `foreman.run` reports under `pool.quarantined` (car#1323). It is NOT
    persisted on the session: it describes this run's pool rather than the work,
    and each placement's `failed_attempts` already carries the per-subtask
    evidence.

    **`coder.cancel` keeps the ledger** (car#1346). Cancel aborts the loop task
    at its next await, so the fold at the end of the run never happens — the
    pool dropped and the record of where the work went was gone for exactly the
    run an operator wants a receipt for, the one they stopped because it looked
    wrong. The pool is now reachable from the session entry and cancel drains it
    before the state transition (the transition is what writes the snapshot, so
    a drain after it would never reach disk). Cancel writes ONLY `placements` —
    it cannot reach the integrated set, and guessing one would be the false
    attribution above.

    **The cancel-time ledger is a floor, not a census.** A placement is recorded
    when a worker RETURNS, and foreman runs a level under `join_all` rather than
    spawning, so aborting drops every in-flight future before it records: the
    subtasks running at the moment an operator gives up are precisely the ones
    missing. `pool_workers` is what answers "which machines was this farmed
    to?" completely, which is why it is persisted up front rather than folded at
    the end. Each serving peer also appends its own audit row keyed by the same
    `run_id`, so the peer side can name what the orchestrator never saw finish.

    The ledger itself is in memory until a drain, so a killed daemon still loses
    it — this closes the cancel path, not the crash path.

    The integrated set also goes into the **delivered commit**, as
    `CAR-Placement: subtask=… worker=… remote=… files=…` trailers. The commit is
    the artifact a reviewer of a distributed run reads — `coder.approve_merge`
    publishes a `car/coder/<id>` branch, not a pull request — and its body opens
    "Authored by CAR Coder.", which is wrong on its own for work authored on
    several machines. Same argument as car#1263 one level up: a caveat has to
    reach the thing it is read on, not only a status call. Trailers rather than
    prose so `git interpret-trailers` and `%(trailers:key=CAR-Placement)` can
    read them; not `Co-authored-by:`, which GitHub resolves to user accounts.
    Values are control-character-stripped and length-capped, and the ledger's
    failure strings are deliberately **not** in the commit at all — they carry a
    peer's verbatim response body and git stderr, which in the last paragraph of
    a `git commit -m` is a trailer-forgery seam and, at NUL or at length, makes a
    green run undeliverable.

    A local run's commit body is byte-identical to before, and a distributed run
    whose every peer was excluded — the pool always seeds the local worker — adds
    no trailers rather than announcing a fleet that did not participate.

    Recorded when the loop completes. `coder.cancel` aborts the task, so a
    cancelled run records nothing; car#1346 tracks making the ledger survive
    that.

- **`base`** (optional) starts the worktree at this commit-ish instead of the
  repository's `HEAD` — another developer's published branch, a tag, a SHA —
  without touching the user's checkout. It is resolved to a full commit SHA
  before anything is provisioned, and that SHA is what the reply's `base`
  carries (`null` = the repository's `HEAD`) and what the session snapshot
  persists, so the session names exactly what it started from after the ref
  moves. An unknown revision, a non-commit, or a value beginning with `-`
  fails the start with no worktree and no session left behind; fetch another
  developer's branch before naming it. Not valid with `project`, which
  delivers straight to the project's `main`. Explicit branch delivery publishes
  `car/coder/<id>` on top of the base, carrying its history plus this session's
  squash commit. Checkout delivery applies only the task delta. This is the primitive a
  multiplayer Improve or Polish stage starts from
  (`docs/proposals/multiplayer-development.md`).
- **Current checkout inputs.** Without an explicit base, saved conversation result,
  retained workspace, or managed project, a task snapshots the current tracked
  and non-ignored untracked files into a private input commit. A temporary index
  leaves the original HEAD and staged index unchanged. The reply's `base` names
  this input commit when it differs from HEAD; review compares against it so
  preexisting edits are not attributed to the agent. An unresolved merge refuses
  start. Ignored inputs are excluded. Concurrent edits during capture are not an
  atomic filesystem snapshot. After a checkout delivery, follow-ups capture
  current checkout files again, including manual edits and deletions.
- **Baseline inputs are disposable.** Each baseline check runs in its own temporary workspace copied from the task's current tracked and non-ignored untracked files, including staged and unstaged contents. Its writes cannot feed the next baseline check through the task directory. Existing frozen policies still apply, with additional path checks for the temporary root. The check-private target is discarded after its guarded publication to the trusted target store. The protected Cargo home is also cleared and rematerialized before every run, although its repository-keyed pathname is stable so Cargo registry fingerprints remain reusable. An exclusive lock serializes protected checks for that repository across baseline publication and verifier `run_check`; a lock timeout is infrastructure failure. Ignored dependencies/caches are not copied into the workspace. Internal symlinks point into the copy; external/broken symlinks and nested Git inputs currently fail preparation rather than being followed or silently flattened. Preparation failures produce failed checks. This is filesystem separation, not a new OS sandbox or a guarantee about external side effects. Ordinary post-implementation checks retain their existing execution path.
- **Red-green baseline** (car#707): before returning, the contract is evaluated once against the **unmodified** worktree. `baseline` is a `CheckResult[]` in check order, and `baseline_gates_nothing` is true when *every* check already passed. A result that passed while its own output says it ran no tests carries `ran_no_tests: true` (omitted otherwise): it is read from libtest totals and from `scripts/smart-test.sh` saying it had nothing to run. For a model-derived contract with fan-out outcomes, all-green now triggers exactly one contract-repair round with the baseline results and the instruction: "These checks already pass on the untouched repository; write checks that fail until the requested change is made." The repaired contract is evaluated again under the same sandbox, policy, approval, timeout, and silence settings. A completed repair whose ordinary derived checks are still all green ends `abandoned` with `failure_kind: "already_satisfied"` only when no outcome is held or Not verified; otherwise it proceeds to `contract_proposed` with the unresolved outcome visible. A repair that produces a red check also proceeds to `contract_proposed`. This differs from thin intent: authored outcomes establish specificity, while `fix it` or a fan-out with zero outcomes retains the thin refusal. The journal records `coder.outcomes_step` with `step: "baseline_repair"`, `phase: "started"` and `"finished"`; the finished event uses `detail: "already_satisfied"` for this result. Supplied contracts keep their verbatim all-green behavior, and Agent projects skip the shell baseline. Only an all-green baseline sets the flag: individual passing checks are ordinary (a refactor's checks are green before and after by design), and an exit-zero-only check that already exits zero counts as passing. Contract derivation rejects contracts that gate nothing structurally: assertion-less checks, toolchain-only no-ops, output claims without output assertions, and simple literal echo branches whose success and failure both satisfy the assertion. The baseline catches the semantic case that clears validation. A check with `timeout_secs` is bounded by that explicit cap; one without it runs until exit, while output keeps the silence watchdog alive. The same full results are pushed as a `coder.contract_baseline` event; `car code-task` likewise emits full `CheckResult` values rather than projecting them down to `{name, passed, exit_code}`. The pass also captures the output of checks marked `baseline: true`; later differential checks receive those runtime-owned before-values and compare them with their current output as `changed`, `unchanged`, or `delta_within`. This makes a live-system before/after claim expressible across the session, while an evaluation after a deployment the session does not perform still belongs to the surrounding orchestrator. See "What a contract can and cannot assert" in [`docs/car-code-task.md`](../car-code-task.md).
- **Visible while drafting.** The session is registered at `created` **before**
  contract derivation begins, so it appears in `coder.list` / `coder.watch` (and
  fans out a `coder.session_changed`) for the whole 3-5 minute drafting window,
  with `needs_you: null` — nothing is being asked of the operator yet. It is
  also **cancellable** there: `coder.cancel` aborts the derivation, removes the
  unpublished worktree and its Git registration, and lands the session at
  `abandoned`, and the abandon sticks (the
  contract is never proposed into existence afterwards, and no
  `contract_proposed` reaches a subscriber). `coder.start`'s own return shape
  and timing are unchanged — it still returns after drafting with the same keys;
  this is purely additive visibility. Previously the session was registered only
  once drafting finished, so it existed on disk but was absent from the wire:
  unaddressable, uncancellable, and invisible to every other client.
- **Survives the calling connection.** `coder.start` runs on a daemon-owned
  task, not on the connection that asked for it. Every other method is
  dispatched on a per-connection task set that is aborted the moment the
  WebSocket closes; for `coder.start` that was wrong, because the session is
  registered and its worktree provisioned *before* the multi-minute contract
  derivation — so a client that disconnected while drafting left a `created`
  session row, a provisioned worktree, no contract and no driver until the
  daemon restarted. Disconnecting now abandons only your own response: the
  derivation, the red-green baseline and the transition to `contract_proposed`
  all complete, and any client can pick the session up from `coder.list` /
  `coder.watch`. A connection that stays open sees the same response at the
  same time as before. The only supported way to stop a drafting session
  remains `coder.cancel`.

#### `coder.confirm_contract`
- **Params**: `{ session_id: string, contract?: OutcomeContract, accept_partial_protections?: [{check, script, line, reason}], approval_digest?: string, held_check_approvals?: [{name, command, network_approved, approved_credentials}] }` — pass `contract` to replace the proposal with a user-edited version (validated before acceptance). Check objects in this confirm-only payload may add `network_approved?: boolean` and `approved_credentials?: string[]`. A credential is approved only when it is both declared in `credentials` and listed in `approved_credentials` on that exact name and command. An unchanged check, including its credential declaration, keeps prior approval; changing its name, command, or declarations drops approval. Model revisions never carry approval. Network approval retains its existing exact-command behavior. `coder.start` reads the same `network_approved` flag on a supplied contract's checks; a contract a person supplies approves its declared credentials but none of its network checks. In both methods, only a person can approve network access or credentials: an agent without the host role is refused.
- **Returns**: `{ state: "running" }`
- The first human gate. Spawns the work loop; progress streams as `coder.event`.
- **Partial protection needs a person.** When part of what a check runs cannot be resolved (`eval`, `xargs`, command substitution and the other reasons reported in `partially_protected`), the builder could edit it, so the run does not start unless the confirm lists every such record in `accept_partial_protections`, exactly as `coder.start` or `coder.revise_contract` returned them. The records are checked against the contract being confirmed, edited or not; a missing or changed record refuses with a message naming each one and what to do (rewrite the check, or confirm again accepting them). A connection bound to an agent that passes `accept_partial_protections` is refused: only a person can accept. Accepting widens nothing: the unresolved scripts stay outside the protected set, as the warning says. `car code --accept-partial-protection` and `car code-task --accept-partial-protection` send this acceptance. The rule applies to agent-kind projects too (`car agent new`, Agent Builder): their synthesized `agent_scenarios_pass` check runs in the daemon and names no repository script, so it never produces a record, but a person-edited contract that adds a shell check is held to the same acceptance on both confirm paths (car#10638).
- **Less protection needs a person.** A connection bound to an agent that confirms a replacement `contract` may drop `editable_paths` of the proposed contract, but not add any. It must keep every entry of the proposed `protected_paths`, and may add more. If the proposed contract has no such list, the agent can't add one, because a list replaces the files CAR finds on its own.
- **What a headless start does about partial protection.** When CAR derived the checks itself, `coder.start` with `headless: true` tests them before the baseline runs. It asks the model, at most twice, to rewrite the commands of the partly protected checks, and uses a rewrite only if every other check is unchanged and nothing is left partly protected. If no rewrite works, the original contract is proposed, and the refusal here adds why each rewrite failed. A contract the caller supplied is never rewritten. One check may run without acceptance: `scripts/ci-local.sh --preflight`, when CAR added it as a delivery rule itself and a fully protected behaviour check still gates. It is listed in `unproven_checks` on `coder.get`. If it passes, its status is `unproven`, not `passed`, and `coder.approve_merge` needs a person to name it; if it fails, the run fails.
- **Reviewing held checks.** While a proposal is live, the start reply and `coder.get` can supply `held_check_review` with `version: 1`, a boolean `credential_blocked` and ordered `checks`. When `credential_blocked` is true, the original stage contract excludes a required permission. The client must leave the stage at review without asking for approval. Each row has the full `check` and a `reason` of `network` or `credentials`. A missing or null review provides no permission. A person reviews each command and its declared credential names. To restore those checks, send the current `approval_digest` and a nonempty `held_check_approvals` array in review order. Each decision repeats the exact name and command, sets `network_approved` only for a network hold and lists the declared names in order in `approved_credentials` (empty when none). The preview includes partial protections for restorable held checks. Return the exact records in `accept_partial_protections` after reviewing them separately. Omit `contract` and any other permission fields. If the proposal changes or a decision is refused, fetch the current proposal and review it again. An agent cannot approve held checks.
- **Confirming what was reviewed.** `coder.start`, `coder.revise_contract` and `coder.get` return `approval_digest` while a contract is proposed. It is a SHA-256 over the proposed contract, the commit its checks run against (`start_commit`), and the `partially_protected` records. When `outcomes.not_verified` contains checks, the digest also covers each check definition and its reason in review order. Rows without a check do not affect the digest. Clients should return the digest they received. A confirm that sends `approval_digest` starts the run only if it still matches. Otherwise it is refused with `the contract changed since you reviewed it: …`, nothing changes, and the run stays `contract_proposed`. Fetch the contract again with `coder.get` and confirm with the new digest. A confirm cannot send both `approval_digest` and `contract`: a replacement contract is not what was reviewed, so the pair is refused with `approval_digest confirms the contract you reviewed, so it cannot come with a replacement contract: …` and the run stays `contract_proposed`. Change the proposal with `coder.revise_contract` and confirm with the digest it returns, or send the replacement contract without a digest. A confirm without `approval_digest` is not checked and behaves as before, so older clients keep working. `car board`, `car code` and `car agent new` send the digest of the contract they showed; `car code`'s network approval sends the contract with the approved checks and no digest.
- On a session that builds an agent, only the CAR app or you at your terminal may confirm; see [agent builds](#managed-projects-coderprojects).
- Only the run's owner or the CAR app may call this; see [who acts on a Coder run](#who-acts-on-a-coder-run).

#### `coder.list`
- **Params**: `{}`
- **Returns**: `{ sessions: [session_summary] }` — live sessions plus persisted snapshots from prior daemon lifetimes (`live: false`), newest first. Each row includes additive `queued: boolean`, `activity_state: "queued" | <state>`, and `queue_wait: { subject, command, reason, started_at, waited_secs, position? } | null` so queued buildpool waits are distinct from running and stalled sessions (car#3863).

`live: true` means this daemon holds the session in memory. That includes a
session that has already ended: a `merged`, `reported`, `failed` or `abandoned`
session stays in memory, still `live: true`, for 30 minutes after it ends, and
leaves only when a later `coder.start` sweeps it (there is no background
sweep). So `live` alone does not say a session is still running. Read activity
from `state`: a session is still going when it is `live` and its `state` is not
one of those four terminal states. A row with `live: false` is a saved snapshot
that no process is running.

##### `session_summary`

The row shape shared by `coder.list`, `coder.watch`, and the
`coder.session_changed` notification. Every pre-existing key keeps its name and
type; the rest is additive.

```jsonc
{
  // --- existing ---
  "session_id": "coder-…", "state": "running", "intent": "…", "repo": "/abs/path",
  "engine": "native", "iterations": 3, "updated_at": 1781234567, "live": true, "error": null,
  // `iterations` tracks the run live (the last `iteration_started.n`) and settles
  // to the loop's final count when it finishes — it previously read 0 until then.

  // --- which engine, asked for vs. ran ---
  // `engine` above is the RESOLVED choice: `auto` that picked claude-code and an
  // explicit `external:claude-code` both read `external:claude-code` there.
  "requested_engine": "auto" | "native" | "external[:id]" | "foreman[:id]" | null,
                                      // what the caller passed to `coder.start`;
                                      // null on a session started before this existed
  "engine_ran": "native" | "external:id" | "foreman:id" | null,
                                      // the engine that produced the outcome —
                                      // `native` after an external → native fallback.
                                      // null until the run ends, and on older sessions;
                                      // show `engine` when it is null.

  // --- what the session is waiting on a human for ---
  "needs_you": "contract" | "question" | "approval" | "auth" | null,
  "needs_you_label": "contract awaiting confirmation" | "question waiting"
                   | "diff ready for approval" | "sign-in needed" | null,
  "question_prompt": "…" | null,      // set iff needs_you == "question"
  "auth_message": "…" | null,         // set iff needs_you == "auth"
  "auth_wait_secs": 120 | null,       // set iff needs_you == "auth"

  // --- outcome + provenance ---
  "failure_kind": "checks_red" | "already_satisfied" | "stalled" | "no_progress" | "cancelled" | "inference_unavailable" | "model_not_found" | "engine_fallback_then_failed" | "delivery_failed" | "interrupted" | "budget_exhausted" | "auth_required" | "configuration" | "infrastructure" | "verification" | "usage_limit" | "error" | null,
                                      // set for failed sessions and an
                                      // abandoned already-satisfied session
  "quota_resets_at": 1900000000 | null, // Unix seconds; set iff failure_kind
                                      // == "usage_limit" and the engine said
  "worktree": "/abs/path" | null,     // only when the directory still exists on disk
  "project": "slug" | null,
  "result_branch": "car/coder/ab12cd34" | null,
  "result_commit": "<full delivered commit SHA>" | null,
  "excluded_artifacts": [{"path":"car_runtime/car_runtime.abi3.so","reason":"compiled_binary","size_bytes":127926272}],
  "delivery_rule_checks": [{"name":"preflight","command":"bash scripts/ci-local.sh --preflight",
                            "status":"passed" | "failed" | "could_not_run" | "unproven",
                            "exit_code":0 | null,"evidence_dir":"/abs/path" | null}],
                                      // the contract's delivery_rule checks, run once at
                                      // delivery and disclosed, not a gate; a linked
                                      // delivery file fails the run (car#10012);
                                      // on macOS, a could_not_run row follows the
                                      // preflight for each step CAR's sandbox cannot
                                      // run (car#12359);
                                      // [] until they run
  "model": "…" | null,                // the pin the CALLER asked for
  "authored_by": ["…"],               // every model that actually completed a turn
                                      // (for an Agent project, every model that wrote
                                      // or repaired its spec), distinct, first-seen
                                      // order; `[]` for a foreman/external session
                                      // (no native turns)
  "distributed": false,               // the session farmed subtasks across the fleet
  "discussion_id": "disc-…" | null,
  "client_request_id": "…",           // the id `coder.start` was sent; absent without one
  "benchmark": false,                 // `coder.start` was sent `benchmark: true`, as
                                      // `car coder-ab` does; false on older records.
                                      // CarHost lists a finished one only in Project
                                      // history and search
  "next_seq": 42 | null               // live sessions only; the coder.subscribe cursor
}
```

`needs_you` is **always `null` for a non-live session** (`live: false`), even a
`needs_approval` snapshot preserved across a daemon restart. Such a session is
genuinely not approvable — `coder.approve_merge` requires a live registry entry,
which orphan adoption deliberately does not rehydrate — so advertising it as
actionable lit up a board row whose action returned a protocol error. A board
renders those from `state` plus the retained `worktree` path, and
`coder.approve_merge` / `coder.cancel` on one answer with the already-happened
wording (naming the surviving worktree so it can be merged by hand).

For a live session `needs_you` is derived **server-side** by one function, and
`needs_you_label` is a fixed daemon-owned string — the same precedent as `diff_ready`'s
`overlap_disclosure`, so two clients can never say different words about the
same state:

| value | condition |
|---|---|
| `"contract"` | `state == contract_proposed` |
| `"approval"` | `state == needs_approval` |
| `"question"` | `state == running` AND a mid-session question is parked on the input gate |
| `"auth"` | `state == running` AND an `auth_required` event is the latest unresolved auth event (cleared by any subsequent event) |
| `null` | otherwise |

`failure_kind` is `"budget_exhausted"` when the session hit its native or explicit
iteration cap or an explicit wall-clock cap; the reason names the elapsed/used amount and cap.
It is `"auth_required"` when it ended waiting on a sign-in nobody supplied —
**or** when contract DERIVATION or REVISION died on a rejected credential, which
does not wait at all (`coder.start` and `coder.revise_contract` are synchronous
RPCs the client is blocked on, so they emit `auth_required` with `wait_secs: 0`
and end rather than hold the call open). `"configuration"` means routing
constraints left no eligible model before dispatch, or, after the change was
built, that the final check had no eligible auditor (outside Build an Agent;
see `auditor_model`). For a configuration failure before any work, self-heal
releases the item claim without adding item backoff or posting a public
failure comment, because changing the item cannot repair heal's `[heal]`
configuration; one that
follows a contract that went green (no auditor) takes the ordinary failure
path's backoff, so the item is not rebuilt on every tick, and its comment
says the contract passed but no independent auditor was available; it is not
recorded as a contract or gate failure. Since car#1534 it also
covers a broken ENVIRONMENT under an external engine: the MCP config could not
be written, or stdin/stdout/stderr could not be acquired, so the CLI never
received the task. That ends the session naming the underlying error and
NEVER falls back to native — the native engine would run in the same broken
environment. Automatic fallback is now exactly one case: the engine cannot run
here at all (not installed, not detected, not executable, unknown adapter,
`ENOENT`), on a session that did not name its engine. An explicit
`engine: "external:<id>"` or `"foreman:<id>"` never falls back; it ends with
its typed cause plus guidance to re-run without the pin, or with
`engine: "native"`. A run loop with no auth gate — the
default adaptive-routing path — is the one case that emits `auth_required` and
still ends `"infrastructure"`: it does not wait, so the strikes run out
normally.

Since the failure-reason change, every failed session carries a redacted plain-language reason in `error` and one of these kinds. `checks_red` names the checks still red on the last round and the round count; after `coder.refresh_review` it has no round count and reads `Review recheck failed: <checks> still red.`, naming only checks that ran and failed (a timeout counts as red), followed by `; could not run: <checks>` when other checks could not run. With red checks, a headless native session keeps iterating until it succeeds or ends through `NoProgress` (the idle-iteration guard or session no-progress turn guard), the silence watchdog, cancellation, or a genuine infrastructure, authentication, or configuration failure; a repeated-read trip ends only that attempt. A worker-reported execution error is `failure_kind: "error"`, and its reason keeps the worker's text followed by the final red-check summary. `already_satisfied` belongs to an `abandoned` session whose authored ordinary checks all passed after baseline repair; its error names every passing check and says nothing needs to change. `interrupted` is a daemon restart that adopted a mid-flight session (it replaces `infrastructure` there). `inference_unavailable` and `model_not_found` refine an inference-backend failure and name the model when known. `engine_fallback_then_failed` names the engine asked for and the one that ran. `delivery_failed` names the delivery step that failed after the checks passed. An external agent that could not be given its task (its MCP config could not be written, or its stdin or stdout could not be acquired) is `infrastructure`, with a reason beginning `external agent '<id>' failed:`; a contract the model proposed that cannot be executed stays `configuration`. `cancelled` is recorded on the snapshot of an abandoned session, though this summary field stays null for it.

`usage_limit` means a subscription limit stopped the run. Native coding turns and agent builds preserve typed subscription exhaustion and pre-dispatch deferrals. A native turn still evaluates the contract before recording a failure. Temporary throttling alone does not establish subscription exhaustion. Driven reports include Claude Code's structured `rejected` event, Codex's usage-limit notice and Kiro's monthly refusal. A driven failure reason begins `external agent '<id>'`. A limit known before dispatch can still allow engine fallback when none was named, in which case the fallback's ending wins.

`quota_resets_at` is the reported reset in Unix seconds or null. A Codex CLI notice without a time zone and a Kiro monthly refusal give no usable timestamp. Gemini and Antigravity limit messages remain unverified.

`error` is otherwise the residual. Scorers exclude `already_satisfied`, `infrastructure`, `usage_limit`, `auth_required`, `inference_unavailable`, `model_not_found`, `interrupted` and `delivery_failed`, because the work was not judged as an attempted change. A record written before this change has no reason, and listings show it as "not recorded".

Read the **event**, not `failure_kind`, to decide whether to show a
sign-in prompt.
`"infrastructure"` is used when the machinery failed rather than the work (the
worker could not be started — an external CLI that never received the task
because its environment was broken is `"configuration"` instead, see above —
the backbone stopped answering, or the outcome contract could not even be
derived for any reason other than a rejected credential). `"stalled"` means
the live-session watchdog observed no runtime-owned progress for the configured
silence window. Its reason names what the session was waiting on and the
retained worktree path. `"no_progress"` means either the configured number of
native agent turns changed nothing, an unchanged native candidate repeatedly
failed the same checks as described above, or an external/foreman CLI streamed output
inside the silence window that just elapsed without changing its pinned worktree.
An older line followed by a full silent window is `stalled`. Streamed CLI lines
alone are output, not progress. Sessions waiting at a contract, approval,
question, or sign-in gate are exempt from the silence watchdog. `"error"` means
the work ran and was judged red.

`"infrastructure"` is the one to check before reading a failure as a result: no
check ever passed judgement on the task, so a scorer must exclude it rather than
count it as a loss. It exists as its own value because the alternative — folding
it into `"error"` — leaves consumers recovering the distinction by matching the
runtime's error prose, which only recognises failure modes somebody already met.
One such prose scan silently recorded 18 sessions that died in seconds on a
backbone that could not make structured tool calls as genuine task failures, and
while the kinds stay collapsed the
next unfamiliar error string reads the same way. `"auth_required"` outranks it:
both mean nothing was attempted, but only one is fixed by asking a human.

`failure_kind`, `needs_you`, `worktree`, `result_branch`,
`project`, `model` and `discussion_id` are all **persisted on the session
snapshot**, so a summary read after a daemon restart still carries them —
otherwise the distinction between "ran out of clock", "nobody signed in", "the
machinery broke" and "the work was judged red" would go blank exactly when the
operator comes back to look. `worktree` is reported only when the directory
still exists (the
`keep_workspace_on_failure` / preserved-orphan cases): a path whose tree was
reaped is a snapshot detail, not a place to send someone.

#### `coder.watch` / `coder.unwatch`
- **Params**: `{ renew?: boolean }` (default `false`) / `{}`
- **Returns**: `{ sessions: [session_summary] }` (newest `updated_at` first) — or,
  when `renew: true`, `{ was_registered: boolean }` / `{ ok: true }`
- The board's **one** subscription. `coder.subscribe` is per-session, which is
  exactly what a board cannot use: it has to learn about sessions started by
  *any* client (`car code`, CarHost, milo) without polling and without
  restarting. `coder.watch` answers with the current full list **and** registers
  the caller for change notifications, atomically — registration happens under
  the same `coder_sessions` lock the snapshot is taken under, so a session
  created between the two cannot slip through the gap and go unrendered until
  some later unrelated change.
- Watchers are keyed by `client_id` and dropped on disconnect, exactly like
  `coder.subscribe`rs. **Lock order:** a session's `events` buffer →
  `coder_subscribers` → `coder_watchers`; never the reverse.
- **Idempotent, and meant to be re-called on a timer.** Registration is keyed by
  `client_id`, so a second call is a no-op on the registration and answers with
  a fresh snapshot. Because a shed is silent and the connection survives it (see
  `coder.session_changed` below), a client with no periodic re-watch can render
  a permanently frozen list with nothing on the wire to tell it — the reference
  board renews every **4 s**.
- **Renew on the timer, not the full call.** `{ renew: true }` re-registers
  idempotently and returns `{ was_registered }` and nothing else: `true` if a
  live registration was already present, `false` if this call had to create one
  — i.e. the client had been shed or dropped and has missed changes, so it
  should follow up with a default `coder.watch` to resync. A renewal builds **no
  summaries**, which is the point: the default call lists every persisted
  session from disk, and that scan grows with accumulated history rather than
  with what is live. A daemon predating `renew` ignores the unknown param and
  answers with the full list — clients should treat a missing `was_registered`
  as "old daemon, this reply is the snapshot".
- Each registration is stamped internally, so a registration **created** while a
  shed is timing out on a previous one (an unwatch/reconnect) is not removed by
  that shed's cleanup. A bare re-watch or renewal from a connection that already
  has a live registration keeps that registration's stamp — deliberately: with a
  new stamp per call, a client renewing faster than the 10 s write deadline
  could never be shed at all.

#### `coder.session_changed` (notification)
- **Payload**: `{ summary: session_summary }`
- Pushed to every `coder.watch`er when a session is created, changes `state`,
  changes `needs_you`, changes `error`, or reaches a terminal state. Emitted
  **synchronously from the event path, never from a poller**, so an
  operator-attention transition reaches an open board in well under 5 s. Two
  boards — one open the whole time, one that just called `coder.watch` —
  converge to the same list.
- Fanned out on **one** daemon-wide drain, coalesced per session, so a board
  that stops reading cannot slow the others down. A watcher whose socket does
  not take a frame within **10 s** is **deregistered** — its
  `coder.session_changed` stream ends and it must call `coder.watch` again to
  resume (which also re-answers with the full current list).

#### `coder.refresh_review`

- **Params**: `{ session_id: string }`.
- **Returns**: `{ state: "running", review_refresh: true }`; progress and the
  refreshed diff arrive on the existing task event stream.
- Available only for a stopped native task with a pending diff, valid saved
  checks, and a saved review identity. `coder.get` exposes
  `review_refresh_available`; older daemons omit it.
- Restages the task's current files and reruns the accepted checks in disposable
  workspaces. Original differential baseline captures are retained. There is no
  inference, replanning, check rewrite, checkout delivery, or branch publication.
- The old review is invalidated before work starts. Passing checks and unchanged
  task files produce a new diff and return to `needs_approval`. Failed checks,
  a changed task HEAD, or files changing during verification fail the task and
  retain its worktree; those results cannot be delivered. Red checks record
  `failure_kind: "checks_red"` with an `error` naming each red check. When no
  check is red and some could not run at all (exit 126/127, or no exit code
  without a timeout), the kind stays `error` and names them as could not run.
  `delivery_failed` records a failure to set up the check executor, to stage
  the refreshed diff, or to read the review identity, and a task HEAD that
  changed since review. Cancellation uses `coder.cancel` and drains the
  verification task.
- Delivery still requires a separate `coder.approve_merge` action after review.
- Only the run's owner or the CAR app may call this; see [who acts on a Coder run](#who-acts-on-a-coder-run).

#### `coder.revise_contract`
A revision request of `/check name command` sets that named check's command
verbatim (or appends a new exit-zero check when absent), without inference.
Existing check assertions, captures and timeouts are preserved. It still uses
the same validation, baseline execution, concurrency guard and separate confirm
step; it does not authorize broader execution or credentials.
When it changes a command, that command decides the check's outcome. The
outcome's earlier wording moves under Not verified, with the reason that the
person replaced its check, unless it only said that the check succeeds. It is
not graded and does not stop a person from approving the diff.

A revision request of `/editable path [path ...]` is a person's grant of edit
access to protected contract files, also without inference. Each path is an
exact repo-relative file path, separated by whitespace, and must name a file the
proposed contract protects (a file in `protected_surface`, or a specific file
path under a protected directory; directories, globs, and non-normalized paths
are refused and never unlock descendants). The daemon adds the paths to the
contract's `editable_paths`, journals the request as `operator_guidance` with
status `applied` followed by `contract_proposed`, and records it in the
session's guidance history. Every other protected path stays protected. A path
the contract does not protect, a directory or glob, or one that is already
editable, returns `revised: false` with a message and a
`contract_revision_rejected` event, and the contract is unchanged. No model can
add `editable_paths`: derivation clears them and a model revision keeps the
prior contract's (car#8542, car#10082). A connection bound to an agent is
refused, as it is on `coder.respond`: only a person can grant.

A model revision preserves a prior network approval only when the complete
check is byte-identical. A changed or duplicate network check is held under Not
verified instead of being executed or panicking the revision task.

- **Params**: `{ session_id: string, request: string }` — `request` is plain English, e.g. `"also verify the Windows path"`, or one of the verbatim `/check` and `/editable` forms described above.
- **Returns**: `{ state: "contract_proposed", revised: boolean, contract: OutcomeContract, baseline: CheckResult[], baseline_gates_nothing: boolean, message: string | null, protected_surface?, unprotected_checks, partially_protected, invoked_product_files, protection_conflicts, approval_digest, main_behaviour_warning?: string }` — the protection fields preview the revised contract's protected surface, and `approval_digest` identifies the revised proposal, as on `coder.start`
- Redrafts a **proposed** contract from the operator's reply instead of making
  them hand-edit JSON or reject and start over. Legal **only** in
  `contract_proposed`; any other state returns the already-happened error below.
  Baseline checks execute; coding stays at the gate awaiting a fresh
  confirm/reject. Requests are limited to 16 KiB, and accepted revisions share
  the session's 64-message durable guidance limit. Their exact wording is
  retained for execution and subsequent revisions.
- `message` lists every check this revision held or moved to Not verified, with
  its reason and any required approval action, whether or not the rest of the
  revision applied. It is `null` when this revision held no check.
- `CheckResult` is `{ name, command, started_at, passed, exit_code: number | null, output_tail, duration_ms, timed_out, deadline_clamped, credentials_allowed, credential_sources?: Record<string, string>, credentials_withheld?: string[], network_isolation: "sandboxed" | "unwrapped_approved" | "unavailable", secret_isolation: "sandboxed" | "unavailable", keychain_access: "denied" | "allowed", evidence_dir: string | null, evidence_files: string[], env: Record<string, string>, cwd: string | null }`. `secret_isolation` records whether the platform applied the operator-secret and daemon-endpoint sandbox and defaults to `"unavailable"` for old records. `keychain_access` records the pinned macOS posture and defaults to `"denied"`; it does not change Linux behavior. `credential_sources` maps injected names to value-free labels; `credentials_withheld` names declared values refused for missing approval. Empty collections are omitted. Credential values never enter `env`, output tails, events, journals, or evidence; exact printed occurrences are redacted before persistence. Human reruns resolve approved values without embedding them as `NAME="$(car secrets get NAME --check-credential)"`. The existing booleans and isolation/evidence fields retain their additive defaults and semantics.
- Plain-English corrections are explicit coverage-review criteria alongside
  retained task constraints. An unrelated check change does not suffice when
  review reports the requested correction missing. If that review fails or
  remains negative after drafting attempts, the revision is rejected and the
  current contract and baseline are retained. This assessment is model-based,
  not proof of semantic correctness; inspect the commands and results.
- On success: `revised: true`, a re-run red-green `baseline` for the new checks,
  and fresh `contract_proposed` + `contract_baseline` events so **every**
  subscribed client re-renders the new draft and cannot confirm the stale one.
- On failure to honor (the redraft does not validate, or the request is not
  expressible as checks): `revised: false`, the previously drafted contract
  returned **byte-identical** together with **its own stored `baseline` and
  `baseline_gates_nothing`**, `message` explaining why, and a
  `contract_revision_rejected { request, reason }` event. A revision that
  silently passed as applied would let an operator confirm a contract they
  believe says something it does not — the one outcome this must never produce,
  so read `revised` before trusting `contract`. The baseline is returned rather
  than blanked because a board renders it beside the contract: an empty
  `baseline` would read as a change to the very draft this reply promises is
  unchanged. (The baseline is persisted on the session snapshot for exactly this
  reason, and moves with the contract it describes on every successful
  revision.)
- "Expressible as checks" is judged on the **checks alone**. A redraft that
  changes only `description` gates nothing new, so it comes back
  `revised: false` — restating an unverifiable requirement in prose is exactly
  the case this rejection exists for. `output_contains` is compared
  byte-for-byte, so tightening `"0 failures"` to `" 0 failures "` (so it can no
  longer match `"10 failures"`) *is* a revision.
- Targeted generated edits may remove and upsert the same existing check name;
  this means replacement in its original position, preserving baseline dependency
  ordering. Unknown removals, repeated removals and duplicate upserts remain
  invalid. Unmentioned checks are retained unchanged.
- Check `output_contains` accepts `$exact:<text>` for complete, lossless captured
  UTF-8 output equality, including whitespace and final newlines (64 KiB limit).
  `$json:` retains semantic JSON matching; other values remain literal substrings.
  Exact equality requires local capture evidence and never accepts truncated or
  unattested output. See [contract assertions](../car-code-task.md) for examples and
  compatibility. Clients display the exact expected text with escaped whitespace.
- **Two revisions racing**: the write is conditional on the stored contract
  still being the one this redraft was derived from. If another revision landed
  first, this one is **not applied** and returns `revised: false` with the
  **current** contract and baseline plus a `message` beginning `another revision
  of this contract landed while yours was being drafted` — re-read it and revise
  again if you still need your change. Both revisions previously reported
  `revised: true` and the second silently discarded the first.
- Only the run's owner or the CAR app may call this; see [who acts on a Coder run](#who-acts-on-a-coder-run).

#### Already-happened errors (confirm / approve / revise)

Acting on a session that is past (or not yet at) the gate returns a JSON-RPC
error whose `message` names what already happened and the current state — never
a panic, never a silent `{ok: true}`:

- `contract already confirmed for coder-ab12cd34 (state: running)`
- `coder-ab12cd34 was already merged — nothing left to approve`
- `coder-ab12cd34 was already merged — nothing left to revise`
- `coder-ab12cd34 is not ready to approve yet (state: running, expected needs_approval)`

These three are exactly the gates a second operator can wrongly believe they
just passed — two boards racing on one session is the normal case now, and a
bare success for "confirm this contract" or "approve this merge" would tell them
their decision took effect when it did not.

**`coder.cancel` is deliberately excluded** and reports the same information
without erroring — see its section below. Cancelling a stopped session is the
outcome the caller wanted, and `car code`'s one-shot Ctrl-C path calls it
unconditionally, so making it an error would change the frozen one-shot flow.
Every pre-existing `coder.*` method keeps its parameters **and its return
shapes**; the already-happened information arrives in additive keys there.

#### `coder.get`
- An authenticated host may set `include_native_session_receipts: true`. CAR checks the task's original credential context before returning `native_session_receipts`, an array of `{ harness, attempt_id, session_id, requires_reconciliation? }` from the local task evidence (`requires_reconciliation: true` appears only on the entry whose `attempt_id` matches the task's `reconciliation_attempt_id`). When a managed ACP attempt requires reconciliation, `coder.get` reports the local attempt UUID as `reconciliation_attempt_id` if CAR allocated one. If the harness returned a session ID but the receipt is missing or invalid, the error identifies the attempt and explains that the receipt is unavailable. The UUID alone cannot recover the native session. Startup failures without either a valid receipt or a returned session ID do not enter reconciliation. Use `car coder session-receipts <task-id>` for an unbound task, or pass `--org <id>` for its original organization. A receipt identifies the session that was ready to receive a prompt. It carries no execution or approval verdict. Managed Grok and Kiro check the evidence directory before each attempt. A task can retain 64 native session receipts. CAR refuses another managed ACP attempt at that limit and rejects a serialized receipt over 8192 bytes before sending a prompt.
- **Params**: `{ session_id: string }`
- `remote_checks` (additive, live and saved snapshots) is `[{ name, state, verdict }]`, one row per contract check with `kind: "ci"`. `state` is `"waiting" | "pending" | "green" | "red" | "skipped"` and `verdict` is `"not_verified" | "pass" | "fail"`. Before PR delivery, each row reports `"waiting"` / `"not_verified"`; once pushed and polled on the delivered head SHA, each row reflects the real forge check result (`"skipped"` stays `"not_verified"` and never passes). `pending_ci` (additive, omitted when absent) holds `{ branch, base_branch, head_sha, pr_number, pr_url, checks, observation_error? }`. (car#3854)
- `contract_changes`, `protected_surface`, `unprotected_checks`, `partially_protected`, `invoked_product_files` and `protection_conflicts` are all present once the state is `merged` or `reported`, with the values [`coder.approve_merge`](#coderapprove_merge) replied with, so a client that lost that reply can still show them. `protected_surface` is `null` when it was not recorded; the others are empty arrays when there is nothing to show. In any other state, and from an older CAR, a field can be missing: treat that as unknown, never as "nothing changed".
- `queued` (additive boolean), `activity_state` (`"queued"` while waiting on a machine buildpool slot or same-checkout lock, otherwise `state`), and `queue_wait` (`{ subject, command, reason, started_at, waited_secs, position? } | null`) report active machine buildpool waits detected via `buildpool status --json` (car#3863).
- `approval_digest` (live sessions) is a string while the state is `contract_proposed` and `null` otherwise. It is the value to send with [`coder.confirm_contract`](#coderconfirm_contract).
- `event_cursor` reserves the next event sequence at durable state transitions. `review_restored: true` identifies a review reopened after restart; its check results are historical, not newly executed.
- Completed diff reviews may include `review_identity: { head, tree }`, the worktree HEAD and staged Git tree presented for review. It persists across restart and is absent on older snapshots and no-change findings. Delivery for a live task carrying this receipt refuses changed HEAD, staged content, unstaged tracked files, or non-ignored untracked files. The receipt does not claim fresh verification or restore a post-restart approval gate by itself.
- **Returns**: the full session snapshot (contract, `outcomes_path?`, `outcomes?`, `contract_derivation?`, `external_usage?`, `last_check_results`, `protected_edits?`, `evidence_dir`, `evidence_bytes`, `workspace_path`, `result_branch?`, `result_commit?`, `excluded_artifacts?`, `delivery_rule_results?`, `delivery_rule_checks`, `main_behaviour_warning?` (a proposed contract only), `error?`, `live`, `next_seq` when live). `delivery_rule_results` is the `CheckResult[]` of the contract's `delivery_rule` checks, run once at delivery and disclosed, not a gate except that a linked delivery file (car#10012), or a preflight failure introduced by a task that edited a script (car#12355), fails the run; it is omitted until they run. Live and saved sessions also return the summary's `delivery_rule_checks` array (empty before delivery). Its `status` is authoritative. An optional `sandbox_note` describes a network failure with networking disabled, a denied Git ref write in the sandbox, or a failed repository preflight that was already failing at the start commit or could not be compared with it, in a run a person approves. It quotes no check output and does not attribute every failure to the sandbox. `protected_edits` is `[{ path, kind: "modified" | "deleted", allowed, first_iteration_seen? }]`, retaining the first observation of each distinct builder edit to a start-commit contract input. `excluded_artifacts` is omitted when empty; otherwise it is `[{ path, reason, size_bytes }]` and records either a delivery-time exclusion or a check effect that CAR reverted before returning the check result. Delivery-time `reason` values are `"over_size_limit" | "compiled_binary" | "ignored" | "root_check_evidence" | "interceptor_screenshot" | "copy_of_tracked_files" | "beside_copies_of_tracked_files"`. `copy_of_tracked_files` marks an unchanged copy of a tracked file in a new folder that is a scratch copy: at least 90% of its files, and at least 20 of them, are unchanged copies of tracked files in the same layout. `beside_copies_of_tracked_files` marks the other files in such a folder, which are withheld with it. The folder is delivered when it was renamed, or when the name of the folder that holds the copy appears as a whole word in the request, its constraints or later guidance, in a contract check, or in another delivered file. The files stay in the worktree. Successful check restores use ``"reverted: written by contract check run `<name>`"``, `"reverted: written by a coder-shell check run"`, ``"reverted: modified by contract check run `<name>`"``, `"reverted: modified by a coder-shell check run"`, ``"reverted: deleted by contract check run `<name>`"`` or `"reverted: deleted by a coder-shell check run"`. If snapshot or restore fails, the delivery backstop retains the older ``"written by contract check run `<name>`"``, `"written by a coder-shell check run"`, ``"modified by contract check run `<name>`"`` and `"modified by a coder-shell check run"` reasons for the unrestored paths only. Each check that executes in the coder worktree snapshots its non-ignored tree through private copied Git indexes, restores changed bytes, executable modes, and symlinks immediately, removes check-added paths and newly empty directories, and never writes the real index. Ignored output remains in place. Baseline and review rechecks execute in disposable `check_workspace` copies instead. `outcomes` has shape `{ source: "fan_out" | "supplied" | "agent_project", groups: [{ group, outcomes: [{ text, check, network_approved, approved_credentials? }] }], not_verified, not_in_this_version, dropped, missing_groups, critic_ran, main_behaviour?: { request, tested_by: string[], other_checks: string[] } }`; `OutcomeContract` is `{ description, allow_credentials?, protected_paths?: string[], editable_paths?: string[], checks: ContractCheck[] }`, and `ContractCheck` is `{ name, command, credentials?, expect_exit_zero, output_contains?, timeout_secs?, baseline?, differential? }`. Empty path and credential collections are omitted for backward-compatible reads. `not_verified[].check` carries the complete held check; legacy string-valued checks load as absent. `contract_derivation` retains `{ calls, prompt_tokens, completion_tokens, cost_usd, billing, models }`, with metered cost separated from execution-loop spend. `evidence_dir` and `evidence_bytes` retain the durable evidence root and recursive size. Restart adoption records interrupted checks as `{ name, completed: false, rerun_required: true }` without inventing a verdict. The snapshot also includes optional `agent_target: { id, fingerprint?, registration_id? }` for an Agent-project build — the registered agent the build replaces, recorded at `coder.start` (`fingerprint` absent means the id must still be free at approval; `registration_id` is that agent's `registration_id`, absent when the project recorded none, and an absent one matches any registration) — and optional `agent_build_progress` for an Agent-project build:
  `{ phase: "generating_spec" | "repairing" | "running_scenario", attempt, max_attempts, scenario?, scenarios_total?, model?, started_at, elapsed_secs }`. `scenario` is 1-based and appears only while a scenario is running; `model` is the requested pin until a completed generation identifies the model that actually served; it clears when a repair attempt or scenario starts, because those route independently of spec generation, and then follows the model serving each scenario turn. `started_at` is Unix seconds and `elapsed_secs` is refreshed on each live `coder.get` poll, then frozen when the build ends. The whole object is additive and omitted for every non-Agent session, so older hosts keep working unchanged.
- For an external coding loop, `external_usage` reports invocation count, token and estimate coverage, available input/output and cache subtotals, and the CLI's API-equivalent cost estimate. Each token subtotal carries its observation count. Unavailable counters are omitted. `external_usage.models` (additive, omitted when empty) is `[{ engine, requested?, reported?, invocations, not_reported, cli_versions? }]`, one row per engine and pinned model. `requested` is the model pinned for the run, spelled as the pin was given (CAR may pass the engine a shorter name for it), and is absent when none was pinned, so the engine ran its own default. `reported` lists the models the engine itself named, at most 16: the one its result names (Codex: the one that contradicted the pin, or the last one), else those its turns name, else the one its start event names. It is never filled in from `requested`. `not_reported` counts the invocations in which the engine named no model, which is every run of a Codex version whose event stream carries no model. `cli_versions` lists the versions of the engine's CLI that ran, at most 8, as CAR read them when it chose the binary; it is absent when the CLI did not say or the run failed before returning a result. Foreman workers are counted in the same rows, by the engine, pin and names their own machine reported. A peer whose CAR is too old to report a model adds no row and is not counted in `not_reported`. The counters are present while the session runs and persist with the final session snapshot. CAR audits the coding session ID and reported metrics independently of its prompt and answer. Foreman includes usage returned by local and fleet workers. Worker counts use the authenticated peer selected for dispatch. The host that executes the worker records its own audit observation. A peer running an older build contributes an invocation with unknown token counts. Foreman keeps usage reports that arrive before a worker error or patch rejection, including attempts made before a retry. Older peers may return an error without usage.
- `answered_questions` (additive, omitted when empty) is `[{ question, answer, answered_by }]`: the questions the builder asked through `ask_user` and the answers recorded for the reviewers, oldest first, at most 64. `question` is the builder's own wording. `answered_by` is `"host"` for a client holding the host credential, `{ "agent": "<id>" }` or `"unidentified"`; only `"host"` is the person's preference. Answers to questions about credentials are not recorded, and a secret CAR recognizes in any other answer is masked; a `plan_text` event tells the person in both cases.
- `benchmark` (additive boolean) is what `coder.start` was sent, and `false` on snapshots from before the field.
- `owner_agent_id` names the bound agent that started the run, and is absent when a person started it or the snapshot predates the field. Clients that do not know it ignore it.
- **Error: no such session.** A session the daemon holds neither live nor saved fails with JSON-RPC code `-32021` (`CODER_SESSION_NOT_FOUND_ERROR_CODE`) and `data: { reason: "session_not_found", session_id }`. The message stays `read <dir>/<id>.json: No such file or directory (os error 2)`, as before the code existed, so a client that matches on it keeps working. Any other failure (an unreadable or corrupt snapshot) carries no such code.

#### `coder.subscribe` / `coder.unsubscribe`
- **Params**: `{ session_id: string, from_seq?: number, reattach_headless_start?: boolean }` / `{ session_id: string }`
- **Returns**: `{ state, events_replayed, events_skipped, live, replay_available, review_restored, silence_window_secs, reattached_headless_start, start_result? }` / `{ ok: true }`
- `reattach_headless_start: true` reclaims a detached headless starter role on a
  freshly authenticated connection. While `coder.start` is still pending, the
  subscription is registered first, then the RPC waits without a separate wall
  clock and returns the original `coder.start` result in `start_result`. A
  competing live starter is refused. A session whose reconnect window expired
  or was cancelled returns a definitive error. After confirmation the flag is
  an idempotent event resubscription and does not reopen the contract gate.
- Opening a stopped native task at diff review can restore its live delivery gate. Restoration requires a saved review identity, event cursor, passing saved checks, the original linked worktree, and unchanged staged/revision/file state. It runs no model or verification commands. It emits a newly reconstructed diff and a notice labeling the saved checks and historical activity. The reply includes `review_restored: true`, `live: true`, and `replay_available: false` (earlier activity is not in the live buffer); new review events use sequences above the saved cursor. Clients should refresh `coder.get` for delivery capabilities after restoration. Repeated opens reuse the live entry. A failed restoration keeps the snapshot readable and adds `review_restore_error`. A restore is refused while another process (a second daemon, or a `car code-task` still delivering) holds the task's session lease: `review_restore_error` is "This task is still running in another process; wait for it to finish before reopening its review." and the snapshot stays readable; legacy snapshots, unfinished executions, managed projects, and external-engine tasks remain historical. A stopped native task waiting on a no-change finding (`no_change_finding` with `resolved_at: null`) reopens at its finding gate the same way: restoration requires the saved contract to validate and the original linked worktree to sit exactly at the session's start commit, runs no model or verification commands, and emits a notice plus the saved `finding_proposed` event, so `needs_you` reads `"finding"` again and `coder.approve_merge { accept_finding: true }` or `{ approve: false }` resolves it. A worktree that moved since the finding refuses with `review_restore_error`. Direct approval before opening a recoverable task asks the caller to open it first.
- A session that is **not live but has a persisted snapshot** (the daemon
  restarted under it) succeeds with `{ state, events_replayed: 0,
  events_skipped: 0, live: false, replay_available: false }` rather than erroring. Erroring made every
  pre-restart session unopenable from a board — precisely when an operator goes
  looking for it. Historical activity is returned separately from live notifications, as described below. Only an id with neither a live entry nor a snapshot is an
  error. `coder.unsubscribe` on a non-live session is a no-op returning
  `{ ok: true }`.
- A **headless native session that was `running` or `verifying` when CAR
  stopped** keeps that state while CAR checks whether it can go on, which can take up to
  30 minutes if a command it started is still running, if its account can't be
  checked, if the trust file can't be read (for a task in a trusted repository),
  or if the repository folder can't be reached. A repository that is no longer
  trusted ends the session at once. Subscribing during that
  time returns the non-live reply above and also registers the subscription, so
  the events of the new round arrive on it. A session that was `verifying` goes
  back to `running` for the new round, and its verification then starts over. If CAR can't go on with the
  session, its state becomes `failed`, with `failure_kind: "interrupted"` and
  `lost: <why>` in `error`. `coder.cancel` during that time stops it for good.
- Historical sessions and restored reviews additionally return `history: { events, partial, events_skipped }` when their journal can be read, or `history_error` when it cannot. `events` contains saved Coder event envelopes at or after `from_seq`, retaining original sequences and timestamps. These are **presentation only**: clients must not fold them into live prompts, checks, state, or approval controls. `replay_available` continues to describe the in-memory notification stream, independently of this historical payload. Older audit-only rows, sequence gaps, and retention trimming set `partial: true`; this is not a guarantee against a lost journal tail after a crash. The existing `max_replay_events` setting bounds the returned historical window (`0` disables the event-count cap); `events_skipped` counts matching saved events removed by that cap. Journals over 64 MiB are refused before loading, and malformed/torn journals are reported without rewriting them. A missing or unreadable journal never prevents opening the saved task snapshot.
- A live task that began before CAR last restarted (a headless run or a CI wait CAR went on with, or a reopened plan or no-change finding) also returns `history`, or `history_error`, when `from_seq` is below its first live event. The live stream holds only what happened since the restart; `history` holds what was saved before it. In every live reply `history.events` stops before the first live event, so no event is both there and in the `coder.event` stream. Such a task has `live: true`, `review_restored: false` and `replay_available: true`; its checks and state are current, and only the events in `history` are from before the restart. The top-level `events_skipped` still counts every event from `from_seq` that the live stream did not send, those in `history` included. A client that reconnects with a `from_seq` at or past the first live event gets neither field. `partial: true` also covers events missing between the saved ones and the first live one. One exception: subscribing again to a restored review on a connection that is already subscribed replays no live events, so `history` then holds those too.
- A live session retains the newest **2,000 events** for reconnect replay by
  default. Operators can set `[coder] max_replay_events` in `~/.car/coder.toml`;
  `0` means unlimited, and the value is captured when a new session starts. When
  `from_seq` predates the retained window, the surviving events retain their
  original `seq` values and `events_skipped` reports exactly how many earlier events are
  unavailable. It is `0` for an in-window cursor and for a persisted non-live
  session, so replay loss is explicit rather than inferred from the response
  length.
- A **finished** session leaves the in-memory registry once it has been terminal
  for 30 minutes, so a long-lived daemon does not hold every event of every
  session it has ever run (car#1262). It keeps appearing in `coder.list` — that
  merges persisted snapshots from disk — and subscribing to it still succeeds;
  what expires is `replay_available`, which becomes `false` with
  `events_replayed: 0`, the same shape as a session that outlived a daemon
  restart. This bounds MEMORY only: nothing prunes the snapshots themselves, so
  `coder.list` still reads every session ever run.
- The sweep runs when a session is **started**, not on a timer, so a daemon that
  has stopped starting sessions keeps its last generation of finished ones. Two
  cases are never collected however old: a session that is not terminal
  (`NeedsApproval` is deliberately not terminal — it is waiting on a human), and
  a terminal session with no snapshot on disk, since that entry is the only copy
  left. `coder.cancel` and friends answer a collected session from its snapshot,
  so an id that merged an hour ago still reports as merged rather than as
  unknown.
**`coder.diff_ready` payload** (car#706): `{ stat, patch, patch_truncated: boolean, patch_full_bytes: number, changed_paths: number, overlap_disclosure: string | null, contract_overlap: [{ check, paths }] }`. `stat` is the full `git diff --cached --stat`, never truncated. `patch` is tail-capped to `~/.car/coder.toml`'s `approval_patch_bytes` (default 512 KB, previously a hardcoded 32 KB), and `patch_truncated` says so as a field rather than only via the `…[truncated]…` marker inside the string — a reviewer must be able to tell they are approving against a partial diff without string-matching. `changed_paths` counts every path the diff touches, including BOTH endpoints of a rename — one moved file is two paths, because a file moved out of a directory is a change to that directory, and reporting only the destination made a rename look like a creation. `overlap_disclosure` is the rendered sentence, or `null` when nothing overlaps; it is on the wire so every surface prints the same words rather than hand-rolling copies that drift. `contract_overlap` lists contract checks whose commands execute a path this diff modified: **disclosure, never denial**, since editing tests is frequently the task and `coder::policy` deliberately does not block test-adjacent edits. Path extraction from a shell command is heuristic and biased toward flagging — a false positive costs one line a human dismisses, a false negative silently restores the gap.

- Subscribes this connection to the session's `coder.event` stream. Buffered events with `seq >= from_seq` are replayed before live delivery (no gap, no dup), so a reconnecting client resumes from its cursor. Subscriptions are per-connection and dropped on disconnect; the session keeps running.

#### Who acts on a Coder run

`coder.respond`, `coder.revise_contract`, `coder.confirm_contract`,
`coder.refresh_review`, `coder.approve_merge` (with either `approve` value) and
`coder.cancel` act only for the run's owner or the host. `coder.start` records a connection bound to an agent as
the run's owner (`owner_agent_id`); a run a person starts, from the CAR app or an
unbound client, has no agent owner. The host-management connection may act on
any run. A connection bound to an agent may act only on a run that agent
started. An unbound connection may act on a person's run, never on an agent's
run, whether or not the daemon has a host token. Every other caller is refused with
`Coder session '<id>' belongs to another principal; only the agent that started
it or the CAR app can act on it`. A run saved before owners were recorded
belongs to a person. Like every host-only rule, this doesn't stop a program
running as you that connects without an agent identity. A run that is not
live is checked against the owner in its saved snapshot, the same owner
`coder.subscribe` restores with it; a connection bound to an agent is refused a
saved run whose snapshot cannot be read. `car board` on a terminal connects with
CAR's local host key (unless it was started as an agent), so it can act on any run. An SDK
client acting for you on an agent's run sends these methods through
`daemonCallHostManagement` / `daemon_call_host_management`, which presents the
host credential. That call refuses `coder.confirm_contract` and
`coder.approve_merge` on an agent build, which stays with the CAR app or you at
your terminal; like the agent-build rule, it doesn't stop a program running as
you that reads CAR's local host key. On an agent build, `coder.confirm_contract` and `coder.approve_merge`
also need the authority described under [agent builds](#managed-projects-coderprojects).

#### `coder.respond`

With `steer: true`, queues operator guidance for a running native loop instead
of answering a question. First require `steering_available: true` from
`coder.get` or a session summary; older daemons do not support this mode.
Returns `{ok: true, queued: true}` after persisting the text in the session's
`steering_messages`. The running task receives the text as typed. If the text
holds something that looks like a secret, the saved copy, the event log and the
summary given to a follow-up conversation have it masked (car#15833).
Guidance is delivered at the next model-turn boundary;
an unused tool proposal from an in-flight inference is discarded if another
turn remains. An already executing tool is not interrupted. Use `coder.cancel`
to stop execution. This does not revise the approved checks or permissions.
The event `operator_guidance {text, status}` distinguishes `queued`, `applied`
(included in the next model request), and `not_applied` (the loop ended first). For an unread answer to a question that asks for a secret, `text` says so instead of repeating the answer. In any other unread answer, text that looks like a secret is masked.
At most 16 messages may be pending, with 64 accepted per task and 16 KiB per
message. Rejected guidance leaves the persisted history unchanged. Saved
guidance is included in linked-task observations for follow-up conversations;
it does not make a crashed task automatically resumable.
- **Params**: `{ session_id: string, text: string, steer?: boolean }`
- **Returns**: `{ ok: true }` when a pending request was fulfilled; errors with "no pending user-input request for this session" when nothing is waiting.
- **`/editable path [path ...]` grants edit access to a running task.** When `text` is the `/editable` form (on either mode), no model reads it: the daemon checks each path with the same narrow rules as the contract-review grant (an exact repo-relative file the running task's checks protect; directories, globs, unprotected and already-editable paths are refused and nothing changes), adds the paths to the session contract's `editable_paths`, records the request in the guidance history, and replaces the running task's protected surface, so the next check run uses the builder's copy of each granted file and `protected_edits` shows it `allowed: true`. It emits `contract_protected_surface` and `operator_guidance` with status `applied`. A pending `ask_user` question is answered atomically under the user-input gate lock (serialized with timeout expiration, cancellation, and future drop so a racing grant answer is never silently discarded) with a daemon-written notice naming the granted paths; with no question pending the notice is queued to the running task's steering inbox (bypassing the 16-message operator guidance cap while steering is open). Returns `{ ok: true, granted: [path...], notice_status: "queued" | "not_delivered", notice_queued: boolean, notice_error?: string, message }`: `"queued"` (`notice_queued: true`) when handed to a waiting `ask_user` receiver or accepted into steering for pickup on the coder's next read (if the run is cancelled, dropped, or finishes before pickup, `operator_guidance` with status `not_applied` is emitted); and `"not_delivered"` (`notice_queued: false`, with `notice_error` and immediate `operator_guidance` `not_applied`) when the running coder cannot be notified automatically (for example, steering is closed), while keeping the grant saved and applied and explaining in `message` what failed and what to do next. A refused grant returns an error and leaves any pending question or approval untouched. Only a person can grant: a connection bound to an agent is refused, and approval exclusion is enforced atomically across the grant commit so a grant is refused if an approval request is pending or arrives before commit, once the task's last check run has finished, or once the task has left `running` (at the contract review, use `coder.revise_contract` with the same form). A free-text answer such as "yes" never grants: the `user_input_requested` prompt names the exact `/editable` answer for every protected file the builder has edited and every protected file the question itself names, and a non-grant answer reaches the model with a note that those paths stay protected (car#10665, car#10938).
- Answers a mid-session `user_input_requested` event. The **native** loop can call an `ask_user` tool (offered to the model only when it genuinely cannot proceed without a user decision); the loop emits `user_input_requested { prompt }` and blocks until either `coder.respond` supplies `text` or a 600s timeout elapses (on timeout the model receives a tool error and continues). `coder.cancel` unblocks a waiting request immediately. In an attended session, an `external:<agent_id>` engine is told in its task to end a turn with a line starting `QUESTION FOR THE PERSON:` when it needs a decision only the person can supply; after a round whose checks are red, CAR emits this same event for that question (read from the engine's streamed and final messages, outside fenced code blocks; the prompt starts `The <agent_id> engine asks:`), and `coder.respond`, including `/editable path`, answers it. The answer reaches the engine's next round, which does not count against `repair_invokes`, and at most 3 questions are asked per run. When the checks pass, CAR asks nothing and names the open question in `plan_text`. A headless session's task says that nobody can answer. If its engine asks anyway, on timeout, or past that limit, CAR emits `plan_text` naming the question and tells the next round to take the most conservative choice that needs no answer (car#13874). Foreman worker CLIs do not surface this event. For every engine, CAR itself also emits it before a check evaluation that would ignore a builder edit to a file the checks protect only because a check runs or reads it (origin `check_command` or `transitive`; never a declared path, a protected directory, a test configuration, a file in a test location or with a test-like name, or a file withheld by a line that is exactly `Do not edit PATH` or by a `/check` revision for a path nothing else in the request names): the prompt names the file and what protects it and offers `/editable <path>` or `keep`, a `/editable` answer is the running-task grant above and that evaluation then runs the builder's copy, and any other answer, a timeout, a cancel or a headless session keeps it protected. Each file is asked about once per task (car#11574). The prompt always ends with a line telling the person the answer does not change the task's checks, and the answer reaches the model with a note that no check changed: the outcome contract is fixed while the task runs, so a check no correct edit can satisfy is reported with `report_blocked` instead. When the prompt names a protected file it offers `/editable <path>` and says that a grant keeps every check's command and expectation while the checks run the coder's copy of the granted files; after a grant the model's note says the same, without the `report_blocked` advice (car#11015).
- Only the run's owner or the CAR app may call this; see [who acts on a Coder run](#who-acts-on-a-coder-run).

#### `coder.approve_merge`
- **Params**: `{ session_id: string, approve: bool, accept_unproven_checks?: string[] }`
- **Returns**: `{ state: "merged", branch, commit, excluded_artifacts: [...], contract_changes: [{ path, kind: "modified" | "deleted", allowed }], agent_id?, registry_path?, schedule?, schedule_note?, save_problem? }` on approve; `{ state: "abandoned", save_problem? }` on deny. `excluded_artifacts` uses the `coder.get` shape above. `contract_changes` flags protected edits left in the delivered diff; `allowed: false` means checks ran the start-commit copy, not that delivery removed the edit. Agent-project approvals populate `agent_id` and the daemon-derived declarative `registry_path`; ordinary code-project approvals leave both null. When the project was created with `existing_agent_id`, `agent_id` is that same id rather than the project slug. Approving an agent build is refused, with nothing committed or registered, when the id it replaces no longer holds the agent the build was started against — the version the project recorded (`agent_fingerprint` and `agent_registration_id`), or nothing for a project that has registered nothing — because it was removed, changed, or taken by an unrelated agent, including an agent with identical content registered again after a `declagents.remove` (same fingerprint, new `registration_id`). A built spec that could not be saved against that id (another id, or one that fails validation) is refused the same way. Before committing, the approval records on the project the version it is about to register (`pending_agent_fingerprint`, `pending_agent_registration_id`); when that write fails the approval is refused with nothing registered, and nothing committed unless it resumes an approval interrupted after its commit (car#2882), whose commit stays on main. The check holds the daemon's registry write lock and schedule lock from before the commit until the registry write, so a `declagents.*` change made in this daemon while the approval runs waits and lands after the approved build is registered. While an agent approval commits, every declagents registry write and every schedule sync or launch in the daemon waits, not only that agent's; the wait is bounded by one local git commit. The lock covers this daemon only, so the agent can still change after the commit from outside it (a second daemon sharing the registry through `CAR_DECLAGENTS_PATH`, or a hand edit of `declagents.json`). Whenever the registration is refused after the commit, because the agent changed that way or the registry file cannot be read or written, the project's `main` is moved back to where it was (by compare-and-swap, so a commit made on it meanwhile is never discarded), the build's changes are staged again in the session's worktree, and the approval is refused with the session still `needs_approval`, so approving again retries. A `merged` agent approval has always registered its agent. An approval that stopped after its commit and before registering (the daemon exited in between) registers that commit when it is approved again; if the agent changed in the meantime, it is refused and that commit is taken back the same way. A replacement keeps the replaced agent's `enabled` state. Every approved agent build records the version it registered on the project, so the project's next build replaces that. A session persisted before builds recorded their target is checked against the `agent.json` committed at the session's start commit (what the project's last approval registered); with none there, an edit session is refused and a new-agent session may only take a free id. A build that keeps the agent's fingerprint as an earlier release recorded it (cadence counted) is the same content, but it is still refused when the agent was registered again. For a registered agent not made with Build an Agent, the saved schedule is kept unless the build changed the schedule it started from, so a `declagents.set_schedule` made while the build ran is not undone (for a Build an Agent agent that call also changes the builder answer, which is part of the fingerprint, so such an approval is refused as changed); `schedule: { state, summary?, next_run_at?, note? }` says whether its schedule is now running on its own (`active`), and `schedule_note` explains a schedule answer CAR could not understand (the agent is saved to run only when asked) or one it could not install; see "Schedules" in `declagents.md`.
- **The end is saved before anything is deleted.** CAR saves `merged`, `abandoned` or `reported` first, then removes the worktree and the task's private caches, so a CAR that stops in between still knows the task ended; a later cleanup keeps a delivered worktree if it contains any undelivered files, including files Git ignores. Missing delivered files alone do not prevent cleanup. If the end could not be saved, nothing is deleted and the reply keeps its `state` and adds `save_problem`, a sentence to show the person: the changes were delivered or rejected as `state` says, but after a restart the task may be shown in its earlier state. `coder.cancel` adds the same field. An agent build is saved as `merged` before CAR waits for personal sync; a sync that then fails is named in `schedule_note`.
- The second human gate, valid only in `needs_approval`. Approve squash-commits the worktree (author `car-coder`) and creates `car/coder/<short-id>` in the repo — merge with `git merge <branch>`; fully reversible via `git branch -D`. An Agent rebuild replaces the matching registry entry and retains its immediately preceding spec as `previous` (one level only). A rebuild keeps the registered spec's `inference`, `context`, `cadence` (for an agent made with Build an Agent, the cadence comes from the builder's schedule answer instead), `denied_tools`, `spend_caps` and `enabled`, read when the build runs; if that registered spec cannot be read, the build ends as an Infrastructure loss ("cannot read the registered agent '<id>' this build replaces").
- On a session that builds an agent, only the CAR app or you at your terminal may approve or reject; see [agent builds](#managed-projects-coderprojects).
- Only the run's owner or the CAR app may call this; see [who acts on a Coder run](#who-acts-on-a-coder-run).
- **Unproven checks need a person.** When `unproven_checks` on `coder.get` is not empty, approving is refused unless `accept_unproven_checks` names every one of them. The builder could have changed what those checks run, so their result proves nothing. An agent cannot send this param, and `car code --yes` never does: the work stays saved in `needs_approval`, and a person approves it in `car board`.
- **A pending no-change finding** (`needs_you: "finding"`, `no_change_finding` on `coder.get` with `resolved_at: null`) is decided by the same call, with an **explicit** optional param: `{ session_id, approve: true, accept_finding: true }` accepts it — publishes nothing, marks the finding `verification: "human_approved"`, emits `finding_resolved { accepted: true }`, and returns `{ state: "reported", branch: null }`. A plain `approve: true` on a finding is **refused** (it is what every pre-finding client and every unattended approver sends, and an accepted finding leaves nothing in git to review afterwards), and `accept_finding: true` on a session with a diff waiting is refused too. `approve: false` resolves the finding as rejected (`resolved_at` set, `verification` null), emits `finding_resolved { accepted: false }`, and abandons. A daemon session reaches a finding two ways: the native loop's `report_no_change` nomination, judged by the runtime (the native loop returns tool feedback for a nomination after its executor recorded an edit or when the run began with retained worktree changes, allowing ordinary verification to continue without undoing those changes; the runtime still refuses and fails an ineligible nomination that reaches adjudication, including a worktree moved off its provisioning commit; an admissible one **always** waits here — the daemon never takes `car code-task`'s autonomous path, because it cannot know a human read the contract), or a run that finished green with the worktree still on its provisioning commit and no edit recorded by the session's executor, which the runtime records itself (noting whether the baseline was already green) rather than offering an unpublishable empty diff. `car code --yes` never accepts a finding; it leaves it at the gate and exits non-zero.

- `delivery: "checkout"` applies the reviewed patch to the original checkout without moving its HEAD or staged index. It is available only for live, ordinary-repository tasks whose worktree starts from the checkout's current `HEAD` (or the private input snapshot committed on top of it) — a task started from an explicit `base`, a follow-up continuing a published branch, or a continuation whose checkout has since moved reports `checkout_delivery_available: false`, because its patch is computed against a tree the checkout does not have. Clients must check `checkout_delivery_available: true` in `coder.get` before sending this option, so an older daemon cannot silently ignore the additive option. A changed starting revision/branch or a conflicting patch is refused, preserving the worktree. Returns `{state:"merged", delivery:"checkout", branch:null, commit, repo, already_applied, excluded_artifacts:[...]}`. The commit is a private checkpoint under `refs/car/coder/<session-id>` for follow-up work, not a commit on the user's branch. Checks passed in the isolated worktree, not necessarily in a checkout with additional user edits. The default remains legacy branch delivery for callers omitting `delivery`. Managed projects retain their existing save flow. A task started from a dirty checkout also reports `inputs_snapshot: "<commit>"` — the private `refs/car/coder-inputs/<session-id>` commit holding the user's uncommitted work that the worktree starts from. It is informational: branch delivery rebuilds the delivered commit on the checkout's `HEAD` rather than on that snapshot, so the user's uncommitted work is never published, and a multiplayer stage is placed on that same `HEAD`.

#### `coder.cancel`
- **Params**: `{ session_id: string, reason?: string }`
- `reason` names a non-operator cause — a harness wall bound, a supervisor shutting down. The session records `failure_kind: "cancelled"` with the reason `cancelled: <reason>`. Omit it only when a person cancelled: the record then reads `cancelled by the operator`, and that sentence appears nowhere else. A blank reason or one over 1024 bytes is refused as invalid params. `car coder-ab run` sends `harness wall bound <N>s reached` when its explicit `--timeout-secs` fires, and the daemon itself names a disconnected headless client.
- **Returns**: `{ state: "abandoned", already_terminal: false, message: null, worktree: string | null, recoverable: bool, save_problem?: string }`
- Flags the loop, aborts and joins its task (in-flight shell processes are killed), and abandons the session. A standalone session cancelled while it is still `created` (contract/outcome derivation), or rejected at `contract_proposed` before confirmation starts, removes its task worktree, Git worktree registration, and any task branch; `worktree` is null and `recoverable` is false. If confirmation is already preparing work, an iteration has run, execution is running, or the session is conversation-backed, cancellation preserves the unfinished worktree for recovery. `worktree` is returned only while that path still exists, and `recoverable` additionally requires confirmed execution stop; a retained path alone does not prove execution stopped. Cancelling an already-terminal session leaves its prior cleanup or retention unchanged. Valid from any non-terminal state. Note: an in-flight **external** CLI invocation cannot be killed mid-run yet (same limitation as `agents.chat`); its own timeout bounds the wait.
- Cancelling an **already-terminal** session **succeeds** — same `state` key, same
  type — with `already_terminal: true` and an operator-readable `message`, e.g.
  `{ state: "merged", already_terminal: true, message: "coder-ab12cd34 was already merged — nothing left to cancel" }`.
  Deliberately not an error, unlike the confirm/approve/revise gates below, for
  two reasons: `car code`'s one-shot Ctrl-C path calls `coder.cancel`
  unconditionally, so a session that raced to terminal first would turn a quiet
  exit into a protocol error; and "stop this" on a session that already stopped
  is the outcome the caller wanted, so the honest answer is "yes, it's stopped,
  and here is why nothing happened just now". The `state` key and its type are
  unchanged for every input — the two new keys are purely additive.
- Only the run's owner or the CAR app may call this; see [who acts on a Coder run](#who-acts-on-a-coder-run).

#### `coder.discuss.*`

The conversation behind `car code`, grounded in one repository and run on the
same agent as `car do`. It has two postures, and `coder.discuss.start` returns
which one it opened as `can_edit`.

**Editing.** A connection holding the host role, with no agent identity and no
work context of its own, gets a conversation that edits the repository and runs
commands itself. It edits the checkout in place, uncommitted changes included.
No edit asks for approval; each turn that changed something ends with a
`turn_changes` event carrying the files and the diff. The operating system's
sandbox holds shell commands to writes inside the repository and a private
temporary folder. Everything under a `.git`, the folder `core.hooksPath` names
and `.car` are read-only. The keychain and the operator's sign-in
files cannot be read, forge credentials and inherited secrets are withheld, and
commands have no network or name lookup unless the repository is trusted. The
model gets no `http_request` tool. It may ask to use `web_search`: the
conversation sends `approval_requested {approval_id, tool, query}` with the
whole query, and the host ledger holds a row with the same id (`host.approvals`),
which only the owner's host client or dashboard can answer, with
`host.resolve_approval { approval_id, resolution: "approve" | "deny" }`.
`approval_resolved {approval_id, resolution}` follows, where `resolution` is
`approve`, `deny`, `timeout` (nobody answered within five minutes),
`cancelled` (the reply was stopped or ended first), `expired` (approved after
the reply stopped waiting) or `unavailable`. `query`, there and in the host
ledger row, is text to show and not always what is searched for: a character a
person can't see is replaced by its code, such as `⟨U+200B⟩`, and 16 or more
spaces in a row by their number, such as `⟨40 spaces⟩`. The search itself uses
the query as the model wrote it. A query longer than 300 characters, before or
after that marking, or one with control characters, is refused
without asking, and so is any search while no client is attached to the
conversation or host approvals are off. An Agent Permissions `Deny` for
car-coder still refuses it first. A `shell` call with `access: "full"` asks the
same way to run that one command outside the repository confinement (for
example `git commit`, which the read-only `.git` refuses): the conversation
sends `approval_requested {approval_id, tool: "shell", command}` with the whole
command, the host row's `details.source` is `coder_unsandboxed_command`, and
the same owner-only answer and `approval_resolved` outcomes apply. An approved
command runs once without the filesystem and network confinement; the
keychain, sign-in files and daemon tokens stay unreadable, forge credentials
and inherited secrets stay withheld, its processes are tracked like any other
command, and it cannot run in the background. `command`, there and in the host
ledger row, is text to show, marked line by line the way `query` is: a tab
reads `⟨U+0009⟩`. The command itself runs as the model wrote it. A command over
4,000 characters, before or after that marking, or with control characters
other than newline and tab, is refused without asking, and so is one with
characters such as a zero-width space or one that reverses the text's direction. The approval is never
remembered. Every command's processes are
recorded on disk before the command runs, and CAR stops what is left of them
when the turn ends, when the conversation closes, and when the daemon next
starts, so a daemon that dies during a command does not leave it running. Only a
process whose id and start time match the record, or that still carries that
command's own marker, is stopped, and a record from before the computer
restarted is discarded. A process that
cleared its environment, closed the marker and left its process group between
two checks cannot be seen. An Agent Permissions
setting that denies `car-coder` applies. Only
such a connection can `send` to it.

**Read-only.** Every other caller gets a conversation that cannot write files or
run commands, and prepares a task for `coder.start` instead. So does a start
with `read_only: true`, and a host connection anywhere but macOS today, which
also gets the cause in
`read_only_reason` and as a
`history_notice`. `coder.start` is the only thing that starts a separately
checked task.

Discussion model transcripts and action receipts are checkpointed through the
daemon's existing assistant oplog, scoped to the discussion id and repository.
Use `coder.discuss.start { repo, resume_id }` to recover a closed conversation,
including after a daemon restart. Recovery rebuilds the repository
runtime and projects saved user/assistant messages into a fresh event stream
(subscribe from sequence 0). The conversation id and exact model checkpoint
are retained. Local metadata binds recovery to the same canonical repository
and authenticated principal: operator connections share the single-owner daemon
identity; supervised agents are bound to their authenticated agent id. Caller
parameters cannot choose this identity. Resuming a conversation that is still
open **reattaches** to the live discussion instead of rebuilding it (see
below). Closing revokes its checkpoint writer before cancelling the turn,
preventing late writes from an old runtime after recovery.
This recovers discussions, not unfinished coding worktrees.

**Discussions are owned by a principal, not a connection, and outlive the
connection.** The owner is the same identity saved conversations are bound to:
`operator` for a connection authenticated with the daemon-wide token or the
host token (or on a daemon with auth disabled), `agent:<id>` for a connection
bound to a supervised agent with `session.auth { token, agent_id }`. A connection that opens, subscribes to, sends to,
promotes or starts a task from a discussion is *attached* to it until that
connection closes. Closing a connection (the app quits, sleeps, crashes or
reconnects) only detaches it and ends its event stream: **a turn in flight
keeps running**, and every event it emits lands in the discussion's replay
buffer. The owner reconnecting on a new connection finds the discussion in
`coder.discuss.list`, catches up with `coder.discuss.subscribe { from_seq }`
(from `0`, or one past the last `seq` it saw), and can `send` to it again.
`coder.discuss.start { repo, resume_id }` for a discussion that is still open
returns it with `resumed: true` and attaches the caller, so a client that
already reopens by id after a disconnect needs no other change. Passing a
`model` different from the live discussion's is refused; close it first.

**Quitting `car board` detaches; it does not close** (the owner's decision on
car#2153, restated for car#4293). CarHost or another terminal may be in the same
discussion with a reply running, so `q` and Ctrl-C leave it open, and `x` is
the way to close one on purpose. The cost: when nothing else is attached, a
reply that is still running keeps going, and spending, until it ends, and the
discussion itself stays open until the detached TTL below closes it.

A discussion **no connection is attached to** is closed once its turn has
ended and it has had no activity for the **detached TTL (1 hour)**, through the
same terminal close as `coder.discuss.close`. The TTL starts when the last
connection detaches or the turn ends, whichever is later, and is checked at
most once per TTL while a turn runs, so the close lands between one and two
TTLs after the turn ends. A running turn is never closed by it. A closed
discussion stays in `saved` and reopens with `resume_id`, including its
visible history. An explicit `coder.discuss.close` still closes at once and
cancels any turn in flight; a daemon shutdown ends every discussion with the
process.

Bounded five ways: at most **8 open discussions** per daemon (a slot is
reserved before the runtime is built, so pipelined starts cannot exceed it;
see "At the limit" below), a
**1-hour idle TTL** reaped on the next `coder.discuss.start` (activity is a
send, an attach, a subscribe or an event from the turn, so a working turn is
spared and one that has emitted nothing for an hour is stopped), the **1-hour
detached TTL** above, per-discussion caps on the replay buffer (2000 events;
streamed chunks are dropped first, oldest first, so a finished reply's go
before those of the reply still streaming, and that reply loses its oldest
chunks once its chunks plus every retained message and other event exceed
2000; only when no chunk is left does the oldest event go) and the distillation transcript (40 turns retained, the most
recent 12 handed to `promote`), and a **64 KiB cap on one `send`**.

**At the limit, a start closes an idle discussion instead of being refused.**
It closes the least recently active open discussion that has no reply running
and no `promote` or `coder.start` in progress from it, whether or not a
connection is attached, and takes its slot. Which discussions a start may
close depends on who starts it:

- **Operator** (CarHost, the CLI, `car code`): any principal's.
- **Agent-bound connection**: only that agent's own. Another principal's is
  closed for it only by the 1-hour idle reap that runs first, as before.

A running reply or start is never closed. The closed discussion stays in
`saved` and reopens with `resume_id`, with its visible history. When no
discussion the caller may close is idle, the start is refused with `8
conversations are open and none of them can be closed to make room — wait for
one to finish answering or starting a task, or close one, before opening
another`.

A client attached to a discussion that was closed this way is not sent an
event. Its next `send`, `promote`, `close` or `coder.start { discussion_id }`
returns `no open discussion '<id>' — …`; answer it with
`coder.discuss.start { repo, resume_id }`. A `send` that races the close is
refused with `<id> was closed while your message was being dispatched`, which
is answered the same way.

**Ownership is enforced, not merely recorded.** `send`, `subscribe`, `promote`,
`close` and `coder.start { discussion_id }` all refuse a caller whose principal
does not own the discussion, including while no connection is attached, with
`discussion '<id>' belongs to another principal — a discussion is owned by the
operator or agent that opened it; start your own with coder.discuss.start`.
`coder.discuss.list` keeps live `discussions` scoped to the caller's principal.
Its additive `saved` array lists every conversation saved by the same
principal, open or closed, each with an `open` flag. Every operator connection is
the same principal, so two operator windows see and may drive the same open
discussion; a connection bound to an agent identity sees only that agent's.
The boundary is the credential: a process holding the daemon-wide token is the
operator here, as it is everywhere else on the daemon. So any operator client
may read, send into and close any operator discussion; that sharing is how a
conversation is picked up from another client (#2073), and a narrower rule
among clients holding the same token would not be a boundary, since any of
them can read the transcripts on disk. What ownership separates is an agent's
discussions from the operator's. A client leaving a discussion detaches from
it rather than closing it: `car code`'s board sends no `coder.discuss.close`
when it quits, so a reply another client has running there goes on (#2153).

**One wedged subscriber cannot stall a discussion.** Each subscriber owns a
bounded outbound queue drained by its own task, so the discussion's event drain
never awaits a socket: a subscriber that stops reading (queue full, or a write
that does not complete within 10s) is **dropped from the fanout**, and its
`coder.discuss.event` stream simply ends. Re-`subscribe` with `from_seq` to
resume. The turn itself is unaffected either way.

**Read scope.** In both postures the
discussion's bound environment pins the read tools (`read_file`, `list_dir`,
`find_files`, `grep_files`) inside the repo root. Mutation-gating alone left
those pointed at the whole filesystem, and their output streams to every
subscriber — so a prompt-injected repo file could ask for
`grep_files {"path":"/Users/<user>","pattern":"sk-ant-"}` and exfiltrate the
hits. Scoped to this surface; the general assistant's read reach is unchanged.

- `coder.discuss.start` — **Params** `{ repo: string, resume_id?: string, model?: string, organization_id?: string, personal?: boolean, decision_class?: string, read_only?: boolean, engine?: string }`. **Returns**
  `{ discussion_id: "disc-…", repo, repo_summary, persistent: true, resumed: boolean, model: string | null, can_edit: boolean, read_only_reason?: string | null, engine_refusal: { engine, message, alternatives: string[] } | null }`.
  `engine` names the engine the conversation's tasks will run on, in `coder.start`'s
  form; an unknown value is invalid params. `engine_refusal` is the refusal
  `coder.start` would give a task on that engine in this conversation's work
  context, computed by the same rule and shaped like the `coder.start` error's
  `data.engine_refusal` (today: `external:claude-code` or another CLI that cannot
  run organization work, in an org-bound conversation). It is `null` otherwise,
  and `null` does not promise a start: opening a conversation does not
  look up the Codex login, so an engine whose answer depends on it (`codex`
  itself, and `external` or `foreman` with no CLI named) always gets `null`, and
  `coder.start` settles it. It is also `null` when `engine` is omitted. It treats
  `isolate_external_network` as off. A conversation saved before ownership was
  recorded reopens personal and gets no prediction, though its tasks resolve
  their organization afresh.
  `read_only: true` asks for a conversation that does not edit; it cannot grant editing.
  `decision_class` is the bead or agent manifest class id, retained across resume.
  Omission uses the authenticated owner class; a resumed class cannot change. A non-git path errors with
  `"<path> is not a git repository — discuss needs a repo to ground itself in"`
  (the same git check `coder.start` uses).
  `model` pins replies, task distillation, and new linked native tasks to a
  registered tool-capable model without cross-model fallback. Models without
  tool support are rejected before opening, including a saved choice that is
  no longer supported. Omission restores the saved
  choice on resume; `"auto"` or a blank string clears it. The returned `model`
  is the effective saved choice, or `null` for default routing. Close the
  conversation before reopening it with a different model. Changing its saved
  model is refused while a linked task is unfinished. A pinned conversation
  selects the native engine for linked tasks and rejects an explicitly requested
  external engine; an explicit per-task model can override the conversation pin.
  A new conversation records its organization by the `coder.start` rule: a
  caller attached as an agent bound to a context keeps it; an agent with no
  organization of its own opens a personal one; otherwise `organization_id`
  (one a signed-in login holds) or `personal: true`, else the repository's
  `[organization] id` (or `personal = true`, or its mapped `origin` owner),
  else the default org, else personal. A default that
  cannot be used refuses and names `personal: true`. A reopened conversation
  keeps the organization it recorded, personal included, so `organization_id`
  and `personal` are refused with `resume_id`; one saved before ownership was
  recorded reopens personal. `coder.discuss.list` returns an operator's
  conversations in every organization, each saved row naming its
  `work_context`.
- `coder.discuss.send` — **Params** `{ discussion_id, text, require_subscription?: boolean }`. **Returns**
  `{ ok: true, seq }`, where `seq` is the sequence number of the FIRST event
  this turn emits (the `user_message`), so a caller that has not yet subscribed
  can resume from exactly there without missing or replaying a frame. The reply
  streams as `coder.discuss.event`.
  **Returns as soon as the turn is dispatched** — it never waits on the model,
  and it never waits on a subscriber's socket, so a stalled board cannot delay
  it. **One turn at a time.** A `send` arriving while a turn is in flight is
  **refused** with `<id> is still answering the previous message — wait for
  \`turn_complete\` before sending another`, not queued: two overlapping turns
  clone the same model thread and the last to finish overwrites the other, so
  an exchange would vanish from the conversation *and* from what `promote`
  later distills. Wait for `turn_complete`. That in-flight latch is released on
  every exit path including a cancelled request, so a `send` that is abandoned
  mid-flight leaves the discussion answerable rather than stuck reporting "still
  answering" with nothing running.
  A message over **64 KiB** is refused naming its size and the limit; a `close`
  that lands while a `send` is still being dispatched refuses the `send` with
  `<id> was closed while your message was being dispatched` and starts no turn.
  With `require_subscription: true`, a `send` from a connection the discussion is
  not streaming to is refused with `this connection no longer receives updates for
  discussion '<id>', so the message was not sent — …` and starts no turn. That
  happens after another client closed and reopened the conversation, or after this
  connection was dropped from the fanout. Reopen it with `coder.discuss.start
  { repo, resume_id }`, subscribe from 0 (a reopened conversation numbers its
  events afresh), and send again. Omitted or `false` sends without the check.
  Subscribing needs a WebSocket connection, so the Node and Python methods do not
  offer this field.
- `coder.discuss.subscribe` / `coder.discuss.unsubscribe` — **Params**
  `{ discussion_id, from_seq?: number }` / `{ discussion_id }`. **Returns**
  `{ events_replayed, next_seq, answering_seq: number | null }` / `{ ok: true }`.
  `answering_seq` is the `seq` of the `user_message` whose reply is running now,
  or `null` when none is. An event at or above `next_seq` happened after the
  subscription. A replayed `user_message` below both is history, even when no
  answer follows it: a stopped reply leaves one. Replayed events can arrive before
  or after this result. Same replay-then-register-under-the-
  buffer-lock discipline as `coder.subscribe` (no gap, no dup). Owner-only.
  Replays events emitted while no connection was subscribed, up to the
  2000-event buffer. Once the buffer is full, the `assistant_delta` chunks of
  a reply that has finished (its `assistant_message` carries the whole text)
  are dropped before any other event, so a long conversation's earlier
  messages stay in the replay; the chunks of a reply still streaming stay.
  Replayed `seq` values can therefore skip numbers, in the middle as well as
  at the start. When original organization admission is temporarily
  rate-limited, `coder.discuss.subscribe` returns `-32603` with structured
  `data: { reason: "organization_admission_rate_limited", retry_after_secs?: number }`
  so clients can retry the read subscription with bounded backoff without
  parsing error text; genuine admission denials omit that reason. WS-only.
- `coder.discuss.promote` — **Params** `{ discussion_id, draft?: string }`. **Returns**
  `{ discussion_id, proposed_intent, constraints: string[], draft_included: boolean }`.
  An optional nonblank draft (at most 64 KiB) enters only the planning prompt.
  It never opens an editing turn or adds a transcript message. Clients submitting
  a draft must check `draft_included` before showing the proposal. **Starts
  nothing** — no worktree, no branch, no session. It is a pure distillation
  call: the caller shows `proposed_intent` (a distilled instruction, never the
  transcript) to the operator, who may edit it before calling `coder.start`.
  Callable repeatedly on an open discussion. **Refused while a turn is
  streaming** (`<id> is still answering — try again in a moment`): distilling
  then would run on the operator's question with no answer beside it, and the
  model would return a confident intent invented from an unanswered question —
  which then feeds `coder.start { discussion_id }` and contract derivation.
- `coder.discuss.close` — **Params** `{ discussion_id }`. **Returns**
  `{ ok: true }`. Frees the in-memory discussion, cancels any turn in flight
  and drops its subscribers. When a reply is interrupted, other subscribed
  connections receive a final `error` event so they can stop waiting. Their
  subscription ends with it: each reopens and subscribes again to follow the
  conversation. This notice is not replayed on resume. Delivery is best effort with a shared
  500 ms deadline across subscribers. Owner-only.
- `coder.discuss.undo` — **Params** `{ discussion_id, paths?: [string], started_ms?: number }`. **Returns**
  `{ ok: true, undone: { started_ms, restored: [path], kept: [{ path, reason }],
  putting_back_deletes?: [path], commits_kept } }`. Puts back the files the conversation's newest reply not
  yet undone changed, as they were when that reply started, from the turn
  snapshots each reply records. A file edited after the reply ended is kept
  with reason `changed_since_the_turn`, and one a pull, merge, rebase or
  checkout also changed during the reply is kept with `also_changed_by_git`.
  A file someone else changed while the reply ran, alone or as well as the
  reply, is kept with `changed_by_someone_else`: CAR records each file the
  reply's own tools write, and what is in the file at the two ends of the reply
  has to match that record. A command can also write files, which CAR does not
  see, and can go on after its reply, so once the conversation has run one such
  a file is kept with `may_be_someone_elses` instead. So is a file whose write
  failed partway, and any file when CAR has no record of what this or an earlier
  reply wrote, for example because CAR stopped during it. A file that may have
  been there before the reply, and that CAR has no copy of from then, is kept
  with `no_copy_from_before`, because putting it back would delete it: the
  snapshot at the start of a reply leaves out ignored files, untracked files
  over 1 MiB, and every untracked file when there are more than 2,000. Such a
  file is never deleted, even when it is named in `paths`. If the first snapshot
  omitted a `.gitignore`, CAR also keeps apparent additions in that folder
  and below unless the recorded tool writes account for them. A missing
  root rule, an incomplete folder list or a snapshot predating this check
  extends that protection to the whole checkout.
  Omit `paths` to undo the whole reply. Sending an empty array fails
  without undoing a reply.
  `putting_back_deletes` names the files kept with `may_be_someone_elses` that
  were not there when the reply started, so putting them back deletes them; it
  is left out when there are none. Call again with those files in `paths` to put them back too: that
  acts on the reply the newest undo undid, still keeps a file edited since,
  and refuses the whole call for any other path. Send that undo's `started_ms`
  too. If another reply was undone since, from any client, the call is refused
  and no file changes; without it, the files are put back as they were before
  whichever reply was undone last, which can delete a file the person agreed to
  restore. A daemon that takes `paths` but predates `started_ms` ignores it and
  does the same. `started_ms` without `paths` is refused. Pass `paths` only after an
  undo has returned that reason: a daemon from before it ignores `paths` and
  undoes one more reply.
  Each file is checked again just before it is put back, so an edit saved
  while undo works on other files is kept too. An edit saved to the same file
  in the moment between that check and Git putting the file back is lost.
  Every file change goes through Git under the conversation's confinement, so
  a folder swapped for a link is not followed. Commits and the index are
  never touched: when the reply made commits, `commits_kept` is true and the
  restored files show as uncommitted changes. Calling it again walks back one
  more reply; with none left it is refused with `there is no turn left to
  undo`. Refused while a reply is running, while another Git command holds the
  index lock, and for a read-only conversation
  (`this conversation cannot change the checkout, so there is nothing to
  undo`). Owner-only.
- `coder.discuss.archive` — **Params** `{ discussion_id, archived?: boolean }`
  (default `true`). **Returns** `{ ok: true, archived }`. Hides one of the
  caller's saved conversations from a client's default list, or brings it back
  with `archived: false` (car#2089). Archiving removes nothing: the record,
  the transcript and the display history all stay, the row is returned in
  `coder.discuss.list`'s `saved` (with `archived: true`) when the caller passes
  `include_archived: true`, and the conversation reopens with `coder.discuss.start
  { repo, resume_id }` (which does not unarchive it). Allowed whether the
  conversation is open or closed, since it ends nothing. Scoped like
  `coder.discuss.list`: an id the caller's principal does not own, or one that
  does not exist, is refused with `saved conversation is unavailable`. The
  state is a marker beside the record rather than a field in it, so a live
  discussion rewriting its record cannot undo it. Erasing a conversation is
  not offered here (#3387).
Discussion answers and promotion read linked coder records matching both the
conversation id and repository. They include bounded check results and task status
as runtime observations, persisted with the model checkpoint. These observations
do not switch the repository checkout to a result branch or retained worktree.
Conversation-backed tasks retain their worktree on cancellation, failure, and
restart. Cancellation waits for the execution task to exit before returning its
retained path. `recoverable` is true only after native execution was joined.
For a conversation-backed task with no explicit base, the next `coder.start`
reopens this retained tree without reset and returns `resumed_from` naming the
prior task. It creates a fresh plan and verification run, preserving partial
files and recording the continuation link. Reopening validates both the state
directory and Git repository identity. A failed reopen cannot delete the tree.
While another process holds the prior task's session lease — a second daemon,
a `car code-task` still delivering it, or another daemon reopening or adopting
it — `coder.start` refuses with "The retained task is still running or being
reopened in another process; wait for it to finish before reopening." and
recovers nothing into the tree. The reopening process holds that lease until
the continuation's snapshot, naming the prior task in `resumed_from`, is saved.
A request that reaches the lease after that refuses with "The retained task was
already reopened as <session id>; open that task instead." A daemon of this
version or later never reopens a tree another process holds. A daemon from
before car#2704 sharing the same state root does not take that lease the same
way, so while two daemon versions run against one state root, run continuations
from only one of them.
Crash orphans and external-engine tasks remain retained but cannot automatically
resume without evidence that their execution stopped.
Starting another task from a discussion with unfinished linked work is refused;
finish or cancel the existing run first. New turns invalidate cached constraints.
For a raw-repository task with `discussion_id` and no explicit `base`, the next
worktree uses the previous delivery destination: a branch delivery starts from
the recorded `result_commit`, while a checkout delivery captures current checkout
files so later manual edits and deletions remain authoritative. Approval persists
the immutable result SHA and returns it as `commit`; branch movement does not
change a branch delivery's continuation base. A legacy delivery without a recorded SHA,
or retained failed/abandoned work without a confirmed native stop, refuses implicit
restart from repository HEAD.
Ambiguous delivery ordering (different commits with the same recorded timestamp)
also requires an explicit base. An explicit `base` remains authoritative.
Managed projects keep their existing
main-based delivery behavior.

- `coder.conversation_report` — **Params** `{ conversation_id }` (a saved
  conversation's `discussion_id`). **Returns** `{ conversation_id, stores: [{
  store: "conversation_record" | "model_checkpoint" | "sync_oplog_visible_turns",
  holds_conversation: boolean, entries: number, bytes: number }] }`. Read-only:
  lists every store on this device that can hold the conversation's content
  (its record, the assistant model checkpoint, and the visible turns in the
  sync oplog) with entry counts and sizes, and returns none of the content
  (car#3387). It creates nothing: a work-context conversation whose checkpoint
  store was never opened reports that store and the visible turns as empty. For the model checkpoint, `entries` is the message count; for the
  visible turns, the oplog row count. Scoped like `coder.discuss.archive`: an id
  the caller's principal does not own, or one that does not exist, is refused
  with `saved conversation is unavailable`. Relay ciphertext and
  supervised-action audit records are outside its scope.
- `coder.conversation_redact` — **Params** `{ conversation_id, reason?: string }`.
  **Returns** `{ conversation_id, status: "redacted", placeholder: "[REDACTED]",
  recoverable: true, stores_redacted: string[], tombstone }`. Owner-scoped like
  `coder.conversation_report` (car#3387). Saves recoverable originals in
  device-local private storage (never sent to the relay), replaces checkpoint
  messages and pending task content with `[REDACTED]` placeholders while keeping
  conversation metadata intact, writes a deterministic `car-sync` redaction
  tombstone op so synced replicas also project `[REDACTED]` turns. It records a
  two-phase local audit trail: before changing any store, it durably appends a
  `redact_started` entry and fails without changing anything if that write
  fails; once the store changes finish, it durably appends the completed
  `redact` entry (or returns an error if that completion write fails); if a
  store change fails, it appends `redact_failed` and returns the error. A crash
  between `redact_started` and the store changes leaves only `redact_started`,
  never a completed `redact` entry. Refuses conversations that were already
  permanently purged. Relay ciphertext and supervised-action audit records are
  untouched. Restore and purge follow the same two-phase order with
  `restore_started` / `restore` / `restore_failed` and `purge_started` /
  `purge` / `purge_failed`.
- `coder.conversation_restore` — **Params** `{ conversation_id }`. **Returns**
  `{ conversation_id, status: "restored", restored_stores: string[], tombstone }`.
  Owner-scoped (car#3387). Recovers the saved originals from the device-local
  archive, restores the conversation record and model checkpoint (at a newer
  revision), writes a `restored` tombstone op in `car-sync` so synced replicas
  project the original turns again, and removes the consumed local archive,
  wrapped in a two-phase `restore_started` / `restore` (or `restore_failed`)
  local audit trail. Refuses with an error sentence if the conversation was
  permanently purged or has no recoverable local archive.
- `coder.conversation_purge` — **Params** `{ conversation_id, confirm: boolean,
  reason?: string }`. **Returns** `{ conversation_id, status: "purged",
  recoverable: false, archive_removed: boolean, tombstone, audit_entry }`.
  Owner-scoped (car#3387). Requires explicit `confirm: true`; otherwise refuses
  without changing any store. Removes the device-local recovery copy (the
  original archive), ensures the current checkpoint and record content are
  redacted to `[REDACTED]`, writes a `purged` tombstone op in `car-sync`,
  wrapped in a two-phase `purge_started` / `purge` (or `purge_failed`) local
  audit trail; `audit_entry` is the completed `purge` entry, and its
  `archive_removed` reflects whether a local archive was removed. Purge does
  not erase the synced turns: `car-sync`'s oplog is append-only, and purge
  removes them from no device. The `purged` tombstone only hides them (they
  project as `[REDACTED]`). They stay in the oplog, or in the compaction
  checkpoint that replaces truncated ops, until `car-sync` conversation
  retention (`RetentionRule::LastN`) drops them. Earlier model checkpoint
  revisions likewise stay until a compaction folds them into the latest one.
  When original visible turns remain in the local `car-sync` oplog (or its
  compaction checkpoint), the completed `purge` entry says so with
  `retained_hidden: ["sync_oplog_visible_turns"]` (additive; omitted when no
  visible turns remain, such as after retention dropped them or when none were
  recorded, and omitted on `purge_started` and every redact and restore entry).
  If purge fails after committing the `purged` tombstone (for example, removing
  the local recovery archive fails), the RPC error reports that the purged
  tombstone was committed and synced content is now hidden, and the
  `purge_failed` entry records the actual `retained_hidden` stores
  (`["sync_oplog_visible_turns"]` when turns remain, omitted otherwise);
  failures before committing the tombstone omit `retained_hidden`. Removing the
  oplog bytes is open in car#8270. Later `coder.conversation_restore` calls
  fail with an explicit
  refusal. Relay ciphertext and supervised-action audit records remain
  untouched.
- `coder.discuss.list` — **Params** `{ include_archived?: boolean }`. **Returns**
  `{ discussions: [{ discussion_id, repo, created_at, turns, answering, work_context }], saved: [{ discussion_id, repo, created_at, work_context, open, archived }] }`.
  `discussions` contains the **caller's principal's** open discussions, whether
  or not any connection is attached, so a reconnected client finds what it left
  running; `answering` (additive) is `true` while a reply turn is in flight.
  `saved` contains every conversation the same principal has saved,
  newest-created first. A conversation is saved from the moment it opens, so
  one still open is listed too, with `open: true` (additive; `false` once it
  closes): a client that left a conversation without closing it finds it in
  the same list and reopens it with `coder.discuss.start { repo, resume_id }`,
  which reattaches an open one. Both arrays come from one read of the open
  discussions, so a row is never open in one and closed in the other. A
  conversation still being opened (its record written, its discussion not yet
  live) reads `open: false` until the start returns. Daemons before car#2089
  listed only closed conversations here and omit `open`. A conversation
  hidden with `coder.discuss.archive` is left out of `saved` unless
  `include_archived: true` (default `false`), so a client that knows nothing
  about archiving shows only what the person kept in view; every row carries
  an additive `archived` flag. `discussions` is unaffected by archiving.
  Missing `saved` indicates an older daemon without history discovery. Also serves
  as the **capability probe**: a daemon predating this work answers JSON-RPC
  `-32601` (method not found), which a client maps to a plain "this daemon is
  too old for discuss / promote / revise" message rather than a raw protocol
  error or a hang.

`coder.start` accepts `discussion_id`: the discussion's agreed `constraints` are
appended to the repo/intent context handed to contract derivation — so a
constraint stated only in the discussion lands in the drafted contract without
the operator restating it — and the session records the id, which `coder.get`
and every session summary surface as provenance. An unknown `discussion_id` is a
clear error; it never silently starts an ungrounded run. It must be **your own**
discussion, and it must not be mid-turn — starting while it is still answering
is refused, because the constraints would be distilled from a question with no
answer beside it. If extracting requirements from the conversation fails,
starting also fails before provisioning a task; retry after resolving model
access. Failure never substitutes an empty requirements list.

Carry-through is **verified against the checks, not the prose.** Each constraint
is judged against the drafted contract, and a constraint counts as captured only
when some check's command would fail if it were violated. A constraint that
reaches only the contract's `description` drives the repair loop like a dropped
one; if the attempt budget runs out with it still ungated, the contract comes
back with a `NOT VERIFIED BY THIS CONTRACT` block in its `description` naming
it. Render that block — it is the difference between a constraint the run
enforces and one it merely narrates.

#### Managed projects (`coder.projects.*`)

A **project** is a named, CAR-managed git repository under `~/.car/projects/<slug>/` — created and initialized for the user so the coder's worktree/branch machinery works underneath while they only ever see a name. The non-developer path: no repo to pick. Projects have a **kind** — `app` (generic code) or `agent` (an in-daemon declarative agent, see `declagents` below). A project session delivers on approve by committing straight to the project's `main` (fast-forward), not a `car/coder/<id>` branch. `coder.start` takes **exactly one of** `repo` (a raw git path) or `project` (a managed slug).

**Agent builds need the CAR app or you at your terminal.** An agent connected to CAR can't create, confirm or approve an agent build; the CAR app or you at your terminal can. Three calls take the authority `declagents.remove` takes: `coder.projects.create` when a new project's requested `kind` is `"agent"` or an existing project's persisted kind is `"agent"` (even when the request says `kind: "app"`), and `coder.confirm_contract` and `coder.approve_merge` (with either `approve` value) on a session that builds an agent. That authority is a host-management connection. A daemon with no host token installed (including one started without authentication) has no host, so there every caller is refused ("Host authority fails closed"). Every caller without the authority is refused with ``Building an agent needs the CAR app or `car agent new` in your terminal.`` App projects and ordinary coding sessions are unchanged. A connection bound to an agent is refused on every daemon, including one without a host token. `car agent new` and `car project new --kind agent` refuse with `Building an agent needs you at the terminal or in the CAR app.` when `CAR_AGENT_ID` or `CAR_AGENT_TOKEN` is set, whether or not CAR's local host key exists. When stdin and stdout are a terminal (and, for `car agent new`, `--yes` is not given), they ask first (for example `Build an agent for "<description>" with CAR's permission? [y/N]`); nothing is sent to the daemon before the answer, a no sends nothing, and a yes connects with CAR's local host key when the key file exists. Otherwise (`--yes`, or no terminal) they never present the key and connect as usual, so the daemon refuses the build, with or without a host token. When a person said yes but there was no key file to present and a daemon with a host token refuses, they say where CAR expected the key and how to recreate it. Like every host-only action, this doesn't stop a program running as you that reads CAR's local host key.

- `coder.projects.create` — **Params** `{ name: string, kind?: "app"|"agent", existing_agent_id?: string, builder_draft?: { template_id, name, responsibility, example, access, cadence, delivery, privacy, mail_access?: boolean, local_only?: boolean, working_folder?: string, timezone?: string, connector_tools?: string[], picked_files?: string[], rolling_files?: { folder, pattern, when_missing: "copy_headers"|"template"|"stop", template? }[] } }` (default `kind` is `app`; the two edit fields require `agent`). **Returns** `CoderProject { slug, display_name, kind, repo_path, created_at, existing_agent_id?, agent_fingerprint?, agent_registration_id?, pending_agent_fingerprint?, pending_agent_registration_id?, reseeded, builder_draft?, made_agent_folder? }`. `made_agent_folder` is the new folder a build made when the person chose none, either for an agent another person shared (see `declagents.import`) or for a new agent whose default folder another saved agent keeps (see `declagents.get`); the project's next build uses it again while it is empty and no agent keeps it. `existing_agent_id` must name a registered declarative agent and makes the approved build replace that id instead of minting the project slug; an existing project cannot be rebound to a different id. An edit project is seeded with that agent's spec as `agent.json` and `scenarios.json`. `agent_fingerprint` is the SHA-256 fingerprint of a canonical form of the spec the project's next build replaces (fields equal to their defaults, empty values, `previous`, `enabled`, `verification` and `registration_id` left out): the edited agent as registered when the edit was opened, then whatever each approval of the project registers; absent for a new-agent project that has registered nothing. `agent_registration_id` is the `registration_id` of that same version (see `declagents.list`), recorded and moved together with `agent_fingerprint`; absent on a project saved before it was recorded or whose agent had none, in which case only the fingerprint is compared. `pending_agent_fingerprint` and `pending_agent_registration_id` are the version an approval of the project is about to register, recorded before its commit with the `registration_id` the registry will assign, and cleared once the registered version is recorded; if that last write fails, the project's next build replaces the pending version as long as the registry still holds exactly that fingerprint and registration (an identical agent registered again under a new `registration_id` is still refused). Repeating the call with the same `existing_agent_id` after that agent changed re-seeds the project from the agent registered now, records its fingerprint, and takes its stored `builder_draft` unless one is supplied; `reseeded` is `true` on exactly that response (it is `false` everywhere else, including `coder.projects.get`/`list`). A repeat after the agent was removed and identical content registered again records the new `agent_registration_id` but returns `reseeded: false`, because the project tree is unchanged. `coder.start` on an Agent project is refused when its id no longer holds the recorded version, including when identical content was registered again under a new `registration_id`, which reopening the edit records; a new-agent project whose agent was deleted may re-create it; and on an edit project saved before the field existed with no approved spec committed (reopen the agent to record it). `builder_draft` carries the seven guided answers and template id through registration; `timezone` (an IANA name, default empty for the Mac's own clock) is the fixed zone the `cadence` answer keeps, as in `declagents.set_schedule`. Idempotent: an existing slug loads its metadata (the persisted kind wins) and may refresh its staged builder draft. Agent project names are free-form build descriptions: descriptions whose sanitized form exceeds 64 characters receive an at-most-64-character slug made from a readable prefix plus a 16-hex-character digest, while `display_name` and the later `coder.start` intent retain the complete description. Slugs contain only lowercase ASCII letters, digits, and hyphens.
- `coder.projects.list` — **Params** `{}`. **Returns** `{ projects: [CoderProject], unreadable?: [{ slug, error }] }`, newest first. `unreadable` is present only when a project folder's `project.json` is there but can't be read; `error` names the file.
- `coder.projects.get` — **Params** `{ slug: string }`. **Returns** `CoderProject`. A `slug` that is not one folder name under the projects folder (empty, made only of dots, ending in a dot or space, or containing `/`, `\`, `:` or a NUL, or an absolute path) is refused as invalid params (`-32602`, message `invalid params: invalid project slug "<slug>": …`, the slug quoted with Rust string escapes) before any project file is read or written; `coder.start`'s `project` is checked the same way.

### `coder.event`
Pushed to `coder.subscribe`d connections during a coder session. `seq` is
monotonically increasing per session (the resume cursor for
`coder.subscribe { from_seq }`).
```json
{
  "jsonrpc": "2.0",
  "method": "coder.event",
  "params": {
    "session_id": "coder-…",
    "seq": 17,
    "ts": 1781234567,
    "type": "check_completed",
    "result": {
      "name": "tests_pass", "command": "cargo test", "started_at": 1781234559,
      "passed": true, "exit_code": 0, "output_tail": "…",
      "protected_edits": [{"path":"checks/walk.sh","kind":"modified"}],
      "duration_ms": 8123, "timed_out": false, "deadline_clamped": false,
      "credentials_allowed": false,
      "credential_sources": {"OPENAI_API_KEY": "store"},
      "credentials_withheld": [],
      "network_isolation": "sandboxed",
      "evidence_dir": "/…/coder-…/evidence/1/tests_pass",
      "evidence_files": ["/…/coder-…/evidence/1/tests_pass/result.json", "/…/coder-…/evidence/1/tests_pass/stderr.txt", "/…/coder-…/evidence/1/tests_pass/stdout.txt"],
      "env": {"CAR_CHECK_EVIDENCE_DIR": "/…/coder-…/evidence/1/tests_pass", "CAR_CHECK_TMPDIR": "/…/coder-…/evidence/1/tests_pass/tmp", "CAR_HOME": "/…/coder-…/evidence/1/tests_pass/car-home", "GGML_CCACHE": "OFF", "INTERCEPTOR_GROUP": "cc-coder-…", "PATH": "/…", "PYTHONDONTWRITEBYTECODE": "1"},
      "cwd": "/…/worktree"
    }
  }
}
```
A `CheckResult` carries three additive booleans alongside the verdict (all
default to `false`, so older persisted results still deserialize) and an
additive `network_isolation` string and `secret_isolation` string; both default
to `"unavailable"` for old records. `keychain_access` is also additive and
defaults to `"denied"`. Its additive `protected_edits` array names
start-commit check files the builder modified or deleted and that this command
used; the check ran their pristine bytes. The array is empty when no protected
input changed or when a changed path was opted into `editable_paths`.
`credentials_allowed` records that command inspection omitted
`DenyCredentialAccess`; it does not grant or report an injected value and does
not describe the model shell, which always keeps that inspector. A contract check's
`credential_sources` records only injected names and value-free source labels;
`credentials_withheld` records declarations refused for missing approval.
Both are omitted when empty. Credential values never enter `env`, event
payloads, output tails, journals, session snapshots, or evidence files; exact
occurrences printed by a check are replaced with `[REDACTED:NAME]`. A human rerun resolves the
same source order without embedding a value by using
`NAME="$(car secrets get NAME --check-credential)"`. A contract check's
`cwd` and non-secret, runtime-injected `env` make the recorded command
copy-pasteable without persisting inherited environment variables or
credentials. The one inherited value recorded is the effective `PATH` after
the login shell and CAR's prepend, because the rerun must resolve the same
binaries. A contract check's
`timeout_secs` is optional: absent means it runs until it exits. The optional
`[coder] max_check_timeout_secs` is a separate operator ceiling; unset or `0`
means no ceiling. `timed_out` says the command was killed by either an explicit
check/operational cap, the session's remaining explicit wall-clock cap, or the
silence watchdog. A check that produces no output for `silence_window_secs`
returns `timed_out: true`, and `output_tail` ends with
`[runtime] check produced no output for <N>s (the silence window) and was killed`.
Checks do not run in the Docker or VM environment bound with
`session.bindSandbox` or `session.bindSubstrate`.
`deadline_clamped` is true only when the **session's** remaining wall-clock cap,
or the wait for the protected Cargo home's lock, cut the check's limit below its
own and it ran under that reduced limit. Those two booleans together mean the check was starved by the session
clock and its `passed: false` is not a verdict on the work — see "A starved gate
is not a red contract" in `docs/car-code-task.md`. `timed_out: true` with
`deadline_clamped: false` is an ordinary red check, including a silence kill.
Evidence uses `<state dir>/<session-id>/evidence/<evaluation-n>/<check-name>/`,
with `stdout.txt`, `stderr.txt`, `result.json`, and anything the check writes under
`$CAR_CHECK_EVIDENCE_DIR`; `evaluation-n` counts the baseline, every repair
round, and the final gate in order. Text files are redacted with the same
feedback-bundle scrub up to 64 MiB per file; any larger stream or text artifact is
replaced with a placeholder instead of being retained unredacted, while a
larger binary artifact is kept as it always was. `output_tail`
keeps its type and size bound but is redacted with the same scrub before it is
emitted or persisted.
Recorded rerun lines export the recorded effective `PATH` inside the login
shell and restore `CAR_CHECK_TMPDIR` plus isolated `CAR_HOME`. On POSIX they
prepend the same `mktemp` function used for live execution, so top-level
`mktemp` calls write below evidence while nested programs continue to inherit
the host `TMPDIR`; Windows `cmd /C` has no prelude. Reruns include the complete
`sandbox-exec` or `unshare` wrapper for `sandboxed` results; approved and
unavailable results retain the plain shell invocation.
Before a check runs, a lexical policy denies recognized write targets outside
the worktree, evidence directory, `$CAR_CHECK_TMPDIR`, or `$CAR_HOME` and
records the failure in `stderr.txt`; `$TMPDIR` writes are outside those roots
and are denied. For
both model and check shells, every Interceptor browser verb must carry the
literal `--context interceptor-test` (a missing, indirect, or other context is
denied; metadata verbs and `macos` window automation need none).
`type` values and their payload fields: `state_changed {from, to}`,
`contract_proposed {contract}`, `engine_selected {engine, reason}`,
`harness_overlay {fingerprint, prompt_chars, tools}` (the native loop started
with an operator-approved system-prompt or tool-description overlay in force —
see `evolution.run`; `fingerprint` is a content hash, so two runs under
different overlays can be told apart),
`engine_fallback {from, to, reason}`,
`model_fallback {from, to, reason}` (the preferred inference **lane** was
skipped and a different MODEL served the call — distinct from
`engine_fallback`, which is about the coder engine, native vs an external CLI,
not the model behind it. Emitted at most once per **phase** — contract
derivation, each contract revision, and the run loop announce independently, and
a session that degrades in more than one of them emits more than one; the guard
is against narrating every routing decision inside a phase, not against a second
phase reporting a degrade the operator has not seen resolved. Emitted only when
the skipped lane's credential was **rejected**: the run keeps working on a
fallback backbone, so without this event an operator whose sign-in lapsed sees a
healthy run on a model they never chose, and `reason` names that remedy. A
degrade with another cause — a rate limit, a timeout — is deliberately NOT
announced here, because this event's wording tells the operator to sign in and
sending someone to fix a credential that is not broken is worse than saying
nothing.

Those degrades are not lost: a backbone change, whatever the cause, is written
to the session journal as `model_fallback` with `from`, `to` and a `reason` of
`credential_rejected` / `credential_absent` / `rate_limited` / `quota_exhausted`
/ `timed_out` / `failed`. One row per HOP of a fallback chain — `from` is the
candidate skipped and `to` is the next one tried, so a 1→2→3 chain is two rows,
not one summary.

Repeats are collapsed **consecutively**, not globally: a condition that persists
across fifty turns writes one row, but a lane that rate-limits, recovers, and
rate-limits again later writes a second — otherwise the journal could not tell
"changed once, early" from "flapped all run", which is the question it exists to
answer. The event stays latched per phase; the journal is
the surface to read for why a run's results changed mid-session (car#1351).

Two limits worth knowing before counting rows. A `reason` is classified from the
runtime's own typed error, so `credential_rejected` covers both a lapsed Parslee
session and a provider refusing an API key — broader than the sign-in
announcement above, deliberately, because those need different remedies.
(`quota_exhausted` is likewise kept apart from `rate_limited`: an empty balance
does not clear by waiting.) A statusless transport failure — connection refused,
DNS, TLS — is `failed` rather than `timed_out`, since the runtime cannot tell
those apart from a real deadline. And a
candidate the **router never offered** uses a second journal-only payload shape:
`model_fallback {lane, reason, until}`. `reason` is `rate_limited` when a prior
429 excluded the lane for the engine session, or `circuit_open` when the lane's
breaker filtered it before dispatch. `until` is the Unix cooldown end for an
open circuit and `null` for a session-long rate-limit exclusion or a half-open
circuit waiting on its probe. These pre-dispatch conditions are recorded once
per lane per coder session, unlike dispatched hops whose repeats are collapsed
only consecutively. They stay journal-only and do not change the live
`coder.model_fallback {from,to,reason}` event),
`iteration_started {n, max}` (the native loop reports its effective cap, including 30 for a configured zero),
`verification_started {round}` (a fresh independent verifier began on one
frozen tree), `outcome_verdict {outcome_id, verdict, probes}` (one frozen
outcome's verdict and evidence references), `verifier_tool_call {round, tool,
params_preview}` and `verifier_tool_result {round, tool, ok, preview}` (one
independent-verifier tool call and its result, redacted like the builder's
`tool_call`/`tool_result`; `ok: false` carries the refusal reason in `preview`.
Journaled in the session's `.events.jsonl` with `data.actor: "verifier"` and
`action_id: "verifier:<tool>"`, kept apart from the builder's per-tool
buckets), `audit_completed {provider,
model_served, family, findings, unresolved}` (the different-vendor audit
attestation; `findings` contains defect claims only, while notes remain in the
persisted `verification.audit` and `unresolved` keeps the outstanding question
text),
`audit_reply {call, attempt, model, model_served, stop_reason, content_chars,
reasoning_chars, tool_calls, parsed, evidence_path}` (one reply from the
different-vendor auditor, parsed or not; `call` is `audit` or `follow-up-N`,
`attempt` counts retries of that call from 1, and `evidence_path` holds the
redacted reply body capped at 64 KiB, or is `""` when that file could not be
written (a full disk, a folder CAR cannot write). Journaled with `data.actor: "auditor"`.
An unusable reply is retried under the shared three-strike policy and then
ends the run as `infrastructure`),
`inference_waiting {elapsed_secs}` (a native model call is still pending,
reported every 15 seconds; not evidence of tool activity or completion),
`inference_retry {model, attempt, reason, backoff_ms}` (sanitized retry metadata
from the inference engine within one native model call; `attempt` starts at 2,
and `reason` is a generic failure class, not a provider response body),
`budget_exhausted {reason, elapsed_secs, iterations}` (the session hit its
iteration or wall-clock ceiling and the next iteration was not admitted; the session ends in
`failed` — it does not reach the approval gate, which requires green checks —
but its worktree is retained on disk at `workspace_path` so the partial work
survives for inspection),
`invocation_retried {hypothesis, reason, retries_remaining}` (an external-CLI
invocation died mid-run — timeout or I/O — with the contract still red, and the
same hypothesis is being re-invoked; this costs no `iteration_started`, so one
iteration may legitimately show two runs), `plan_text {text}`,
`outcomes_step {step, group: string | null, phase, outcomes: number | null,
detail: string | null}` (one fan-out, critic, or merge progress step; a
critic that fails reports `phase: "retrying"` once and then `"finished"` or
`"failed"`;
`group` and `outcomes` are present when the step applies to one user group),
`outcome_dropped {kept, dropped, group, reason}` (the merge removed a duplicate
or contradiction and records which outcome survived),
`outcomes_written {path, groups: [{group, outcomes}]}` (the outcomes file was
written and reports the outcome count for each included group),
`tool_call {tool, params_preview}`,
`tool_result {tool, ok, preview, worktree_changed?}` (`worktree_changed` is
`true` only when that tool call changed the worktree and is omitted when false),
`baseline_check_started {name}`,
`baseline_check_finished {name, passed, duration_ms}` (preparation-only baseline
check lifecycle and wall-clock duration, distinct from work verification),
`buildpool_queued {subject, command, reason, waited_secs, position?}` (emitted
on entry and at least every 4 minutes while a shell or check waits on a machine
buildpool slot or same-checkout lock reported by `buildpool status --json`;
wire event name `coder.buildpool_queued`, pauses silence and command timeouts,
car#3863),
`buildpool_acquired {subject, waited_secs}` (emitted when the buildpool wait
ends and active execution resumes; wire event name `coder.buildpool_acquired`,
car#3863),
`check_started {name, index, total}` (`index` is one-based; `total` is the
number of checks in this evaluation),
`check_progress {index, total, elapsed_secs, output_bytes, last_compiled_crate?}`
(emitted every 15 seconds while a check runs; `last_compiled_crate` is the crate
name from the latest `Compiling` or `Checking` line Cargo wrote to stderr, for any
crate. No other output text is sent, and the field is absent until Cargo names one),
`check_completed {result}`,
`contract_protected_edits {edits: [{path, kind}], allowed: [{path, kind}], note}`
(emitted once per evaluation that observes either kind; `allowed` paths ran the
builder's copy, while `edits` ran their start-commit copy),
`contract_protected_surface {paths: [{path, origin, kind}], unprotected_checks,
partially_protected: [{check, script, line, reason}], invoked_product_files:
[{path, invoked_by}], protection_conflicts: [{check, path, reason}]}`
(the complete start-commit grading boundary after each fresh capture; the
latest fields are also persisted on the session. `protection_conflicts` names
each protected path that a check also lists the builder's changes for, so the
check may require a change protection discards, car#8485),
`contract_unprotected_check {check, warning}` (one visible warning per check
whose command names no start-commit test logic CAR can protect),
`contract_partial_protection {partial: {check, script, line, reason}, warning}`
(one visible warning per unresolved invocation inside protected helper logic or
on the check's own command line, where `script` is `<check command>`),
`interceptor_group_close {group, success, detail, trigger}` (best-effort cleanup
after an evaluation pass whose contract contains an Interceptor check when
`trigger` is `"contract_pass"`, or once when a session ends when it is
`"session_end"`; `success: false` records the redacted spawn, timeout, or exit
failure without changing the contract verdict or terminal outcome),
`external_event {raw}` (forwarded external-CLI
stream event), `policy_decision {verdict, tool, reason}` (CAR's policy hook
refused (`verdict: "deny"`) or asked about (`"ask"`) one of an external Claude
Code run's own tool calls, so the call did not run; `reason` is what the hook
told the CLI, naming the rule; one event per decision, in order, after that
invocation ends; car#8199), `delivery_rule_checks {results}` (the contract's `delivery_rule` checks run once at delivery, emitted before `diff_ready`; disclosure, not a gate, except that a linked delivery file fails the run and so does a failed `scripts/ci-local.sh --preflight` when the task edited a file under `scripts/`; car#10012, car#11338), `diff_ready {stat, patch, patch_truncated, patch_full_bytes, changed_paths, contract_overlap}` (`changed_paths` counts BOTH endpoints of a rename, so one moved file is two paths; `contract_overlap` lists checks whose commands execute paths this diff also modified — disclosure, not a denial),
`artifact_excluded {artifact: {path, reason, size_bytes}}` (one event per check effect reverted immediately or path withheld from staged review and delivery, except `copy_of_tracked_files` and `beside_copies_of_tracked_files` paths, which one `plan_text` event counts, naming up to five of the latter; `reason` values are listed under `coder.get`),
`user_input_requested {prompt}` (reserved),
`user_input_expired {prompt, waited_secs}` (the answer window closed
server-side without an answer and the loop carried on without one — the prompt
is DEAD). A client has no other way to learn this: the gate simply stops being
pending, which is only discoverable by asking again, so a board kept rendering
the question as live and counting it under "needs you" until the operator
refreshed. It also drives the `coder.session_changed` that drops `needs_you`
back to `null`,
`auth_required {message, wait_secs}` (the run is blocked on **sign-in**.
`wait_secs > 0` means the loop is waiting rather than failing — **not terminal**:
if a credential appears within `wait_secs` the session resumes where it stopped,
worktree intact, and no iteration is consumed. `wait_secs: 0` means this emitter
is **not** waiting and the call is ending: contract derivation and contract
revision are synchronous RPCs the client is blocked on, and a run loop with no
auth gate configured — the default adaptive-routing path — has nothing to poll a
sign-in against, so it says "sign in" and then fails the turn normally instead of
stalling for minutes — and it says it at most **once per run**, because it cannot
resume, so the second and third strike would repeat a prompt that has not changed.
A `wait_secs > 0` emitter repeats on every lapse instead: it can resume, so a
second lapse after a successful sign-in is a new event the operator must act on
again. Either way the remedy is the same: `car auth login`, then
start or revise again). Surface this as an action the user can take ("sign in to
continue"), not as an error: it is the one failure mode a person at the machine
clears in seconds, and it previously surfaced as `no inference backend is
available`, which points at models and accounts rather than at the sign-in it
actually needs. Only the **native** engine emits it — an external CLI owns its
own credentials, so CAR has nothing to re-authenticate on its behalf. If nobody
signs in within the window the session ends with a distinct `needs_auth`
failure rather than `infrastructure`, and its worktree is retained, so re-running
after `car auth login` resumes from the work already done.
`contract_revision_rejected {request, reason}` (a `coder.revise_contract`
request could NOT be honored — the redraft did not validate, or the request was
not expressible as checks — and the session is still sitting on the PREVIOUS
contract; its own event rather than a generic `error` because an operator has to
know the contract in front of them is the old one),
`merge_completed {branch}`, `error {message}`.

### `coder.session_changed`
Pushed to `coder.watch`ing connections whenever any session is created, changes
`state`, changes `needs_you`, changes `error`, or reaches a terminal state.
```json
{
  "jsonrpc": "2.0",
  "method": "coder.session_changed",
  "params": { "summary": { "session_id": "coder-…", "state": "needs_approval", "needs_you": "approval", "needs_you_label": "diff ready for approval", "…": "…" } }
}
```
`summary` is the full `session_summary` documented under `coder.list`. Emitted
from the event path rather than a poller, so an operator-attention transition
reaches an open board in well under 5 s. It is a *notification*, not a stream
with a cursor: a client that missed frames re-derives the whole list from
`coder.watch`.

### `coder.discuss.event`
Pushed to `coder.discuss.subscribe`d connections during a discussion. `seq` is
monotonic per discussion (the resume cursor for
`coder.discuss.subscribe { from_seq }`).
```json
{
  "jsonrpc": "2.0",
  "method": "coder.discuss.event",
  "params": { "discussion_id": "disc-…", "seq": 7, "ts": 1781234567, "type": "assistant_delta", "text": "…" }
}
```
`type` values and their payload fields: `user_message {text}`,
`history_notice {message}` (nonterminal recovery, retention, or history-write notice),
`prompt_progress {model, percent}` (live percentage of uncached prompt tokens read during managed oMLX discovery, 1–100, only display for the matching pending model),
`inference_started {model, attempt}` (a request began, not proof of generation progress; one per model call, since the assistant's minute-by-minute waiting repeats are not forwarded),
`inference_retry {model, attempt, reason, backoff_ms}` (nonterminal retry status),
`model_served {model_id, local_last_resort, substituted_from?, substitution_reason?, route_class?}` (actual serving model and on-device fallback attribution; on a last-resort turn, the model it replaced and why, absent otherwise; `route_class` is what kind of route served: `local`, `free_open_router`, `subscription` (ChatGPT) or `paid` (Parslee), and is absent when CAR cannot tell or the route is none of these, such as a metered provider API key, so show its absence as unknown, never as free),
`assistant_delta {text}` (streaming chunk), `assistant_message {text}`
(the complete turn), `tool_call {tool, params_preview}`,
`tool_result {tool, ok, preview}` — **`ok` is always `false` today**: the underlying loop does not surface successful tool results as their own event (the model's following text conveys them), so the only `tool_result` emitted is the auto-denied write/shell refusal below. Treat a success row as reserved, not as something to wait for.
`task_prepared {proposed_intent, constraints}` (an editable task prepared from an
implementation request; no execution or approval has occurred),
`approval_requested {approval_id, tool, query?, command?}` and
`approval_resolved {approval_id, resolution}` (an editing conversation's web
search or run-outside-the-sandbox approval, described under Editing below),
`turn_complete {}`, `error {message}`.

Before `prepare_coding_task` can save a proposal, a separate model review checks
the latest user request against the proposed change and recent role-tagged
conversation. It uses the conversation's selected model, offers no tools, and
requires a boolean approval. Explicit verification and continuation of stopped
work qualify even when the request prohibits additional edits; questions and
planning-only requests do not. Refusal, malformed output or inference failure
leaves the proposal unset and returns feedback to the discussion loop. This is
an additional semantic check, not a deterministic proof of user intent; check
approval remains required before execution.

`turn_changes {files, diff, truncated, notice?}` comes before the turn's
`assistant_message` or `error` when an editing conversation's turn changed the
repository. For a reply that was stopped, it is sent when the conversation is reopened with `resume_id`.
Each file is `{path, status, added?, removed?}`, where `status` is `added`,
`modified`, `deleted` or `type_changed` and the counts are absent for a binary
file. `diff` is at most 64 KiB, and `truncated` says it was cut. The comparison
is between snapshots of the checkout at the two ends of the turn. When the
conversation has run no command, a file someone else changed during the turn is
left out and named in `notice`. Once it has run one, CAR cannot tell, so the file is listed and `notice`
names it. In both cases `notice` says which files `coder.discuss.undo` puts back
and which it leaves. `notice` also says why the list may be
incomplete, or that CAR could not confirm that everything the turn's commands
started has stopped; a turn that changed no file still sends the event to say
that. When an earlier daemon, or closing the conversation, left cleanup to
report, reopening with `resume_id` sends it once as a `history_notice`.

One `shell` call in an editing conversation waits at most 600 seconds. For a
longer build or test run the assistant sets `background`, and the command then
runs for up to two hours while the assistant waits for it with further `shell`
calls (`wait_for`), each of at least a minute unless the command ends sooner. Such a call appears as another `tool_call`; while the command
is still running no `tool_result` is sent for it. A command that is still running
has no exit code and never counts as a passed check. When files in the checkout
changed after the command started, by any means, its result says so
(`files_changed_since_start`), or says CAR could not check. Ignored files and
edits inside a Git submodule are not compared. CAR stops whatever is still
running when the reply ends, is cancelled, or the conversation closes; when a
reply ends, `turn_changes` names what it stopped in `notice`.

`task_prepared` is emitted when `prepare_coding_task` succeeds. The shared
assistant loop ends that reply immediately with a host-authored review notice,
without another model request. Remaining tool calls in the same response are
recorded as skipped, not executed, and checkpointed before the handoff. A failed
or policy-denied preparation does not end the reply, so the assistant can explain
or correct it. Clients may show the existing task editor, but must preserve
unsent drafts and deduplicate by `seq`. Terminal and desktop clients can prepare
checks directly for the current submitted request: they require its acknowledged
`coder.discuss.send` sequence, a later `task_prepared`, and the subsequent
`turn_complete`. A replayed proposal alone never triggers this transition, and
an unsent correction or edited task summary keeps the task in manual review.
Existing `coder.start` and check review remain required before execution. Prepared proposals and constraints are persisted
in the owned conversation record and replayed as `task_prepared` after reopening.
A new conversation turn or acceptance through `coder.start` clears the saved
proposal. Unsent client-side edits are not included in that saved proposal.

A `tool_result` with `ok: false` is how the no-mutation boundary surfaces: a
discussion's write/shell attempt is auto-denied and reported, never silently
dropped and never parked as a human approval prompt.

Each subscriber is fanned to through its own bounded queue, so a subscriber that
stops reading is **dropped from the fanout** (queue full, or a write that does
not complete within 10 s) rather than being allowed to delay the discussion's
turn. Its stream just ends; re-`subscribe` with `from_seq` to resume from the
last `seq` seen, up to the 2000-event buffer (finished replies' chunks are
dropped first, so `seq` numbers can skip).

When the **Foreman (parallel)** engine runs, it reports its pipeline through
`external_event` payloads whose `raw` object is tagged `foreman`. Run-level
stages: `{foreman: "planning", adapter}`, `{foreman: "planned", subtasks,
levels, prefer_single_session}`, `{foreman: "union_verified", applied}`, and
`{foreman: "union_rejected", reason, implicated, detail}` — emitted when the
integrated union is rejected even though the subtasks gated green individually;
`reason` is `patch conflict` | `duplicate declaration` | `build/test failed` |
`rejected`, `implicated` is the list of subtask ids blame attributes the failure
to, and `detail` is a short human string. A renderer flags the implicated rows
and shows why (see the CarHost Coder tab's board).
Per-subtask lifecycle (per farmed-out subtask, in order):
`{foreman: "subtask_started", subtask_id, index, level, total}` (worktree
provisioned, agent editing) →
`{foreman: "subtask_verifying", subtask_id}` (agent done, gate build/test
running — its own event because that phase can dominate wall-clock) →
`{foreman: "subtask_gated", subtask_id, accepted, status}` where `status` is
`accepted` | `rejected` | `inconclusive` | `error`. (An agent that fails before
the gate goes `subtask_started` → `subtask_gated` with `status: "error"`, no
`subtask_verifying`.) Subtasks in the same `level` run concurrently, so their
events interleave. A renderer can fold these into a live per-subtask board (see
the CarHost Coder tab). Unknown `foreman` stages should be ignored
(forward-compatible).

---


{% endraw %}
