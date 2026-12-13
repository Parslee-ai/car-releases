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
  checkpoint is saved. Each pass records how that read ended in
  `read_outcome`: `{ status: "read", items }` when the read succeeded (even
  when `items` is `0`), `{ status: "failed", failure }` (carrying the
  channel `SweepFailure`) when the read returned an error,
  `{ status: "no_reader" }` when the channel's kind has no reader, or
  `{ status: "busy" }` when the channel could not be claimed (for example, a
  sweep held its lease, or the claim expired/was revoked before fetch could
  checkpoint). `read_outcome` is `null` before fetch runs, on a pass that
  stalled before fetch, or on records saved before this field existed.

An item gets exactly one receipt per channel, one disposition and one ledger
entry, however many paths delivered it.

**What intake keeps.** Intake bounds its receipts, audits and stalls; the
ledger is kept in full and still grows (#7758 tracks a cursor that would let
old entries go). The window gate admits an item older than the channel's window
as late — recording how many milliseconds past the window it arrived in
`late_by_ms` on the disposed outcome — instead of dropping mail or messages
that arrived while the daemon or machine was off. It still drops an item dated
more than the longest channel window (an hour) ahead and records that drop in
the ledger; for `slack` items, the gate drops any syntactically valid Slack id
naming an excluded or wrong conversation or any bare `<ts>` without
`<channel_id>:` that reaches the gate, and checks both `at_ms` and the creation
time syntactically encoded in `ts` (even after a scope change) so an edited or
timestamp-less replay of an old message uses its earliest timestamp for
lateness and future-dated checks. Slack items currently arrive only from
external callers via `channels.event` (no in-tree Slack reader yet); Slack IDs
are canonicalized once at arrival and stored as `<conversation>:<ts>` (never
rewritten after storage), and a bare `<ts>` is accepted only on arrival for a
source scoped to one conversation. A Slack scope refusal (`WrongConversation`,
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
time (today `messages`, dated `mail`, `calendar` with stable per-state
observation times, and `slack` when an item carries a canonical Slack
identity whose explicit `at_ms` matches the `ts` creation time), and only if
its item was read or recorded under that same naming of the channel. Any change
to a channel's target or kind starts a new naming, so a receipt from before the
change is kept whichever way it is renamed afterwards. When a pass closes, such
receipts are dropped once both the item's time and the time it was settled are
more than twice the longest window of any channel kind (two hours) in the past.
Identity suppression checks both live receipts and `Outcome::Disposed` entries
in the retained ledger (using the canonical item id), so a disposed item is
never disposed a second time across retargets, upgrades, or entry-point
orderings, while genuinely unseen older items are admitted late with
`late_by_ms` and ranked strictly after fresh items. Ledger `Dropped` entries
never suppress on their own (so un-excluding a conversation still recovers its
items). As a decided conservative tradeoff for stores upgraded from before
canonical Slack ids (`09b4bbfc85`), a bare legacy Slack `Outcome::Disposed`
ledger entry `<ts>` suppresses any `<conv>:<ts>` on that same `source_id`
(even after a retarget), because historical conversation scope is not recorded
in pre-`09b4bbfc85` entries and avoiding double-disposal is strictly safer than
risking a duplicate on a cross-conversation same-`ts` collision; current
canonical `<conv1>:<ts>` entries never suppress `<conv2>:<ts>`. An
item sent with `channels.event` and no `at_ms` gets the current time and keeps
its receipt on the conservative path. Slack items with missing, unparseable,
synthetic/mismatched, unscoped, or excluded-conversation identities keep their
receipts in full, as does every other external kind (`teams`, `bee`, `granola`,
`wiki`). Undated mail keeps `at_ms: 0`, explicit unknown arrival, and an
unmarked durable receipt across absences of any length. Dated mail keeps the
backend arrival time. Calendar cursors retain the first observation time of
each fingerprint while its event can return in the sweep range, including
A → B → A and temporary absences. Legacy snapshot fingerprints have unknown
observation time and use zero; their absent history stays conservative. A receipt stays while a pass still holds it.
Retiring a channel — whether by `channels.retire` or automatically when its
`ends_at_ms` passes — durably purges that channel's intake state: its
enrollment, any open pass (releasing its intake lease), queued inbox offers,
receipts, ledger entries, audits, stalls, and pass metadata are removed while
other channels stay untouched and `ledger_seq` remains monotonic. Pending
purges are persisted alongside the retirement in `channels.json`, and any open
pass's `PassLease` is persisted atomically in `intake.json`
(`pending_lease_releases`) with its originating coordinator authority
(`local` or `remote` scope and endpoint) and a TTL-safe `release_after_ms`
expiry bound (`max(lease_expires_at_ms, now_ms + lease_ttl_ms)`, or
`now_ms + 30 min` stamped on first observation for pre-upgrade legacy records).
Before `release_after_ms`, a pending release clears only after the matching
coordinator confirms the lease is released or already absent (`Lost`);
restarting onto a different or local-fallback coordinator fails closed and
keeps the release pending rather than accepting `Lost` from the wrong register
(and legacy untagged sync leases clear only on an explicit `Released`
confirmation, never on `Lost`). Once `now_ms >= release_after_ms`, because the
purged pass can never renew and the remote lease TTL is guaranteed expired, any
queued sync lease release (matching-authority, mismatched-authority,
local-fallback, or legacy-untagged) terminates as `AlreadyAbsent` without
requiring the remote relay to be reachable, so retired sources are never locked
out forever.
Lease release I/O runs outside the channel, intake, and sync subsystem locks:
local leases release and acknowledge first with zero network dependency, remote
leases release concurrently with per-lease durable acknowledgement before
waking waiters, target-scoped operations wait only on in-flight entries for
their targeted sources, and unfiltered reconciliation spawns idle remote
retries in the background rather than awaiting them inline. If coordinator access or lease release fails (for example when the sync relay is unavailable
for a `lease_scope: "sync"` source), retirement and operations targeting that
source (such as re-naming or starting a pass on it) return the error and keep
both retry markers on disk until the matching coordinator clears it, while
background reconciliation and unrelated channels continue sweeping, accepting
events, and running intake passes normally. Re-naming
the same id later starts a fresh watch with no leftover intake state, and
in-flight sweeps or intake pass drivers from before retirement are discarded
rather than resurrecting the source. Each time a pass closes or
stalls, audits and stalls are kept for the newest 200 passes of its channel;
`mismatches` still counts every mismatch ever recorded. Pass ids count up per
channel. The ledger's `seq` keeps counting up from the last entry (and from
the persisted high-water mark after a source purge).

**Gate and rank.** The gate admits an item that arrived more than the channel's
window before the pass opened as late (`late_by_ms` is the milliseconds by
which `opened_at_ms` exceeds `oldest_at_ms + window_ms`), drops items dated
more than the longest channel window ahead (and Slack scope refusals), and
admits the rest as fresh (`late_by_ms` omitted). Rank puts every fresh item
strictly ahead of every late item so a late backlog cannot starve fresh items
in the same pass, and orders items newest-first (highest score first, then
timestamp, then item id) within each group.

**Leases, the fence, and what leaves the machine per sync mode.** A pass holds
the execution lease `intake:<source_id>` for one sweep interval and renews it
at every phase. A second `intake.start` while the lease is held elsewhere is
refused (`intake lease for <id> is held by <holder> ...`); each channel has
its own lease, so one channel held open delays no other. Dispose runs only
after the dispatch fence on `intake:<source_id>`, with the pass id as `run_id`
and the pass's epoch, returns `may_dispatch: true`; otherwise the pass stays
open at dispose and nothing is written. Intake never writes ops to the
`car-sync` oplog (its state stays on local disk in `<CAR_HOME>/intake.json`).
What leaves the machine during an intake pass depends on the daemon's sync
mode (`sync.status` `mode`) and the source's `lease_scope`:

- **`local` sync mode** (no `PARSLEE_SYNC_PASSPHRASE`, no Parslee login yet,
  local-only encrypted history, or local fallback): the lease coordinator is
  an in-process `InMemoryLeaseCoordinator` and the relay is local filesystem
  storage (`FsRelay`). An intake pass sends **nothing off the machine** to any
  sync relay.
- **`parslee` sync mode with default `lease_scope: "sync"`**: the lease
  coordinator is `NetworkLeaseCoordinator` over `ParsleeSyncTransport`, scoped
  to the signed-in user (`user:<account_id>`). Opening, renewing, fencing
  (`current`), and releasing a pass sends authenticated HTTPS requests to
  `{base}/{seg(scope)}/leases/{seg("intake:<source_id>")}[/acquire|/renew|/release]`
  carrying:
  - the lease key `intake:<source_id>` in the URL path in cleartext, with
    characters outside `[A-Za-z0-9_-]` replaced by `_` (so `source_id` is
    readable from the request path; `account`, `container`, and `conversation`
    are not sent as separate fields, but anything embedded in `source_id` is
    readable from the sanitized key);
  - `device_id` (the holder), `epoch`, and `ttl_ms` (the channel's
    `sweep_interval_ms`) in the JSON body;
  - the sync `scope` in the URL path and the Parslee bearer token in request
    headers.
  No channel items, cursors, or `pass_id` values are sent to the sync relay.
- **`lease_scope: "local"` (in any sync mode, including `parslee`)**: both the
  channel sweep lease and the intake pass lease (`acquire`, `renew`, fence
  `current`, `release`, watchdog stall release, and retire-purge release) run
  on strictly local in-process lease coordinators. **Nothing about the
  channel's leases or intake passes is sent to the sync relay.** Because the
  lease stays in-process, it is separate from the remote `lease.*` register in
  `parslee` mode and does not coordinate across devices. Switching an existing
  source's `lease_scope` via `channels.expect` is refused while an intake pass
  is open for that source, so no pass continues using a stale lease scope after
  a scope change is acknowledged.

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
  | "stalled", read_outcome: ReadOutcome | null, audit, stall, ledger }`,
  where `audit` is `{ pass_id, source_id, end, should_have_run: string[], ran:
  string[], missing: string[], divergence: { position, expected, ran } | null,
  mismatch: boolean, read_outcome: ReadOutcome | null }`, `ReadOutcome` is
  `{ status: "read", items: number } | { status: "failed", failure:
  SweepFailure } | { status: "no_reader" } | { status: "busy" }`, `stall` is
  null or `{ pass_id, source_id, phase, opened_at_ms, deadline_ms,
  detected_at_ms, resume_cursor, carried, lease_released }`, and `ledger` is
  the pass's entries `{ seq, pass_id, source_id, item_id, outcome: { outcome:
  "disposed", rank, score, late_by_ms? } | { outcome: "dropped", reason },
  at_ms, identity? }` (`late_by_ms` is present only when the item was admitted older than
  the channel's window; `identity` is present for items whose reader reported
  exact provenance). If the pass is still open at the timeout, `{ pass_id,
  source_id, state: "open", next_phase, ran, read_outcome: ReadOutcome | null,
  opened_at_ms, deadline_ms, epoch, holder, cursor, driving: boolean, error:
  string|null }`; `error` is the last phase failure (the daemon retries within
  30 seconds). A pass that ended but whose record was pruned is refused with
  `intake pass <pass_id> finished; its record was pruned to keep the newest
  200 passes on its channel`. An unknown `pass_id` is refused with `no intake
  pass <pass_id>`.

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

**Exact mail identity, duplicate `Message-ID`s, and in-place edits.** For
`mail` channels, `item_id` is the provider's own opaque message locator
(`MessageSummary::id`, such as `mailapp:...` or `msgraph:...`), never the RFC
5322 `Message-ID` header. Two rows in the same mailbox that share a
`Message-ID` (duplicate delivery, moved copy, or forged/reused header) carry
distinct `provider_locator` values and both survive sweep, queue, dedupe, and
the ledger as separate items. Each mail item and its `LedgerEntry` carries
`identity`:

```json
{
  "account": "acct-1",
  "folder": "INBOX",
  "provider_locator": "mailapp:...",
  "message_id": "<id@example.com>",
  "arrival": { "state": "known", "at_ms": 1800000000000 },
  "content_fingerprint": "sha256:<64-hex>"
}
```

- `arrival` is `{ state: "known", at_ms }` when the backend reported
  `date_received`, or `{ state: "unknown" }` when it did not (intake never
  fabricates sweep time as arrival time, and admits unknown-arrival items
  without false lateness or future-date drops).
- `content_fingerprint` is a deterministic SHA-256 digest (`sha256:<hex>`)
  over domain tag `"car.intake.mail.content.v1\0"` and length-prefixed
  canonical values of `message_id`, `subject`, `sender`, `recipients`, `cc`,
  `date_received` (Unix milliseconds, or absent), and `body`. Mutable read
  flags and folder location are intentionally excluded so marking a message
  read does not invalidate the fingerprint and moving a message preserves its
  content fingerprint. When the backend could not return a complete message
  body at observation time (`body` absent, `body_truncated` set, or
  `body_unavailable` set), `content_fingerprint` is omitted.
- **Edit under the same locator.** When the same `provider_locator` is
  observed again with the same `content_fingerprint`, it is suppressed by its
  receipt and ledger index and never loops. When it is observed with a
  **different** `content_fingerprint`, intake treats it as a new revision:
  channels and intake dedupe admit it, update the item's receipt to the new
  fingerprint, and append a new `LedgerEntry` with a strictly greater `seq`
  and the updated `identity` while keeping the earlier revision entry intact.
  Receipts persist `settled_fingerprints` (for disposed and permanently dropped
  revisions) and `scope_refused_fingerprints` (for generation-bound scope
  refusals) so re-observing any previously settled revision — including after a
  content revert across dropped revisions — stays suppressed without
  oscillating, while scope-refused revisions still recover after a channel
  generation change. Pre-#8445 unfingerprinted disposed items (keyed by RFC
  `Message-ID`) conservatively suppress upgraded offers matching that legacy
  `Message-ID` alias without collapsing new distinct `provider_locator` items
  that share a `Message-ID`.

#### `intake.read_entry`
- **Params**: `{ seq?: number, source_id?: string, item_id?: string }`. Pass
  `seq` to select one ledger entry directly (optionally validated against
  `source_id` / `item_id`), or pass both `source_id` and `item_id` when a
  single ledger entry exists for that item (refused when multiple revision
  entries exist for that item; pass `seq`).
- **Returns**: `{ entry: LedgerEntry, ...outcome }` where `outcome` is tagged
  by `status`:
  - `{ status: "ok", message: { summary: MessageSummary, content_type: "text" | "html", body: string, truncated: boolean } }`:
    exact `provider_locator` matched in the recorded `account` and `folder`,
    and the live message's recomputed `content_fingerprint` matched the
    recorded fingerprint.
  - `{ status: "missing", reason: string }`: the message no longer exists at
    its recorded locator and no moved copy was found across mailboxes.
  - `{ status: "ambiguous", reason: string, candidates: MailLocation[] }`:
    more than one live candidate matched the locator or moved-copy search,
    where `MailLocation` is `{ account, folder, provider_locator }`.
  - `{ status: "moved", reason: string, recorded: MailLocation, current: MailLocation }`:
    the message was found in a different `account` or `folder` than recorded
    with a complete, untruncated body whose `content_fingerprint` matches the
    recorded fingerprint (either at the same locator or as a single moved copy).
  - `{ status: "changed", reason: string, recorded_fingerprint: string, current_fingerprint: string }`:
    the exact locator was found with a complete, untruncated body whose
    `content_fingerprint` differs from the recorded fingerprint.
  - `{ status: "incomplete", reason: string }`: the entry lacks exact
    identity or `content_fingerprint` (including legacy pre-#8445 entries or
    non-mail entries), the mail backend or message body is unavailable or
    truncated (so exact unchanged content cannot be verified), or mailboxes
    were unresolved/truncated or held an unverifiable candidate (so neither
    unique `moved` nor `missing` can be proven; `ambiguous` is still returned
    when two or more confirmed copies are already found).

{% endraw %}
