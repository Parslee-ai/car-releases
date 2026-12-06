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

**Sweeps.** The daemon sweeps every named source at its interval. Each due
source is claimed under a lease that lasts one interval and is read on its
own, so one source whose provider never answers delays no other; when its
lease runs out the source is claimed again and the late answer is discarded.
`channels.expect` wakes the sweeper, so a newly named readable source is read
within seconds (`health.state: "pending"` until then).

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
`since_ms` and the `failure`) the moment it is first seen failing. Once it has
lasted one sweep interval, or at once when the sweep is overdue, the daemon
raises exactly one need for it: a system-level approval with id
`channel-outage:<id>:<since_ms>` and the option `acknowledge`. Repeated
failures of the same outage raise nothing more. When the source is read again
the approval is closed (`cancelled`), `outage` is cleared and
`last_healed_outage` records `since_ms`, `healed_at_ms` and `need_id` (null
when it healed inside one interval and no need was raised).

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
- **Params**: `{}`
- **Returns**: `{ channels: ChannelRow[], coverage_failures: number, retired: Retired[], excluded_kinds: string[], at_ms: number }`.
  A `ChannelRow` is `{ id, kind, account, container?, conversation?,
  exclude_conversations?: string[], named_by?: string, window_ms,
  sweep_interval_ms, sweep_deadline_ms, named_at_ms, cursor: string|null,
  last_seen_at_ms: number|null, last_sweep_ok_at_ms: number|null,
  last_sweep_attempt_at_ms: number|null, items_seen, connector: string|null,
  health, event_source?, event_path: { source: string|null, delivered, misses,
  last_event_at_ms: number|null, last_miss_at_ms: number|null,
  last_missed_item: string|null }, outage: { since_ms, failure, need_id:
  string|null }|null, last_healed_outage: { since_ms, healed_at_ms, need_id:
  string|null }|null }`. `connector` is `car-mail`, `car-calendar` or
  `car-messages` for a source a reader listed. `last_seen_at_ms` is the arrival time of the newest item the
  sweeps have seen. Rows are in `id` order. A `Retired` is `{ source:
  ExpectedSource, named_at_ms, named_by?, retired_at_ms }`, the latest
  retirement of each id that is no longer expected, in `id` order.

#### `channels.expect`
- **Params**: `{ sources: ExpectedSource[] }`, where an `ExpectedSource` is
  `{ id: string, kind: string, account: string, container?: string,
  conversation?: string, sweep_interval_ms?: number, event_source?: string,
  exclude_conversations?: string[] }`. `id` is the owner's
  stable name for the source (for example `slack:automata:C0123`); `container`
  is the workspace, tenant or folder; `conversation` the channel or DM inside
  it; `exclude_conversations` the conversations never read through it (none
  may be empty or equal `conversation`). An unknown field is refused.
- **Returns**: the same shape as `channels.list`, after the sources are stored.
  Every source is checked before any is stored, so one refused source stores
  none. Naming a source again updates it and keeps its `named_at_ms`. A
  source another caller named is refused (see "Who may change a source").
  Naming a retired id expects it again and drops its `retired` record.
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
  closed (`cancelled`), and `retired` records when and by whom it was named
  and when it was retired. Connector state is untouched.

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
