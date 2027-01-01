{% raw %}
# Self-healing

`heal` is CAR's self-repair feature. It finds defects in CAR's own runtime,
repairs them with a coder session, has an independent review panel judge the
fix, and can arm GitHub auto-merge for an eligible pull request. After a merge,
heal checks that the failure stopped. It is on by default and needs no
configuration.

Heal is held back: it is built and shipped, but not marketed until it confirms
its first healed detection (owner decision, 2026-11-19).

## What a tick does

The daemon runs one heal tick every 900 seconds (`CAR_HEAL_INTERVAL_SECS`
changes the cadence), and `car heal run` runs one immediately. A tick that
finds another tick still running stands down instead of queueing. Each tick:

1. reads `[heal]` from `<CAR_HOME>/config.toml` (`<CAR_HOME>` defaults to
   `~/.car`). By default, Heal is on and has a $0 cap for paid inference;
2. runs the deterministic detectors over the evidence CAR already owns
   (below);
3. checks the precondition chain and records the first failure as the one
   reason heal is blocked;
4. moves work already in flight forward: a heal pull request that merged, a
   merge waiting for a daemon build that contains it, and a build that has run
   long enough to call a defect healed or has seen it come back;
5. starts at most one repair round, on the oldest active, undismissed
   detection of a repairable kind;
6. sweeps any issues a person handed in through `[[heal.target]]` or
   `[[heal.org]]`. Those get a pull request only.

Every model call a tick makes is charged to the `car:heal` spend meter.

## Status: one state, one reason

`car heal status` (and `heal.status` over JSON-RPC) reports one `state` and
exactly one `reason`. The states are `off`, `blocked`, `idle`, `working`,
`awaiting_merge`, `verifying` and `escalated`.

Every tick evaluates this chain in order. The first link that fails is the
reason:

1. **Off.** `[heal] enabled = false`. The state is `off`, and the tick does
   nothing else: no detection, no notifications, no repair. Turning heal off
   turns detection off too, deliberately: there is one switch, and the
   reason says so (`heal is off: ... Detection is off too`).
2. **No source checkout.** Heal repairs CAR from a Git checkout whose `origin`
   is `github.com/Parslee-ai/car`. It considers `[heal] source_checkout` first,
   then the ancestors of the running binary, the `.car` project, the
   checkouts coding sessions on this machine were enrolled from (the machine
   ledger's sessions, most recent first), the repositories the daemon's coder
   knows, and the checkouts under any
   `[[heal.org]]` roots. It prefers a main checkout to a linked worktree. The
   reason names every place it looked and why each was refused, and that
   `[heal] source_checkout` names one. A fork whose
   origin is `github.com/<owner>/car` does not qualify. Detection still runs
   when no checkout qualifies; nothing is repaired. A daemon on its own state
   root (any `CAR_HOME` other than `~/.car`, such as an isolated verification
   daemon) discovers no checkout at all: it heals one only when
   `[heal] source_checkout` names it, so it never works the operator's
   checkout by accident. *Test:*
   `heal::live::tests::only_the_default_state_root_discovers_the_operators_checkout`,
   `heal::live::tests::a_checkout_a_coding_session_ran_in_is_a_heal_candidate`.
3. **Missing tools.** `git`, `cargo` or `gh` is not on `PATH`. `PATH` is the
   one the coder's shell and the contract checks run with: the daemon's own
   with the login shell's entries merged in
   (`coder::effective_check_path_for_checks`), so a daemon started by launchd
   sees the same tools as your terminal, and heal's tool check, its scripts,
   its `gh` calls, the coder's shell and the contract checks never disagree
   about what is installed. *Test:*
   `heal::live::tests::heal_resolves_its_tools_on_the_path_the_coder_shell_and_checks_use`;
   a live run (car#4981) found `gh` calls still on the daemon's own PATH.
4. **No OS secret sandbox.** Every repository script and every test heal
   runs goes under the OS secret sandbox, in both network postures. Where it
   cannot be applied, heal does nothing; on Windows, which has none, this is
   always the reason. *Test:*
   `heal::e2e::each_broken_precondition_blocks_with_exactly_its_own_reason`.
5. **Forge authentication.** Heal checks the active github.com account from the daemon with
   `gh auth status --active --hostname github.com`. An expired inactive
   login does not block a valid active account.
   On macOS a Background LaunchAgent cannot read the desktop login keychain.
   A successful `gh auth status` in Terminal can therefore coexist with a
   blocked Heal run. In CarHost Settings → Secrets, use Add Secret with the
   name `GH_TOKEN`, leave Service blank and save a dedicated repository token.
   The background service uses owner-only files in its CAR home. Keep the
   token local and limit it to the intended repository. On a headless host,
   pipe the token from a secret manager into `car secrets put GH_TOKEN` with
   the local daemon connected. Run `car heal run` and check the new reason
   before changing any other settings. A missing executable or a network
   outage needs its own fix.
6. **Budget spent.** A zero-cost coder and panel are unavailable and the configured
   daily budget for paid fallback is exhausted or zero. The reason says when the
   budget resets.
7. **No coder model.** No usable model can write code and call tools. The
   reason names each model and why it was excluded.
8. **No independent panel.** Fewer than two usable reviewers come from
   vendors other than the coder's.
9. **Fetch failing.** `git fetch` from the checkout's origin failed.

When the chain passes, the reason describes the current work, for example
`repairing <key> on car/heal/<key>-o1`, `pull request #123 is queued to merge
once every required check passes`, or `nothing to repair`.

Work already in flight (a queued merge, a build to wait for, a recurrence to
notice) moves forward once links 1 to 5 pass, even when the budget is spent or
no model fits, because it needs neither.

For a builtin replay, Heal identifies the registered handler in
`car-rs/crates/car-engine/src/agent_basics.rs` when available. Searches that
omit a path start in the engine source directory so archived benchmark
transcripts cannot crowd out the implementation. Explicit paths still work.
After a failed contract or session timeout, Heal tries another eligible free coder when available.
The failure still counts toward escalation.

When a builtin replay fails on unchanged source, Heal gives the coder the
redacted error from the CLI response as untrusted diagnostic data. This
keeps compiler logs from hiding the failure. Only the error field of a
failed JSON response on stdout qualifies. Heal skips empty errors, errors
over 1,024 bytes and timed-out checks.

## Models and budget

Any capable model may do the work, local or remote. Local models count when
the local memory check allows loading after accounting for idle models CAR can release. If free memory is still insufficient, Heal skips that model for this tick.
Remote models count only when CAR knows their price, because a daily budget
cannot bound a model it cannot price. An unpriced remote model is refused.

- **Coder.** Heal prefers local models, then reviewed OpenRouter free chat
  routes, then paid models. The coder must write code and call tools, and
  leave at least two independent reviewers.
- **Panel.** Heal prefers available, price-verified OpenRouter free chat routes
  and then local reviewers. Paid reviewers fill missing seats up to the
  minimum of two. Each reviewer comes from a different vendor than the coder
  and the other reviewers.

For a curated free OpenRouter route, the audit checks the catalog entry
against its upstream name. Heal accepts that name at delivery when the
matching eligible route has the same vendor. A conflicting family or unknown
vendor blocks delivery. If a previously unknown author becomes identifiable,
Heal can retry an unfiled vendor escalation once per occurrence. This starts
a new repair with all verification and review requirements intact.

If detection finds work but no free panel is ready, Heal refreshes the configured
OpenRouter catalog and quota before selecting again. When a provider rate limit,
an OpenRouter HTTP 400 rejection, or insufficient local memory prevents every response, Heal defers the attempt.
On each retry Heal advances to the next eligible zero-cost coder with an
independent panel, wrapping back to the first after the last. The same
evidence restrictions apply. Failed repairs still count
toward escalation.

If no model answered before the first edit, a temporary dispatch failure
ends that attempt without rebuilding the same failed baseline. At the failure limit, before a ticket is filed, Heal can reconcile a
timeout against local receipts. The latest failure must match a first-iteration
session for the same detection, model and time window with zero responses,
three recorded rate limits, request rejections or memory refusals, and no tool
calls. Heal appends a correction for proven unanswered rounds only. Earlier
failed edits stay counted. An existing escalation issue blocks automatic retry.

Set `daily_budget_usd` under `[heal]` in `<CAR_HOME>/config.toml` to enable
paid fallback. The default is $0. Local models and verified free OpenRouter
routes remain eligible when the paid cap is zero or exhausted. The inference
spend gate enforces the cap per dispatch against the `car:heal` meter.
`car spend` shows what Heal has been charged.

## Redaction

Anything heal sends off the machine must pass through CAR's store-aware
redactor byte-unchanged. The redactor removes known secret values, provider key
shapes (including PEM private keys) and values assigned to a credential name. It
has no rule for long random text, so a diff that carries commit hashes or
digests still goes out. The byte-unchanged rule covers a prompt to a remote model, the diff a
remote review panel reads, a pull request body and an escalation issue. When
the redactor would change the text that describes a defect (for example a
secret stored after the defect was detected), that defect is repaired by local
models only, for the coder, the panel and the coder session's independent
auditor (a local panel seat, since the `auto` auditor never picks a local
model). When no local coder and panel
fit, the round fails and the status reason says the evidence may not leave the
machine. A diff the redactor would change is never shown to a remote panel,
and never pushed: before every push heal checks exactly the diff delivery
stages. The pull request title and commit messages name the dedup keys, never
the detection's record. A pull request body the redactor would change (a
test's output, say) is not opened. An escalation issue whose detail the redactor would change is filed
with only the dedup key, and the detail stays on the machine. *Tests:*
`heal::e2e::an_unclean_detection_is_repaired_by_local_models_only`, the main end-to-end test (the title and every pushed commit message name the key only),
`heal::e2e::an_unclean_detection_with_no_local_models_is_held_with_its_reason`,
`heal::e2e::a_diff_carrying_a_secret_is_never_shown_to_a_remote_panel` and
`heal::e2e::a_pull_request_body_that_would_carry_a_secret_is_not_opened`.

## Repair, review and merge

A repair round runs one coder session against the runtime-authored outcome
contract for the detection, on branch `car/heal/<dedup-key>-o<occurrence>`
with base `main`. When the source checkout has a CAR worktree pool (`car
worktree status` there shows one), the session works in a slot heal leases for
the round and gives back as soon as the round fails or its pull request merges
or closes. Without a pool, the session works in its own worktree under
`<CAR_HOME>/heal/worktrees/`.

Heal considers `recurring_tool_failure`, `capability_miss`, `flaky_test` and
a specific supervisor defect under `agent_gave_up`. On Unix, a failed spawn
with a missing working folder and no diagnosis from CAR qualifies for a
source check. The protected test starts a disposable service in an isolated
home, verifies the missing-folder diagnosis, restores the folder, observes the
running child and checks that Heal retires the incident. The check requires
the named test to pass. No agent command or log text enters the check.

The replay contract for a recurring builtin tool failure runs one local command.

```text
cd car-rs && cargo run --locked -p car-engine --example heal_replay -- call <tool> --params-file <private-params-path>
```

The engine example compiles the same tool command module as the CLI. It runs the same project policies and built-in checks without linking the daemon. The contract protects both the example and the CLI module from edits.

For a single built-in replay, CAR runs the contract after a complete turn
of successful edits that changed the source. It checks both the exit code
and the JSON success flag. A failed replay goes back to the builder.
Independent verification and panel review still apply.

Heal writes each recovered input to its own owner-only temporary directory
for the round. The builder and verifier replay the same file. The verifier
keeps the daemon state directory private. Heal removes the temporary input
when the round ends.

A builtin repair session allows up to 90 minutes after the baseline, including one 45-minute allowance for verification. Batching several replays does not multiply that allowance. Other sessions retain their existing limit.

The replay check allows 45 minutes for a cold build and requires exit 0 and a single JSON document with `ok` set to true on stdout. Cargo progress and warnings on stderr remain available for diagnosis.
A detection with no runnable contract is escalated, not repaired: heal does not
merge a fix judged against a contract a model wrote. That covers every
`capability_miss`, every `flaky_test`, and a recurring tool failure whose call
could not be recovered from the same journal, was `delegate_gui`, or carries a
secret-shaped value. For tools shipped by apps or agents, Heal records recurring
failures in the ledger with `foreign_tool: true` for the agent's owner (car#6848).
Calls whose recovered parameters pass redaction stay in the ledger. When
redaction rejects the parameters, Heal discards them and escalates the failure.
An escalation is visible in
two places: `heal.status` reports `escalated` with the issue number (when
nothing more urgent is in flight; the `work` list shows it until the detection is resolved or dismissed with `car heal dismiss <dedup-key>`), and heal
files a redacted issue on the checkout's own repository, labelled
`needs-human` (or `[heal] human_label`; the label is created when the
repository lacks it) and assigned to `[heal] escalate_to`, or to the `gh`
login heal acts as. *Test:*
`heal::e2e::a_defect_with_no_runtime_contract_escalates_to_a_person_visibly`.

Heal arms auto-merge only when all of these hold:

- the work started from the detector, on `Parslee-ai/car`;
- the runtime authored the outcome contract, the session ended with that
  exact contract, and the fix passes it (a person's handed-in item never
  gets auto-merge: `coder::heal_e2e::a_tick_takes_an_issue_through_a_real_session_to_a_pull_request`);
- the review panel approves. The panel must have at least two seats, every
  seat from a different vendor, and no seat from a vendor that wrote the
  change. The authoring vendors are read from the session journal, not from
  configuration;
- the scoped CI tests pass and return their passing summary;
- the remote head still matches the recorded head and its change matches the
  reviewed change (see rule 10);
- the objection check succeeds and finds no stop.

Heal opens the pull request before scoped CI. If the run is interrupted or
returns no result, heal retries on that pull request before trying to arm it.
A scoped test failure fails the round and heal closes the pull request. When
scoped CI cannot run or auto-merge is refused by policy, the pull request
stays open for a person.

Heal pins `gh pr merge --auto --match-head-commit <sha>` to the reviewed
head. For a branch with a merge queue, the queue owns the merge method and
GitHub evaluates its required checks. CAR's main branch uses plain
`--squash` auto-merge, with `lint` and `supply-chain` as its current required
checks. Heal takes that path only when it can verify that the branch requires
status checks (see rule 5).

### Stopping a heal pull request

CAR's main ruleset requires status checks. Heal implements its own objection
check because the ruleset has no review requirement. Heal reads the labels and
latest reviews before arming and when an enabled tick reaches a pull request
it has armed (`gh pr view --json labels,reviews`). Either of these is a stop:

- a `needs-human`, `do-not-merge` or `hold` label (any case);
- a request for changes that the reviewer has not since replaced with an approval or had dismissed. A later comment-only review does not lift it. A pull request's author
  cannot request changes on it, and heal opens its pull requests as the `gh`
  login, so the operator uses a label instead.

A successful objection read blocks arming. For an already-armed pull request,
heal removes it from a merge queue if present, disables auto-merge, and
escalates once disarming succeeds. Heal leaves that pull request to a person.
If the objection read or disarm fails, heal waits for another tick. An armed
pull request can merge before heal reaches it. Comments alone have no effect.

`[heal] enabled = false` makes subsequent ticks return before the objection
check. To stop an already-armed fix on CAR, disable it on GitHub. Keep a stop
label on the pull request so heal sees the objection if you turn it back on.

```bash
gh pr merge PR_NUMBER --repo Parslee-ai/car --disable-auto
gh pr view PR_NUMBER --repo Parslee-ai/car --json state,autoMergeRequest
```

Replace `PR_NUMBER` with the pull request number. Verify `state` is `OPEN`
and `autoMergeRequest` is `null`. If GitHub reports `MERGED`, the merge
already happened. For a queue-enabled branch, also remove the pull request
from GitHub's merge queue and verify it is absent there. Queue membership is
separate from `autoMergeRequest`. Closing the pull request declines the fix
outright.

*Test:*
`heal::e2e::a_person_who_stops_a_heal_pull_request_is_never_overridden`.

Heal never pushes to `main` directly and never edits the operator's working
tree or index: its worktrees are pool slots it leases, or live under
`<CAR_HOME>/heal/worktrees/`.

## How a repair round behaves

These rules come from an issue burndown on 2026-11-19 (owner decision). Each
rule names the test that covers it, or why it has none. All tests named here
are in `car-server-core`.

1. **Related defects ship together.** Heal groups repairable defects by the
   crate their contract builds and replays through. A builtin tool failure
   groups by the crate that owns the tool. One coder session fixes up to five
   of them on one branch, which means one build, one panel review, one pull
   request. The pull request body lists every key it
   closes. Each member's own checks are named after its key, and a check two
   members share runs once. If a member's own checks fail, that member goes to
   a person on its own, and the others retry without counting a failed round
   and ship on the next tick. A failure that cannot be attributed to one
   member, such as a shared check or a panel rejection, counts against every
   member. *Tests:*
   `heal::e2e::two_defects_in_the_same_crate_are_fixed_in_one_pull_request`,
   `heal::e2e::one_member_failing_its_own_checks_escalates_alone_and_the_others_still_ship`
   and
   `heal::pipeline::tests::a_batch_runs_a_shared_check_once_and_names_each_members_own_checks`.
2. **The repository's cheap required checks run before anything is
   pushed.** After the panel approves, heal runs
   `scripts/ci-local.sh --preflight` in the fixed worktree. That script runs
   no build. If the change touches an RPC, wire, FFI or capability surface,
   heal first runs `build-capabilities.sh`, `build-daemon-wrappers.sh` and
   `build-wire-schema.sh`, in that order. A failing preflight is a failed
   round, and nothing is pushed. Which paths changed, and so whether to
   regenerate and which crates' tests run on CI, is read from the whole change
   since the round's start commit, never from `git status` or the index alone.
   Heal's coder session is headless, and the permission policy's
   non-interactive default denies `git commit` there, so today the change is
   the worktree against the start commit; reading from the start commit (and
   checking every commit message before a push) keeps that true if the policy
   ever changes. *Test:*
   `heal::e2e::a_headless_heal_coder_cannot_commit_and_only_heals_own_commit_is_pushed`. *Tests:* the main end-to-end test
   (`heal::e2e::a_detected_defect_is_fixed_reviewed_merged_and_confirmed_healed`)
   asserts that the preflight ran on the fixed worktree, without
   regeneration, before the push.
   `heal::pipeline::tests::only_an_rpc_wire_ffi_or_capability_change_regenerates`
   covers the regeneration trigger.
3. **Tests run on CI, not on this machine.** Locally, the contract runs one
   cargo invocation, the replay's `cargo run` (which builds the CLI it
   replays through), and only while the 1-minute load is at most three times
   the core count. After the push and before it arms auto-merge, heal runs
   the touched crates' tests on CI with the **round's base commit's** copy of
   `scripts/ci-scoped-test.sh --non-mac` (the commit the session started from, or the
   main commit a refresh merged in; never a working tree's, and never a
   `origin/main` that moved since). For a base before the Linux opt-in, heal
   keeps the script’s original branch and package arguments and adds the
   confirmation to its scoped workflow dispatch. A successful run must
   also return its passing summary. For a completed run with a result, `failure` is a failed round (heal closes the pull
   request and deletes its branch, and auto-merge is never armed). A run that
   never happened (the script's exit 2, "no run appeared", a `gh` or GitHub
   error, a cancelled run) is a wait: the pull request stays open and unarmed,
   and Heal explains the delay. Before retrying CI, Heal checks the pull request.
   A confirmed merge starts build verification even if the branch was deleted.
   Closing without merging stops the repair. If GitHub cannot confirm the
   state, Heal waits. Only an open pull request gets another CI attempt.
   The trusted base script uses the same GitHub login as delivery.
   When the tests cannot run at all (no such script, or no touched crate can
   be named), auto-merge is refused with that reason and a person merges. The
   run's result goes in the pull request body. GitHub's required branch checks
   stay the final gate, on the pull request or its merge group as configured.
   *Tests:*
   `heal::e2e::the_touched_crates_tests_run_on_ci_before_auto_merge_and_a_failure_closes_the_pull_request`,
   `heal::e2e::a_ci_run_that_never_happened_waits_and_the_next_tick_resumes_the_same_pull_request`,
   `heal::e2e::without_scoped_ci_auto_merge_is_refused_with_its_reason`, the
   live `heal::live::tests::ci_tests_runs_mains_scoped_script_and_reports_pass_and_fail`
   (pass, fail, the base's copy, and three kinds of infrastructure failure),
   `heal::pipeline::tests::a_local_build_waits_while_the_load_is_above_three_per_core`,
   and `heal::templates::tests::recurring_template_contract_commands_are_registry_owned_and_exact`,
   which asserts one cargo invocation, no `cargo test`, and that `scripts` and
   `.github` are protected paths.
4. **Watch it fail.** The runtime evaluates its contract on unmodified main
   before the coder starts, and refuses a contract that already passes there.
   It evaluates the contract again after the fix, and the pull request body
   records both results, check by check. Every test the fix adds or changes
   is also run twice before the push: with the whole fix, where it must pass,
   and with the source half of the fix reverted, where it must compile and
   fail. The test half is the hunks in test files (under `tests/`, or named
   `tests.rs`, `*_test.rs`, `*_tests.rs`) and the hunks at or below a file's
   `#[cfg(test)]`; everything else is the source half. Both runs happen
   locally, in throwaway worktrees heal makes and removes, with `cargo test
   --offline` under the same secret sandbox as a contract check (a test's
   crate may carry the model's `build.rs`), after a `cargo fetch`, and only on
   a quiet machine: the load is asked again before every test, and a machine
   that stays busy is a wait, never a failed round. Nothing from the
   watch is pushed. A test that passes with the source reverted fails the
   round with "test does not catch the defect", and nothing is pushed. A test
   that does not compile with the source reverted is not shown failing: the
   body says so ("Not shown failing", "DOES NOT COMPILE"), and the runtime's
   contract, shown failing before the fix, is the evidence for it. *Tests:*
   `heal::e2e::a_fix_whose_new_test_passes_without_the_fix_is_not_pushed`,
   `heal::e2e::a_new_test_that_fails_without_the_fix_ships_with_both_runs_in_the_body`
   (which also asserts no `-watch-` ref reached origin),
   `heal::e2e::a_new_test_that_does_not_compile_without_the_fix_is_reported_as_not_shown`,
   `heal::live::tests::a_compile_error_is_not_a_test_failing`, the live
   `heal::live::tests::run_tests_runs_each_test_in_the_sandbox_and_tells_pass_from_fail`, the
   `heal::watch::tests`, and the main end-to-end test.
5. **GitHub landing and refresh.**
   - *Conflicts:* when siblings merge first and an approved pull request
     becomes `DIRTY`, heal first turns its auto-merge off (`gh pr merge
     --disable-auto`), so nothing can merge on a head no check has seen, then
     merges one main commit (read once, and the base for everything after)
     into the branch in a heal worktree. Wholly generated files that conflict
     are taken from main. A conflict in a hand-maintained stub (`index.d.ts`,
     the `.pyi` files) leaves the pull request open, auto-merge off, and goes
     to a person; a conflict in any other file fails the round. The generators
     then run when the merge brought in a generated surface (sandboxed, the
     base's copies), and the preflight runs. The refreshed change and every
     commit message it carries pass the redactor before the push. The push is
     recorded; then heal repeats the watch and the scoped CI run on the new
     head and re-arms auto-merge only after both pass. A check that could not
     run waits with auto-merge off and resumes at the re-arm next tick,
     without pushing again. The panel's review stands, because heal's own
     change is unchanged by the merge. A fetch or push that fails is a wait.
     This is not a failed round. The refresh's pool slot, and its local
     `heal/refresh/<key>-o<n>` branch, go back when it ends. *Tests:*
     `heal::e2e::a_pull_request_main_overtook_is_refreshed_and_requeued_without_a_failed_round`
     (disable before the push, re-arm after the CI run, the branch removed),
     `heal::e2e::a_refresh_whose_recheck_could_not_run_stays_disarmed_and_resumes_at_the_rearm`,
     `heal::e2e::a_refresh_conflict_in_a_hand_maintained_stub_leaves_the_pull_request_open_for_a_person`,
     `heal::live::tests::a_conflict_in_a_hand_maintained_stub_goes_to_a_person`,
     the live
     `heal::live::tests::refresh_branch_merges_main_and_regenerates_only_when_the_merge_needs_it`
     (also: a refused push and an unreachable remote are waits), and the live
     `heal::live::tests::the_pool_is_leased_and_released_through_car_worktree_and_never_another_agents_slot`
     (a detached refresh slot's branch is still deleted).
   - *Drop-outs:* when the queue drops a pull request on failing checks, heal
     reads the failed tests of the merge-group run that dropped it, and of the
     other queue entries' failed merge-group runs within a day, through `gh
     run list --event merge_group` and `gh run view --log-failed`. A sibling
     counts only when its merge group does not contain heal's change (GitHub's
     compare of the two heads is `behind` or `diverged`), so a test heal broke
     is never called a flake. When every failed test is outside the change's
     diff and also failed on such a sibling, the drop-out is a flake: heal
     re-queues the pull request once, on the same head, and it is not a failed
     round. Each flaky test is recorded as its own item, a `flaky_test`
     detection keyed by the test's name; it has no runtime contract yet, so
     today it goes to a person. Any other drop-out, and a second one, is a
     failed round. *Tests:*
     `heal::e2e::a_queue_drop_out_caused_by_a_sibling_flake_requeues_without_a_failed_round_and_records_the_flake`,
     `heal::e2e::a_drop_out_on_a_test_the_diff_touched_is_a_failed_round_not_a_flake`,
     `heal::pipeline::tests::a_drop_out_is_a_flake_only_when_every_failure_also_failed_elsewhere_and_only_once`,
     `heal::live::tests::only_a_sibling_without_heals_commit_speaks_for_a_flake`
     and `heal::live::tests::failed_tests_are_read_from_a_cargo_log`.
   - *After delivery:* the moment a pull request opens, heal records it,
     before the CI run and before arming, so a round stopped from there on
     resumes that pull request and never opens a second. Every failure of the
     change after that (a real drop-out, a red CI run, a refresh that fails
     its checks or conflicts in a source file) closes the pull request and
     deletes its branch, so it cannot sit open with auto-merge off; a close
     that does not go through is recorded and tried again every tick, and the
     next round never attaches to it. A retry works on a fresh branch,
     `car/heal/<key>-o<n>-r<round>`, because delivery never pushes to a branch
     whose pull request a close parked. A forge, `gh` or network error while
     reading the pull request is transient: heal waits and reads again next
     tick. A pull request **a person** closed without merging is declined:
     heal escalates the defect and opens no other pull request for it. Heal's
     own closes are recorded first and leave the waiting phase, so a close
     heal sees there is always a person's. *Tests:*
     `heal::e2e::a_failure_after_delivery_closes_the_pull_request_and_a_transient_error_waits`,
     `heal::e2e::a_failed_close_is_tried_again_and_the_failed_pull_request_is_never_attached`
     and
     `heal::e2e::a_pull_request_a_person_closed_is_declined_and_never_reopened_as_another`.
   - *Confirming auto-merge:* `autoMergeRequest` stays null under a merge
     queue, so heal reads the `mergeQueue` GraphQL query and reports what it
     shows. On a repository with no merge queue, heal arms plain auto-merge
     (`--squash`) only when main requires status checks (branch protection or
     a ruleset); otherwise it refuses, because plain auto-merge would merge
     before any check ran. There, `mergeQueue` is `null`, which reads as "no
     queue", not as an error, and the pull request's own checks decide: a red
     one fails its round instead of waiting on queue evidence that does not
     exist. *Tests:* the main end-to-end test asserts "confirmed in the merge
     queue"; `the_merge_queue_listing_is_read_by_number_not_by_substring`;
     `a_repository_without_a_merge_queue_reads_as_no_queue_not_as_an_error`;
     `heal::e2e::without_a_merge_queue_a_red_pull_request_fails_its_round`;
     and
     `heal_auto_merge_arms_the_queue_on_one_head_and_names_a_method_only_without_a_queue`.
6. **Waiting is bounded, and nothing waits silently.**
   - *Every process is bounded.* Every external process heal starts (git,
     `gh`, `car worktree`, a repository script, cargo) goes through one
     helper, `heal::proc::run`: asynchronous, waited on as its own child, in
     its own process group, and stopped with that group at a wall (5 minutes
     for local git, 10 for anything that crosses the network, 2 hours for a
     script or build). The synchronous forge client is reached only through a
     bounded adapter. Nothing else in `heal/` spawns, waits on or blocks on a
     process; a source-level test enforces it. It never polls by process
     name. *Tests:* `heal::proc::tests::nothing_else_in_heal_starts_a_process`,
     `heal::proc::tests::a_process_past_its_wall_is_stopped`,
     `heal::e2e::a_fetch_that_never_answers_is_stopped_and_the_tick_ends`
     (a server that accepts and never answers) and
     `heal::live::tests::run_capture_returns_only_after_its_own_child_has_exited`.
   - *Every non-terminal state has an age.* A change approved and not yet
     delivered, a pull request waiting on its CI run, queued to merge, waiting
     for a person, disarmed after a refresh, or merged and waiting for a
     daemon build: past 24 hours in that state, a person is told with an
     issue and the reason, once per state, and heal keeps working it. So is a
     delivery deferred three times in a row. A deferred delivery resumes from
     the approved change; the coder and the panel are not paid again. An
     infrastructure error never becomes the change's failure: each step says
     which it is, and a preflight the base commit itself fails is a wait.
     *Tests:*
     `heal::e2e::every_non_terminal_state_held_past_its_bound_goes_to_a_person_once`
     and
     `heal::e2e::a_waiting_delivery_resumes_without_paying_the_coder_again_and_three_go_to_a_person`.
7. **Duplicates and defects already fixed.** An open pull request already on
   any of the occurrence's branches (`car/heal/<key>-o<n>`, or a retry's
   `-r<round>`) is attached to, not duplicated, and heal does not arm
   auto-merge on a pull request it did not review. A defect counts as fixed
   by another route only when its own checks already pass on unmodified main
   (the session's baseline) **and** a commit on `origin/main` carries its
   `Heal-Key: <key>` trailer and is not a revert; a mere mention of the key
   is not enough. Heal writes that trailer on its own commits. Such a commit
   is verified like heal's own merge. A batch member whose own checks already
   pass on main without such a commit is dropped from the fix and recorded as
   `already_passing`: it is not closed by the pull request and is never
   counted healed; it is worked again only if the detector sees it again.
   *Tests:*
   `heal::e2e::an_open_pull_request_for_the_key_is_attached_to_and_no_new_one_is_opened`,
   `heal::e2e::a_round_cut_off_after_delivering_on_a_retry_branch_is_attached_not_duplicated`,
   `heal::e2e::a_defect_already_fixed_on_main_is_verified_not_coded_again`
   (also: a mention is not a fix),
   `heal::e2e::a_member_already_passing_on_main_is_dropped_from_the_fix_and_not_healed`,
   `heal::pipeline::tests::only_a_heal_key_trailer_on_a_non_revert_marks_a_defect_fixed`
   and `heal::pipeline::tests::a_member_is_already_passing_only_when_all_its_own_checks_passed_at_baseline`.
   Issues a person hands in keep the issue loop's own coverage rule. Their
   claims moved from the coder state directory to `<CAR_HOME>/heal/` and are
   copied there once (`heal::pipeline::tests::hand_in_claims_are_migrated_once_and_never_over_a_newer_file`).
8. **Machine budget.** One tick runs per state root: ticks never overlap in a
   process, and a lock (`<CAR_HOME>/heal/tick.lock`) makes a second daemon on
   the same state root stand down. The lock is per `CAR_HOME`, not host-wide;
   a daemon on another state root discovers no checkout unless one is named
   (precondition 2), so two state roots never heal the same checkout by
   default. The lock file holds the ticking process's pid and its kernel start
   time, written to a temporary file and hard-linked into place, so it appears
   whole or not at all; a lock whose process is gone, or whose pid now belongs
   to a process that started later, is taken over. A daemon that starts
   observe-only (another car-server owns the supervisor) does not start heal's
   cadence, and its `heal.status` says where heal runs, until it takes the
   supervisor over; then it starts heal (car#14569). A daemon that does not
   own the spend meter is blocked with that reason instead of reporting 0
   spent. With a worktree pool, the session works in a leased slot (`car
   worktree acquire`, owner `car-heal/<slot-branch>`, held by the daemon's
   pid) only while it is actively coding or refreshing. Heal releases it as
   soon as the round is delivered (a pull request waiting to merge or waiting
   on a person holds no slot) or fails, and a refresh leases a slot of its
   own for its duration. It checks first that it still holds the lease (after a
   restart and a reclaim the slot may be another agent's) and only then
   discards what the round left. A round still marked working at the start
   of a tick was cut off (the daemon stopped, or the tick ended early); it is
   retried, not counted as a failed round, and its slot is released. Cut off
   three times in a row without a round reaching an outcome, the defect goes
   to a person with the reason "interrupted 3 times", so a crash loop does not
   retry forever. A full
   pool is a wait, not a failed round. The session only borrows the slot:
   nothing in the coder session removes it, after a daemon restart either.
   Without a pool, the session's own worktree under
   `<CAR_HOME>/heal/worktrees` is removed when the session ends. *Tests:*
   `heal::e2e::a_round_works_in_a_leased_pool_slot_and_a_finished_round_leaves_no_lease`,
   `heal::e2e::a_round_cut_off_mid_way_is_retried_and_its_slot_freed`,
   `heal::e2e::a_defect_interrupted_three_times_goes_to_a_person`, the live
   `heal::live::tests::the_pool_is_leased_and_released_through_car_worktree_and_never_another_agents_slot`
   (a stand-in `car` with the real CLI's output),
   `heal::e2e::heal_runs_once_per_host_and_never_without_its_spend_meter`
   (also: a reused pid is taken over), and
   `heal::live::tests::a_slot_is_touched_only_while_heal_holds_its_lease`.
9. **Nothing runs with the network on a tree with the model's code in it.**
   Every repository step (the preflight, the generators, `cargo test`) runs
   under the same secret sandbox as a contract check (the daemon's state,
   credential stores and keychain hidden; writes to CAR's state roots denied
   except the tree), with the contract checks' environment scrub
   (`CHECK_ENVIRONMENT_ALLOWLIST`: no provider key, no `GH_TOKEN`), a Cargo
   home of its own for that one call (seeded from the shared caches, never
   its credentials, and removed after), and the network denied. The only
   step with the network is `cargo fetch`, and it runs on a pristine
   checkout of the round's base commit, never on the fix. One type
   (`heal::live::OfflineSandbox`) is the only way to a sandbox for a tree with
   the model's code in it: it refuses a change that touches anything a step
   runs or configures (`.cargo/`, `rust-toolchain*`, `scripts/`, `.github/`,
   any `build.rs`, and the npm, dashboard and Python tests the preflight
   runs) or any `Cargo.toml` or `Cargo.lock`, fetches on the base, and can
   only run offline after that. A change to dependencies goes to a person.
   The preflight runs offline with `CAR_CI_LOCAL_OFFLINE=1`, which skips the
   one step that reads the network (cargo-deny's advisory fetch) with that
   reason. The base is the commit the round started from (or the main commit
   a refresh merged in), never a moving `origin/main`. Every request a remote
   model would be sent passes the outward redactor first (one wrapper around
   the coder's inference); one that would carry what it removes is refused
   and the defect goes to local models. `ci-scoped-test.sh`, which needs the
   operator's `gh` credential, runs from the base commit's copy only. A heal
   commit renders its contract with `$CAR_HOME` in place of the operator's
   state root path. Every seed field comes from the detection record
   restricted to `[A-Za-z0-9._:-]`. *Tests:*
   `heal::live::tests::a_change_to_what_a_step_runs_or_to_a_dependency_runs_nothing`,
   `heal::live::tests::a_rustc_wrapper_in_the_fix_tree_runs_nothing_with_network`,
   `heal::live::tests::a_repository_script_runs_without_the_daemons_secrets`,
   `heal::live::tests::each_call_gets_a_cargo_home_of_its_own`,
   `heal::live::tests::a_busy_machine_is_a_wait_and_is_checked_at_every_step`,
   `heal::e2e::replay_output_a_remote_coder_would_see_keeps_the_round_local`,
   `heal::e2e::main_landing_a_script_change_mid_round_does_not_refuse_the_round`,
   `coder::heal_runner::tests::a_public_commit_names_no_state_root_path` and
   `coder::provenance::tests::a_seed_carries_no_character_outside_the_token_charset`.
10. **Only the reviewed change is ever armed.** At approval heal records the
   reviewed change as a commit on the start commit, kept by a local ref, and
   delivers from that record in a tree of its own. Auto-merge is armed in one
   place, and only on a head that `origin/<branch>` still holds and whose
   change equals the reviewed change merged with main (`git merge-tree`)
   except in generated files. Anyone else's push to a heal branch is never
   armed or refreshed: auto-merge goes off, and a person decides. A pull
   request heal finds already open after a stop goes through the same path,
   so its CI run and arming resume; without a reviewed change on record,
   a person merges it. *Tests:*
   `heal::e2e::someone_elses_push_to_a_heal_branch_is_never_armed` (before
   arming and before a refresh) and the live refresh test (another's push is
   refused for a person).
11. **The lock on a filesystem without hard links.** The tick lock is taken
   by hard-linking; where that fails, heal is blocked with that reason, never
   taking the lock some weaker way. *Test:*
   `heal::pipeline::tests::a_filesystem_without_hard_links_refuses_the_lock_with_its_reason`.

When Heal assigns an independent auditor, the verifier uses the selected
coder route instead of inheriting a separate model from the machine’s coder
settings. If inference stops before a verdict after the checks pass, Heal
retries the repair and all review gates. It prefers the same coder when the
route remains available at no charge. If the verifier or auditor could
not finish, Heal rotates the first seat when the previous auditor is on
the next panel. Every reviewer still votes. An inference outage after
passing checks does not count as a rejected repair.

## Healed, recurrence and escalation

A merged fix is not yet healed. After the merge, heal waits for the daemon to
run a build whose commit contains the merge commit (`git merge-base
--is-ancestor <merge_sha> <build_sha>`). From then on the defect is healed
when it has not come back for three live ticks and 24 hours. The detector
can still hold failures from its 24-hour window. Recurrence requires evidence
newer than the confirmation of the fixed build. Once verified, the repair stays
in history while the active warning disappears from both the list and the
counts. Replaying earlier failures does not reopen it or count as a dismissal.

If the defect comes back on a build that contains its fix, heal reopens it as
the next occurrence on branch `car/heal/<dedup-key>-o<n+1>` and counts a failed
round. A round also fails when the session does not pass its contract, the
panel does not approve, or the pull request cannot be opened. After three
failed rounds on one key, heal escalates it: it files an issue titled `heal
needs a person: <locator>` on `Parslee-ai/car`, and the state becomes
`escalated`.

If issue filing fails after the repair limit, `car heal status` shows
`car heal run --retry KEY:ROUND`. This requests one more attempt, preserving
the failure count. The request is specific to that round and cannot be reused.
Dismissed detections and filed issues are excluded. Scheduling, budget,
verification and independent review still apply.

## Issues a person hands in

`[[heal.target]]` and `[[heal.org]]` are optional. They name repositories whose
labelled issues a person wants heal to work. Those issues go through the
provenance-tier gate (an issue body is data, never the source of an outcome
contract) and get a pull request only; a person merges it.
`car heal run --item owner/repo#number` runs one such issue now.

## Configuration

Everything is optional. All keys live under `[heal]` in
`<CAR_HOME>/config.toml`:

```toml
[heal]
enabled = true                 # the one off switch
daily_budget_usd = 5           # daily cap on the car:heal meter
# source_checkout = "/absolute/path/to/Parslee-ai/car"
# notification_command = { program = "/absolute/path/notify-agent", args = [] }

# Optional: issues a person hands in. These get a pull request only.
# review_models = ["model-a", "model-b"]
# coder_model = "model-c"
# engine = "native"
# human_label = "needs-human"
# escalate_to = ["github-login"]
# notify = ["lattice-address"]
# [[heal.target]]
# repo = "owner/name"
# label = "heal"
# [[heal.org]]
# owner = "owner"
# roots = ["/absolute/path/to/checkouts"]
# [[heal.azure_devops]]               # a project the idle pull may work
# project = "org/project"
# path = "/absolute/path/to/checkout"  # else its one checkout under the roots
```

An unknown key under `[heal]` is ignored with a config warning. A malformed
`[heal]` section is reported and its keys are ignored, but heal stays on: only
an explicit `enabled = false` turns it off. `heal.status` lists every warning
in `config_warnings`.

Earlier releases configured this feature in other places. `<CAR_HOME>/heal.toml`
is no longer read, and a present file produces a config warning; move its
targets to `[[heal.target]]` / `[[heal.org]]`. The `[selfheal]` section is no
longer read either, and also produces a warning; its `auto_fix`,
`max_concurrent`, `max_per_day` and `max_rounds_per_key` keys have no
replacement (the daily budget and the three-failed-round escalation bound heal
instead), and `notification_command` moved to `[heal]`. The `[unattended]`
section was removed. `CAR_SELFHEAL_INTERVAL_SECS` was removed;
`CAR_HEAL_INTERVAL_SECS` sets the one cadence.

## State

Heal keeps its state under `<CAR_HOME>/heal/`. Every file is owner-private
(0600 on Unix):

| Path | Contents |
|---|---|
| `ledger.jsonl` | Append-only detections, dismissals and repair steps |
| `notifications.jsonl` | Give-up notification incidents and attempts |
| `issues/<dedup-key>.md` | The local issue document for each active detection |
| `issues/<dedup-key>.call.json` | The recovered call and eligibility for a recurring tool failure |
| `worktrees/` | Repair worktrees |
| `heal-pull.json` | Pulled pull requests and their reviewers, held items, and the last pull sweep's status |

One more file sits beside the work-pattern store rather than under `heal/`:
`<CAR_HOME>/work-patterns/heal-outcomes.jsonl`, one line per attempt on a
tracker item (pull request opened, or the gate rejected the work), with
whether it was pulled or handed in, whether it ran on local models only, and
the checkout's root commit and `origin` forge namespace.
`car sessions patterns --share` counts it per repository for an
organization's work-pattern summary, matching root commit and origin
together: a fork in another organization shares the root commit, so an
attempt recorded without an origin counts only where its pull request or
tracker names one of the organization's repositories with that root. A
checkout with no `origin` remote names no organization's repository, so its
attempts count for no organization.

On first start, a daemon from this release copies the older detector's ledger
and notification journal into `<CAR_HOME>/heal/` once, when heal's ledger does
not exist yet; the old directory is not read again.

## Commands

The CLI is a thin client over the daemon's `heal.*` methods, so a running
`car-server` (or CAR Host) is required.

```bash
car heal status
car heal run [--item owner/repo#number]
car heal list [--kind <kind>] [--severity <severity>] [--since <RFC 3339>]
car heal show <dedup-key>
car heal dismiss <dedup-key>
car heal inventory [--refresh] [--json]
car heal triage [--limit N] [--json] [--score <checkout>]
```

- `status` prints the state, the one reason, the cadence, the budget, the
  checkout, the picked coder and panel, the work on each key, and the last
  pull sweep (see "Idle-driven pull").
- `run` runs one tick now. With `--item`, it runs that one handed-in issue
  instead.
- `list` prints active detections with their route and, for a recurring tool
  failure, its eligibility and recovered call.
- `show` prints one detection's local issue document.
- `dismiss` stops heal from listing or repairing a key without deleting its
  history.
- `inventory` and `triage` are the exceptions to the thin-client rule: they
  run in the CLI's own process (see "Intake inventory" and "Re-triage" below).

`car info --json` carries the same summary under `heal`, or
`heal_unavailable_reason` when the daemon cannot answer. The JSON-RPC methods
are `heal.status`, `heal.run`, `heal.detections` and `heal.dismiss`
([protocol reference](websocket-protocol/heal.md)).

## Intake inventory

`car heal inventory` lists every open item on your forges and says why each
one is or is not Ready for an agent. It is read-only and runs in the CLI's own
process, with no daemon: it reads GitHub with your `gh` login and Azure DevOps
with your `az` login, and keeps the latest result in
`<CAR_HOME>/work-patterns/inventory.json`. On Azure DevOps an `az login`
without a subscription works, and so does a personal access token in
`AZURE_DEVOPS_EXT_PAT`: when `az rest` has no `az login` session, the REST
reads send that token directly to `https://dev.azure.com/`. A token saved
with `az devops login` is kept by the Azure CLI and cannot be read.

Who "you" are is asked of each Azure DevOps organization
(`_apis/connectionData`, the authenticated user's account), so an
organization's items are judged by the account that organization names. When
an organization cannot say, its items are still listed, none of them counts as
yours (so your pull requests there read `others_pr`), and a warning names the
organization and the reason.

GitHub is read with `gh`'s own login (or a token already in the
environment); CAR's secret store is never consulted, so an unattended refresh
cannot reach the Keychain.

```bash
car heal inventory            # the saved inventory (reads the forges if there is none)
car heal inventory --refresh  # read the forges again
car heal inventory --json     # the whole inventory as JSON
```

It reads the same sources heal does. On GitHub that is each
`[[heal.target]]`'s repository and every unarchived repository your login can
push to under each `[[heal.org]]` owner. On Azure DevOps it is every project in
each organization that a checkout under the `roots` points into. Repositories
and projects with no checkout are read too, and their items are reported as
`no_checkout`. A `[[heal.target]]` checkout counts only while its directory
exists, is a git worktree, and has an `origin` naming the target's repository
(or its `fix_repo`); one that was moved, deleted or points elsewhere does not. A clone of
a repository you cannot push to is not read.

Each issue, work item and pull request gets exactly one reason code. The first
rule that applies decides it:

| Code | Meaning |
|---|---|
| `no_checkout` | No checkout of its repository or project on this machine |
| `assigned_to_other` | Assigned, and not to you |
| `in_review_or_deployed` | Azure DevOps state other than New, Approved, To Do, Reopened or Active |
| `needs_breakdown` | An Azure DevOps Epic or Feature |
| `public_author` | Its author may not seed a heal session: a GitHub author without write, maintain, triage or admin permission on the repository, or any item in a public Azure DevOps project |
| `needs_decision` | Labelled or tagged `question`, `discussion`, `design`, `decision`, `needs-decision`, `blocked`, `wontfix` or the human label (`needs-human`) |
| `in_flight_by_author` | Someone other than you updated it in the last 3 days |
| `thin_spec` | Under 100 characters of description plus acceptance criteria (Azure DevOps markup removed) |
| `ready` | None of the above |
| `others_pr` | A pull request someone else opened |
| `pr_followup` | Your pull request, with failing checks, conflicts, or changes requested (on Azure DevOps a reviewer voted -5 or -10) |
| `pr_checks_unknown` | Your Azure DevOps pull request otherwise: its listing carries no build or policy status, and reading it would cost a call per pull request, so it may be failing or waiting on review |
| `pr_waiting` | Your GitHub pull request, otherwise |

`ready` says the forges give no reason an agent could not start on the item.
It does not read the org board, so an item can be `ready` while another
session holds it there. Whatever starts work from the inventory must claim the
item on the board first; the board grants one owner at a time, so the claim is
the check, and a refused claim means the item is not Ready.

Every listing asks for a fixed number of rows: 5,000 issues and 5,000 pull
requests per GitHub repository, and 1,000 projects per organization and 1,000
pull requests per project on Azure DevOps. A listing that comes back full is
reported as possibly cut short (in that source's error, or as a warning for a
project list), and the rows it did return are kept. Work items the WIQL query
listed but the batch call did not return are counted in the project's error.
When an organization's project list cannot be read, only its checked-out
projects are read, and because their visibility is then unknown they are
treated as public: no titles, and every work item `public_author`.

The inventory keeps logins, numbers, states and reasons for every item. It
keeps a title only when its author may seed a session: a GitHub author with
write, maintain, triage or admin permission on the repository, or any author in
a private Azure DevOps project. It never keeps a body, only its length.

## Re-triage

`car heal triage` asks whether each item intake left `ready`, `thin_spec` or
`needs_breakdown` is still worth an agent's time, and records one verdict per
item in `<CAR_HOME>/work-patterns/triage.jsonl`:

| Verdict | Meaning |
|---|---|
| `still_real` | It still applies to the code, and one coding session could do it |
| `already_fixed` | The facts show it was done |
| `not_code` | Not a change to the repository's code |
| `needs_spec` | Too vague to start without asking someone |
| `too_big` | Needs splitting into several pieces of work first |

```bash
car heal triage                     # up to 25 items not triaged since they last changed
car heal triage --limit 100 --json  # more, and the records as JSON
car heal triage --score ~/git/acme  # score against that repository's closed issues
```

It reads the saved inventory (run `car heal inventory` first) and, for each
item, gathers facts before any model sees it, all read-only:

- whether each file path and code symbol the title and body name exists on
  the checkout's default branch (`origin/HEAD`, else `origin/main` or
  `origin/master`, as of the last fetch: nothing is fetched);
- which commits on that branch since the item was opened reference it (`#N`,
  `repo#N`, `owner/repo#N`, or `AB#N` on Azure DevOps), and whether one says
  it fixes or closes it;
- whether a pull request linked to close it has merged (GitHub's
  closing references; Azure DevOps pull request links, each read in the
  project the link names).

A fact that could not be read is said to be unknown, never recorded as its
negative: a linked pull request the forge does not answer for is "could not be
checked", not "has not merged", and a path or symbol no search could look up
is neither found nor missing. A failed symbol search is recorded without the
symbol, so a public author's word never reaches the facts through an error
message.

Then the best installed local model, picked the way heal picks its local
models (fits the allocation once idle models are evicted, enough context,
highest measured quality), reads the item as untrusted data together with the
numbered facts and answers one JSON object: a verdict, a confidence from 0 to
1, and the ids of the facts it rests on. It has no tools. What is kept as
evidence is the text of the cited facts, never the model's own words. An
answer that names no known verdict, cites no fact or cites one that does not
exist, or comes back from any model other than the local one it was pinned to,
is recorded as failed, and the item is triaged again next time.

Triage refuses to run when no local model is installed; it never falls back to
a paid model. The model call goes through the daemon's `infer` method, so the
daemon must be reachable (it is started if it is not running).

An item whose author may not seed a heal session (in practice an Epic or
Feature in a public Azure DevOps project) never reaches a model: it gets a
verdict from the facts alone, and its facts count the paths and symbols it
names rather than naming them.

An item is triaged again only when the forge says it changed after the version
its latest verdict read, or when that attempt failed. Items never triaged or
changed since come first; retries of a failed attempt on an unchanged item
come after them, the longest-waiting first, so an item that fails on every run
cannot keep `--limit` from reaching new work.

`--score <checkout>` runs the same triage over a sample of closed issues of
the GitHub repository the checkout's origin points at, and writes nothing.
An issue closed by exactly one merged pull request with no comment from a
person should have been `still_real`; one closed as completed with no pull
request closing it should have been `already_fixed`. Each is triaged as of
before it closed: just before its pull request merged, or the default branch
when it closed, and its facts name only the branch and commit, as a live
triage's do, never how it ended. Neither class is shown a linked pull request,
since only the `still_real` class has one and the fact alone would give the
answer away.
Issues whose author may not seed a heal session are left out, since intake
never passes them to triage. The report gives
the agreement, the agreement of model verdicts alone, the majority-class
baseline and the confusion between the two. The body is read as it is today,
so an edit made after the close can still give the answer away.

## Idle-driven pull

Heal also takes work nobody labelled, when there is room for it. On every
tick that has handed-in targets, after the labelled sweep, it pulls at most
one item that:

- `car heal inventory` classed `ready`, an issue or an Azure DevOps work
  item, in an inventory at most 24 hours old;
- `car heal triage` last judged `still_real` at confidence 0.8 or more, in a
  verdict that read the same version the inventory holds;
- was filed by an author whose provenance tier may seed a session.

Every other rule of a handed-in item still applies: the tier is resolved live
before a session starts, the target must be writable, and an item that is
claimed, waiting out a backoff, covered by an open pull request, labelled for a
person or escalated to one is skipped. The item gets a pull request and is
never merged. Pulled work runs on local models only: the coder, the review
panel and the session's auditor (the panel's first seat), on the native coding
loop. When no local coder and panel fit, heal pulls nothing and says so. A
tick considers at most the 10 least recently updated admitted items of each
repository or project, since it re-reads each from the forge first.

**Room.** Heal pulls only while the capacity sampler rates the machine
`plenty`, and fewer of your coding sessions were working in the 10 minutes
before the work-pattern store was last collected than the machine has agent
slots (one per 6 cores, at least one). The daemon does not collect the store;
`car sessions patterns` does. A store collected more than 30 minutes ago, or
none at all, is no room, and so is a missing capacity sample.

**The board.** Before it starts an item, heal writes a `work` item in
`in_progress` on the board of the repository's work context, titled
`self-heal: <key>`, with the item's key (`owner/repo#N` or `org/project#N`) in
`refs.tickets`. That is the organization the repository declares in
`.car/config.toml`, or your personal board when it declares none. On an
organization's shared board the item is also claimed. Heal skips the item
when another open, not stale, board item already carries the full key, or
carries its bare number (`#N`, `N` or `AB#N`) in the same board project (the
last segment of the repository or project). After writing, it reads the board
again, and of two items racing for one ref the older keeps it. When the work
ends, the board item moves to `review` with the pull request in `refs.pr`, or
to `abandoned` with the reason. A board item a stopped daemon left
`in_progress` is moved to `abandoned` by the next pull sweep once its local
claim has expired. A board that cannot be read or written holds the item.

**Review budget.** The pull request asks one reviewer: the item's author when a
maintainer filed it, otherwise the first person in `[heal] escalate_to` with
budget left. A reviewer is sent at most as many pulled pull requests a day as
they reviewed per day over the last 14 days, rounded up (none if they
reviewed none). On GitHub the count is the pull requests they reviewed and did
not author, updated in the window (`reviewed-by:` search). On Azure DevOps it
is the pull requests in the item's project on which they voted, created or
closed in the window. A count that cannot be read holds the item. Every hold
is recorded with its reason.

**Azure DevOps.** Only a project a person named in `[[heal.azure_devops]]`
(`project = "org/project"`) is worked; a checkout found under the
`[[heal.org]]` roots is not a hand-in, and an admitted work item of any other
project is listed in `unplaced` once per project, with its count. A work
item is worked from the `path` its entry names, or else from the single
checkout of its project under the `[[heal.org]]` roots. A project with several
checked-out repositories and no `path` is not worked, because a work item does
not say which repository it changes. Naming a project also enables the loop by
itself. Before a work item is selected, its `ArtifactLink` relations are read:
a linked pull request that is active, in any project, or whose status cannot
be read, covers it, as does an active pull request of the project whose title
names `#N`. The work item is re-read before the session, and the project's visibility decides its tier
(private: maintainer; otherwise public, which never seeds a session). The pull
request opens through the Azure DevOps forge client and mentions the work
item as `#N` in its description. A pulled item that fails posts nothing on its tracker. After two
failed attempts it is handed to a person with a comment (on GitHub also the
human label and the `escalate_to` assignees), and no frontier run is offered.

A target whose listing fails starts nothing, so the sweep goes on to the next
one. A pulled item whose session could not be seeded backs off like any failed
attempt. When a pulled item cannot start because of this machine's
configuration (no coder the routing rules allow), pulling stops for an hour
and the status says why, because every other item would fail the same way.

`car heal status` shows the last pull sweep: whether there was room and why,
the budget of each reviewer it read, each held item with its reason, and
admitted items with no checkout to work from.

When `heal-pull.json` is there but cannot be read (damaged, or written by a
newer CAR), heal leaves it as it is and pulls no new work. `car heal status`
names the file and why. Handed-in issues, repairs and work already under way go
on. Pulling starts again at the next sweep after the file is repaired or CAR is
updated. Moving the file away starts a new record, which forgets how many pull
requests each reviewer was sent that day. A missing file starts a new record
unless a save is in progress or was interrupted.

During replacement Heal keeps the previous file in `.heal-pull.saving` and
checks its contents against what it read at the start of the save. A file
that arrived in the meantime takes precedence. If a second file arrives
during recovery, Heal keeps both and stops new automatic pulls. If
`car heal status` keeps naming this directory after a restart, stop Heal and
preserve both copies. Check the history in the directory and the main file,
restore the intended `heal-pull.json` in the state directory, then move the
recovery directory aside before resuming.

## Deterministic detectors

The daemon runs seven pure detectors over its own evidence every tick:
`metrics_alerts.v1`, `agent_gave_up.v1`, `agent_log_errors.v1`,
`agent_protocol_skew.v1`, `recurring_tool_failure.v1`, `capability_miss.v1`,
and `scheduler.v1`. An eighth, `flaky_test.v1`, runs when the merge queue drops
a heal pull request (see "How a repair round behaves"): one `flaky_test`
detection per test name. There is no model in the detection path.

`recurring_tool_failure.v1` needs three failures of one tool with one error
class across two runs. It reads a rolling 24-hour window, not only the
events since the last tick: each tick's `ActionFailed` events (and the
`ProposalReceived` events their calls are reconstructed from) are held for 24
hours, so failures spread over several ticks group. The journals under
`<journal dir>/*.jsonl` of sessions no longer connected, touched since the last
tick, are read too, so a failure in a short-lived session counts (car#6655).
A journal that can't be read is logged as a warning on the `car::heal` target,
naming the file and the error, and retried every tick until it reads or falls
out of the 24-hour window, however long ago it was last written (car#6671).
A failure always counts on the tick that brings it, whatever its timestamp;
from the next tick on, it is dropped once it is more than 24 hours old.
The window lives in memory: a daemon restart starts it again.

`scheduler.v1` watches the scheduled-task health check `car doctor` prints, on
every tick: one `scheduled_task_problem` detection per task and problem
(`failing`, `overdue`, `orphaned`, `not_recorded`, `no_backend`,
`dream_detached`, `unreadable`). A task whose last three or more finished runs
all failed is `failing` and critical (a task that runs on time and fails is not
overdue); the rest are warnings. A dream loop detached from the user's memory
records every pass failed by design (car#3495), so it is reported as
`dream_detached` only, never also as `failing`. When a later tick no longer
finds the problem, the detection is recorded resolved, and if it comes back it
is a new `occurrence` under the same key, reported again even if the last one
was dismissed. A tick that cannot read the task store records nothing for the
scheduler, so a read error never looks like a recovery (car#4414).

### Recovering a supervised agent

Open **Agents**, select the affected agent and read **Right now**. Use
**Process settings** under Settings → Agents to correct a command or folder.
**Run CAR Heal** requests a system-wide tick with the configured repair budget.
A tick can resume a service when its missing program or folder returns, even
when the forge is unavailable. This applies to auto-start services with a
restart policy and a positive restart budget. It excludes workers, orchestrators,
outside agents and explicitly stopped processes. Heal never creates an empty
replacement for a missing data folder.

A later owner snapshot must show the process running or stopped, or the
registration removed, before the terminal alert clears. A restart storm can
still keep it open. **Clear and keep stopped** only clears a failed process that has
ended. The daemon refuses a stale click if the process has restarted.
**Dismiss process alert for this session** keeps the report visible and
removes it from the issue count until the report changes or CarHost closes.
**Dismiss work issue** acknowledges one saved result without deleting
history or marking it successful. A later failure raises a new alert.
`car heal dismiss <key>` suppresses repair for the current incident. A
confirmed recovery rearms the detector.

`agent_protocol_skew.v1` reads the handshake the daemon recorded for each
supervised agent: a refused handshake (the agent's client shares no
wire-protocol version with the daemon) is critical, and an agent that connected
on an older protocol version or a different package build is a warning
(car-releases#104).

`agent_log_errors.v1` closes two supervisor blind spots:

- **Healthy-but-erroring:** the process remains `running`, but its bounded
  activity-log tail repeats the same genuine error signature. A line is an error
  only when it carries an `ERROR`, `FATAL`, or `CRITICAL` level token or is a
  traceback header. INFO/WARN/unlevelled lines remain routine even when they say
  "failed". Signatures normalize timestamps, UUIDs, long hex ids, numbers, and
  whitespace before counting.
- **Silently idle:** the process remains `running`, but its newest write to
  either stdout or stderr is older than the configured threshold. Both streams
  count: Python's `logging` and `car do --serve` write only to stderr.
  Deduplication uses only the monotone `hour` / `day` / `week` / `month` age
  bucket, never a raw minute count or tick time. A measured zero bytes on both
  stdout and stderr is listed by the supervisor but produces no detection
  because no activity was observed.

The detector core (the `car-selfheal` crate) reads none of this itself. The
daemon supplies bounded tails, stream sizes, and activity metadata explicitly
on each supervisor snapshot.

Detection is ledger-first. A detection is appended to `ledger.jsonl` when it is
first seen and again only when something other than its observation timestamps
changes, so an unchanged signal adds no row however long it stays active;
`heal.detections` still reports its `last_observed_at` as the latest tick that
saw it. A metric alert's evidence is its message, which carries the measured
value, so a cost or error-rate alert whose value moves between ticks is a
changed signal and is appended each time it moves. Dismissals and repair steps
are append-only records too; history is not deleted.

Agent-health, metric and scheduler kinds are detected and reported but not
repaired: they describe other programs, spend or load, which a change to CAR's
source cannot fix.

## Reconstructed calls

For each active `recurring_tool_failure`, the daemon matches the detection's
failure provenance to an `ActionFailed`, then joins that event's `proposal_id`
and `action_id` to `ProposalReceived.data.proposal` in the same journal. This
recovers the accepted tool name and exact parameter object without putting raw
parameters on outcome events.

The recovered params are serialized as JSON and passed through
`car_selfheal::Redactor`. The detection's `eligible` field is true only when
the failed event says `tool_source: "builtin"`, the tool is not the
side-effecting `delegate_gui`, the call was recovered, and redaction changed no
bytes. A secret-shaped value makes the key ineligible and `reconstructed_call`
is omitted, so the ledger and derived files never gain another raw-secret copy.
Safe recovered calls are exposed as `{ tool, params }` and written to the
`issues/<dedup-key>.call.json` sidecar, whose path `heal.detections` returns as
`reconstructed_call_path`. Other detector kinds omit all three
reconstructed-call fields.

## Consuming local issues

Each active detection on a machine with a valid source checkout gets one
owner-private local issue document, `<CAR_HOME>/heal/issues/<dedup-key>.md`.
Recurrence updates the same document. The document is evidence: it is never
committed or uploaded. Heal acts on detections itself, so a consumer is
optional; one that wants to track detections in its own backlog can read these
documents or poll `heal.detections`.

The labels and section headings below are exact and case-sensitive; text in
angle brackets represents the rendered value. A change to these names or their
meaning is a consumer-contract change and must update this document in the same
release.

```text
# CAR self-heal detection: <locator>

Trust-Tier: trusted
Dedup-Key: <SHA-256 dedup key>
Detector-ID: <detector id>
Severity: <severity>
Route: local
Repair-Eligible: <true, false, or not-applicable>
Repair-Ineligible-Reason: <reason, or (none)>
Occurrence-Count: <count>
First-Observed: <RFC 3339 timestamp>
Last-Observed: <RFC 3339 timestamp>

## Provenance

- CAR-Version: <version>
- Platform: <operating system>/<architecture>
- Event-IDs: <comma-separated values or (none)>
- Run-IDs: <comma-separated values or (none)>
- Evidence-Paths: <comma-separated values or (none)>

## REDACTED Evidence Excerpt

- <redacted excerpt, or (none)>

## Repro Hints

- Re-run `heal.run` and correlate the detector identity and provenance above.
- Inspect the named local CAR evidence source; do not send it off-machine.
```

A consumer should key on `Dedup-Key`, follow `next_offset` when paging
`heal.detections`, and remember processed keys: `car heal dismiss <key>` (or
`heal.dismiss` with `{ "dedup_key": "<key>" }`) suppresses a key from active
results and later ticks but deletes neither its ledger history nor its
document.

## Relationship to car-tank

The external `car-tank` agent's daemon-adjacent signal sources are covered by
CAR's in-daemon deterministic detection. Its repository-side sources (open
issues, CI, parity checks, and benchmark artifacts) remain the responsibility of
whoever runs the repository backlog. Tank's LLM judge is not part of this path:
its calibration record at `../car-tank/docs/calibration-probe-2026-08-11.md`
reports a failed probe, and CAR's design requires deterministic detection.
Stopping the external Tank process is an operator decision (`car stop
car-tank`); CAR does not change its configuration or stop it.

## Notify an operator when a supervised agent gives up

Add this optional setting to `<CAR_HOME>/config.toml` and restart the daemon:

```toml
[heal]
notification_command = { program = "/absolute/path/notify-agent", args = [] }
```

Leaving `notification_command` unset is always correct: notifications are
optional, and with no setting, no notification process starts. A malformed
setting is reported and refuses delivery while detection continues. The setting
permits only a program and arguments; it has no credential or environment
field. The sender owns its credentials independently of CAR. Notifications are
sent from the heal tick, so `[heal] enabled = false` stops them too.

Notification warnings go to the daemon's stderr, subject to its `RUST_LOG`
filter. For a foreground daemon, read that terminal; for a service, read its
stderr capture. When macOS CarHost launches the daemon, it also saves stderr to
`<CAR_HOME>/logs/car-server.stderr.log` (with one rotated `.1` file).

When an agent gives up, the next tick sends one JSON object on stdin, then
closes stdin (EOF). Its only `kind` is `agent_gave_up` and its only `severity`
is `critical`:

```json
{
  "agent_id": "nightly-agent",
  "kind": "agent_gave_up",
  "severity": "critical",
  "first_observed_at": "2026-11-03T12:00:00Z",
  "last_observed_at": "2026-11-03T12:00:00Z",
  "car_version": "0.60.0",
  "exit_code": 17,
  "restart_count": 2
}
```

Exit code may be null when unavailable. Evidence text has been removed: no
stderr, stdout or other agent-written text is sent, regardless of secret length
or shape. Only allowlisted structured facts are sent, including when reading a
legacy pending incident. CAR does not need to read `<CAR_HOME>/env` or resolve
a credential for this payload. The command starts with a cleared environment
and minimal platform baseline.

A 30-second limit bounds a command that has not exited. The direct child's exit
code 0 marks delivery successful, even if a descendant holds stdout/stderr
open. After exit CAR allows a brief final drain, closes the pipes and cleans up
remaining owned descendants. It drains concurrently while retaining at most
16 KiB per stream. All sends in one tick share a 60-second total budget. A
sender still has its own 30-second limit, shortened when less tick budget
remains. CAR rotates the next starting agent after the last attempted sender,
so deferred agents get a fair turn on the next tick. Skipped sends are recorded
as `tick_budget_deferred` with `sent: false`; no sender was started for those
rows. The tick then continues with repair. The sender should exit 0 only after
its destination accepts the event.

Notification state is in `<CAR_HOME>/heal/notifications.jsonl`, separate from
`ledger.jsonl`. Observation, recovery, retirement and attempt rows are private.
Attempts include only the sender's own output tail (at most 4096 bytes), exit
result and failure class. Each failure class adds at most one attempt row per
incident, even if exit codes alternate or the sender prints a different tail
each time. A new incident always records its first failure; every failed
attempt still logs a warning. Failed deliveries retry on later ticks. An unsent
give-up survives a restart only if `notifications.jsonl` can be written. With a
writable journal, retries continue after restart even when the original agent
is stopped and `auto_start` is false. If that path is unusable (a directory, a
symlink, or a read-only file), the daemon warns and keeps ticking, but it
cannot remember across a restart what it failed to send. A notification journal
append failure logs a warning and does not fail the tick or skip other agents.
CAR retains the row in memory, including a successful delivery, so a lost sent
row does not cause a resend every tick in that daemon life. Success stops
retries. A crash after delivery but before persisting the sent mark may cause a
duplicate; senders can deduplicate downstream.

Within one daemon life, after that daemon observed the give-up, a tick seeing
Running, Backoff or Stopped rearms the next give-up. Immediately after daemon
boot, Stopped alone is not recovery; CAR needs proof of execution, such as
Running or a newly observed exit code. Recovery and give-up entirely between
ticks remain one incident. A never-Errored agent merely climbing restarts does
not notify. Removed agents retire pending incidents, so re-adding the id does
not deliver an obsolete event.

Torn, garbage and unknown-kind notification rows are skipped with a warning
naming `notifications.jsonl` and their line number. Such rows never establish
successful sending; valid retained incident rows remain eligible for retry. A
torn final row is separated before the next append.

### Webhook sender with sender-owned credentials

Install this executable as `/absolute/path/notify-agent`:

```sh
#!/bin/sh
exec /usr/bin/curl --fail --silent --show-error \
  --config /absolute/private/webhook.curl \
  --header 'Content-Type: application/json' --data-binary @-
```

The sender-owned `/absolute/private/webhook.curl` has mode 600 and curl's
syntax:

```text
url = "https://example.invalid/agent-notifications"
header = "Authorization: Bearer REPLACE_WITH_SENDER_OWNED_TOKEN"
```

Provision that file independently. CAR receives only its path in the sender
script; CAR neither reads nor supplies that credential. The default cadence is
900 seconds; `CAR_HEAL_INTERVAL_SECS` shortens it for isolated development
proofs.

### Offline preflight on macOS

The native macOS sandbox can block the verifier's process and open-file checks.
If both the base and the patch fail there, use a locally built image for the
preflight. Build it from a trusted checkout of main with a local Docker engine.

```sh
docker build -t car-heal-preflight:local - < scripts/heal-preflight.Dockerfile
mkdir -p "${CAR_HOME:-$HOME/.car}/heal"
docker image inspect --format '{{.Id}}' car-heal-preflight:local > "${CAR_HOME:-$HOME/.car}/heal/preflight-image"
car heal run
```

The daemon reads this image ID on each delivery attempt. Remove the pin to
return to native checks. Only the preflight uses this container. The daemon
sends the base history, candidate tree and private Cargo registry cache over
stdin to a non-root container with its own process table, no host mounts,
no network and no image pulls. It checks the tree ID before running the
repository's offline preflight. If the repair fails, CAR checks the original
source in a fresh container. A failure on both keeps the approval for retry.
If only the approved repair fails offline preflight, Heal gives it one more
full check on a later tick. It reuses the panel decision and publishes only
after the checks pass. A second failure counts against the repair limit.
Dismissing the detection stops this automatic recheck.

For a recurring builtin tool call, delivery adds a release note named for
the reviewed commit when the patch lacks one. The merge check permits only
the exact generated text and regular file mode at that path.

A deferred delivery can use a newer main commit if it descends from the
reviewed base, merges cleanly, and the old and new blob IDs, file modes and
paths of every reviewed change still match. This lets fixes to the preflight
itself reach waiting repairs. Initial delivery stays on the original base.

{% endraw %}
