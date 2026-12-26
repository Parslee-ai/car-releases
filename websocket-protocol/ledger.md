{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### ledger

The owner's decision ledger, stored in the same device oplog as assistant action
records. All methods except `ledger.undo_report` require host-management
authority, including grades; a supervised agent cannot grade itself or override
its class. `ledger.undo_report` is the one agent method: the agent that owns an
entry reports how an Undo it was handed went. The one other caller
is the owner's signed-in dashboard (`car ui`), which may call `ledger.list`,
`ledger.classes.list`, `ledger.rung_changes.list` and `ledger.grade`: the
methods its decision-ledger feed, one-click grades and autonomy view use. Its
grades must carry `source: "dashboard"`, and it cannot settle an undo
(`undo_resolution`). Node and Python use
the generated `HostClient` methods (`ledgerList` / `ledger_list`, etc.); Swift
and Kotlin use the host-management daemon bridge.

Rungs, ordered from most to least autonomy: `out_loop` (act, count), `near_loop`
(act, offer for grading and undo), `draft` (owner sends), `ask_first` (owner
decides). A new class starts at `near_loop`, or at an explicitly declared
`starting_rung: draft` or `starting_rung: ask_first`; `out_loop` is never a
starting rung. Wrong drops one rung; promotion
requires owner-configured pass-rate bars, a clean streak, and enough tap cases.
Without evaluated bars, promotion is disabled.
A class with `no_rungs: true` is never moved by a grade on its own entries:
Good, Wrong and Undo are still recorded and counted, and a Wrong or Undo still
becomes a classifier case, but the class keeps its rung, including a rung an
owner override (`ledger.class.override`) set above its family cap. An owner
override still moves it, and the `succeeds` family cap still applies when
another class in its family moves. The field is omitted on a class without it;
a put that leaves it out keeps the stored value, and `false` clears it. Class scope and paid-spend fields
are shared policy data for later classifier/enforcement consumers; they do not
replace existing tool permissions, grants, or spend gates.

**Test records.** Class ids that start with `test:` are a reserved test
namespace, for live tests that write to a daemon other agents also read.
Nothing stops a test from writing there, and nothing is deleted: test records
are kept apart, not removed. `ledger.list`, `ledger.classes.list` and
`ledger.rung_changes.list` leave out every `test:` class and its entries and
rung changes unless the call passes `include_test: true` or names a `test:`
class in `class_id`, so the dashboard's feed, standup numbers and autonomy view
never count them. A `test:` class and an ordinary class cannot succeed one
another (`ledger.class.put` refuses it), so a test grade never moves an
ordinary class's rung or counters. Persisted legacy cross-namespace `succeeds`
edges written by older builds are quarantined during ledger reconstruction (and
never traversed by lineage lookups), and any test-derived rungs, counters, or
cross-namespace lineage changes on ordinary classes are reconciled against their
remaining same-namespace decisions while retaining all stored classes, entries,
grades, and valid same-namespace predecessors. A Wrong or Undo on a test entry still
records its classifier case, which `ledger.get` returns, but adds no memory
fact. `ledger.get`, `ledger.grade` and the other methods by id treat test
entries like any other. Mark a test write by choosing a class such as
`test:<suite>`; an agent's default class `agent:<owner>` is never a test class.

A `LedgerEntry` requires `id`, one-line `what` and `why`, `class_id`,
`deciding_rung`, `evidence_link`, `undo`, `actor`, `bead_id`, `created_at`,
`version`, `grade_state`, `note`, `dispatch_state`, and `provider_message_id`.
Additive `graph_fact_ids:string[]` names the exact curated facts a compiled precedent carries.
Additive `undo_status` appears once an Undo is accepted and handed over, and is
omitted otherwise: `{state: "requested", owner}`, `{state: "undone", evidence}`
(`evidence` may be null), `{state: "undo_failed", reason}`, or
`{state: "settled", resolution}`. A put cannot set it.
Nullable fields use JSON null. `undo` is either the exact string
`"cannot be undone"` or `{tool, params, timeout_ms}`. The body assigns time,
rung, initial version 1, ungraded state, and pending dispatch; callers cannot
supply history or an already-completed entry.

A class has `id`, `name`, `rung`, `allowed_tools`, `denied_tools`,
`data_scope_tags`, `recipient_scope`, `stance` (`as_<role>_openly` or
`as_<role>_no_disclosure`), nullable `paid_spend_cap` (USD millionths), nullable
`pass_rate_bars` (map keyed by rung, with `min_tap_cases`, `min_clean_streak`,
`pass_rate`), `tap_graded_case_count`, `clean_streak_length`, and nullable
`last_mover`, plus optional `approval_rules:string[]`, `report_format:string`,
and `skill_ids:string[]` for the brief compiler. Optional
`standup_reports: "stored"|"learned"|"source_health"` marks a class whose
entries the owner's standup reports as records rather than decisions (the
assistant's `standup.reports`); it is omitted on a decision class and on every
class stored before the field existed. Any other value is refused with
`invalid class: unknown variant ...`. Put replaces it with what the caller
sends, like the other policy fields. The dashboard's standup numbers read it
from `ledger.classes.list` and from nothing else: every entry in a class that
carries it is a record, left out of handled, needed and the out-of-the-loop
share, and from agents working now. Optional
`standup_agents: "actor"|"none"` (the assistant's `standup.agents`) marks a
class, usually a record class, whose entries put their actor in agents working
now: a session's own activity, such as a tool call, a question asked, a
check-in or a handoff. A class put without it, and every class stored before
the field existed, carries no `standup_agents`; one put with `"none"` keeps
`"standup_agents": "none"`. Both mean none, and any other value is refused. Agents working now
counts an actor with an entry in the last hour that is a counted decision or
sits in a class marked `actor`; bookkeeping records count nowhere. Configuration through put preserves the existing rung and counters.
Creation records `{creation: class_id}` in `last_mover` and rung history, with
no owner override. Grades, owner overrides and recorded lineage caps can change
a rung. Promotion reads the TARGET rung's `pass_rate_bars[target]`, never the
departing rung's bar. The target's tap minimum, clean-streak minimum and weighted
pass rate must all be met; a missing target bar disables that promotion.

The role starts with a lowercase ASCII letter and contains up to 64 lowercase
ASCII letters, digits and hyphens. Automatically created classes use
`as_assistant_openly`. Explicit names survive ledger replay unchanged. Stance
describes a class. It never authorizes impersonation, dispatch or tool access.

The dashboard counts an entry named `<actor>-registry:<class_id>` as a
registration only when both parts match the record. It strips the optional
`agent:` prefix from the actor for this comparison. A trailing
`[<role>-rung: reason]` in the decision's rationale marks owner involvement
for the report. Neither convention changes the actual rung or permissions.

#### `ledger.put`

**Params:** `{ entry?: LedgerEntry, class?: DecisionClass, expected_class_rung?: "out_loop"|"near_loop"|"draft"|"ask_first" }`.

At least one of `entry` and `class` is required. A class alone returns the configured class without a registration entry. `expected_class_rung` is checked under the write mutex against the current class rung; stale writes are refused.

Creates an immutable decision description. Duplicate entry ids are refused.
Optional owner-authored class configuration initializes the policy or updates its
thresholds without changing its rung. Returns the stored entry. Each ledger
mutation crosses the oplog's fsync barrier before returning success.

#### `ledger.get`

**Params:** `{ id: string }`.

Returns `{entry: LedgerEntry|null, grades: GradeRecord[], classifier_case: object|null}`.
Grades include their request, accepted time, weight, and nullable `undo_result`.

#### `ledger.list`

**Params:** `{ class_id?: string, since?: number, until?: number, grade_state?: string, actor?: string, include_test?: boolean }`.

Returns entries filtered by class (including all recursive predecessors), inclusive Unix-millisecond time bounds,
`ungraded|good_tap|good_silence|wrong|undone`, and `actor`. `actor` matches the entry's `actor` exactly, as recorded
(`reader` and `agent:reader` are different actors). Entries in `test:` classes are left out unless `include_test` is
true or `class_id` names a `test:` class (see Test records above). It only narrows the entries the caller could already read: an actor
with no entries returns `[]`, and an empty or absent `actor` applies no actor filter. Only completed entries age; refused, pending, dispatched and indeterminate entries never earn silence Good. Reads apply seven-day aging using
the body's clock. A silence Good weighs 1 versus 4 for a tap Good, does not add
a tap-graded case, and does extend the class's clean streak by one. Silence
never satisfies the target rung's tap minimum and cannot itself promote a
class. A later tap can promote once all target thresholds are met. Tapping a
silence-graded entry adds one tap case without counting that decision twice in
the clean streak.

#### `ledger.grade`

**Params:** `{ grade: { entry_id: string, entry_version_seen: number, operation_id: string, kind: "good"|"wrong"|"undo", note?: string|null, source: "phone"|"dashboard"|"import" }, undo_resolution?: string }`.

Returns `{entry, accepted}`. Exact operation retries are no-ops (`accepted:false`);
reusing an operation id for a different grade is refused. Stale versions are
refused. Wrong and Undo are final: Good never revives them. Every accepted grade
moves autonomy at most once. Internal `silence` grades cannot be submitted.

Every accepted grade is announced to the entry's owner as one `host.event` of
kind `ledger.graded`, with `agent_id` set to the entry's `actor` (an `agent:`
prefix removed) and payload `{entry_id, entry_version, operation_id, grade:
"good"|"wrong"|"undo", source: "phone"|"dashboard"|"import", via:
"host"|"dashboard", note, at}`. `source` is the surface the grade names, `via`
is the connection that submitted it, and `at` is the Unix-millisecond time the
grade was recorded. An agent-scoped `host.subscribe` receives only grades on its
own entries, so the owner can react at once instead of sweeping `ledger.list`.
A retry that is not accepted announces nothing; a later grade with a new
`operation_id` (Good, then Wrong) announces again. An Undo announces its grade
before the `ledger.undo_requested` handover below. Seven-day silence Goods are
not submitted through `ledger.grade` and are not announced (car#7395).

Undo is accepted only for an entry whose `dispatch_state` is `dispatched`,
`completed` or `indeterminate`: the action may have reached someone. On a
`pending` or `failed` entry it is refused with `Undo refused: this action was
never sent, so there is nothing to take back; grade it Wrong instead`, and
nothing is recorded; Wrong stays available.

Undo commits Wrong, its rung drop, classifier case and replayable memory fact.
The daemon never runs the stored compensation itself: the entry's `actor` owns
that tool and runs it under its own guards. CAR hands it over as one
`host.event` of kind `ledger.undo_requested`, with `agent_id` set to the actor
(an `agent:` prefix removed) and payload `{entry_id, entry_version,
operation_id, undo: {tool, params, timeout_ms}}`. An agent-scoped
`host.subscribe` receives only its own, and any entry still in
`undo_status: {state: "requested", owner}` is durably redelivered as
`ledger.undo_requested` (both in the `host.subscribe` snapshot's `events` and
as a `host.event` notification to the owning agent) whenever that agent
connects and subscribes, across disconnects, event-ring evictions and daemon
restarts, until reported via `ledger.undo_report` or settled by the owner. If
the durable ledger exists and cannot be opened or projected during
`host.subscribe`, the subscription fails with an explicit error (and unsubscribes
the caller) instead of returning a snapshot that looks like no pending Undo.
While the ledger is still being read after a restart, the snapshot says
`pending_undos_loading: true` and the entries follow as `host.event`; if reading
then fails, the caller stays subscribed and gets one `host.event` of kind
`ledger.pending_undos_unreadable` that says why. `undo_result` then reads
`"unresolved: handed to <agent> to run under its own guards; it reports with
ledger.undo_report"`, the entry's `undo_status` becomes `{state: "requested",
owner: "<agent>"}`, and the entry stays `wrong` until that agent reports with
`ledger.undo_report` or the owner settles it as described below. `cannot be undone` hands nothing over and
records `undo_result: "cannot be undone"`. The handover is at-most-once: a
retry of the same operation is not accepted again, so it is never repeated,
and a crash after acceptance leaves
`undo_result: "unresolved: compensation outcome unknown; owner settlement required"`.
After reconciling the external outcome, the owner can retry the exact original
`grade` with `undo_resolution: "<what was verified or done manually>"` to settle
that unresolved record without dispatching compensation again. This is only
accepted for an already committed Undo operation. The result becomes
`"owner settled: <resolution>"` and `undo_status` becomes `{state: "settled",
resolution}`; the entry stays Wrong and its class is not demoted again. Existing completed results cannot be replaced. A retry still
projects the Wrong memory fact without duplication.

#### `ledger.grade_note`

**Params:** `{ entry_id: string, grade_operation_id: string, operation_id: string, note: string }`.

Host authority attaches a nonempty one-line note to an already accepted tap
grade. Returns `{entry, accepted}`. One note is allowed per grade, including a
note supplied with the original grade; a second note is refused. Exact retries
of the note operation are no-ops (`accepted:false`), and reusing its operation
id with different params is refused. The grade record returned by `ledger.get`
exposes the attached `note` alongside the immutable original grade request.
Notes do not add a grade, bump the entry `version`, change its grade state, or
move autonomy. The entry's `note` reflects its latest grade; a note attached to
an older grade remains on that grade without replacing the latest entry note.

#### `ledger.undo_report`

**Params:** `{ entry_id: string, operation_id: string, outcome: "undone"|"undo_failed", evidence?: string, reason?: string }`.

The owning agent's report on an Undo it was handed as `ledger.undo_requested`.
`operation_id` is the Undo grade's, from that event's payload. Only a session
bound to the agent the event named (the entry's `actor`, `agent:` prefix
removed) may call it; the host, an operator and every other agent are refused.
`undone` may carry `evidence`, what the agent read back at the destination; it
sets `grade_state: "undone"`, `undo_status: {state: "undone", evidence}` and
`undo_result: "undone"` or `"undone: <evidence>"`. `undo_failed` requires
`reason`; the entry stays `wrong` with `undo_status: {state: "undo_failed",
reason}` and `undo_result: "failed: <reason>"`. Either bumps the entry
`version` and never moves autonomy. Returns `{entry}` and emits one
`host.event` of kind `ledger.undo_reported`, with `agent_id` the reporter and
payload `{entry_id, entry_version, operation_id, undo_status}`.

Refusals, each with nothing recorded:

- not an agent session: `Undo report refused: only the agent that owns the entry reports its Undo, and this session is not an agent`
- `undone` with `reason`, `undo_failed` without `reason` or with `evidence`, or empty text: `Undo report refused: `undone` takes optional nonempty `evidence` and no `reason`; `undo_failed` requires a nonempty `reason` and takes no `evidence``
- no Undo grade with that `operation_id` on that entry: `Undo report refused: no Undo was requested for this entry under that operation_id`
- another agent: `Undo report refused: only <owner>, the agent that owns this entry, reports its Undo`
- the Undo was never handed over (`cannot be undone`, or a crash before the handover): `Undo report refused: this entry has no Undo waiting on a report`
- a second report, or one after the owner settled it: `Undo report refused: this Undo was already reported or settled`

#### `ledger.classes.list`

**Params:** `{ include_test?: boolean }`.

Returns all decision classes owned by this body, leaving out `test:` classes
unless `include_test` is true. A non-boolean `include_test` is refused.

#### `ledger.class.override`

**Params:** `{ class_id: string, rung: "out_loop"|"near_loop"|"draft"|"ask_first", operation_id: string }`.

Returns the class after an idempotent explicit owner override. `out_loop` is refused with `zero tap graded cases` when the class has no tap cases, including inherited cases. Its change names
`{owner_override: operation_id}`; grade changes name `{grade: operation_id}`.

#### `ledger.rung_changes.list`

**Params:** `{ class_id?: string, include_test?: boolean }`.

Returns `{class_id, from, to, cause, at, grade_record?}[]`, leaving out changes
to `test:` classes unless `include_test` is true or `class_id` names a `test:`
class. Causes name a committed grade, override, creation, or `{lineage: source_class_id}` cap in the same ledger transaction. A grade-caused change also carries `grade_record: {entry_id, kind, source, at}`, naming the decision and the grade that moved the rung. A successor filter includes every predecessor recursively, deduplicating shared ancestors.

The dispatch boundary covers configured assistant executor tools in daemon MCP
runs and coding discussions, including delegates. Both the entry and dispatch
claim share one fsynced transaction before the inner tool executes, followed by
one durable outcome transaction. The projection is rebuilt once at open and
updated after each committed delta, so dispatch never replays historical rows.
Identified actions include the caller's run id (even without a runtime session)
and retain one ledger
id across retry attempts; a cancelled call retains its dispatch claim, and a tool
error leaves an indeterminate result. Existing entries refuse automatic replay. Classes at draft or ask_first refuse autonomous dispatch.
The caller supplies the bead or manifest's `decision_class` to the runtime
binding (`assistant_start` and `coder.discuss.start` accept this optional id).
A discussion preserves its declared class on resume. Without a declaration the
class is `agent:<owner>`, shared by that owner's tools; classes are never per tool.
The executor is generic over class ids and uses the configured class rung.
Direct messaging RPCs, engine Message actions, proposal.submit callbacks,
loop-intercepted delegation, and supervised/CLI assistant runs are not covered
by this boundary. Applications supply their own classifiers and reconcile
provider outcomes. Provider-message ids remain null until a provider read-back
adapter is integrated. Ledger rows are body-owned. Cross-device write arbitration is outside this
change. The dashboard's feed and grades are described above; the phone grades
through the owner's assistant.

CLI: `car ledger list --json`; `car ledger grade <id> good --version <n>
--operation-id <stable-id> --json`. Reuse that operation id for a retry.

#### `ledger.class.put`

**Params:** `{ class: DecisionClass }`.

Creates or configures a class without an entry, using the same host-authority and
fsync barrier as `ledger.put`. Returns the stored class. New optional class fields:
`starting_rung` (`near_loop`, `draft`, or `ask_first`, creation only), `succeeds` (an array of
existing class ids; a single string is also accepted), `irreversible_actions`
(array of action descriptions), `gates` (array of `policy:<file>`,
`reversible_default`, or `approval_rule:<id>`), and `no_rungs` (boolean; `true` means
grades on the class's own entries never move its rung). Omission defaults to no predecessors,
no irreversible actions and no gates. An irreversible class without a gate is
refused. Gates are declared policy references; this method does not load policies.
Existing lineage is immutable, preventing cycles and removal of restrictions.
A `test:` class and an ordinary class cannot succeed one another: `a test:
class and an ordinary class cannot succeed one another; test grades never move
real autonomy`.

Successors inherit the most restrictive predecessor rung, distinct tap cases,
clean streak (the minimum at merges), and predecessor grade/rung history. Shared
ancestors count once. A Good cannot promote a successor above an ancestor's
current rung. A later family move reapplies the most restrictive family cap over
an earlier owner override; caps name their source and never become independent
restrictions that prevent that source recovering. A fresh override stands until
another family move. No parallel history store is introduced.

New optional entry fields: `reserved_markers` is an array from `money_or_legal`,
`identity`, `no_undo`, `reserved_for_owner` (default empty); `reason` is nullable
and is one of those four values or `pulled_back_to_ask_first`; `recipient` is
nullable `{kind: "person"|"org"|"system", id: string}`. A class with nonempty
`recipient_scope` requires a recipient on its entries. A reserved entry is
recorded at `ask_first`; every entry recorded at `ask_first` requires a reason.
The internal executor records a reserved marker's reason when it forces
`ask_first`, or `pulled_back_to_ask_first` when the class requires that rung.
Its entries at other rungs carry `reason: null`.
The internal executor accepts `reserved_markers` and `recipient` tool metadata,
refuses a reserved autonomous dispatch regardless of class rung, and opens one
system-level approval through the host approval mechanism. The pending entry
remains durable; a repeated entry cannot dispatch again.

#### `ledger.dispatch`

**Params:** `{ id: string, state: "dispatched"|"completed"|"failed"|"indeterminate", provider_message_id?: string|null }`.

Host-management authority only. Returns the updated entry after the existing
oplog fsync barrier. Allowed transitions are pending → dispatched → one of
completed, failed or indeterminate; repeats, including a second completed, are
refused. Each transition is recorded in ordered ledger revisions. The host may
record its own authorized dispatch at owner rungs; the autonomous boundary
retains its rung and reserved-marker checks. Completed entries age into silence
Good after seven days on the body's injected clock. Provider ids are retained
on the recorded outcome.

{% endraw %}
