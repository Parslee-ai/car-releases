{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### channels

The owner's continuous source channels: every mailbox, Slack conversation,
Teams chat, Messages thread, calendar, transcript feed and wiki an assistant
must read without being asked, each with its own cursor, sweep interval and
health record. Every method requires host-management authority.

**The expected set is kept apart from the connectors.** A source is *expected*
the moment the owner names it (`channels.expect`), whether or not anything can
read it. Health is judged against that set, never against what a connector
happens to list, so a workspace that disappears from a connector's listing, a
revoked sign-in or a lost permission is a coverage failure and never a quiet
green channel.

**Readers.** The daemon reads `mail` sources through `mail.*` (`account` is
the mail account id or address, `container` the mailbox; unset reads the
inbox), `calendar` sources through `calendar.*` (`container` is the calendar
id; unset reads every calendar) and, on macOS, `messages` sources through the
Messages database (`conversation`, when set, keeps one sender handle). Every
other kind (`slack`, `teams`, `bee`, `granola`, `wiki`, and `messages` off
macOS) has no reader here and is recorded at once as failing with
`no_connector`. A mail cursor is the arrival time of the newest message read;
the first read starts one window back, and more than 1,600 new messages since
the cursor fails the sweep rather than dropping mail. A calendar has no change
token, so its cursor is the set of event fingerprints last seen from one
window back to 30 days ahead: a new invitation, or a change to an event's
time, status, title, place or attendee answers, is a new item, and the first
read records the calendar without reporting it. A Messages cursor is the
highest database row read (`{"last_rowid": N}`); the first read starts at the
newest row, and a database whose newest row is below the cursor (replaced or
reset) starts again from its newest row.

**Sweeps and end times.** The daemon sweeps every named source at its interval.
Each due source is claimed under an in-process lease that lasts one interval
and is read on its own, so one source whose provider never answers delays no
other; when its lease runs out the source is claimed again and the late answer
is discarded. Channel sweeps never contact the sync relay in any sync mode
(`local` or `parslee`); only the channel reader itself talks to its configured
provider (`mail.*` or `calendar.*`; macOS `messages` reads the local Messages
database). `channels.expect` wakes the sweeper, so a newly named readable
source is read within seconds (`health.state: "pending"` until then). A source
may set `ends_at_ms` (a Unix-millisecond timestamp above zero) to bound the
watch. Once `now >= ends_at_ms`, the daemon stops sweeping the source and
retires it automatically without any caller connected (on daemon startup, on
the sweeper tick scheduled at the earliest `ends_at_ms`, and before serving
channel or intake RPCs), recording `reason: "ended_by_limit"` on its `Retired`
entry, closing any open outage approval, revoking its sweep lease, and purging
its intake state. Naming a source whose `ends_at_ms` has already elapsed
retires it immediately with `reason: "ended_by_limit"` without ever sweeping
it, and an in-flight sweep that finishes at or after `ends_at_ms` is discarded
without updating channel state or offering items to intake.

**Kinds and windows.** `kind` is one of `mail`, `slack`, `teams`, `messages`,
`calendar`, `bee`, `granola`, `wiki`. The window is how long an item may wait
to be handled: 60 minutes for mail; 30 for `slack`, `teams`, `messages` and
`calendar`; 15 for `bee`, `granola` and `wiki`. A sweep runs at most every half
window (30, 15 and 7.5 minutes); a `sweep_interval_ms` above that is refused.
`telegram`, `github`, `linear` and `voicemail` are never channels: naming one
is refused with `<kind> is never a channel`.

**Health.** `health.state` is `ok` (swept successfully before its deadline),
`pending` (named, not yet swept, deadline not passed) or `failing`, with
`failure.reason` `sweep` (with `failure.cause`: `no_connector`,
`not_listed` with the `connector` that no longer lists it,
`exclusion_unsupported` with the `connector` that cannot promise to leave a
source's `exclude_conversations` unread, `read` with the
`connector` and the provider's `error` (`{reason: "revoked" | "permission_lost"
| "cursor_expired" | "unavailable", detail?}`), or `runaway` for a source whose
cursor never moves) or `sweep_overdue` (no successful sweep by `sweep_deadline_ms`, whatever events
arrive). `since_ms` is when the failure was first recorded. The sweep deadline
is the last successful sweep (or the time the source was named) plus two
sweep intervals, which is never later than the window.

**Event-path misses.** A source may name the `event_source` that also
delivers its items (a webhook, a socket, a poller), and that path reports each
item with `channels.event`. An item a sweep catches that the event path never
delivered, older than two minutes (so an event still in flight is not
counted), counts against it: `event_path.misses`, `last_miss_at_ms` and
`last_missed_item`. Misses are counted only for a source with an
`event_source`, named or reported.

**Outages and needs.** A source's outage is recorded (`outage`, with
`since_ms`, `failure`, `need_id`, `need_raised_at_ms`, and optional
`need_open_pending`) the moment it is first seen failing. Unless the source
sets `silent_outages: true`, once an outage has lasted one sweep interval, or
at once when the sweep is overdue, the daemon raises exactly one need for it: a
system-level approval with id `channel-outage:<id>:<since_ms>` (appending
`:<N>` starting at `:2` if a clock rollback or collision repeats an earlier
timestamp) and the option `acknowledge`. When `silent_outages: true` is set,
failed and overdue sweeps still record `health`, `outage`,
`last_healed_outage`, and `outage_history` in `channels.list`, but raise no
owner approval (`need_id` and `need_raised_at_ms` stay `null`, and
`need_open_pending` stays `false`); reconfiguring an already-failing source to
`silent_outages: true` via `channels.expect` cancels any open or pending outage
approval and clears `need_id` while keeping the active outage record. While approval
creation is queued or retrying and not yet confirmed, `need_open_pending` is
`true` and `need_raised_at_ms` is `null`; once approval creation succeeds,
`need_raised_at_ms` records that confirmation timestamp and `need_open_pending`
is cleared (omitted from JSON when `false`). Repeated failures of the same
outage raise nothing more. When the source is read again the approval is closed
(`cancelled`), `outage` is cleared, and the healed record (`since_ms`,
`healed_at_ms`, `failure` — the latest observed failure of that outage —
`need_id` and `need_raised_at_ms`, both `null` whenever no need was confirmed
opened — if an in-flight approval creation succeeds after healing, it still
records its `need_id` and `need_raised_at_ms` on the healed entry) is stored in
`last_healed_outage` and appended to
`outage_history`. Each channel retains at most 64 healed outages
(`MAX_OUTAGE_HISTORY`) in chronological order (oldest first), evicting the
oldest entries when the bound is exceeded. Pre-upgrade healed records loaded
from disk keep `failure: null` and `need_raised_at_ms: null`; a pre-upgrade
active outage whose need was already opened before upgrade preserves its
`need_id` with `need_raised_at_ms: null` when it heals.

**Who may change a source.** Each source records who named it: `named_by` is
the agent id of the authenticated session that named it, and is absent when
the owner's own host session (no agent identity) named it. It is taken from
the session, never from a param. Only that same caller may name the source
again or retire it; any other caller is refused with
`` `sources[<n>].id`: <id> was named by agent <a>; only that caller may change
or retire it`` (`` by the owner`` for the owner's sources; `` `ids[<n>]` `` from
`channels.retire`) and nothing is stored. Today every caller that may call
these methods is a host-token session with no agent identity, so every source
is the owner's and the refusal is not yet reachable over the wire; it applies
once a session with an agent identity is allowed to name sources.

**Excluded conversations.** A source may list `exclude_conversations`, the
conversations inside its container that must never be read through it (a
humans-only DM inside a workspace-level Slack source). A connector reads such
a source only if it promises to fetch nothing from those conversations, and
the exclusions are handed to every read it makes; with no such connector the
source is failing with `exclusion_unsupported` (or `no_connector` for a kind
with no reader at all, such as `slack` today) and nothing is read. No reader
the daemon ships honours exclusions yet, so today a source with exclusions is
never read. Only `slack`, `teams` and `messages` sources may list exclusions;
on any other kind they are refused.

**Invalid params** name the field and why it was refused, for example
``invalid params: `sources[1].kind`: telegram is never a channel`` or
``invalid params: `sources[0].sweep_interval_ms`: sweep interval must be above zero``.

State lives in `<CAR_HOME>/channels.json`, written atomically; an unreadable
file is reported and left as it is.

#### `channels.list`
- **Params**: `{ outage_since_ms?: number, outage_until_ms?: number }`. Both
  bounds are optional Unix-millisecond timestamps. When omitted (or `{}`),
  `outage_history` returns the full bounded history (up to 64 entries, oldest
  first). When either bound is set, `outage_history` returns healed outages
  overlapping the inclusive period `[outage_since_ms, outage_until_ms]`:
  `healed_at_ms >= outage_since_ms` (when `outage_since_ms` is set) and
  `since_ms <= outage_until_ms` (when `outage_until_ms` is set). Passing
  `outage_since_ms > outage_until_ms` is refused with
  ``invalid params: `outage_since_ms`: ...``; unknown fields are refused.
  `outage` and `last_healed_outage` are always returned unfiltered.
- **Returns**: `{ channels: ChannelRow[], coverage_failures: number, retired: Retired[], excluded_kinds: string[], at_ms: number }`.
  A `ChannelRow` is `{ id, kind, account, container?, conversation?,
  exclude_conversations?: string[], named_by?: string, window_ms,
  sweep_interval_ms, sweep_deadline_ms, named_at_ms, cursor: string|null,
  last_seen_at_ms: number|null, last_sweep_ok_at_ms: number|null,
  last_sweep_attempt_at_ms: number|null, items_seen, connector: string|null,
  health, event_source?, event_path: { source: string|null, delivered, misses,
  last_event_at_ms: number|null, last_miss_at_ms: number|null,
  last_missed_item: string|null }, outage: { since_ms, failure, need_id:
  string|null, need_raised_at_ms: number|null, need_open_pending?: boolean }|null,
  last_healed_outage: HealedOutage|null, outage_history: HealedOutage[],
  ends_at_ms?: number, silent_outages?: boolean, lease_scope?: "sync"|"local" }`, where
  `HealedOutage` is `{ since_ms, healed_at_ms, failure: CoverageFailure|null,
  need_id: string|null, need_raised_at_ms: number|null }` (`failure` is the
  latest observed failure of that outage, `need_raised_at_ms` is when the need
  was confirmed opened or `null` if none was confirmed opened or the need
  opened before upgrade; chronological, oldest first, bounded to 64 entries per
  channel). `connector` is `car-mail`, `car-calendar` or
  `car-messages` for a source a reader listed. `last_seen_at_ms` is the arrival time of the newest item the
  sweeps have seen. Rows are in `id` order. A `Retired` is `{ source:
  ExpectedSource, named_at_ms, named_by?, retired_at_ms, reason:
  "caller"|"ended_by_limit" }`, the latest retirement of each id that is no
  longer expected, in `id` order (`reason` defaults to `"caller"` for
  pre-upgrade records loaded from disk).

#### `channels.expect`
- **Params**: `{ sources: ExpectedSource[] }`, where an `ExpectedSource` is
  `{ id: string, kind: string, account: string, container?: string,
  conversation?: string, sweep_interval_ms?: number, event_source?: string,
  exclude_conversations?: string[], ends_at_ms?: number,
  silent_outages?: boolean, lease_scope?: "sync"|"local" }`. `id` is the owner's
  stable name for the source (for example `slack:automata:C0123`); `container`
  is the workspace, tenant or folder; `conversation` the channel or DM inside
  it; `exclude_conversations` the conversations never read through it (none
  may be empty or equal `conversation`); `ends_at_ms` an optional Unix-ms end
  time above zero after which the daemon stops sweeping and auto-retires the
  source with `reason: "ended_by_limit"`; `silent_outages` (default `false`)
  suppresses system-level owner approvals on failed sweeps while still
  recording health and outage history; `lease_scope` (default `"sync"`) selects
  `"local"` to run intake pass leases on a strictly local in-process
  coordinator with zero sync-relay traffic (see `intake`). An unknown field is
  refused.
- **Returns**: the same shape as `channels.list`, after the sources are stored.
  Every source is checked before any is stored, so one refused source stores
  none. Naming a source again updates it and keeps its `named_at_ms`. A
  source another caller named is refused (see "Who may change a source").
  Naming a retired id expects it again and drops its `retired` record (after
  flushing any pending intake purge from a prior interrupted retirement).
  Changing `lease_scope` on an existing source while an intake pass is open for
  that source is refused (`invalid params: `sources[<n>].lease_scope`: cannot
  change lease_scope for <id> while intake pass <pass_id> is open; wait for it
  to finish or retire the source`) and stores nothing; once no pass is open,
  switching `lease_scope` revokes any active sweep lease before saving so a
  stale in-flight sweep under the prior scope cannot settle.
  Naming an existing source again with any field changed discards a sweep of
  it still running, so a read made under its old fields (another account,
  fewer exclusions) is never recorded, and the source is swept again at the
  next tick. Naming it again unchanged leaves a running sweep alone.

#### `channels.retire`
- **Params**: `{ ids: string[] }`, the `id`s of sources to stop expecting.
- **Returns**: the same shape as `channels.list`, after the sources are
  retired. Each id must be expected and named by the caller, or the call is
  refused and nothing changes: an unknown id with
  ``invalid params: `ids[<n>]`: no expected source is named <id>``, another
  caller's source as in "Who may change a source". A retired source leaves
  `channels`, so it is no longer a coverage failure; its cursor and health are
  dropped, a sweep still running on it is discarded, an open outage need is
  closed (`cancelled`), its intake state (enrollment, any open pass and its
  lease, queued offers, receipts, ledger entries, audits, stalls, and pass
  metadata) is durably purged even if it was never enrolled (the pending purge
  is recorded atomically with the retirement in `channels.json`, any open pass
  lease is persisted in `intake.json`'s `pending_lease_releases` with its
  originating coordinator authority and TTL-safe `release_after_ms` bound until
  that matching coordinator confirms release or absence — or, for any queued
  sync lease release (matching, mismatched, local-fallback, or pre-upgrade
  untagged), until `now_ms >= release_after_ms` when the remote lease TTL has
  guaranteed expired without requiring the remote relay to be reachable — local
  leases release and acknowledge first while remote leases run
  concurrently outside channel/intake/sync locks with per-lease durable
  acknowledgement and target-only waiting, and a coordinator or lease-release
  failure returns an error for the affected source while keeping both retry
  markers intact without blocking unrelated channels' sweeps, events, or intake
  passes),
  and `retired` records when and by whom it was named, when it was retired, and
  `reason: "caller"`. Connector state is untouched.

#### `channels.event`
- **Params**: `{ source_id: string, event_source: string, item_id: string, at_ms?: number }`.
  `source_id` is a named source's `id`; `event_source` names the event path
  that delivered the item; `item_id` is the provider's own id for the item,
  the same id a sweep reads; `at_ms` is when the item arrived (default: now).
- **Returns**: `{ new: boolean, channel: ChannelRow, intake_queued: boolean }`.
  `new` is false when the item was already counted, by an earlier event or by
  a sweep. `intake_queued` is true when the item was queued for the channel's
  next intake pass (see `intake`); it is false when the channel never opened
  one or intake already has the item. An unknown
  `source_id` is refused with `no expected source is named <id>` and nothing
  is stored.

{% endraw %}
