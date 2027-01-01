{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### host

The `host.*` namespace is the OS-integration surface — terminal/tray clients use it to provide a unified UI across multiple agents. See also [`docs/host-protocol.md`](../host-protocol.md).

#### `host.subscribe`
- **Params**: `{}`
- **Returns**: `{ subscribed: boolean, agents: HostAgent[], devices: HostDevice[], approvals: HostApproval[], events: HostEvent[], pending_signins: { conversation_id: string, standing_session: boolean, message: string }[], event_sequence: number, identity?: HostIdentity, pending_undos_loading?: true }`
- Registers the connection to receive `host.event` notifications. Returns the current snapshot.
- A host connection may receive `chat_model` with the shared remote Chat model ID. An empty string clears the cached shared choice. Changes also arrive as `sync.chat_model.changed` with payload `{model: string}`.
- **`pending_undos_loading: true`** means `events` does not name the open Undo requests yet: right after a restart, CAR may still be reading them from disk, and the answer does not wait for that. The same holds while the stored login is not active yet, for example without a network: `events` then names what this machine knows, and the login's own requests come once it is active. In both cases they arrive on this connection as `host.event` of kind `ledger.undo_requested`, with the same restriction as in the answer (an agent gets only its own). If CAR cannot read them, one `host.event` of kind `ledger.pending_undos_unreadable` says so, with `payload: { error: string }`, and the connection stays open. When the login's own data could not be opened, its requests still follow if a later try opens it. The field is absent when `events` names them all.
- **Handshake first.** The connection must have completed `server.handshake` (`{"protocol_version":N}`) with a success reply before `host.subscribe`; until then the call is refused with error code `-32005` and a message that starts `protocol handshake required:` and names `server.handshake`.
- **Who sees which records (#3419).** A session bound to a supervised agent (`session.auth { agent_id, token }`, or an outside credential acting as one) is subscribed to its own records only: the snapshot's `agents`, `approvals` and `events` hold only what is attributed to that agent (`approvals` also keeps a row its own connection raised), and the later `host.event` broadcasts it receives are only those whose `agent_id` is its own, plus the `approval.resolve_requested` fan-out for an approval its connection owns. `devices`, `pending_signins` and `identity` are unchanged. On macOS and Windows, an agent the host granted the watcher view (`agent_permissions.set_observer`) gets every record, as host sessions, the daemon-token operator and the CLI always do; its snapshot `agents` holds every registered agent too. Granting or withdrawing through `agent_permissions.set_observer` re-scopes a subscription that is already open; the snapshot already returned is not re-sent, so call `host.subscribe` again for it. A grant changed by another process (a hand edit of `agent-permissions.json`) applies to an open subscription only when it subscribes again. On Linux a walled agent cannot call this method at all, so for a walled agent the grant changes nothing there (CAR's own assistant runs unwalled and is scoped like any agent).
- **`identity` (added 2026-05)**: daemon-identifying metadata so hosts that connect to multiple daemons (e.g. one supervised by CarHost.app plus an ad-hoc `cargo run -p car-server` dev/eval daemon on a different port) can tell which one they're on and whether it's the supervisor lock owner.
  - `version` — `CARGO_PKG_VERSION` of the daemon binary
  - `pid` — daemon process id
  - `manifest_path` — absolute path to the agents manifest this daemon supervises or observes; `null` when no manifest is configured (HOME unset; embedder didn't install one)
  - `manifest_role` — exactly one of the lower-case strings `"owner"`, `"observer"`, or `"none"`. `"owner"` = this daemon holds the manifest's exclusive `<manifest>.lock`; `"observer"` = another `car-server` on the host owns it and this daemon runs in observe-only mode (Parslee-ai/car-releases#44); `"none"` = no manifest is configured
- The role can change once while the daemon runs: an observer whose manifest is in its own `CAR_HOME` takes over when the other daemon releases the lock (car#14569). The daemon then broadcasts `host.event { kind: "daemon.identity.changed", payload: <identity> }`, where the payload is this same `identity` object with `manifest_role: "owner"`. Replace the snapshot's `identity` with it. The event names no agent, so a connection bound to a supervised agent does not receive it unless it holds the watcher grant. An older daemon sends no such event; subscribe again to read the current role from one.

#### `host.agents`
- **Params**: `{}`
- **Returns**: `HostAgent[]` — agents explicitly registered into host state (callback clients via `host.register_agent`, multi-agent runners), **merged** with any registry-supervised agent that advertises `capabilities` (e.g. the flagship assistant, `parslee-core`, with `["chat"]`) and in-daemon declarative agents (tagged `kind:"declarative"` with `capabilities:["chat"]`). Supervised agents attach via `session.auth { agent_id }` and don't register into host state, so their `AgentSpec.capabilities` are read from the supervisor at request time (status/pid reflect the live supervisor; an explicit registration for the same id wins). This lets a host show a Chat tab by checking `capabilities.contains("chat")`.
- **Who sees which rows.** A session bound to a supervised agent (`session.auth { agent_id, token }`) gets only the row whose `id` is its own, on every platform. That holds for an agent with the watcher grant too: `agent_permissions.set_observer` covers `host.approvals`, `host.events` and `host.subscribe`, not this method. Host sessions, the daemon-token operator and the CLI get every row.

#### `host.devices`
- **Params**: `{}`
- **Returns**: `HostDevice[]` — native host apps currently linked to the daemon.
  `HostDevice` is status and capability metadata: `{ id, name, platform,
  capabilities, status, session_id?, updated_at, metadata }`. It is not a raw
  remote-exec or sensor-invoke surface; privacy-heavy phone capabilities still
  require dedicated, policy-gated RPCs.
- Parslee Core exposes this same read-only roster through its `linked_devices`
  tool when it is running as the supervised flagship assistant (agent id
  `parslee-core`; `car-assistant` is accepted as a server-side compatibility
  alias for pre-car#1107 clients), so the assistant can reason about the
  user's phone/tablet surfaces without gaining access to contacts, location,
  photos, microphone, or other private device data.
- With full-access approval, Parslee Core can also call `notify_linked_device`
  for a device that advertises `notifications.deliver`. That path sends only a
  title/body notification through `host.notify`; it is not contacts, location,
  photos, microphone, files, or arbitrary phone control.

#### `mobile.runtime`
- **Params**: `{}`
- **Returns**: `{ name: "Parslee Core", source: "car", url, token? }`.
- Returns the internal runtime payload Parslee can use after account sign-in to
  connect a consumer mobile app to this CAR runtime. `url` is the daemon
  WebSocket URL from `CAR_MOBILE_RUNTIME_URL` or the daemon bind address, and
  `token` is the current per-launch auth token when auth is enabled **and the
  caller holds host authority**. A session bound to a supervised agent, and any
  unbound client on a daemon that has a host token but did not authenticate with
  it, gets the response without `token`, as does every session on a daemon
  with no host token, which has no host.
- This method is protected by the normal `session.auth` gate. It does not grant
  host-management authority and does not expose the host token.
- For a phone off the local network, run CAR behind a reachable `wss://` relay
  or reverse proxy and set `CAR_MOBILE_RUNTIME_URL` before starting
  `car-server`. Parslee cloud mobile discovery returns the same shape under
  its `/mobile/runtimes` endpoints.
- When the daemon is signed in to Parslee and `CAR_MOBILE_RUNTIME_URL`
  is explicitly set, `car-server` best-effort registers this connection with
  Parslee at startup via `POST /mobile/runtimes`. Registration failure is logged
  but does not block local CAR startup.

#### `host.register_device`
- **Params**: `{ id?: string, name: string, platform: string, capabilities?: string[], status?: string, metadata?: object }`
- **Returns**: registered `HostDevice`.
- Ownership follows the registering WebSocket session. Re-registering the same
  `id` from the same session updates the row; another session cannot overwrite
  it.

#### `host.update_device`
- **Params**: `{ device_id: string, name?: string, platform?: string, capabilities?: string[], status?: string, metadata?: object }`
- **Returns**: updated `HostDevice`.
- Broadcasts a `device.updated` host event to subscribers. Only the owning
  session can update its device row.

#### `host.events`
- **Params**: `{ limit?: number = 100 }`
- **Returns**: `HostEvent[]` — a bare array of `{ id, sequence, timestamp, kind, agent_id?, message, payload }`, newest first. There is no `events` envelope: unlike the `host.subscribe` snapshot, whose `events` field holds the newest 50 rows in this same shape and order, this reply is the array itself, so a client reading `result.events` gets nothing. Lattice events about a connection, or naming an org, hidden from the signed-in Parslee account are left out of both, as a view: nothing is deleted from the event ring. Such an event recorded while it is hidden is not pushed to subscribers as a `host.event` either; it is still in the ring and its `sequence` is still used, so a subscriber can see a gap in `sequence` (see **Account scope** in [lattice](lattice.md#account-scope)).
- **Who sees which events (#3419).** An agent-bound session gets only the events whose `agent_id` is its own (an unattributed event such as `device.*` is not its own), and `limit` counts those, so it gets its own newest `limit` rather than its share of everyone's. On macOS and Windows, an agent the host granted the watcher view (`agent_permissions.set_observer`) gets every event, as host sessions, the daemon-token operator and the CLI do. On Linux a walled agent cannot call this method at all, so for a walled agent the grant changes nothing there (CAR's own assistant runs unwalled and is scoped like any agent).

#### `host.approvals`
- **Params**: `{ pending?: boolean, collaboration?: string }`
- **Returns**: `(HostApproval & { subscribed: boolean, answerable: boolean })[]`;
  with `pending: true`, the person's pending asks (below).
- Without `pending` (or with `pending: false`), newest first: the approvals
  ledger, described in the rest of this section, every row with exactly the
  fields it always had. `collaboration` is read only with `pending`.
- **Every other ask, in the unfiltered list.** For the person's own two
  surfaces (the host client and the signed-in dashboard) the list also holds
  every other ask the pending view lists, with the same `id`, and each of
  those settled in the last 24 hours, in the ledger row's shape: `action` is
  the question, `details` is the pending view's row for it (`kind`,
  `source`, `from`, `collaboration`, and the rest below), `options`,
  `status` (`pending` or `resolved`), `created_at` (when it was asked),
  `resolved_at` and `resolution` once settled, `presented` (false for quiet conversational asks),
  `subscribed: false` and `answerable: true`. `resolution` is the answer as
  this CAR holds it: the option or words the person chose, the reply that
  settled a thread question, `accept` or `decline` for a board item
  (`withdrawn` when its sender took it back), or a Lattice request's answer.
  A settled question asking everyone (`details.everyone: true`) also names
  who took it in `details.resolved_by` (their name, as `from` names people)
  and `details.resolved_by_account`, for every member it asked.
  Every one is read from the mechanism that owns that ask, the same read the
  pending view and the `collab.list` and `collab.wait` counts make, so the
  lists cannot disagree; settled asks survive a restart because each owner
  keeps them (the collaboration store, the Lattice request ledger, the work
  board). A source that cannot be read just now is missing from the list,
  which has no `unavailable`. Any other session gets the ledger alone, as
  before.
- **The person's pending asks (`pending: true`).** Every ask waiting on the
  person signed in here, oldest first:
  `{ count, attention_count, asks: [PendingAsk], scope, unavailable?: [{ source, org, sentence, parslee_sign_in? }] }`.
  `count` is the length of `asks`. `scope` is `{ hidden, reason }` for the
  Lattice requests: how many were left out because they are on a connection
  an organization vouched for that the signed-in account is not a member of,
  and why (`null` when none were). See **Account scope** in
  [lattice](lattice.md#account-scope). `attention_count` counts the rows that can
  raise an attention badge. Ledger approvals include `presented` in their row.
  A false value keeps the approval listed and answerable. Other asks and older
  rows default to presented. On each read, a direct decision, Lattice request
  or own-session question or decision waiting at least 168 hours gets
  `presented: false`. It stays pending and answerable. Missing, zero or future
  timestamps never quiet a row. A Lattice question from another device
  (`source: "lattice"`, `origin: "device"`) uses the request ledger's
  `asked_at_ms` just like a local question. Fleet snapshots carry only
  ledger approvals (`source: "agent"`, `kind: "approval"`). Their
  `asked_at_ms` is the approval's creation time, distinct from the snapshot's
  `as_of_ms`. Board items, collaboration questions and ledger approvals
  keep their own lifecycles. A pending ledger approval whose requesting coding
  session has ended carries `asker_ended: true`: the session that filed it
  (as the daemon recorded the filer, never an `agent_id` the caller only
  claimed) is no longer running, the session-end sweep has noted it, and no
  session continuing it is running in the approval's collaboration (the same
  seat by car#7302 lineage, whose rooms move with it; a new session that took
  the seat without lineage is not in the room). It stays listed and answerable
  like any pending approval, and is never resolved for the person, but it is
  not in `attention_count`, the
  `collab.list` and `collab.wait` `asks` counts or `asked_by`. For a remote
  approval the originating device supplies this mark over both direct and
  relay routes. Older devices omit the mark. The mark is
  worked out on every read, so it goes away when a continuing session runs. The
  unfiltered list carries the same `asker_ended: true` on that ledger row. Open collaboration and direct decision asks filed by a local session of your own account whose session has ended, and pending board handoffs whose item is labelled `owner_ended`, carry `asker_ended: true` the same way. Open collaboration asks with active `terms` also expose `expires_at_ms?` and `fallback_to?`; pending board offers older than 24 hours carry `expired: true`. A board ask read from a copy of the board that was 90 seconds old or more, or whose last check failed, carries `stale_reason`; accepting or declining it checks the board first. Each `PendingAsk` is
  `{ id, kind, ask_type?, goal_reminder?, account?, source, org?, from, question, options, collaboration, asked_at_ms, message_id?, everyone?, item?, request_id?, request_kind?, to?, origin?, remote?, asker_ended?, expires_at_ms?, fallback_to?, expired?, stale_reason? }`:
  - `id` is what `host.resolve_approval` takes as `approval_id`. A ledger
    row keeps its own id (`approval-…`); the other kinds use
    `ask:<org>:<collaboration>:<message_id>`, `direct:<org>:<conversation>:<message_id>`,
    `board:<org>:<item>` and `lattice:<request_id>`. Treat it as opaque.
  - `kind` is `decision` (a question asking the person, in a collaboration or
    a direct conversation), `approval` (a ledger row: a solo agent's approval,
    or an agent's approval raised for a collaboration), `handoff` or
    `assignment` (a work-board item waiting on the person to accept it), or
    `request` (a Lattice request to a person: a question, review, handoff or
    message another session or agent sent a person node outside any
    collaboration, as `lattice.requests` lists it).
  - Decision rows carry `ask_type` from the stored post. Only `question` identifies
    an ordinary question that can show a reply form. A `goal_reminder` points
    to a goal vote; never offer a typed answer for it, because a reply settles
    the reminder without a vote. For `unknown` or a missing field (older
    daemons), a room row offers only the conversation link. A direct row has
    no conversation link, so it may keep a typed answer. An unverified adoption still has no reply
    action. The sender's display name and message text never determine the type.
  - Open room and direct questions carry `account` for `host.resolve_approval`.
  - A pending room reminder can include `account` (the account that listed it)
    and `goal_reminder: { proposal_id, state, blind, actions, reason?, closed_reason?, adopts_at_ms?, adopts_on_accept? }`.
    Join `proposal_id` to the room's goal view for the proposal text. Offer a
    vote only for `open`, with both fields present and an explicitly allowed
    action. Otherwise link to the conversation. A `closed` reminder no longer
    authorizes a vote. For `unverified` or `unavailable`, CAR could not check
    the reminder or read the proposal. Never infer a deadline from the message.
  - Each action has `action` (`accept` or `object`), `allowed`, `seconds_first_goal`,
    optional `counts` toward the majority and an optional explanation in `reason`.
    `seconds_first_goal` is true only if this acceptance would supply the
    missing second for the first goal, even if the person has no majority vote.
    `adopts_on_accept` predicts immediate adoption from the confirmed history.
    A missing prediction or count means unknown. `adopts_at_ms` is the confirmed
    silence deadline in Unix milliseconds, when available. This is the earliest
    time for adoption by silence. CAR must still confirm that the room is open
    and caught up, then post the adoption.
  - Blind reminders link to the goal view and offer no actions or predictions.
    The goal view withholds objections until the reader votes or the proposal
    settles. This display rule does not guarantee secrecy. For a reminder vote,
    pass the row's `account` as `expected_account` and `message_id` as
    `reminder_message_id` to `collab.goal.consent`.
  - `source` is `collaboration`, `direct`, `agent` (a ledger row raised for no
    collaboration), `board` or `lattice`.
  - A `request` also carries `request_id` (its id in `lattice.requests`),
    `request_kind` (`question`, `review_request`, `handoff` or `message`),
    `to` (the person it asks, by name), `origin` (`local`, `device`,
    `another_owner` or `unknown`, as `lattice.requests` says) and `remote`
    (the asker's CAR, or `null`). Its `options` are `["approve", "deny"]`
    for a review and empty otherwise. A review that has an approve/deny row
    right now is listed once, as that `approval`, never also as a request.
    A request is in no collaboration, so it is counted in the unscoped view
    and `collab.wait`, never in a collaboration's.
  - `from` is who asks (a member's name as `collab.list` shows it, or the
    agent's name). A question one of another person's sessions or supervised
    agents asked on their CAR is from that session, and its row adds
    `from_owner`, the person's name, as `collab.read` does; it is never shown
    as from the person; `question` is the question's text, the approval's action,
    or the board item's title; `options` are the choices the ask offers (empty
    for a question that offers none; `["accept", "decline"]` for a board item).
  - `collaboration` is `{ id, title }` for an ask in a collaboration (an
    approval is in one when its `details.collaboration` names it), else
    `null`. `message_id` is the question's message id; `item` the board item.
  - `everyone: true` marks a question asking every person in its
    collaboration (`collab.message` with `ask: "everyone"`): it is listed for
    each of them, and the first answer, from any of them through any route,
    takes it off every one of their lists and counts. Who took it, and what
    they answered, is on the question's `ask` mark in `collab.read` and
    `collab.conversation`.
  - When an enrolled device owns an approval, its row also carries the device
    name (`device`), `details` and optional `a2ui` for the approval preview,
    `as_of_ms` (when that device made the snapshot), and `answerable` and
    `stale` flags. A recent sealed relay snapshot can supply the current
    view when the devices cannot connect directly. Older and last-known
    direct rows are marked stale and stay visible with their device name.
    A verified relay route may still accept a decision for the originating
    device to validate. Stale rows do not add to the confirmed attention count.
    While the device roster is busy (its lock is not free within the
    two-second read budget), CAR still reads each device on the last known
    roster directly. Those rows are current (`stale: false`) but
    `answerable: false`, because answering re-checks the device against the
    live roster. The roster-wide `device` gap (no `device` field) and each
    current remote row blocked by that read carry the same optional
    `roster_busy` object, for example
    `{"holder":"a personal sync pass","minutes":3}`. Minutes measure the
    observed busy interval in whole minutes (zero means under a minute),
    which can span multiple holders. The holder is a fixed activity label
    from that roster snapshot or `"unknown"`. Treat unrecognized labels as
    unknown. Older daemons omit the object. Never infer a cause from the
    sentence. An unreachable device has its own gap and its cached rows
    stay stale, without this marker. CarHost can show the roster status
    even with no requests. Device gaps do not add to the badge or make
    the list partial.
  - With `collaboration` (a handle from `collab.list`), only that
    collaboration's asks. A plain @-mention is never an ask, and a question
    asking someone else, a resolved approval or an answered question is not
    listed.
  - `unavailable` names a source that could not be read just now, such as
    an organization's shared work board, the Lattice request ledger, or an
    enrolled device (`source: "device"`). A device's last-known rows can
    remain visible with `stale: true`. A missing row from an unavailable
    source is not evidence of an answer.
    A `source: "sync"` gap means the current owner's journal has unreadable
    records, the sync keeper reports a pending roster, or this device is
    waiting for sync approval. Treat the visible
    count as partial even if the roster listed no other devices. This gap reports no device names or underlying errors.
    A row whose own read failed because the Parslee sign-in has to be
    redone also carries `parslee_sign_in` (`signed_out` or `expired`). A
    device certificate that waits on a sign-in for one organization is its
    own row, `{ source: "certificate", org, account, email, sentence, parslee_sign_in }`
    (`account` is the account id of the login whose sign-in renews it, to pass
    as `auth.start` `account`; `email` is that login's email, or null),
    and never marks another source's row (car#10175). A board read blocked
    by that same certificate is shown once for the organization and login.
    Independent failures, including rate limits and service outages, keep
    their own rows even in that organization. CarHost warns when it cannot
    read an `unavailable` list or row, even alongside readable failures.
  - Only the person's own two surfaces read it: the host client and the
    signed-in dashboard. Any other session is refused with a JSON-RPC error
    ("Only the person answers their own asks…").
- Every row has the same readiness fields as `host.request_approval`, computed
  from current subscriptions whenever the list is read. Subscription changes
  therefore update readiness without replacing the approval.
- Resolved rows stay for 24 hours from `resolved_at`, including across daemon restarts, or until `host.dismiss_approval` removes them. Restart preserves the row id, resolution, `resolved_at`, `resolver`, and presentation choice without replaying `approval.requested` or `approval.resolved`. `resolver` carries the daemon-stamped `{principal, transport}` from the resolving connection or trusted transport, as described under `host.resolve_approval`. Disconnect reaping (`agent_gone`) has no resolver (`None`, omitted on the wire); older rows may also omit it. Reading the ledger drops expired resolved rows using their original resolution time (creation time only for older rows without `resolved_at`). Creating an approval also drops pending rows older than 24 hours unless a high-risk-method gate is still waiting on them; no event is sent for a pending row dropped that way.
- Resolution, dismissal, disconnect reaping, withdrawal, and hidden-row creation each save one complete floor-journal revision before changing the live approval ledger or publishing an approval event. The saved resolved row includes its resolver before the transaction commits. The resolution audit sink runs only after that commit and after `approval.resolved`. A failed save calls no resolution sink, restores the prior floor and ledger and returns a persistence error; disconnect cleanup logs that error because its socket has already closed. Withdrawal still removes the asker's pending question and records its reason; it does not create an owner decision.
- **Who sees which approvals (#3419).** An agent-bound session gets only the approvals raised for it (`agent_id` is its own) or by its own connection, so another agent's `details.params_preview` never reaches it. The approval the high-risk-method gate raises for an agent's own call is attributed to that agent, so it stays visible here. On macOS and Windows, an agent the host granted the watcher view (`agent_permissions.set_observer`) gets every approval, as host sessions, the daemon-token operator and the CLI do. On Linux a walled agent cannot call this method at all, so for a walled agent the grant changes nothing there (CAR's own assistant runs unwalled and is scoped like any agent).

#### `host.fixes`
- **Params**: `{}`
- **Returns**: `{ fixes: [{ key, kind, area, sentence, account?, devices?, count?, device_id?, records?, newest_ms?, retirable?, action?, org?, channel?, since_ms?, detail?, car_version?, failures?, log? }], unsettled: string[] }`
- What only the person can fix, for CarHost's Needs You (car#8925). Each row
  is read from state CAR already keeps when this is called and is keyed by
  its cause (`key`), so the same cause is one row however often it is read,
  and the row is gone once the cause is. A client announces a `key` once
  and takes the announcement down when the row leaves the list. `sentence`
  is one plain sentence for the person; `area` is where it is fixed
  (`sync`, `relay`, `messaging`, `board`, `assistant_plugins`). `unsettled` lists keys CAR cannot decide yet (just
  after it starts, or after it stopped trying an org); a client keeps a row
  it already shows for such a key and neither withdraws nor re-announces it.
  A cause is over only when its key is in neither list.
- `kind: "sync_key_mismatch"` (`key: "sync.key_mismatch"`, `area: "sync"`):
  records from `count` of the person's other devices do not decrypt here,
  because those devices sync under a different key. `devices` names them.
  Records from an id that no device on the sync device list wrote are not
  counted here: each such id is its own `sync_unlisted_writer` row. `account` is the login whose sync it is; a client signed in as
  another account does not show it. It ends when every device's records decrypt; a sync pass that
  fails for another reason does not end it. While this login's devices are
  withdrawn (sign-out, or its credentials cannot be listed) the key is
  `unsettled`; a client clears rows on its own account change. With no
  Parslee login activated and CAR's credential hint saying it is signed out,
  there is no personal sync to wait for, so the key is in neither list; the
  same holds for a withdrawn login once that hint says signed out. Sessions are told only
  that those items are not in the board's view (`board.list` `not_in_view`).
- `kind: "sync_unlisted_writer"` (`key: "sync.unlisted_writer:<device_id>"`,
  `area: "sync"`): `records` records in this account's sync came from
  `device_id`, which no device on `sync.devices` or the announced endpoints
  is, and do not decrypt here, so CAR cannot tell which device wrote them (an
  old smoke test, or a device that never synced under this key). `newest_ms`
  is the newest one's stamp. `action` is `{ method: "sync.remove_device",
  params: { device, set_aside_only: true }, label }`: it sets those records
  aside, and refuses rather than removing a device if the id is no longer an
  unlisted writer by the time it is called; `retirable`
  says whether it will be accepted now (only once the id has written nothing
  for a day). Setting aside deletes nothing; a record the id writes after it
  raises the row again. `account` is as for `sync_key_mismatch`, and it ends
  the same way, or when its records are set aside.
  Optional `pending_join: { device: string, name: string }` names one current
  manual request on this account claiming this writer. Its `device` is the
  certificate ID from `sync.join_status`. The row and Set aside action keep the
  journal ID. Missing, expired or ambiguous matches omit the field. Treat the
  name and claim as display context only. Verify the device and code through
  the normal manual flow. A claim proves no ownership and grants no authority.
- `kind: "relay_unreachable"` (`key: "relay.unreachable:<org>"`,
  `area: "relay"`): this CAR's inbox pulls from `org`'s Parslee relay have
  failed for at least an hour, since `since_ms`, through transport failures,
  an unreadable reply, a 5xx, or the relay reporting itself unavailable;
  `detail` is the last error. The start survives a daemon restart. Relay
  mail waits up to 24 hours, then expires. A pull the relay answers, even
  with a refusal, ends it; a rate limit (the relay's or CAR's own) changes
  nothing. Sends and directory reads do not end it. When no pull has failed
  for 30 minutes (CAR stopped pulling the org, say its relay certificate
  lapsed) the key moves to `unsettled`, and 24 hours after the last failure
  it leaves both lists. If failures resume before expiry, an earlier notice
  stays unsettled until the new run qualifies for an hour or the relay
  answers. A failure at or after expiry starts a new outage.
- `kind: "relay_uncollected"` (`key: "relay.uncollected:<org>"`,
  `area: "relay"`): `org`'s Parslee relay answers, but for at least an hour,
  since `since_ms`, this CAR has not collected and confirmed all the mail
  waiting there for it (car#16113). `detail` says why: it has no certificate it
  can use, its list of revoked devices is too old, the relay refuses the request
  or the confirmation, or a fault on this computer keeps some mail waiting. The
  first two count only while Parslee has answered this CAR's request for its
  trust document in the last 30 minutes, so a computer that is only offline does
  not get this row. A certificate reason never names the login. It ends
  when that step works again, and on sign-out. Mail CAR leaves waiting on
  purpose does not count, nor does an org whose relay is off. The start is
  kept in memory: a daemon restart, or 30 minutes with no try (the computer
  slept), starts the hour again. While `relay_unreachable` is listed or
  unsettled for the org, this row is left out.
- `kind: "messaging_down"` (`key: "messaging.down:<channel>"`,
  `area: "messaging"`, `channel: "slack" | "imessage"`): a messaging channel
  the person turned on cannot carry approval prompts to them (car#8924).
  Raised at once when Slack refuses CAR's token (its Socket Mode loop then
  stops as `disconnected`) or refuses a post for good (a revoked bot token, a
  channel the bot cannot post in); raised after a persistence threshold when
  an unbroken run of failed sends spans five minutes (an approval whose
  every retry fails; failures more than five minutes apart start a new run)
  or Slack's connection keeps failing, or never finishes connecting, for
  ten. A failed post while Slack's connection is up is not an outage, and a
  token Slack refuses after the person saved new ones does not count. `since_ms` is when it went down
  and `detail` is the service's or network's words. A briefer run of
  failures, and a channel with nothing sent or connected since the daemon
  started, are `unsettled`. A channel that was down when the daemon stopped
  stays in `fixes` after a restart, with the same `since_ms`, until it is
  judged again (see `messaging.status`). A successful send or connection ends it, and so
  does saving new Slack tokens with `messaging.config.set`, which also starts
  a disconnected Slack again. A channel turned off is in neither list.
  `messaging.status` reports the same judgment as `health`.
- `kind: "messaging_setup_incomplete"` (`key: "messaging.setup:<channel>"`,
  `area: "messaging"`, `channel`, `missing`): a channel the person turned on
  is not set up far enough to carry approval prompts. `missing` is
  `slack_tokens` (no bot and app tokens saved), `slack_channel` (no channel
  to post in) or `paired_handle` (iMessage with no paired phone). It is read
  from the saved messaging config, so it is raised at once, survives a
  restart, and ends when the missing piece is saved or the channel is turned
  off. While it is listed the channel's `messaging.down:<channel>` key is in
  neither list, because nothing has been tried that could fail; the one
  exception is a Slack with tokens but no channel that is already `Down`
  (say its token was refused), which is listed as down instead.
- `kind: "board_key_missing"` (`key: "board.key_missing:<account>:<org>"`,
  `area: "board"`, `account`, `org`, `since_ms`): this device has held no copy of the
  current key of `org`'s shared board for at least an hour, since
  `since_ms`, so it can neither read nor write that board. Only a CAR that
  holds the key can copy it. Every running one does so by itself: it reads
  each of its org boards once a minute to flag items whose session ended,
  and at least every five minutes that read checks which devices in the
  org's verified directory lack a copy, even when nothing on the board
  changed. A device that joined shows in that directory within half an
  hour. So the person's part is to have CAR running on such a device. A shorter wait is `unsettled`. A board open that finds
  this device's copy ends it, as does leaving the org. The row belongs to
  `account`, the signed-in member whose certificate the board used. The
  start is kept in memory. Until the first check after restart, the key
  for each of that account's orgs is `unsettled`. While a membership refresh
  is pending, the last listed account's orgs can only keep existing notices;
  switching, removing, or signing out clears that cached account until the
  new listing completes.
- The coding assistants' CAR plugin (car#10178), read only from the record
  the release follow writes at `~/.car/doctor/assistant-plugins.json`. The
  first `car` of a new release, and the daemon at start, run that follow
  in the background. Its output goes to `~/.car/logs/assistant-plugins.log`,
  and the record's `log` names that file; a follow run by `car update` or
  `car doctor --repair` prints to the terminal and names no log. A record
  written by another CAR version raises nothing, nor does one written
  before this change (it carries none of the fields below). All three
  kinds carry `car_version` and `since_ms`, the time on the record: when
  the follow ended, or when it started if it has not. While a follow
  retries, the record keeps the failures and unresolved problems the last
  one of the same release found, so their rows stay.
  - `kind: "assistant_plugins_follow_unfinished"`
    (`key: "assistant_plugins.follow"`, `area: "assistant_plugins"`, `log?`):
    the follow started at least an hour ago and never recorded an end, so
    it died or was killed. While it is younger than that, and the last
    follow recorded no failure, the key is `unsettled`.
  - `kind: "assistant_plugins_follow_failed"` (same key and area, `failures`,
    `log?`, `detail`): one or more steps failed. `failures` is
    `[{ step, error }]`, where `step` names an assistant (`Claude Code`,
    `Codex`, `Antigravity`, `Grok`, `Kiro`, `Muse`), `starting the
    background follow`, `reading the CAR plugin's state` or
    `client libraries`, and `error` is up to the last ten
    lines that step printed. `detail` is the first failure's `error`, and
    `sentence` quotes its last line.
  - `kind: "assistant_plugins_unresolved"`
    (`key: "assistant_plugins.unresolved:<digest of the problem>"`,
    `area: "assistant_plugins"`):
    a problem the follow reports but does not fix, one row each, where
    `sentence` is the line the follow printed and names the command that
    fixes it. A plugin the person turned off or removed has no row. One
    that is on and comes from their own folder or URL has a row for Claude
    Code and Codex, because it does not follow releases; for Grok and Muse
    CAR leaves such a plugin as it is, with no row. For Claude Code reading the plugin that ships with CAR in place, a stale cached
    copy is fixed only by an uninstall and reinstall that can turn a
    disabled plugin back on, so it is reported and never run (car#8503);
    that command is offered only when the `car` marketplace is that shipped
    folder.
  The follow runs again an hour after a failed, unfinished or unresolved
  one, rather than a day after a clean one. A failed or unfinished follow
  of this release also shows in `car doctor`, and `car doctor --repair`
  runs it again and rewrites the record; a row ends when a later follow
  records no failure and nothing left to run.
- Host-only: the host client and the operator CLI. FFI: none; the generated
  host wrappers cover package clients.

#### `host.register_agent`
- **Params**: `{ id?: string, name: string, kind: string, capabilities?: string[], project?: string, pid?: number, display?: object, metadata?: object }`
- **Returns**: registered `HostAgent` (with assigned `id` if not provided)

#### `host.unregister_agent`
- **Params**: `{ agent_id: string }`
- **Returns**: `{ ok: boolean }`

#### `host.set_status`
- **Params**: `{ agent_id: string, status: "idle"|"running"|"waiting_for_approval"|"paused"|"completed"|"errored"|"stopped", current_task?: string, message?: string, payload?: object }`
- **Returns**: updated `HostAgent`
- Broadcasts an `agent.status_changed` event to subscribers.

#### `host.notify`
- **Params**: `{ kind?: string = "host.notification", agent_id?: string, message?: string, payload?: object }`
- **Returns**: the recorded `HostEvent`
- Native hosts may honor `payload.target_device_id` to ignore notifications
  intended for another linked device.

#### `host.request_approval`
- **Params**: `HostRequestApprovalParams` (the flattened `CreateHostApprovalRequest` plus presentation controls) — `{ agent_id?: string, action: string, details?: object, options?: string[], system_level?: boolean, deadline?: number, a2ui?: { components: object[], dataModel?: object }, present?: boolean, only_if_floor_clear?: boolean, request_key?: string }`
- **Returns**: `HostApproval & { subscribed: boolean, answerable: boolean }` on acceptance, or `{ refused: true, reason: "floor_busy" }` for a busy-floor refusal.
- `request_key` (1 to 128 characters, caller-chosen) makes the create
  idempotent. While a row the same opener created with that key is still
  pending, a repeat request returns that row unchanged: no second row, no
  second `approval.requested`, no second phone question. A caller whose create
  reply was lost (a timeout, a dropped connection) retries with the same key
  to learn the row's id, or withdraws it by key with `host.withdraw_approval`.
  Keys are matched per opener (see `host.withdraw_approval`), so another
  principal's key never matches. Once the row is settled or withdrawn, the key
  opens a fresh row.
- `present` defaults to `true`. Set `false` to open an approval row without
  opening, presenting, or parking a phone question. The pending row still
  lists in `host.approvals` and the standup/dashboard can resolve it through
  `host.resolve_approval` with one of its `options` (for example `ask`, `leave`,
  `skip`). Existing ownership and `answerable` rules still apply; use
  `system_level: true` for a row the owner answers. The presentation choice
  survives restart until the row is settled or pruned.
- A row whose `details.method` is `coding_session.permission` is a coding
  session's permission prompt, raised by the CAR plugin's
  `car session-permission-hook` (car#8561), or by `car acp run` with no
  terminal for an ACP agent's permission request (car#8566). Its `details`
  are exactly
  `{ method, params_preview: { session?, folder?, branch?, tool, command? | url? } }`
  and its options are `approve` and `deny`. Answering it with
  `host.resolve_approval` from a host session (CarHost), the signed-in
  dashboard, or a paired phone answers the prompt in the session's terminal.
  An answer from an agent-bound session or a daemon-token connection does not:
  the hook ignores it and raises a fresh row. CarHost shows the session,
  folder, branch and the exact command or web address, and the
  phone summary names the same fields. The hook raises it with `present: false`
  after 8 seconds and again with `present: true` and `only_if_floor_clear: true`
  after 60, and withdraws it when the prompt is answered at the keyboard.
  `car acp run` has no keyboard to wait for: it raises the row with
  `present: true` and `only_if_floor_clear: true` at once, holds a
  `present: false` row while the floor is busy and tries the phone again
  every 30 seconds, names the agent in `session` (its `agentInfo` name and
  version), sets the row's `deadline` to the end of the run's `--timeout`, and
  withdraws its rows when the run ends. When the row's `delivery` shows the
  phone given up on (`released_at_ms` set), `car acp run` keeps waiting for an
  answer in CarHost and tells the ACP agent that asked, in ACP's extension
  terms: an `_ai.parslee.car/permissionDelivery` notification at once, with
  `sessionId`, `toolCallId`, `state: "phone_unreachable"`, the `channels` that
  were `undeliverable` or `no_channel`, and a `message`; then the same object
  under `_meta["ai.parslee.car/permissionDelivery"]` on its
  `session/request_permission` answer, and as `delivery` on the permission's
  record in `car acp run --json`. CAR advertises it as
  `clientCapabilities._meta["ai.parslee.car/permissionDelivery"]: true`.
- A row whose `details.collaboration` names a collaboration is that
  collaboration's Approval ask (see `host.resolve_approval`). It offers
  exactly Allow once (`approve`) and Decline (`deny`): `options` must be those
  two or left out (they are then filled in), and any other options are refused
  with a sentence saying to post a question in the collaboration instead. It
  is always raised system-level, whatever `system_level` says, because the
  person answers it, never the session that raised it.
- An agent bound to a work context (an org or account context from
  `agents.upsert`'s `work_context`) may call this method only when the
  context's account, the agent's owner, is this CAR's operator: the Parslee
  account active on this CAR (`car auth accounts`). The approval then goes to
  the operator like any other. When the owner is someone else, or nobody is
  signed in, the call is refused as a structured error (code `-32003`) with a
  sentence naming the owner's account and org, `data.reason:
  "not_the_agents_owner"`, `data.owner` (the context's account) and
  `data.route: ["collab.message", "collab.wait"]`, and no row is raised: an
  approval here would reach the operator, not the person the agent works for.
  Ask the owner in a collaboration with `collab.message` (`ask` set to the
  owner) and wait for the answer with `collab.wait`.
- **Phone delivery (`delivery`, car#8923).** Once the phone floor tries to
  send a row's prompt, `host.approvals` adds `delivery: { channels:
  { [channel: "imessage" | "slack"]: ChannelDelivery }, released_at_ms?:
  number }`. Each `ChannelDelivery` has a `state`:
  `delivered { at_ms, attempts }`; `retrying { attempts, next_attempt_at_ms,
  reason }` after a definite non-send, retried after 10 s, 30 s, 90 s and
  270 s, five attempts at most; `unconfirmed { since_ms, attempts, reason }`
  when the transport cannot say whether it sent (never resent; after two
  minutes it becomes undeliverable); `undeliverable { at_ms, attempts,
  reason }`; and `no_channel { at_ms, reason }` when the channel is on but has
  nowhere to send (no paired phone, no Slack channel) or did not start (a
  Slack with no tokens saved; car#10123), so every enabled channel is listed.
  When such a channel starts while the prompt is still pending, it becomes due
  again and the prompt is sent to it.
  A Slack refusal that a
  retry cannot fix (`invalid_auth`, `token_revoked`, `channel_not_found`,
  `not_in_channel` and the like) is undeliverable at once; `ratelimited` is
  retried; any other Slack error, a post with no answer within 30 s, and a
  send the daemon stopped during are `unconfirmed`; its two-minute hold
  counts from the first restart, however many follow (car#9067). When every
  enabled channel has given up and no channel ever delivered the prompt (a
  channel that delivered and was turned off since still counts), the daemon
  sets `released_at_ms`, gives the phone floor to the next question, and
  emits `approval.undeliverable` (`{ approval_id, reason, delivery }`, scoped
  to the requesting agent) once, with one `conversation.approval_undeliverable`
  line in `alerts.jsonl`. The release is saved before the event and alert go
  out, together with the requester and delivery state they need, so a daemon
  that stopped in between sends them after it restarts, with no phone channel
  attached and after the row has left the ledger. The report counts as sent
  only once the alert is on disk; a replay never writes a second alert for the
  approval, and the event keeps the id `event-approval-undeliverable-<approval_id>`.
  The event is saved with the floor before the report counts as sent, and a
  restarted daemon puts it back in `host.events` for 24 hours (at most the
  newest 100), so a requester that was disconnected through a restart still
  reads it, with its original id and timestamp and a new `sequence`
  (car#9324). The
  row stays pending and answerable on the Mac, and a coded reply to a prompt
  that may have arrived still answers it. Every change to the state emits
  `approval.delivery` (`{ approval_id, delivery }`). Rows the phone never
  tried, and rows read from an older daemon, have no `delivery`.
- Every accepted row carries `presented: boolean`: `false` for `present:false`,
  `true` otherwise. It travels in the request reply, `host.approvals`, the
  `host.subscribe.approvals` snapshot, durable approval records, and full-row
  `approval.requested` and `approval.resolved` event payloads (including
  auto-cancellation). These are the events that announce an approval row;
  `approval.resolve_requested`, `approval.self_resolved`, `approval.withdrawn`
  and refusal events describe lifecycle actions, not new rows.
  CarHost on iOS, Android and macOS keeps hidden rows in its approvals view
  and lets the owner answer them, but skips notifications, sounds, banners and
  new-request activity announcements. Attention badges/counts exclude hidden
  rows; list membership and empty states still include them. Android has no
  separate approval badge. Old stored rows and payloads from older daemons
  without `presented` mean `true`; durable hidden ids from the initial
  `present:false` implementation are migrated to `presented:false` on restart.
- `only_if_floor_clear` defaults to `false`. Set `true` to atomically refuse
  while an owner question is current, including a prior approval awaiting its
  next mirror tick. Refusal creates no approval row or queued topic, returns
  `floor_busy` in this call, and is saved in the owner-floor journal and an
  `approval.request_refused` host event. It can never deliver later. A clear
  floor admits and opens an eligible system-level question under the same lock;
  session-owned and `ws.method:` rows retain their existing transport exclusion. Each transport
  retains its existing once-per-presentation delivery reservation. Physical
  delivery still requires an enabled, paired transport. With `present: false`,
  the busy check still applies, but acceptance only opens the row.
  The guarded reconciliation also opens topics for older eligible pending rows
  on a daemon with no messaging transport; those rows keep the floor busy
  until settled or expired, although no transport sends them.
- `capabilities.list` advertises `present` and `only_if_floor_clear` in the
  `features` array of this method's own entry. Check that entry before sending
  these fields to an older daemon, which could ignore unknown fields. The same
  array carries `assistant_asks` on a daemon that routes an ask from an agent
  other than the bound owner assistant to that assistant (CAR-608, below)
  instead of refusing it with `not_owner_assistant`.
- `subscribed` is literal: whether the requesting session is subscribed to host
  events (the same meaning as `host.subscribe`'s `subscribed`). An unsubscribed
  session receives neither `approval.resolve_requested` nor
  `approval.resolved`, whatever kind of row it raised. Daemon-raised rows have
  no requesting WebSocket session and report `subscribed: false`.
- `answerable` says whether a host's decision can take effect through its live,
  authenticated owner channel. A system-level row is precisely one with no
  owning `client_id` (`system_level: true` at creation); the owner resolves it
  directly in the ledger, so it is answerable independently of the requesting
  session's subscription. A host reading the row or resolving it already has
  that live owner channel. It is also `true` for a session-owned row whose session is subscribed. It is `false` for a
  session-owned row from a session that never completed `server.handshake` +
  `host.subscribe`: a host's answer to that row is an
  `approval.resolve_requested` the session will never receive, so the row stays
  pending and a host trying to resolve it gets `owner_not_connected`. The daemon
  logs a warning for that case. A `system_level` row from an unsubscribed
  session (`subscribed: false, answerable: true`) can be decided, but the
  requester will not hear `approval.resolved`: it has to poll `host.approvals`
  to learn the outcome. The row is created in every case. Subscribe first, and
  set `system_level`.
- `action` is **required**: the one-line summary every approval surface shows.
  `details` is the structured payload surfaces render underneath it (the macOS
  dashboard as typed fields, the Windows tray and the iMessage/Slack prompts via
  `car_proto::approval_summary`).
- A gate-raised row includes `{ method, params_preview, params_preview_shortened? }`.
  The preview is for display only. Approval runs the original request with all
  its parameters. The daemon aims for 2,000 serialized bytes by shortening long
  strings in named fields. Only when it shortens those fields does it include
  `params_preview_shortened`, a list of JSON Pointers into `params_preview`.
  Each pointer (for example, `/reply/request/body`) names a nonempty string
  ending in `… (N more characters not shown)`. To keep lists and short fields
  intact, the preview and its pointers can take up to 16 KiB together. If they
  still cannot fit, `params_preview` is one marked text excerpt and the daemon
  omits the pointer list.
- A row mirrored from Chat for a request other than `meeting_agreements` has
  `{ source: "chat", session_id, agent_id, tool, target, deadline, params_preview }`.
  It also carries `working_folder` when the [Chat approval frame](agents.md)
  supplies it as a string, and can carry `calendar_event_summary` for a calendar
  update or deletion. That summary describes the current event. Surfaces render
  the tool, target and parameters (never `session_id`). The Mac approval preview
  shows the current event alongside the requested update or deletion.
  A `meeting_agreements` row carries `review_session_id` in
  place of `session_id` and omits `params_preview`. An
  agent can instead name its payload with `details.kind`, which the macOS host
  renders as typed fields: `message_send` takes `{ text, target: { counterpart?,
  chatName?, id?, service? }, sourceEmail?: { sender?, subject?, receivedAt?,
  accountName? } }` and shows the recipient, the message and the email it
  answers; `message_send` may add `summary`, the agent's reason for the text, shown as
  Why; `email_reply` takes `{ to, cc?, subject, body, from? }`; `human_request`
  takes `{ question, context?, options?, approveMeans?, requester? }` and shows
  the question and what Approve answers. `colleague_request` is a colleague's
  request that one of the person's agents merge, approve, deploy, delete,
  spend, send outside the organization or change access; it takes
  `{ requester, agent?, operation?, target? }`, with `action` saying what would
  happen. The macOS host labels its buttons Allow once (resolution `approve`)
  and Decline (`deny`), and while CarHost is not the active app it raises a
  banner titled "<requester> asks <agent>" with those two buttons, which
  answer it through `host.resolve_approval`; `approval.resolved` takes the
  banner down however it was answered. Any other
  `kind` gets the generic rendering. The macOS Chat preview shows
  `working_folder` as "Working folder". A row claiming `source: "chat"` can
  fall back to the generic rendering if it carries an unrecognized top-level
  `details` key or lacks a text `session_id` or `tool`. `action` and every
  parameter name and value are agent-authored, so surfaces show each without
  its line breaks: collapsed to one line, or kept inside a labelled block of
  its own. On macOS the generic rendering is never JSON: each field is a
  labelled row, with nested objects flattened into their parents' labels. A
  line break in agent text can't add a line that looks like a field the
  surface wrote. The text summary also prints a parameter's name quoted
  (`"path": /etc/hosts`), so a parameter named `Agent` can't pass for the
  renderer's own `Agent:` line. Bidirectional control characters are dropped
  from those lines, and Slack receives agent text with `&`, `<` and `>`
  escaped, so it can't open a link or a mention. The iOS and Android cards
  read Risk and Reason only from the top level of `details`, never from
  `params_preview`. `options` defaults to `["approve", "deny"]`.
- `a2ui` draws the approval as an A2UI v0.9 component tree, for a host that
  renders A2UI (CarHost on macOS). The host shows it under its own header and
  its own Approve and Deny controls. The daemon checks it with
  `car_a2ui::approval_surface` and refuses the whole request if it fails:
  every component needs an `id`, one must be `root`, and only display
  components are allowed (`Text`, `Row`, `Column`, `List`, `Card`, `Divider`,
  `Image`, `Icon`, `Chart`, `Spacer`, `Badge`), at most 64 KiB. Anything that
  takes input, plus `Tabs` and `Modal`, is refused, because an agent-drawn
  Approve button would be a forged control on the card where a click is a
  decision. An `Image` must be a `data:` image the card carries itself; a
  remote, relative or data-model-bound address is refused, because a host
  would fetch it when the card opens, before the person decides. The stored
  row's `a2ui` is the checked `A2uiSurface` (`surfaceId: "approval"`), not the
  request as sent. `action` and `details` stay required context: the Windows
  tray, iOS and Android, and the iMessage and Slack prompts show those, not the
  tree. A request with `a2ui` and empty `details` (absent, null, `{}`, `[]` or
  `""`) gets `details: { "card_text": "<the card's text, one line per Text
  component in layout order>" }`; one whose card has no text either is
  refused. When a row has both `a2ui` and a `details.kind` layout, CarHost
  shows `a2ui`.
- `system_level: true` opts the row out of per-session ownership so any
  authenticated session (typically CarHost or `car-host approve`) can resolve it.
  Agents requesting user approval should always set it: such a row is the
  person's decision, and the requesting agent itself is refused if it tries to
  resolve it (#3453). Session-owned (the default) is the agent's own record,
  resolved by the requesting connection; a host that resolves it only forwards
  the decision to that connection as `approval.resolve_requested` (the host
  gets the row back still `pending`). If that connection is not currently
  subscribed, the host instead gets the error `approval '<id>' is owned by
  session '<owner>' which is not currently connected`.
- `agent_id` is **stamped by the server** from the session's authenticated agent
  binding when the session has one, so an agent cannot attribute its request to
  another agent or leave it unattributed. The assistant gate applies only to
  agent-originated `host.request_approval`; daemon-raised and owner-raised rows
  pass. An unbound owner connection retains its advisory `agent_id`. When the
  resulting id names an agent, that agent's status auto-flips to
  `waiting_for_approval`.

> Earlier revisions of this page documented the params as
> `{ agent_id?, title, description?, context?, required_approvals? }`. No such
> fields exist — the handler deserializes `CreateHostApprovalRequest`, and a
> payload in the old shape is rejected because `action` is required.

#### `host.resolve_approval`

CarHost adds `confirm_owner_answer: true` for collaboration decisions.
For an opted-in local agent question only, the daemon requests fresh macOS
device owner authentication before posting. Cancellation or timeout leaves
the ask pending. The flag alone provides no evidence. Dashboard, agent and
legacy answers receive no owner attestation.

- **Params**: `ResolveHostApprovalRequest` — `{ approval_id: string, resolution?: string, text?: string, expected_account?: string, confirm_owner_answer?: boolean, acknowledge_processing?: boolean, also_release?: string[] }`.
  For an open room or direct question, send `expected_account` only when the
  pending row carried `account`. Echo that exact value. Older daemons may
  ignore unknown fields, so without the row field the client cannot say the
  account was checked. Omitting the field keeps the previous behavior.
  A blank or mismatched account returns JSON-RPC `-32003` with
  `data.reason: "account_changed"` and `data.approval_id`. This call sent
  nothing. Other approvals reject the field with `unsupported_account`.
  Null and non-string values fail request parsing.
  `acknowledge_processing` and `also_release` are read only for a `lattice:`
  ask (below).
  A ledger row takes `resolution`, one of its options; the other pending asks
  take `resolution` or `text` (below). A call that gives neither, both, or
  only `text` for a ledger row is refused with a sentence saying which to give
  and `data.reason: "invalid_resolution"`. The approval stays pending.
- **Answering any pending ask.** `approval_id` takes any `id` from
  `host.approvals { pending: true }`. A ledger row is resolved exactly as the
  rest of this section describes; when its `details.collaboration` names a
  collaboration, the reply also carries `receipt`, the post in that
  collaboration whose body is the resolution itself (`approve` or `deny`). Such a row is
  that collaboration's Approval ask, the person's decision: only the host
  client and the signed-in dashboard may resolve it, and any other session,
  the agent that raised it included, is refused `not_your_ask` with the row
  left pending. A typed reply in the thread naming it (`collab.message` with
  `in_reply_to` its id) is an ordinary post and leaves it pending; only Allow
  once (`approve`) or Decline (`deny`) answers it. The other ids
  go to the mechanism that owns the ask, and only the host client and the
  signed-in dashboard may answer them:
  - `remote-approval:`: the originating device resolves the durable approval
    row. Send one of the displayed `options` as `resolution`. A repeated
    identical decision returns the recorded resolution. A different
    decision after settlement is refused. The relay accepting a packet
    alone does not confirm a decision.
  - `ask:` (a question in a collaboration): every answer is an ordinary
    post in the thread, a reply to the question that the asker and every
    member read (CAR-1006). `resolution` is one of its `options`, or
    `decline`, which posts the answer "declined"; `text` is a typed answer.
    Returns `{ id, status: "answered", private: false, resolution?, answer?, post }`
    only after the room is durably accounted for through the stored reply's
    sequence. A queued/unconfirmed reply, or a stored reply with earlier room
    sequences still unread, returns `-32003` with `data.reason: "answer_pending"`,
    `data.approval_id` and `data.post` (the saved send receipt). It is not a
    settled answer: keep syncing and refresh the ask instead of sending a new
    choice. `post.status: "delivered"` confirms server storage, not settlement.
    A withdrawal or competing reply received during the send returns
    `withdrawn` or `already_resolved` with that same `data.post`; for both
    single-person and team asks, a different reply from another device of the
    same account is also a competing reply. CarHost keeps answer controls
    disabled while confirmation is pending—even when `host.approvals` omits a
    queued reply—until the daemon reports a terminal outcome (answered,
    withdrawn, or reopened after refusal).
    An unsent reply remains queued and retries as an ordinary discussion post;
    it cannot settle an ask withdrawn or taken earlier in room sequence order.
    A question asking one person settles only by that person's own answer:
    this call, or a `collab.message` from the host client with
    `in_reply_to` the question. A reply from an agent session of the same
    account (Claude Code, Codex) is an ordinary post and leaves the ask
    pending, and such a session reads the ask with `for_you: false`.
    A question asking everyone (`everyone: true`) is answered for the whole
    team, so nothing in it is private: `resolution` is posted in the thread as
    the reply that takes it, with the option as its body, and every member,
    the asker included, reads who took it and what they chose. Returns
    `{ id, status: "answered", private: false, resolution, post }`. An answer
    after someone took it is refused `already_resolved` with the sentence
    "<name> already took this; their answer stands." and
    `data.taken: { resolved_by, resolved_by_account, resolved_at_ms, answer, answer_message_id }`.
  - `direct:` (a question in a direct conversation): `text` (or `resolution`)
    is the reply to it: `{ id, status: "answered", private: true, delivery }`.
    When Parslee refuses that reply, the call is refused with
    `data.reason: "refused"` and the ask stays pending. Answer it again to
    send a new reply.
  - `lattice:` (a Lattice request to a person): `text` is the answer, or
    `resolution`, one of its `options` (a review's `approve` or `deny`). It
    is recorded and delivered exactly as `lattice.respond` from the host
    does, so the asker gets it as an `answer` with `in_reply_to` the request
    and `answered_by: "host"`, and the request leaves `lattice.requests` and
    this list together; an answer through `lattice.respond` likewise
    removes it here. Returns
    `{ id, status: "answered", private: true, delivery, resolution? }`. A
    request from another owner's CAR whose processing notice the person
    has not yet agreed to is refused with `lattice.respond`'s own
    `processing_notice_pending` error (code `-32020`, the notice's text) and
    stays pending. Answering again with `acknowledge_processing: true`
    agrees to that connection's notice and sends, exactly as
    `lattice.respond { acknowledge_processing: true }`. `also_release` is
    passed on with it: only the held messages it names go with the answer,
    and without it all those held only for that notice do. Only the host client
    may agree: from the signed-in dashboard it is refused
    (`consent_is_host_only`) and nothing is sent.
  - `board:` (a handoff or assignment): `resolution` is `accept` or
    `decline`, applied by `board.accept` or `board.decline`:
    `{ id, status: "answered", private: false, resolution, item }`.
  - Give `resolution` or `text`, not both. The first answer stands, whichever
    route gives it: this call, a `collab.message` reply with `in_reply_to`
    from the member the question asks (for a question asking everyone, from
    any person it asks, written by that person and not by any session,
    supervised agent or assistant of theirs), `lattice.respond`, or
    `board.accept`/`board.decline`. A
    later answer is refused and changes nothing.
  - Refusals are JSON-RPC errors carrying `data.reason`: `unknown_approval`
    (no pending ask has that id), `already_resolved`, `not_your_ask` (the ask
    names someone else, or the caller is not the person's own surface),
    `withdrawn` (the member who asked withdrew it with `collab.message
    { withdraws: true }`),
    `invalid_resolution` (not one of the ask's options, a choice where it
    offers none, or both `resolution` and `text`), `no_private_route` (the asker cannot be reached privately
    from here: another person's registered agent, or a question from the
    person's own other computer), `not_saved` (the answer could not be saved,
    so the ask stays pending), `refused`, `receipt_not_posted`,
    `board_refused` (the owning mechanism refused; `data.sentence` says why) and
    `answer_queued` (an answer to a handoff or assignment is not on the board
    yet; CAR is still working on it. Answer again if the ask is still pending
    after 10 minutes. Until then a second answer to the same ask gets this
    refusal too and is not sent).
- **Returns**: the `HostApproval` row, resolved with the canonical option text
  (see the single-option rule below).
  When the resolution could not be appended to the durable journal
  (`host-approval-resolutions.jsonl`), the approval still resolves and the row
  carries `journal_warning`, a string naming the journal path and the error
  (car#4383).
  The resolved row carries `resolver: { principal, transport }`, stamped by the
  daemon from the session or transport that resolved it and never from the
  request (car#3398). `principal` is `conn:<client id>` for a WebSocket client,
  `agent:<id>` for an agent-bound session, `dashboard:<client id>` for the
  signed-in browser, or a messaging transport's own name; `transport` is `ws`,
  `host`, `dashboard`, `agent`, or the messaging transport (`imessage`,
  `slack-transport`). A plain WebSocket client stays a connection id: the
  daemon cannot tell CarHost from `car-host approve` or iOS when each holds the
  host token, so all three read `conn:<id>` with transport `host`. Identity
  only: the text of a message that carried a messaging decision is never
  recorded. Each resolution is also appended to the owner-private
  `host-approval-resolutions.jsonl` beside the peer-message journal (action
  text redacted and bounded, `details` never written, and never trimmed:
  approval records are kept), so a decision is still readable after the 24-hour
  in-memory row is gone and after a restart. It is not `approvals.jsonl`, the
  standing-authority store: a host approval never becomes a standing grant.
  `permission.approve` and `permission.reject` record their reviewer in the
  same form, `conn:<client id>@host`.
  `status: "pending"` means the request was forwarded to the owning session,
  whose own resolve settles the row and broadcasts `approval.resolved`.
- **Errors** (`-32003`, with a stable `error.data.reason`):
  - `already_resolved`: the row was no longer pending. Another decision won,
    or the daemon closed it as `agent_gone` when the session that raised it
    disconnected. Nothing was changed: the first resolution stands.
    `error.data` is `{ reason, approval_id, resolution, resolved_at, approval }`,
    where `resolution` is the one that stands and `approval` is the row as it
    is. Daemons before this change answered this case with a success carrying
    that row, so a client that supports both compares the returned row's
    `resolution` with the one it sent. A walled agent never gets this for a
    gate row or for a system-level row attributed to itself: the walled
    refusal below is checked first, so it gets the plain walled error and
    never the row.
  - `invalid_resolution`: the verb is not an offered option or a supported
    single-option alias, or it is a reserved daemon closing reason.
    `error.data` is `{ reason, approval_id, resolution }`. The row is unchanged.
  - `owner_not_connected`: the row is not answerable: it is owned by a session
    that is not subscribed to host events, so nothing can deliver the request to it.
    `error.data` is `{ reason, approval_id, owner_client_id }`. The message
    still reads "… is owned by session '…' which is not currently connected".
- `resolution` is the **verb**, matched case-sensitively against the row's
  `options` (default `["approve", "deny"]`). When a row has exactly one option,
  `approve` selects a non-negative option: an `options: ["acknowledge"]` warning resolves
  as `acknowledge`, including in the stored row and emitted events. For a lone
  negative option (`deny`, `reject`, `cancel`, `no`, or `decline`, recognized
  without regard to ASCII case), `approve` is refused and names the option;
  `deny` or the exact option text selects that negative option. `deny` on any
  other single-option row is refused and names its option. Multi-option rows
  require an exact option match. These
  rules and the readiness check apply at the shared resolution boundary to
  host apps and paired phone replies alike. The gate treats anything other than
  its approve label as a denial. Both fields are required. An off-option answer
  is refused before forwarding to a session or a parked chat gate. An `answerable: false` row is
  refused even when its requesting session tries to answer it. Both refusals
  emit `approval.resolve_refused` and are durably recorded on the floor journal;
  neither changes the approval.
- **Daemon closure is not an owner resolution.** When a gate ends without an
  owner answer, the daemon closes its row through an internal lifecycle path.
  The resolved row and `approval.resolved` event carry the closing reason in
  `resolution`: `disconnected`, `interrupted`, `timeout`, `cancelled`,
  `answered` (a Lattice answer recorded in its own ledger), or `agent_gone`.
  These reserved reasons are refused from `host.resolve_approval` and paired
  phone answers even if a row lists one as an option; `approve` cannot alias
  one either. Closing a chat after host disconnect clears its pending phone
  question immediately, so later questions can take the floor. A closing
  reason records why the row ended; it grants no owner approval.
- **A supervised agent cannot answer the person's approvals (#3453).** A
  session walled to an agent (`session.auth { agent_id, token }`, or an outside
  credential acting as one) gets a plain error (no `error.data.reason`), and the
  row is left as it is (pending, or as already decided), for:
  - a row the dispatcher's high-risk-method gate raised (system-level, `action`
    `ws.method:<method>`), whether the parked call is its own agent's or
    another agent's;
  - a system-level row attributed to itself (one it raised with
    `system_level: true`): it asked the person, so it does not answer.

  Each refusal is recorded as an `approval.resolve_refused` event and a daemon
  warning. This holds on every platform; on Linux a walled agent is refused the
  method outright (`agent_default_deny`), for every row, as is a Mac's
  orchestrator (a worker session is answered by the worker gate first), and
  that refusal is recorded as the same event
  with `reason: "walled_agent_default_deny"`. One agent is let through that
  outright refusal: the owner assistant bound on the conversation floor
  (`conversation.assistant.bind`, or `agents.install` with `owner_assistant`),
  so on Linux it resolves the same rows as on macOS: any other system-level
  row, under the two refusals above and the host-only rows below (car#7362).
  Every other walled agent is still refused the method. Host sessions, the daemon-token operator, the `car-host`
  CLI and the paired approval transports resolve these rows as before.

  Only system-level approvals, gate rows among them, are the human gate. A
  **session-owned** approval (raised with `system_level: false`) is the
  agent's own record, not a human gate, and no CAR gate waits on it. Its owning connection may resolve it,
  agent or not: that is how an agent records a decision the person made in the
  agent's own UI, and how it completes a decision a host forwarded to it as
  `approval.resolve_requested`.

> Earlier revisions documented the params as
> `{ approval_id, approved: boolean, notes? }`. There is no `approved` or
> `notes` field — a payload in that shape is rejected, because `resolution` is
> required and has no default. The gate description above this section has always
> described the real contract ("waiting for `host.resolve_approval` to land with
> `resolution: \"approve\"`").

#### `host.dismiss_approval`
- **Params**: `{ approval_id: string }`
- **Returns**: `{ dismissed: true, approval: HostApproval }`, the row removed.
- **Role**: `agent`: every supervised agent may call it, walled ones on Linux
  included, because it is scoped in the handler. A session bound to a
  supervised agent may remove only a resolved row raised for that agent; the
  watcher grant does not widen this. The agent identity is the same one
  `host.resolve_approval` walls on, so a `session.auth` rebind in progress on
  the connection does not lift the restriction. Outside credential sessions cannot call
  any `host.*` method, this one included. A host client, the daemon-token
  operator and the CLI may remove any resolved row.
- Removes a resolved row from `host.approvals`, such as one the daemon closed
  as `agent_gone` after the agent's session dropped. No event is broadcast: the
  row's `approval.resolved` already told every host to drop it.
- **Errors** (`-32003`, `error.data.reason`): `approval_pending` (a pending row
  is answered, not dismissed), `not_your_approval` (raised for another agent,
  or for none), `lattice_mirror` (a Lattice review mirror whose review is
  still unanswered in the Lattice ledger: undecided, or decided on an approval
  channel and not yet folded in, which the daemon does within about two
  seconds; once the ledger records the answer, the row can be dismissed), `unknown_approval`,
  `persistence_failed` (the journal could not save the dismissal; the row stays listed).

### `host.event`
Broadcast to subscribers after `host.subscribe`.
```json
{
  "jsonrpc": "2.0",
  "method": "host.event",
  "params": {
    "id": "event-...",
    "sequence": 1042,
    "timestamp": "2026-04-25T13:00:00Z",
    "kind": "agent.status_changed",
    "agent_id": "researcher-1",
    "message": "Researcher completed",
    "payload": {}
  }
}
```

Every `kind` CAR sends. A client that shows what an event changes has to act on it, since nothing else says the screen is out of date.

| `kind` | When it is sent |
|---|---|
| `agent.registered` | An agent was registered. |
| `agent.unregistered` | An agent was removed. |
| `agent.status_changed` | An agent's status changed. |
| `agent.scheduled_run_refused` | A declarative agent's scheduled run was refused for want of host authority, as on a daemon with no host token. Payload `{ scheduled_for, reason }`; see [declagents](declagents.md). |
| `approval.requested` | An approval was opened. The payload is its row. |
| `approval.request_refused` | `host.request_approval { only_if_floor_clear: true }` opened nothing because another question was already waiting. Payload `{ agent_id, method, at, reason }`. |
| `approval.delivery` | What is known about getting an approval prompt to the phone changed. Payload `{ approval_id, delivery }`. |
| `approval.undeliverable` | No phone channel could deliver an approval prompt. The approval stays open on the Mac. Payload `{ approval_id, reason, delivery }`. |
| `approval.resolved` | An approval was answered, or CAR closed it, for example because the agent that asked disconnected. The payload is its row. |
| `approval.withdrawn` | The session that opened an approval took it back, for example because it was answered in the terminal, or CAR withdrew it because the agent that opened it was removed. The row is gone and no `approval.resolved` follows, so remove it from the screen. Payload `{ id, reason }`. |
| `approval.resolve_requested` | An answer was handed to the session that owns the approval. The row stays open until that session settles it. Payload `{ approval_id, resolution, requesting_client_id, owner_client_id }`. |
| `approval.self_resolved` | An agent resolved its own approval; see below. |
| `approval.resolve_refused` | An answer to an approval was refused; see below. |
| `conversation.approval_expired` | An approval's deadline on the phone passed. The approval itself stays open. Payload `{ approval_id, reason }`. |
| `conversation.delivery_failed` | A question could not be sent to the phone. Payload `{ topic_id, reason }`. |
| `messaging.inbound` | A text message arrived from an allowed sender. The payload is the message. |
| `message.reaction` | Someone reacted to a message CAR sent. The payload is the reaction. |
| `host.notification` | `host.notify` without a `kind`. A caller of `host.notify` can also name its own kind, which is not listed here. |
| `notification.requested` | CAR asks the Mac app to show a notification. Payload `{ request }`. |
| `carhost.update_requested` | CAR asks the Mac app to update itself. Payload `{ request }`. |
| `sync.carhost_verification_requested` | CAR asks the Mac app to check sync. Payload `{ request, supports_progress }`. |
| `sync.chat_model.changed` | The synced chat model changed. Payload `{ model }`. |
| `secret.personal_sync.changed` | A synced personal credential was stored or removed. Payload `{ key, stored }`. |
| `assistant.identity.changed` | The assistant's name changed. |
| `daemon.identity.changed` | This daemon took over the agents manifest. The payload is the `identity` object of `host.subscribe`. |
| `device.registered` | A device was registered with `host.register_device`. The payload is the device. |
| `device.updated` | A registered device changed. The payload is the device. |
| `browser.signin_needed` | An agent's browser waits for a person to sign in; see below. |
| `browser.signin_resolved` | That wait ended; see below. |
| `browser.handoff_needed` | An agent handed its browser page to a person; see below. |
| `browser.handoff_resolved` | That hand-off ended; see below. |
| `meeting.summary_done` | A meeting's summary was written, or could not be. Payload `{ meeting_id, summarized }`. |
| `spend.changed` | A principal entered or left "at budget" on its spend caps. Payload in [spend](spend.md#spend). |
| `ledger.graded` | An accepted `ledger.grade`, addressed to the entry's owning agent. Payload in [ledger](ledger.md#ledgergrade). |
| `ledger.undo_requested` | An accepted Undo handed to the entry's owning agent. Payload in [ledger](ledger.md#ledgergrade). |
| `ledger.undo_reported` | The owning agent reported how an Undo went. Payload `{ entry_id, entry_version, operation_id, undo_status }`. |
| `ledger.pending_undos_unreadable` | Sent only to a connection whose `host.subscribe` said `pending_undos_loading`: CAR could not read which Undo requests are open. Payload `{ error }`. |
| `memory.shared_graph.replaced` | A deliberate `memory.load { replace: true }` replaced the daemon-wide shared memory graph. `agent_id` is null, payload `{ path, records, client_id, host, operator }`; see [memory](memory.md). |
| `a2ui.surface_updated` | A panel was drawn or changed. `a2ui.event` carries the same change. |
| `a2ui.surface_deleted` | A panel was removed. `a2ui.event` carries the same change. |
| `a2ui.action` | A person used a control on a panel. |
| `a2ui.render_report` | A client reported how it drew a panel. |
| `lattice.*` | A connection, question or certificate of the Lattice changed; see [lattice](lattice.md). |

`approval.self_resolved` fires when the agent an approval was raised for is the
one that resolved it — the requester approving its own request. Payload:
`{ approval_id, agent_id, action, resolution }`. It is emitted alongside
`approval.resolved`, not instead of it: the resolution **is** applied. A
supervised agent is refused on a high-risk gate row and on a system-level row
it raised (see `approval.resolve_refused`), so for a walled agent this event
now means it resolved its own session-owned row. It still fires for a session
bound to the agent that is not walled. If you see it on a row meant for the
person, something is approving its own work.

`approval.resolve_refused` fires when `host.resolve_approval` is refused by the
agent wall, the walled-agent default-deny, option validation, or readiness
check. Wall and default-deny refusals are attributed to the refused agent;
option/readiness refusals to the approval's agent. Payload:
`{ approval_id, agent_id, client_id, resolution, reason }`, where `agent_id` is
the refused agent for wall refusals (otherwise the approval's agent, or null),
`client_id` is the resolving connection, and `reason` is `"gate_row"` (a
high-risk gate row, anyone's) or `"own_system_row"` (a system-level row it
raised), `"invalid_resolution"`, `"owner_not_connected"`, or
`"walled_agent_default_deny"` (a walled agent may not call the method at all:
an ordinary supervised agent or orchestrator on Linux, an orchestrator on a
Mac; a worker session is answered by the worker gate before this). A
default-deny refusal carries `approval_id` and `resolution` as the caller sent
them, strings only and cut to 256 characters (no row is looked up, so the event
says nothing about whether the approval exists), and
`method: "host.resolve_approval"`; it is in the
host event ledger, not the floor journal. Every refused call adds one event and
none is coalesced, so a walled agent that repeats the call can push older
events out of the bounded ledger, as repeated wall refusals already could.
Option/readiness refusals also carry
`method: "host.resolve_approval"` and are durable on the floor journal. The row is not touched and no `approval.resolved` follows.

For an `approval.requested` created from `agents.chat.event`, the ledger row
uses the chat event's `approval_id` and its `details` include
`{ source: "chat", session_id, deadline? }`, where `deadline` is RFC 3339.
Resolving that row through
`host.resolve_approval` routes the decision to the parked chat gate rather than
only changing ledger state. The agent's matching `approval_resolved` chat event
also resolves the row, covering direct inline decisions and timeouts. When the
parked gate refuses a decision, answering `resolved: false` (the call had
already given up) or with an error, no `approval_resolved` follows: the daemon
closes the row itself as `timeout` or `interrupted` respectively, and
`host.resolve_approval` returns an error ("was not resolved by the parked
gate"). When the agent's turn acknowledged `approval_frames: true` (see
`agents.chat` in agents.md), a decision the gate took does not close the row:
`host.resolve_approval` returns the row as it stands, and the gate's own
`approval_resolved` closes it with the word the gate recorded, also after a
refused decision. If that turn's route ends first, the row closes `unknown`. iMessage and Slack replies to a
chat approval are routed to the parked gate the same way.

#### `browser.signin_needed` / `browser.signin_resolved`

An agent's browser is blocked waiting for a human sign-in
(`browser_await_signin`, which blocks the agent for up to 1800 s), and then
that wait ended.

```json
{
  "jsonrpc": "2.0",
  "method": "host.event",
  "params": {
    "id": "event-...",
    "sequence": 1043,
    "timestamp": "2026-04-25T13:00:00Z",
    "kind": "browser.signin_needed",
    "agent_id": null,
    "message": "Sign in at https://example.com/login",
    "payload": {
      "conversation_id": "chat-6f2c...",
      "standing_session": false,
      "message": "Sign in at https://example.com/login"
    }
  }
}
```

`browser.signin_resolved` is the same envelope with the summary message
`"The browser sign-in wait ended"`; its payload is only
`{ "conversation_id", "standing_session" }` and omits the prompt `message`.

- `payload.conversation_id` — the browser-view key `browser.view.*` takes.
  The **empty string** is the standing session (that surface's
  `conversation_id: null`). For CAR Chat this is the per-turn `agents.chat`
  `session_id`.
- `payload.standing_session` — `true` iff `conversation_id` is empty.
- `payload.message` — the sign-in prompt the tool composed. Never anything
  read off the page: no title, no live URL, no form contents, no cookies.

**These are on `host.event`, not `browser.view.event`, on purpose.**
`browser.view.*` needs a live per-conversation subscription, so it structurally
cannot reach a client whose drawer is closed or who is watching a different
conversation — which is the whole situation this exists for. `host.event` is
subscribed once per connection, for the whole daemon.

**Transition rule.** Emitted on the pending-sign-in transition only:
`none -> pending` emits `browser.signin_needed`, `pending -> none` emits
`browser.signin_resolved`, and a changed pending prompt emits a fresh
`browser.signin_needed`; unchanged pending and `none -> none` emit nothing. A
supervised agent republishes its presentation on every change and
re-registers every 10 s, so an emitter that fired per push would notify
repeatedly for one sign-in.

Every `needed` is followed by a `resolved` — signed in, handed back, timed out
or run ended when nobody engaged, host gone, grace expired, or the supervised
process dying. One `resolved` does **not** always mean the browser is
unblocked: a supervised process backs several per-turn views, and when the view
that was reporting a wait retires the daemon emits `resolved` for that
`conversation_id` immediately followed by `needed` for a surviving one. Treat
that pair as the wait MOVING — clear the old key and raise the new one, which
falls out of ordinary per-key handling — rather than as an ending. If a person
engaged during the wait, timer expiry and run end deliberately leave it pending
until hand-back or disconnect grace.

On every connection, `host.subscribe.pending_signins` is the authoritative
snapshot of active waits (`conversation_id`, `standing_session`, `message`).
`host.subscribe.event_sequence` is captured before that snapshot is read, and
every live `HostEvent` carries its monotonic `sequence`. Reconcile local
attention against that snapshot after reconnect **one conversation key at a
time**: the snapshot's verdict stands for a key — listed means waiting, omitted
means resolved — unless a live event with a strictly larger `sequence` already
arrived on that socket **for that key**. Do not reject the whole snapshot
because one key raced: the subscriber is registered before the response is
written, so an unrelated conversation's event can legitimately overtake it, and
throwing the snapshot away with it leaves the conversation that is actually
blocked with nothing on screen. Do not clear on the transport drop or depend on
the bounded `events` history.

**Both producers emit.** In-daemon runtimes report the transition at their
control reducer; a supervised agent process's browser has its reducer in that
process, so the daemon derives the transition from
`browser.producer.presentation` (which already carries the pending sign-in and
already flows on every change, ungated by any watcher). No extra agent → daemon
method exists for this, and exactly one of the two paths applies to a given
view, so a sign-in is never announced twice. The standing session never emits:
no agent tool can run against it.

#### `browser.handoff_needed` / `browser.handoff_resolved`

An agent handed its page to the person (`browser_handoff`, for example to
check an application and press Submit), and then that hand-off ended. The
hand-off twins of the sign-in kinds above: the same envelope and payload
(`conversation_id`, `standing_session`, and `message` on `needed`), the same
transition rule, the same two producers. `payload.message` is the agent's own
words to the person; keep it out of a system notification. The summary message
on `resolved` is `"The browser hand-off ended"`.

They are separate kinds rather than a field on the sign-in kinds, so a client
that predates hand-offs ignores them instead of asking the person to sign in.
A hand-off ends only when the person hands back or closes the last tab; the
agent's call returning `url_reached` or `timeout` leaves the page with the
person and sends no `resolved`. `resolved` also follows when the reporting
view retires, and as the first half of a wait moving between views.

`host.subscribe.pending_handoffs` is the authoritative snapshot of active
hand-offs, in `pending_signins`' row shape and at the same `event_sequence`;
reconcile it per key exactly as above.


#### `host.withdraw_approval`

- **Params**: `{ id?: string, request_key?: string, reason: string }`, with `id` or `request_key`.
- **Returns**: `{ withdrawn: true, id: string }`, or `{ withdrawn: false, request_key: string }` when no pending row this opener created carries that `request_key` (it was never created, or is already settled or withdrawn).
- `request_key` finds the row the same opener created with that key in
  `host.request_approval`, so a caller that never received the row's id can
  still withdraw it. Withdrawing by key twice is harmless.
- Only the authenticated opener principal may withdraw its own pending question,
  including a system-level row. An agent is its own opener. Every host session
  (one that proved the host token, with no agent bound) is the same opener, the
  operator, so a CLI that opens a question on one connection can withdraw it
  from a later one; any other session is the opener only on its own connection. Withdrawal is never an approval. It closes the
  mirrored floor topic, removes the pending approval and durably records one
  withdrawal on the existing floor journal, then emits `approval.withdrawn`.
  A repeated withdrawal is refused. Opener identity is stamped independently
  of the caller's advisory `agent_id`.

`host.request_approval` accepts an optional `deadline` in absolute Unix
milliseconds. Past deadlines are refused; the returned approval carries it.
The floor uses it instead of its default 24-hour deadline. The opener may take
its own reversible default at the deadline and withdraw the stale question.
CAR does not itself execute a default or infer authorization from silence.
The host installs the assistant with `agents.install {owner_assistant: true, …}`
or binds an existing installation with `conversation.assistant.bind`.
Before the first binding, any authenticated caller may raise an approval.
The binding is durably recorded in the floor journal and activates the gate:
the gate applies to agent-originated `host.request_approval` and accepts only
that authenticated assistant onto the owner's floor. An ask from any other
authenticated agent (a mind, a factory seat, a session holding an agent
credential) is not refused: it lands as an approval record routed to the
assistant (CAR-608; `capabilities.list` advertises `assistant_asks` among
`host.request_approval`'s `features`). The daemon makes that row `system_level` and
`presented: false`, ignores `present` and `only_if_floor_clear`, and never
mirrors it to the floor, so it never reaches the owner's phone. A forged
advisory `agent_id` changes nothing, because `agent_id` is stamped from the
session. The bound assistant sees these rows in `host.approvals` and the
`host.subscribe` snapshot beside its own, and answers one with
`host.resolve_approval`, which the asker sees as `approval.resolved` or by
listing its own rows. What the assistant cannot answer it escalates by raising
its own approval, which the floor sends to the owner one topic at a time, and
then resolves the asker's row with the owner's answer. The row survives a
daemon restart like any system-level row. An unbound non-host session is still
refused while an assistant is bound, and `messaging.send` for the owner's
handles is still the assistant's alone. On Linux a walled agent cannot call
`host.resolve_approval` or `host.approvals`, which includes a supervised
assistant (car#7362).

`car needs open --title <t> --option <a> --option <b> [--detail <d>]
[--default <a>] [--if-no-answer <text>] [--deadline-secs <n>] [--wait] [--json]`
raises one of these rows from any process: with `CAR_AGENT_ID` and
`CAR_AGENT_TOKEN` set it asks as that agent, otherwise with the operator's host
credential. Its `details` are `{kind: "need", detail, default, if_no_answer}`.
`--wait` polls the row until it is answered, reconnecting across a daemon
restart, and never past the deadline: at the deadline it withdraws the row and
prints the `--default` marked `via: default`, or exits 4 when there is none.
`car needs show <id>` and `car needs list [--pending]` read the same rows.
Daemon-raised rows (including spend warnings, heal, and Lattice approvals with
no agent id) and owner-raised rows pass both this gate and the phone mirror.
The opener may still withdraw its own question; withdrawal grants no authority.

{% endraw %}
