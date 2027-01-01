{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### messaging

Approval questions share the [owner conversation floor](conversation.md). Only the
current approval is presented; other approvals wait. Bare approve/deny replies
answer that presented topic, unless an expiry requires clarification. A known non-send releases its reservation for the next tick; an unknown
outcome retains it. A named code can answer a previously presented parked topic
and dismiss a clarification. Pending approvals past their deadline at a sync
tick emit a host event and an eventlog alert, including already mirrored approvals.

The governed `messaging.send` tool has optional `message_kind` (separate from
recipient `kind`: direct/channel). For the paired owner, omission means
`question`; questions join this same floor, and `emergency` interrupts through
it. The only other accepted owner kinds are `notice`, `standup`, `draft_to_send` and
`back_online`; these also cross the floor mutex boundary. Every other owner
kind is refused with a reason. Owner questions default to a 24-hour deadline from acceptance, including time
spent waiting behind approvals. Optional `deadline_ms` overrides it with a future
Unix-millisecond deadline. The 60-second deadline is reserved for clarification.
Every accepted owner-question send returns a receipt containing `topic_id`
(also retained in `message_id` for compatibility), `queued`, `delivered`, and an
optional `reason`. `queued:true` means the question is waiting or parked;
`queued:false` means it is not waiting for a turn. `delivered` reports a
confirmed send by this call (or its cached keyed receipt);
a reused topic can return `delivered:false` when no new send was attempted.
Acceptance is not delivery acknowledgement.
A known soft send failure (for example, Messages offline) returns the normal
receipt with `queued:false`, `delivered:false`, and the failure `reason`. The
floor keeps trying on subsequent ticks until the question's deadline. The caller
should retain the topic id and fetch its answer or `expired` state with
`conversation.get {topic_id}`; the attached session supplies the asker principal.
Questions and answers remain recorded. Delivery failures also emit
`conversation.delivery_failed` host events and local alerts-journal entries.
Refusals (bad recipient kind, unpaired recipient, or refused owner message kind)
and hard failures that leave no accepted topic return errors. A transport failure
after acceptance keeps the topic and returns its receipt. If the transport outcome
is unknown, the floor retains the send reservation to avoid duplicate delivery;
`delivered:false` does not authorize a blind resend of an unknown outcome.

**Quiet hours.** When the owner has set quiet hours (`messaging.config.set`
`quiet_hours`), only `emergency` messages reach the owner at once inside the
window. Every other owner message raised then is held: questions, approval
prompts, `notice`, `standup`, `draft_to_send` and `back_online`. Its receipt
reports `delivered:false`, `queued:true` and `reason:"quiet_hours"`. Held notices
are saved with the floor and survive a daemon restart. On the first floor tick at
or after the window ends, every held notice is sent and the current question is
presented; further questions keep the one-question-at-a-time rule. A held notice
whose send outcome is unknown is reported and not sent again.

**Calendar busy.** When the owner turns on `calendar_busy_holds`
(`messaging.config.set`, iMessage only; off by default), the daemon reads the
owner's calendars once a minute and holds the same messages while an event on a
calendar covers now. Only calendars in accounts the owner explicitly chose
(`accounts.choice.set` with `calendar`) are read, and only when calendar access
is already granted; reading never prompts. An event counts as busy only when it
is timed (not all-day), not canceled, at most 8 hours long, and the owner's own:
it has no attendee record for the owner, or the owner accepted it. An invite the
owner has not accepted (pending, tentative or declined) never holds messages.
Back-to-back or overlapping events run together, and a busy stretch ends no
later than 12 hours after the reading. A held message's receipt reports
`reason:"calendar_busy"`, and it goes out at the first floor tick after the busy
stretch ends. When quiet hours and a busy stretch overlap, the later end applies
and the receipt names that hold. A reading counts for 10 minutes and is never
saved, so after a restart, or when the account choice is missing or empty,
access is not granted or the read fails, presence is `unknown` and messages
follow quiet hours alone. `emergency` messages always go out at once.

Without an `idempotency_key`, identical question text and message kind from the
same asker reuse an unexpired open, waiting, or parked topic. After a
`delivered:false` receipt, poll `conversation.get` instead of sending again; a
retry of the same live question returns its topic id. Reuse preserves the
original deadline. Different text or kind creates a new topic. Settled or expired questions may be asked again. A supplied
idempotency key keeps its existing semantics: it identifies the accepted request
for that asker even if the text changes or the topic has finished. Use distinct
keys to intentionally ask identical questions as separate requests.
Other recipients retain their existing send behavior.

The **multi-channel** approval-transport config surface. This is the **only**
allowlist/config-mutation path in the system for the opt-in approval transport.
Every method here is **host/local-auth gated**: when the daemon has a host token
configured, a connection must be the host-management client (`session.is_host`,
via `session.auth { host_token }`) — the same trust root that gates
permission-tier / approval changes. An inbound message (iMessage text, Slack
event) carries no such credential, so it can **never** mutate the config
(anti-injection invariant). The config persists to `~/.car/messaging.json`
(one atomic write; per-channel sections under a single object).

**Per-channel `channel` field (multi-channel transport):** every method below
accepts an optional `channel` field selecting which channel to read or mutate.
`channel` is a stable string key — `"imessage"` or `"slack"` — and **defaults to
`"imessage"`** when absent (back-compat for the original single-channel surface
and the FFI bindings). Each channel has its own independent `enabled` flag,
allowlist, and pairing code; both channels default disabled (opt-in). An unknown
`channel` string is rejected with a clear error.

#### `messaging.config.get`
- **Params**: `{ channel?: "imessage" | "slack" }` (default `"imessage"`)
- **Returns**: `MessagingConfigView` — `{ channel: "imessage" | "slack", enabled: boolean, allowlisted_handles: string[], pairing_active: boolean, quiet_hours?: { start: string, end: string, zone: string }, calendar_busy_holds?: boolean, calendar_presence?: { state: "busy", until_ms: number, observed_at_ms: number } | { state: "free", observed_at_ms: number } | { state: "unknown", reason: string, observed_at_ms: number } }`. `quiet_hours` appears on the iMessage view when the owner has set it. `calendar_busy_holds` appears as `true` when the owner turned calendar-busy holds on, and `calendar_presence` is the daemon's last reading while they are on. The `channel` key is **always present** and names which channel this view describes (so a per-channel round-trip can confirm which channel the flags belong to).
- Rejected (`-32603`) for a non-host caller when a host token is configured.

#### `messaging.config.set`
- **Params**: `MessagingConfigSetRequest` — `{ channel?: "imessage" | "slack", enabled?: boolean, allowlisted_handles?: string[], add_handles?: string[], remove_handles?: string[], bot_token?: string, app_token?: string, slack_channel?: string, quiet_hours?: { start: string, end: string, zone: string }, clear_quiet_hours?: boolean, calendar_busy_holds?: boolean }`. `channel` selects which channel to mutate (default `"imessage"`). Only supplied fields mutate; `allowlisted_handles` replaces the whole list, then `add_handles`/`remove_handles` apply.
- **Slack token provisioning** (`channel: "slack"` only): supplying BOTH `bot_token` (`xoxb-`) and `app_token` (`xapp-`) writes the bearer tokens to the OS keychain (MC-9) and persists ONLY a keychain *reference* into the config — the bearer values never land in `messaging.json` nor echo back in the response view. Provisioning runs AFTER the host-authority gate (host-only; an inbound message can never reach this surface). Supplying only one token, or `channel: "imessage"`, is ignored for provisioning (the enable/allowlist mutation still applies). This is the path the macOS host UI's "Save Slack tokens" action drives.
- **Slack post-channel** (`channel: "slack"` only): `slack_channel` is the conversation/channel id (`C0123…` / `D024…`) the outbound approval prompt posts into. Unlike the tokens it is CONFIGURATION, not a secret — the daemon persists it IN `messaging.json` (host-gated), never the keychain. The boot path reads it from config to construct the Slack adapter with the channel to post into; without it outbound Slack posts to `channel:""` → `channel_not_found` → zero prompts. Set on the same `messaging.config.set` call as the tokens (the host UI's "Save Slack tokens" action sends all three).
- **Quiet hours** (`channel: "imessage"` only): `quiet_hours` sets the owner's daily quiet window, `start` and `end` as `HH:MM` wall-clock times in the IANA `zone` (for example `{ "start": "23:00", "end": "06:00", "zone": "America/New_York" }`). A `start` later than `end` crosses midnight, and daylight saving time follows the zone. An unknown zone, a time that is not `HH:MM`, or `start == end` is refused. `clear_quiet_hours: true` removes the window; sending both is refused. See the quiet-hours rules above.
- **Calendar-busy holds** (`channel: "imessage"` only): `calendar_busy_holds: true` turns them on and reads the chosen calendars at once; `false` turns them off and forgets the last reading. See the calendar-busy rules above.
- **Returns**: the updated `MessagingConfigView` (with its `channel` key). Never carries a bearer token.
- **Spawn-on-enable**: an OFF→ON `enabled` transition spawns that channel's watcher loop IMMEDIATELY — no daemon/app restart. (Before this, a runtime enable did nothing until car-server restarted, because the watcher was only spawned at boot.) Idempotent: enabling an already-running channel is a no-op. Disabling leaves the loop running (every tick already gates on the enabled flag, so a disabled channel does zero work). If the watcher cannot start (e.g. an unprovisioned Slack channel), the call returns an error AND persists the flag, so the host UI learns the watcher could not start.
- The ONLY allowlist/config-mutation path. Host/local-auth gated.

#### `messaging.pairing.start`
- **Params**: `{ channel?: "imessage" | "slack" }` (default `"imessage"`)
- **Returns**: `MessagingPairingStartResponse` — `{ pairing_code: string, config: MessagingConfigView }`. The 43-char high-entropy `pairing_code` is shown ONLY in local UI; the paired member sends it back over the selected channel to bind its handle into that channel's allowlist (constant-time validated server-side). Rotates any prior active code on that channel. Host/local-auth gated.

#### `messaging.pairing.status`
- **Params**: `{ channel?: "imessage" | "slack" }` (default `"imessage"`)
- **Returns**: `MessagingPairingStatusResponse` — `{ pairing_active: boolean, pairing_code?: string }` for the selected channel. The active code is re-surfaced here (host-gated only) so the local UI can re-display it after a reload; it is never exposed over any inbound channel.

#### `messaging.status`
- **Params**: `{ channel?: "imessage" | "slack" }` (default `"imessage"`)
- **Returns**: `MessagingStatusView` — `{ channel: "imessage" | "slack", enabled: boolean, paired: boolean, watcher_running: boolean, fda_readable: boolean, last_send_at_ms?: number, last_send_ok?: boolean, last_error?: string, failing_since_ms?: number, connection?: "connecting" | "connected" | "reconnecting" | "disconnected", connection_since_ms?: number, connection_error?: string, health?: "unknown" | "healthy" | "failing" | "down" }`. The real runtime liveness, computed daemon-side so a host UI can render a SINGLE readiness state (resolve the FIRST failing condition: `enabled` → `watcher_running` → `fda_readable` → `paired` → Ready) plus "last delivered" (`last_send_at_ms`) and a surfaced send error (`last_error`). `fda_readable` reflects the **daemon's** Full Disk Access (the daemon is the chat.db reader), probed daemon-side. Host/local-auth gated.
  - When `messaging.json` exists but can't be read, the call fails with an error that names the file, instead of reporting the channel as off and unpaired.
  - Slack reports real health (car#8924). Every approval post records its outcome (`last_send_*`, `failing_since_ms`), and `connection` is the Socket Mode connection, with `connection_error` saying why it is reconnecting or disconnected. `disconnected` is terminal: Slack refused the app-level token (`invalid_auth`, `token_revoked`, `token_expired`, `not_authed`, `account_inactive`, `not_allowed_token_type`, `team_access_not_granted`), so CAR stopped reconnecting and `watcher_running` is `false`. Saving new tokens with `messaging.config.set` clears the failures the old ones caused and starts it again. Saving a `slack_channel` ends a refusal about the post channel (`channel_not_found`, `not_in_channel`, `is_archived`) the next time status or `host.fixes` is read, when the saved channel differs from the refused one or was saved after the refusal; this includes refusals saved by an older daemon, and it never discards a token refusal from a post still under way. A token refusal stays `down` (car#9163). Other failures keep reconnecting with backoff up to 30 s.
  - `health` is the daemon's judgment. `down` means a refused post or token, an unbroken run of failed sends spanning five minutes (failures more than five minutes apart start a new run), or a connection failing or stuck connecting for ten. The WebSocket handshake times out after 30 s. `failing` means failures shorter than that, and `unknown` means nothing has been sent or connected since the daemon started and the channel was not down when it last stopped. While an enabled channel is `down`, `host.fixes` lists it as `messaging.down:<channel>`. iMessage has no `connection`.
  - Liveness survives a daemon restart. The daemon saves each channel's send record (`last_send_*`, `last_error`, `failing_since_ms`) and, for a channel that is `down`, that verdict with its reason and start, to `messaging-liveness.json` under the CAR state root. It checks for a change every 2 s, saves at once when new Slack tokens are saved, and saves again on a graceful shutdown. A channel that was `down` stays `down`, with its original reason and start, until it is judged again: a send succeeds, Slack's connection comes up, or new Slack tokens are saved. Slack's `connection` is not saved, so after a restart it starts again at `connecting`.
  - `watcher_running` and the liveness fields come from one snapshot, so a reply never pairs `watcher_running: true` with `connection: "disconnected"`.

#### `messaging.test_send`
- **Params**: `{ channel?: "imessage" | "slack" }` (default `"imessage"`)
- **Returns**: `MessagingTestSendResponse` — `{ ok: boolean, error?: string }`. Sends a fixed, clearly-labeled self-test message and returns the outcome synchronously. A pure send probe: it mints **NO** approval/pairing mapping and resolves nothing — it only proves the daemon can actually deliver. The outcome is recorded into liveness like a real send's, so a following `messaging.status` reflects it in `last_send_*` and `health`. Host/local-auth gated.
  - **iMessage**: texts `"CAR test: your iMessage approvals are connected. No action needed."` to the paired handle (so a pass genuinely proves macOS Automation works). `ok:false` carries an actionable `error` (channel off, no paired handle, Automation denied, recipient-not-found).
  - **Slack** (car#8924): posts `"CAR test: your Slack approvals are connected. No action needed."`, plain text with no buttons, to the configured `slack_channel` with the saved bot token. No paired member is needed. `ok:false` names the fix: Slack off, no tokens saved, or no channel ID (all before any keychain read); a refused bot token (`invalid_auth`, `not_authed`, `token_revoked`, `token_expired`, `account_inactive`) says to paste new tokens; `channel_not_found`, `not_in_channel` or `is_archived` says to invite the bot or enter another channel ID; `missing_scope` says to add `chat:write` and reinstall the app; a network failure gives the error, and a post with no answer within 30 s says CAR cannot tell whether Slack took it. A refused post marks the channel `down` at once. The test is `ok:true` only when the post lands and Slack's Socket Mode connection is `connected` with `health` `healthy` (car#9227). A post that lands while that connection is `connecting`, `reconnecting`, `disconnected` or not running, or while a channel that was `down` before a restart has not connected since, is still `ok:false` and says what to do, because the prompt would arrive but its Approve and Deny clicks could not come back. When the connection has been down past the `down` threshold, the error names the reason and the next steps: check the Mac's internet connection and status.slack.com, paste new tokens if Slack refused them, and run the test again once Slack shows connected. A send succeeding does not end a carried `down` while Slack's connection is not up. Approval posts and the test go to the `slack_channel` saved last, without a restart.


`message_kind: "notice"` asks nothing. It sends through the same serialized
owner-floor transport while leaving the current question and topic count
unchanged. Standup and back-online messages may use this kind. It creates no
answer attribution and does not take the question slot. Once the transport confirms the
send, `conversation.list` lists it under `notices` with its kind and send time.

At installation the host binds the named assistant using
`conversation.assistant.bind {agent_id}`. That durable binding checks the
session's authenticated agent on owner-handle `messaging.send`,
`host.request_approval`, and conversation opens. Other agents and plain sessions
are refused and recorded in the existing floor journal once an assistant is
bound. Before the first binding, authenticated callers may submit approvals
and send to the owner's handles as before. The first binding is durably
recorded in the floor journal and activates the assistant gate. Non-owner
recipients retain their consent checks.
`agents.install` accepts `owner_assistant: true` beside the manifest to bind
that agent after a successful install. Worker bundles cannot hold this role.

#### Received iMessage events (server → client notification)

When enabled, the iMessage poller emits `host.event` kind `messaging.inbound`
for each allowlisted inbound row before the floor handles it. The payload is
`{ rowid, handle_id, body, date, own_echo }`; `date` is Apple-epoch nanoseconds.
`own_echo` is the reader's boolean described in [messages.read](messages.md#messagesread).
Owner assistants must ignore rows marked `own_echo: true`. CAR's floor drops
marked echoes before parsing; its closed approval grammar remains a second
wall for unmarked prompt echoes. Unknown senders are still dropped before
host publication. The persisted watermark advances over marked rows too.

#### Reactions on daemon sends (server → client notification)

A reaction the paired owner puts on an iMessage this daemon sent (a tapback
such as Like, or an emoji reaction) is published as `host.event` kind
`message.reaction` on the poller's next tick (every two seconds). The payload is
`{ channel, send_id, reaction_id, reaction, emoji, removed, from, at }`:

- `send_id` is the `message_id` the `messaging.send` receipt returned for the
  reacted message: the `idempotency_key` when the send had one, the topic id
  for an owner question, and a CAR-minted `message:<uuid>` otherwise. Every
  accepted iMessage send now returns one.
- `reaction` is one of `love`, `like`, `dislike`, `laugh`, `emphasize`,
  `question`, `emoji`, `sticker`, `unknown`; `emoji` is the emoji shown, or
  `null` for a sticker or an unknown code. `removed: true` means the owner took
  that reaction back.
- `from` is the reacting handle; `at` is the reaction time on the device, in
  Unix milliseconds.
- `reaction_id` names the reaction itself. Two identical reactions are two
  events with different ids; a consumer that must apply a reaction once keys on
  `reaction_id`.

A reaction row is never published as `messaging.inbound` text and never
answers an open question. Reactions from handles that are not paired, and
reactions on messages the daemon did not send or sent more than seven days
earlier, publish nothing. Only iMessage reactions are published today.

{% endraw %}
