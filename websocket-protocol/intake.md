{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### intake

Intake runs in the daemon, so an assistant only starts a pass on a channel and
awaits its result. A pass covers one channel named with `channels.expect` and
runs five phases in order: **fetch**, **gate**, **dedupe**, **rank**,
**dispose**. Every method requires host-management authority.

**Checkpoints.** The daemon saves `<CAR_HOME>/intake.json` after every phase.
A daemon that is killed at any point resumes each open pass at the first
phase not saved, by itself, when it starts again. Dispose writes each item's
disposition, its receipt and its ledger entry in the same save, so a restart
never writes an item's ledger entry twice. The ledger is the outbound effect:
whatever acts on an item reads it by `seq` or by item.

**Where items come from.** Only a channel that has opened a pass takes items,
so the first `intake.start` on a channel enrolls it. After that, three paths
feed the channel's next pass, deduplicated by the provider's item id:

- the channel sweeper (see `channels`) queues what it reads before it moves
  the channel cursor;
- `channels.event` queues what an event path delivered (its result says
  `intake_queued`);
- the pass's own fetch reads the channel from its saved cursor when the kind
  has a reader (`mail`, `calendar`, `messages` on macOS) and no sweep holds
  the channel at that moment; the cursor moves only after the fetch
  checkpoint is saved.

An item gets exactly one receipt per channel, one disposition and one ledger
entry, however many paths delivered it.

**What intake keeps.** Intake bounds its receipts, audits and stalls; the
ledger is kept in full and still grows (#7758 tracks a cursor that would let
old entries go). The window gate drops an item older than the channel's window
and an item dated more than the longest channel window (an hour) ahead, and
records each drop in the ledger; for `slack` items, the gate drops any
syntactically valid Slack id naming an excluded or wrong conversation or any
bare `<ts>` without `<channel_id>:` that reaches the gate, and checks both
`at_ms` and the creation time syntactically encoded in `ts` (even after a scope
change) so an edited or timestamp-less replay of an old message cannot pass the
window. Slack items currently arrive only from external callers via
`channels.event` (no in-tree Slack reader yet); Slack IDs are canonicalized once
at arrival and stored as `<conversation>:<ts>` (never rewritten after storage),
and a bare `<ts>` is accepted only on arrival for a source scoped to one
conversation. A Slack scope refusal (`WrongConversation`,
`ExcludedConversation`, or `MissingConversation`) binds its drop receipt to the
channel generation that refused it, so same-generation replays stay suppressed
while retargeting or un-excluding that source allows the item to be
re-evaluated under the new generation. When a reopened scope refusal settles
under a later generation, its new outcome supersedes the prior `Dropped` ledger
entry with a strictly advancing `seq` (computed before replacing the prior
entry), so the ledger still holds one entry per item and `intake.status`
`after_seq` pollers observe the replacement outcome; `Disposed` receipts and
non-scope drops remain permanently final across generations. A receipt
is dropped only while its channel's kind stamps each item with the source's own
time (today `messages`, and `slack` when an item carries a canonical Slack
identity whose explicit `at_ms` matches the `ts` creation time), and only if
its item was read or recorded under that same naming of the channel. Any change
to a channel's target or kind starts a new naming, so a receipt from before the
change is kept whichever way it is renamed afterwards. When a pass closes, such
receipts are dropped once both the item's time and the time it was settled are
more than twice the longest window of any channel kind (two hours) in the past,
so renaming a source to another kind cannot readmit an item whose receipt is
gone. For those kinds, an item read again after its receipt is dropped is older
than any channel's window, so the gate drops it and records that drop; it is
not disposed a second time, provided whoever delivers it passes its original
time (and for canonical Slack items, even an edited or timestamp-less replay is
gated by `ts`). An item sent with `channels.event` and no `at_ms` gets the
current time and keeps its receipt on the conservative path. Slack items with
missing, unparseable, synthetic/mismatched, unscoped, or excluded-conversation
identities keep their receipts in full, as does every other external kind
(`teams`, `bee`, `granola`, `wiki`), plus `mail` (#7802) and `calendar` (#7803)
where the gate cannot tell a repeat from a new item. A receipt stays while a
pass still holds it. A channel that is no longer named keeps its receipts.
Each time a pass closes or stalls, audits and stalls are kept for the newest
200 passes of its channel; `mismatches` still counts every mismatch ever
recorded. Pass ids count up per channel. The ledger's `seq` keeps counting up
from the last entry.

**Gate and rank.** The gate drops an item that arrived more than the
channel's window before the pass opened (`reason: "older than the channel's
window"`) and admits the rest. Rank puts the newest admitted item first.

**Leases and the fence.** A pass holds the daemon's execution lease
`intake:<source_id>` (the lease `lease.*` reads) for one sweep interval and
renews it at every phase. A second `intake.start` while the lease is held
elsewhere is refused (`intake lease for <id> is held by <holder> ...`); each
channel has its own lease, so one channel held open delays no other. Dispose
runs only after `sync.fence_check` on `intake:<source_id>`, with the pass id
as `run_id` and the pass's epoch, returns `may_dispatch: true`; otherwise the
pass stays open at dispose and nothing is written.

**Watchdog and audit.** A pass still open at its deadline (opened plus one
sweep interval) is closed as `stalled`: its lease is released, the stall is
recorded with the phase it never finished, and its undisposed items go back
to the channel's queue, so the next pass starts at the saved cursor and loses
nothing. Every closed or stalled pass leaves an audit of the phases that
should have run against those that ran; a skipped or out-of-order phase is a
`mismatch` naming it.

#### `intake.start`
- **Params**: `{ source_id: string }`, a named channel's `id`.
- **Returns**: `{ pass_id: string, source_id: string, resumed: boolean }`. The
  pass runs in the daemon; await it with `intake.await`. `pass_id` is
  `<source_id>#<n>`. When the channel already has an open pass that is not
  running (after a restart, or after a failed phase), the call resumes it and
  returns `resumed: true`. When that pass is running, the call is refused with
  `channel <id> already has open pass <pass_id> and it is running; await it`.
  An unnamed channel is refused with `<id> is not a named channel`.

#### `intake.await`
- **Params**: `{ pass_id: string, timeout_ms?: number }`. `timeout_ms`
  defaults to 60000 and is capped at 300000.
- **Returns**: once the pass has ended, `{ pass_id, source_id, state: "closed"
  | "stalled", audit, stall, ledger }`, where `audit` is `{ pass_id,
  source_id, end, should_have_run: string[], ran: string[], missing:
  string[], divergence: { position, expected, ran } | null, mismatch:
  boolean }`, `stall` is null or `{ pass_id, source_id, phase, opened_at_ms,
  deadline_ms, detected_at_ms, resume_cursor, carried, lease_released }`, and
  `ledger` is the pass's entries `{ seq, pass_id, source_id, item_id,
  outcome: { outcome: "disposed", rank, score } | { outcome: "dropped",
  reason }, at_ms }`. If the pass is still open at the timeout, `{ pass_id,
  source_id, state: "open", next_phase, ran, opened_at_ms, deadline_ms, epoch,
  holder, cursor, driving: boolean, error: string|null }`; `error` is the
  last phase failure (the daemon retries within 30 seconds). A pass that
  ended but whose record was pruned is refused with `intake pass <pass_id>
  finished; its record was pruned to keep the newest 200 passes on its
  channel`. An unknown `pass_id` is refused with `no intake pass <pass_id>`.

#### `intake.status`
- **Params**: `{ source_id?: string, after_seq?: number, limit?: number }`.
  `source_id` limits every list to one channel; `after_seq` (default 0) and
  `limit` (default 200, at most 1000) page the ledger.
- **Returns**: `{ enrolled: string[], open: OpenPass[], inbox: { [source_id]:
  number }, receipts: number, audits: Audit[], mismatches: number, stalls:
  Stall[], ledger: LedgerEntry[], ledger_seq: number }`. `open` rows have the
  open shape `intake.await` returns; `audits` and `stalls` are the latest 20;
  `mismatches` counts every audit that was ever a mismatch, including pruned
  ones; `receipts` counts the receipts still kept; `ledger_seq` is the newest
  ledger `seq`.

{% endraw %}
