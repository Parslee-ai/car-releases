{% raw %}
# CAR Host Protocol

CAR exposes a host-facing JSON-RPC surface over the existing `car-server`
WebSocket. OS integrations can use this protocol to provide one shared control
surface for agents instead of requiring each agent to build its own UI.

## Host Clients

There are two first-party host clients:

- **SwiftUI `CarHost.app`** (`apps/host-macos/`) — the macOS menu-bar shell.
  Uses `MenuBarExtra` + `Settings` + a SwiftUI `Window` for the dashboard, and
  hosts App Intents/Siri shortcuts. This is the only macOS UX surface; see
  [`docs/proposals/macos-ux-consolidation.md`](./proposals/macos-ux-consolidation.md).
- **`car-host` terminal CLI** (`car-rs/crates/car-host/`) — a portable terminal
  client over the host protocol. Useful for headless deployments, remote SSH
  sessions, CI smoke tests, and Linux/Windows where no native shell exists yet.

```bash
car-host list
car-host watch
car-host approve approval-abc123
car-host deny approval-abc123
```

`car-host --start-server ...` starts `car-server` when the configured WebSocket
endpoint is not reachable.

Protocol smoke coverage lives in:

```bash
cd car-rs
./scripts/smoke_car_host.sh
```

A future Linux/Windows native tray (if there is demand) should be a separate
binary or a cfg-target gated branch — not a feature flag, per CLAUDE.md hard
rule #1.

## Subscribe

```json
{
  "jsonrpc": "2.0",
  "method": "host.subscribe",
  "params": {},
  "id": 1
}
```

The response includes the current `agents`, `approvals`, and recent `events`.
After subscribing, clients receive notifications:

```json
{
  "jsonrpc": "2.0",
  "method": "host.event",
  "params": {
    "id": "event-...",
    "sequence": 1042,
    "timestamp": "2026-04-25T13:00:00Z",
    "kind": "agent.status_changed",
    "agent_id": "agent-id",
    "message": "Researcher completed",
    "payload": {}
  }
}
```

## Methods

- `host.agents`: list registered agents.
- `host.events`: list recent host events. Params: `{ "limit": 100 }`.
- `host.approvals`: list approval requests.

A session bound to a supervised agent sees only its own records on
`host.approvals`, `host.events` and `host.subscribe` (snapshot and live
`host.event` stream), unless the host granted it the watcher view with
`agent_permissions.set_observer` (macOS and Windows; on Linux a walled agent
cannot call these methods). Host apps, the daemon-token operator and the CLI
see every agent's records.
- `host.register_agent`: register an agent visible to host UI.
- `host.unregister_agent`: remove an agent. Params: `{ "agent_id": "..." }`.
- `host.set_status`: update agent status and task text.
- `host.notify`: append and broadcast a host event.
- `host.request_approval`: create an approval request for the host UI.
  Optional `present: false` keeps the row answerable without opening or parking
  a phone question. Rows carry `presented:false` through replies, lists,
  subscription snapshots and the full-row `approval.requested` / `approval.resolved`
  events. CarHost apps retain them for manual answers without notification,
  sound, banner, new-request activity or attention-badge counts. Ordinary rows
  carry `presented:true`; absence on older rows/payloads means true.
  `only_if_floor_clear: true` atomically returns
  `{refused:true,reason:"floor_busy"}` while another question is current,
  creating no row; refusal is durably recorded and emits
  `approval.request_refused {agent_id,method,at,reason}`. Both controls are
  advertised in this method's `capabilities.list` `features` entry. Omitted
  fields retain existing behavior. Full contract: [host methods](websocket-protocol/host.md).
- `host.resolve_approval`: resolve a pending approval request. A row that is
  no longer pending is refused (`-32003`, `error.data.reason:
  "already_resolved"`), never reported as resolved.
- `host.dismiss_approval`: remove a resolved approval row. An agent removes
  only its own; a host app removes any.
- `agents.chat`: issue a chat turn to a named lifecycle agent. See
  `agents.chat` below.
- `agents.chat.cancel`: abort an in-flight chat. Params:
  `{ "session_id": "chat-..." }`. Returns `{ "cancelled": true,
  "session_id", "dispatched"? }`, or `{ "cancelled": false, "reason" }` when
  no turn is routed under the id. `dispatched: false` means no call of the
  turn ran; `true` means one did; a missing `dispatched` (any agent other
  than the bundled assistant, or no answer from it) means unknown, never
  false.
- `agents.chat.approve`: resolve an inline chat approval an agent raised
  via an `approval_pending` event, so the parked turn resumes. Params:
  `{ "session_id": "chat-...", "approval_id": "...", "decision": true }`,
  or, for a four-choice card, `answer` (`allow_conversation`,
  `allow_agent`, `allow_all_agents` or `deny`) plus the event's
  `permission_kind`. Sent by the person's host (a host-management session),
  an allow answer to such a card is remembered for that scope once the agent
  has recorded the approval; the reply does not say whether it was. Only an
  approval for a web search by the built-in assistant is a four-choice card.
  A plain `decision` approves the one call and remembers nothing.
  Reverse-requests the agent's `agent.chat.approve` (carrying the card's
  `turn_id` when the agent's `approval_pending` named one); returns
  `{ "resolved": bool }`. The daemon mirrors each chat gate into the host
  approval ledger under the same `approval_id`, so `host.resolve_approval`
  is also valid and routes back to this parked turn. The `approval_id` a
  host sees is minted by the daemon, one per approval the agent parks, never
  the agent's own. Only an id still outstanding on the session's current turn is
  forwarded (translated back to the agent's id); any other id is refused
  with an error and never reaches the agent.
- `runs.subscribe`: subscribe to a run's live trace. Returns a snapshot +
  cursor, then streams `runs.trace.event` notifications. Params:
  `{ "run_id": "..." }`. See `runs.trace.event` below.
- `runs.unsubscribe`: drop this connection's subscription for a run.
  Params: `{ "run_id": "..." }`.

## `agents.chat`

Unified chat surface — see
[`docs/proposals/agent-chat-surface.md`](./proposals/agent-chat-surface.md)
for the full design.

Request:

```json
{
  "jsonrpc": "2.0",
  "method": "agents.chat",
  "params": {
    "agent_id": "milo",
    "prompt": "what's on my calendar today?",
    "session_id": "chat-abc123",
    "stream": true,
    "voice_input": false,
    "model": "openrouter/deepseek/deepseek-v3.2"
  },
  "id": 42
}
```

`session_id` is host-generated (recommended) so a CarHost window
managing multiple concurrent chats per agent can demux. When omitted,
the daemon generates `chat-<uuid>`. `stream: false` is accepted on the
wire but agents may still emit incremental events — the host should
not rely on a single response frame. `model` is optional. A non-empty CAR model
ID is a strict per-turn selection forwarded to the attached agent (or the
in-daemon declarative runner); omitting it preserves that agent's configured
model and adaptive fallback policy. `shows_agent_drafts: true` says this
host shows the draft card a `propose_agent` call becomes (see `tool_call`
below); the daemon forwards it to the agent as `context.shows_agent_drafts`.
It also tells the built-in assistant that the chat is in CarHost on a Mac, so
it can name that app's screens; a host that is not CarHost must not send it.
The flag is read turn by turn: only a turn that carries it is offered that
tool and its turn-ending reply, and has the tool's prompt line in its system
prompt (the line is added or removed every turn, so a conversation started
on one host does not carry it into another host's turn). A call to the tool
on any other turn is refused with a plain `ok: false` result, and the turn
goes on. A host without the card (iOS, Android and Windows today) leaves
the flag out. A host that sets it may also send `added_agents`, the agents the
person added from that chat's draft cards (`[{ id, name }]`, oldest first);
the daemon forwards it, from the host only, as `context.added_agents`, and
the built-in assistant proposes a change to one of them as an edit of it.
`shows_claim_note: true` says only that this client shows
`receipt_report.claim_note` beside the reply (see below). The daemon forwards
it as `context.shows_claim_note`, apart from `shows_agent_drafts`, and it turns
on no draft card or tool. A client signed in with the plain daemon token may
send it; from an agent, a worker, an inference consumer or an outside
credential, or on a daemon running with `--no-auth`, it is ignored. Send it
only if the client also saves and restores the note with the conversation. No
CAR app sends it yet.

Response (after the agent acks, capped at 5s):

```json
{
  "jsonrpc": "2.0",
  "result": { "accepted": true, "session_id": "chat-abc123", "turn_id": "turn-5f0c…" },
  "id": 42
}
```

`turn_id` is the daemon's id for this turn, present for a turn sent to an
attached agent. Frames of an agent that echoes it carry the same `turn_id`.
A frame can reach the host before this reply does, so use `turn_id` to
correlate frames with a turn, never as a gate that holds frames back until
the reply arrives.

Streaming tokens then arrive on the host's connection as
notifications:

```json
{
  "jsonrpc": "2.0",
  "method": "agents.chat.event",
  "params": {
    "session_id": "chat-abc123",
    "agent_id": "milo",
    "kind": "token",
    "delta": "On your calendar"
  }
}
```

A frame may also carry `turn_id` (see the response above) when the agent
echoes it; the daemon forwards it unchanged.

`kind` is a discriminated enum:

- `inference_started` — a model call is about to begin. `model: string`,
  `attempt: number`, `turn: number`. Emitted before the generator is awaited,
  and repeated every 60 s while the call is still awaited, with
  `waiting_ms: number` (how long it has waited) present only on the repeats.
  The repeats exist so an idle watchdog that renews on any frame does not
  give up on a slow call; a host that shows one waiting line per call
  ignores a frame that carries `waiting_ms`.
  Declarative-agent chat emits the start of each inference turn even when it
  buffers the reply until completion. `model: "Automatic"` means routing
  has yet to select a model.
- `paid_question` — the turn waits for a person to allow a charge, or stopped
  waiting. `model: string`, `state: "waiting" | "queued" | "settled"`, and, when
  `waiting`, `approval_id: string`, the `host.approvals` row to answer with
  `host.resolve_approval`. `queued` means another message's question about the
  same model is open and this turn waits for that answer.
  An open question repeats once a minute in place of the `inference_started`
  repeat. Read the cost and the answers from the approval row, not from this
  event, and resolve it with one of the row's `options`: `approve` and `deny`
  are refused when the row does not offer them.
- `inference_retry` — a transient remote failure will be retried.
  `model: string`, `attempt: number`, `reason: "http_status" | "transport"`,
  `backoff_ms: number`. The reason is generic; provider response bodies are not
  forwarded.
- `model_served` — which model served this call. `model_id: string`,
  `local_last_resort: boolean` (true only when the appended on-device
  last resort actually served), and on such a turn
  `substituted_from?: string` (the model the request named) and
  `substitution_reason?: string` (`credential_rejected`, `credential_absent`,
  `rate_limited`, `quota_exhausted`, `timed_out`, or `failed`).
  `route_class?: "local" | "free_open_router" | "subscription" | "paid"` says
  what kind of route served; it is absent when CAR cannot tell or the route is
  none of these, such as a metered provider API key. Emitted before each completed turn's
  content, so a turn with several model calls emits several of these;
  the macOS host captions the answer with the last one.
- `token` — incremental text delta. `delta: string`. The built-in assistant
  sends the reply as the model writes it when the model's provider route
  supports it, and otherwise sends each model reply whole. A Claude Code chat
  does the same when the installed version can. When CAR drops a
  draft it has already sent (a call that failed partway and is being retried,
  or a reply that failed CAR's own check), the frame carries `revising: true`
  and `text: string`, the part of the reply that still stands: the reply so far
  becomes `text` followed by `delta`. An empty `delta` means the replacement is
  still being written, so show the old draft as being revised rather than as
  the answer. A host that ignores `revising` is corrected by `done.text`.
  When the built-in assistant writes again after a tool call, its next piece
  starts after a blank line, sent as part of `delta`.
  In a host-started Claude Code chat, a successful result after visible reply
  text can produce one non-revising `token` with `delta: ""` and
  `claude_finishing: true`. This means Claude finished answering on the
  active turn's `session_id`. The process and its hooks may still be running.
  Only rely on a flag received for that turn before Stop. Cancellation can
  close the route before delivery. Show “Claude has answered and is finishing up.”
  only while the turn remains open. Keep this status out of the transcript,
  history and copied text. Continue waiting for `done` or `error`, which
  replaces the status. Clients that ignore the flag append no text.
- `done` — final frame for the turn. `finish_reason: string`,
  `text?: string` (the full accumulated text). In a chat a
  client starts, the built-in assistant sends every piece of the reply, with a
  blank line between them. A claim no receipt confirms, in any piece, is named
  in `claim_note` when the host shows it (`shows_claim_note: true`, or the
  macOS host's `shows_agent_drafts: true`), and otherwise in a `[claim check]`
  line at the end of `text`. On its other turns `text` is the last piece alone.
  The daemon drops the
  routing entry on `done`; further events for this `session_id` are
  silently discarded.
- `error` — terminal agent-side failure. The Node and Python SDKs can
  send the reason in `delta: string`. On an error frame, the macOS host
  uses the first nonblank string among `detail`, `error` and `delta`.
  Streamed reply text stays separate from the failure reason.
  The built-in assistant adds `state: "not_done"` and a `cause` (`approval_denied`, `needed_approval`, `action_failed`, `unreachable`) so a host can tell an action that was not done from an inference failure without parsing `error`. When the assistant wrote an answer before ending not done, the frame also carries `answer: string` (the answer without the not-done line) and `not_done_line: string` (that line alone: what was not done and why, then what was); a host shows `answer` as the reply and `not_done_line` as a note. Both are absent when there is no answer. `parslee_sign_in` (`signed_out` or `expired`) is added when a missing Parslee sign-in is the only reason something was not done.
- Declarative runs inside the daemon can include `result.model_served` and
  `result.execution_route` on `done` or `error`. The route comes from the
  request’s settled usage receipts and can be `local`, `subscription`,
  `metered`, `verified_free_openrouter`, `mixed`, or `unknown`. An absent
  route gives the host no evidence about where the run executed.
- `tool_call` — agent invoking a tool that the host may want to
  render. `tool: string`, `params?: object`. Non-terminal. The macOS
  host renders a structured tool-call row (name + collapsible args).
  For back-compat the host also accepts `tool_name`/`name`/`detail`
  as aliases for the name and `tool_args`/`input` as aliases for the
  args; object args are shown as compact sorted-key JSON. The
  external-CLI projection (`agents.invoke_external` with `stream`)
  emits `tool`, a legacy `detail` name alias and the existing `params`
  when available. It includes `call_id: string` when the adapter supplies
  a nonblank tool ID. Codex reports an identified command when it starts,
  even if the turn ends before the command finishes. A
  `propose_agent` call from the built-in assistant is a draft agent
  rather than an action. The assistant is offered the tool only on turns
  whose `agents.chat` carried `shows_agent_drafts: true` (see
  `agents.chat` above); the macOS host sets it and shows the call as a
  card instead of a tool row. The card can be built only after its
  `tool_result` reports `ok: true`, and only when each answer's quote
  (`person_said`) is at least three whole words, in order, inside a
  single message the person wrote in that chat, compared without regard
  to case, punctuation or spacing. That checks the quoted words are the
  person's own; it does not prove the answer means what they said, which
  is why the card shows every answer before the person builds. The host
  builds and adds the agent with its own host authority, on the person's
  clicks.
- `tool_result` — the outcome of a `tool_call`. External CLI runs send
  `{ call_id: string, tool: string, ok: boolean }` for a matching result.
  Calls can overlap and finish out of order. Match by ID within the run.
  The frame omits arguments and output. A call interrupted before a result
  arrives can remain unsettled.
  The built-in assistant sends
  `{ tool: string, ok: boolean, excerpt: string, evidence: object,
  result_not_known?: true }`. `result_not_known` is sent only with
  `ok: false`, when the call may have run but CAR could not record how it
  ended. Show it as not known, not as failed: its effect may have happened.
  A call that never ran, or a command that failed with its own exit code
  (1 to 127), is an ordinary failure and omits the field.
  The daemon scrubs the excerpt through the feedback redactor, keeps at
  most the first 2,048 UTF-8 bytes plus a truncation marker, and sends
  only closed-world structured evidence (ids, URLs, status/title, and
  collection counts, and the `path` / `edited` / `image_path` /
  `audio_path` / `video_path` a tool wrote). The macOS host keeps the excerpt collapsed until
  requested and shows count/final-URL/id evidence in the row headline.
- `todos` — the conversation's whole task list after a successful
  `todo_write`: `{ items: [{ id: number, text: string, status: "open" |
  "done" | "dropped" }] }`. The latest event replaces any earlier one.
  The macOS host renders it as the work panel's Progress section. The list
  stays as the model wrote it; once the chat's latest agent draft card
  knows its build ended (added, stopped or failed), the host adds a line
  under the list saying so, in the card's words.
- `approval_pending` — agent has parked the turn on a user approval
  (e.g. Milo's calendar-write gate, or `car do`'s write/shell gate).
  `approval_id: string`, `action`/`tool: string`, `details?`/`params?:
  object`, `deadline?: string` (RFC 3339), `call_id?: string` (the built-in
  assistant's: for a gated tool call, the id its `tool_call` carries,
  which for a call inside a delegated child is `<parent call id>/<child
  call id>`; a goal check's approval carries an id no `tool_call` event
  names). The daemon mirrors this gate into
  the host approval ledger under the same ID, with `source: "chat"` and
  `session_id` in its details, so Command Deck, badges, tray UI, and the
  inline card all show one request. A host may resolve through either
  **`agents.chat.approve`** `{ session_id, approval_id, decision }` or
  `host.resolve_approval`; both route to the parked `agent.chat.approve`
  handler. Non-terminal — the agent resumes the stream after resolution.
  When the built-in assistant honors a selected folder for the turn,
  `working_folder` is the absolute folder where relative paths start. The
  daemon mirrors it into the approval ledger so both views can show the
  destination. `scope.repository_root`
  continues to identify the action's governance root.
  After reading outside content, the built-in assistant may send a plain
  approval with the same explanation in `purpose` and `reason`.
  `purpose_delimited: true` marks this wording as quoting tool inputs and
  showing parsed web hosts first. Treat a missing marker as legacy wording.
  The daemon strips the marker from other agents. It does not grant access.
  Meeting and reply-draft cards may have their own `purpose` without the marker.
  `approved_earlier: true` means the person approved this call before and it may
  already have run, here or on another of their devices. `purpose` and
  `reason` then say so, with the marker (a meeting card has none), whether or
  not outside content was read. The card offers approve/deny only, and approving
  lets this device run the call. The daemon strips this field from other agents.
  The built-in assistant can remember an answer for two classes of calls:
  read-only `browse_web` tools, `web_search` among them, and `change_files` or
  `send_messages` calls bound to one exact target. An approval for one carries,
  all together, `permission_kind`, `purpose` (a sentence CAR writes) and
  `choices`, each with an `answer` and a `label`: `allow_conversation`,
  `allow_agent`, `allow_all_agents` and `deny` for `browse_web`, and
  `allow_conversation` and `deny` for the others. A target-bound one also
  carries `target`, the file or the recipients the answer covers; show it.
  Offer only the choices the card carries. A plain card may have a `purpose`
  of its own, so tell a rememberable approval by its `choices`. A card
  carries no `choices` when
  an exact `require_approval` override is set on the tool, when
  `agent-permissions.json` is damaged or has gone missing under the running
  agent, in a governed run, and in a turn another agent or an A2A caller
  started. For other approvals the host shows plain approve/deny. The daemon
  removes these permission fields from any agent but the built-in assistant.
  A call a saved answer covers runs without any `approval_pending`.
  [`agent_permissions.*`](websocket-protocol/top-level.md) lists the tools in
  each class.
  `scope.target` is built from `target`/`url`/`path`/`command` only, so
  it is the EMPTY string for a `web_search` gate; a host that shows the
  target should fall back through `params.url`, `params.command`,
  `params.query`, `params.path` rather than render a blank one.
  A shell approval from the built-in assistant may carry `effect`
  `{ writes: "scratch", network: false }` (car#8384): the limits the
  daemon holds the run to if the person approves it. The command runs in
  the OS sandbox with writes allowed only in a scratch folder the daemon
  makes for the run and deletes after it (`TMPDIR` points there; the
  working folder stays read-only) and no network at all, on top of the
  usual secret-file denials. On macOS it also reaches no system service
  but the user-directory lookup (`ls -l` and `id` still name users) and
  cannot write preferences, so it cannot change anything through a
  service either. Here-documents still work: the shell's own `sh-thd-N`
  spool in `/tmp` may be created and removed, never an existing file. A host may state those limits in plain words
  ("Can read your files. Can't change or delete anything. Can't send
  anything off this Mac.") and let the person approve without reading the
  whole command, which it should keep one click away. `effect` is present
  only where the daemon enforces it: a local session on macOS or Linux
  with the sandbox working (never Windows, a Docker or VM substrate, or
  the Landlock-only Linux fallback). A frame without it, a frame whose
  `effect` a host cannot state, and any other agent's frame (the daemon
  removes `effect` from those) keep the card that shows the whole command.
  The approval decision needs nothing extra: approving the card approves
  the bounded run, the daemon records `effect` with the decision, and a
  run replayed after a restart keeps it. The model asks for an unconfined
  run with the shell tool's `access: "full"`, typically after a bounded
  run failed for lack of a write or the network (its result then carries
  `effect_note` saying so); that request gets no `effect`. A bounded
  approval never offers remembered choices.
- `approval_resolved` — authoritative resolution of the preceding chat
  gate. Carries the same `approval_id` and `resolution: "approve" | "deny" |
  "timeout" | "cancelled"` (`"cancelled"` is what an agent emits after a
  Stop; the daemon closes the ledger row itself). Clients keep approval UI pending until
  this arrives; the daemon uses it to resolve the matching host-ledger row.
  The exception is a refused `agents.chat.approve`: after a `resolved: false`
  or error reply no `approval_resolved` follows. That reply is the terminal
  signal, and the daemon closes the row itself (`timeout` or `interrupted`).
  For an agent whose turn acknowledged `approval_frames: true`, a decision
  forwarded with no `approval_resolved` yet when the turn's route ends closes
  the row `unknown`, never a guessed word; show it as "outcome unknown".
- Approval ids are opaque. The daemon mints one per approval the agent
  parks, and the flagship assistant's own ids are unique across turns and
  sessions too. Every turn of a chat shares one `session_id`, so a host
  still scopes cards to the turn that raised them: it applies
  `approval_resolved` only to the open card of the turn that raised it,
  disables (expires) a turn's unanswered cards when the turn ends, is
  cancelled or times out, and sends a click only for an open card of a
  turn that is still running. CarHost decides that from the app-wide record
  of running turns for the conversation the card is shown in, so a chat view
  opened after the turn started can still answer it and a forked chat's copy
  of the card cannot. `approval_resolved` reaches only the view that sent the
  turn, so CarHost shares each card's outcome with every chat view holding
  that card (a view opened before the card was raised has no copy of it), sends at most one decision per card from any view, and never
  lets "not confirmed" or "expired" replace a real decision on screen or in
  the saved transcript. CarHost's rules are `ChatApprovalCards` in
  `ChatTabView.swift`.
- `goal_evaluated` — a goal-driven agent's verifier verdict after each
  pass. `iteration: number`, `met: boolean`, `grounded: boolean`,
  `reason: string`. Non-terminal.
- `receipt_report` — the turn receipt emitted immediately before the
  terminal frame. It carries `tool_receipts` (up to 100 bounded rows plus
  `tool_receipts_omitted`), `desktop_actions: [{ action, target?,
  identifier?, verified, evidence }]` (up to 100, plus
  `desktop_actions_omitted`), and the existing `completion`
  object with the six always-present nullable software stages
  `local_verification`, `remote_main`, `ci_cd`, `deployment`, `health`,
  `production_browser_proof`. An ordinary turn may also carry
  `file_readbacks: string[]`, the redacted filenames after a full read of
  each path following its latest direct write (up to twelve files). The
  array is empty when the runtime cannot attest to the full set. Older
  hosts can still use `file_readback: string | null` for a single filename.
  The daemon compares paths before redaction. The fields attest to the
  operations, not byte equality.
  `ungrounded_claims?: string[]` is absent
  on the goal-turn shape. `claim_note?: string` is a plain sentence about
  claims in the kept reply that CAR couldn't confirm, whichever piece made them.
  It can also come with a reply that failed after CAR had written something.
  After a Stop the daemon sends no more frames, so no note arrives; show it once beside the answer, never as part of it. `skipped_note?: string` and `skipped?: {tool, label, reason: "declined"}[]` come with a done turn whose only undone steps were ones the person declined after a change of the turn succeeded (see docs/contracts/ootb-turn-outcome.md). The done `text` also ends with that line, for hosts that don't read it; a host that does shows it once, as its own row kept in view when the turn folds, and drops it from the text. A host lists the recorded software stages
  beside the desktop actions (a turn can carry both), and shows
  `desktop_actions_omitted` as a count of actions the turn ran that the
  list leaves out, so its verified count reads as covering only the
  listed rows. A desktop action's read is verified when it
  succeeded and produced evidence by its own result fields (never with
  `"ok": false`, `"success": false`, a non-null `error`, `"met": false`,
  `"settled": false` or `"timed_out": true`; a `web_search` only with
  results or an abstract; an `http_request` GET only with a 2xx final
  response (not 204/205) and a body or `binary: true`, never
  `undecodable: true`);
  writes remain attempted until a later verified read contains the
  same object identifier (a fetch never confirms a write by URL; a
  browser read whose page `url`/`final_url` is the URL a browser
  write targeted does, ignoring a lone trailing `/`), where "write" is the advertised tool
  definition's own `mutating` flag rather than a name match
  (`http_request` counts as a read only for GET, its default). Both
  lists and the `completion` matrix cover only the turn that just ran;
  on a goal turn that is every iteration of the goal run, and when its
  rows exceed a list's cap the latest are kept. A `completion` stage's
  evidence string carries the turn's `call_id` and the call's redacted
  excerpt, bounded to 2,048 bytes overall; a call whose output reports a
  non-null `error` records no stage. Missing evidence stays absent rather than inferred,
  so a host must not render an absent stage as passing. Non-terminal.

### Agent-side contract (`agent.chat`)

To opt into the surface, an agent must implement two reverse-callback
methods on its server-bound WS connection:

- `agent.chat { session_id, prompt, stream, context, turn_id, model?, attachments? }` —
  request. Agent acks with `{ accepted: true, session_id }` (or rejects
  with a JSON-RPC error). `context.host_client_id` and
  `context.voice_input` are advisory. `context.shows_agent_drafts` is
  present, and `true`, only when the host's `agents.chat` set it.
  `context.added_agents` is present only alongside it, from the host.
  `context.shows_claim_note` is present, and `true`, only when a person's own
  client set it on `agents.chat`.
  - `chat_deletes` — how many times this chat had been deleted when the daemon
    sent the turn. A turn whose chat was deleted since must not be saved.
  - `turn_id` — the daemon's id for this turn. Echo it as `turn_id` on
    every `agent.chat.event` of the turn, its terminal included. The daemon
    then matches each frame to that turn: a frame naming another turn's id
    (a turn the host's next `agents.chat` on the same `session_id` replaced,
    or one that has ended) is dropped instead of reaching the host or
    ending the newer turn, except its approval frames. The replaced turn
    keeps running, so a card it raises after it was replaced reaches the
    host, which can answer it, and the turn's `approval_resolved` for it
    reaches the host too. A card it raised before it was replaced was
    closed with its turn's route, and its late `approval_resolved` is
    consumed without reaching the host. A frame without
    `turn_id` is matched by `session_id` alone, as before, so a replaced
    turn's late terminal can then end its successor. The Node and Python
    bindings send it with `chatTurnEvent` / `chat_turn_event` (`chatEvent` /
    `chat_event` send none), and their cancelled event for a turn stopped
    while queued carries it.
  - `model?` — optional CAR model ID forwarded from the host's
    `agents.chat.model` selection. A non-empty value is a strict per-turn
    selection: bundled agents send it to inference unchanged and report that
    model's failure instead of silently substituting another model. When the
    field is omitted, the agent keeps its configured model and adaptive
    fallback policy. The generated Node/Python harnesses use request-shaped
    `inferTrackedWithRequest` / `infer_tracked_with_request` only for the
    explicit branch; omitted, null, and blank values retain the existing
    positional request.
  - `attachments?` — optional array of image `ContentBlock`s the user
    attached, e.g.
    `[{ "type": "image_base64", "data": "<b64>", "media_type": "image/png" }]`
    (or `{ "type": "image_url", "url": "…", "detail": "auto" }`). The
    daemon validates the shape and forwards it verbatim. A
    vision-capable agent passes it straight through to inference as
    `imagesJson` — `inferTracked(prompt, …, JSON.stringify(attachments))`
    (NAPI) / `infer_tracked(prompt, …, images_json=…)` (PyO3). Agents
    that don't read the field simply ignore it (the request is
    otherwise unchanged). The daemon validates the attachment shape but
    not provider capability — a non-vision provider rejects the images
    downstream at inference. See the FFI `imagesJson` / `images_json`
    param.
- `agent.chat.cancel { session_id, turn_id? }` — a notification (no id) to
  most agents: best-effort fire-and-forget. `turn_id` is the daemon's id for
  the turn being stopped, sent whenever that turn's route had one. An agent
  that retains its ordering entry stops that turn and every older turn of the session, never a
  newer turn the host has started under the same `session_id`, and stops
  every turn of the session when it is absent. Bundled receivers retain up to 1,024 named ordering entries across sessions: per built-in assistant service, per Node process-wide chat queue, and per Python client queue. The queues' record of which turns have started is bounded too, at 2,048 owner and session pairs, each holding its newest started turn, and gives up the oldest pair no retained entry still names. An absent, unseen or evicted identity uses the legacy session-wide Stop and can affect newer current turns. A bridge drops only that runtime owner's queued session turns and permits its own cancellation handler to receive that Stop; it does not itself terminate arbitrary handler code. An agent declares that it
  does so by acknowledging `agent.chat` with
  `{ accepted: true, stops_by_turn_id: true }`; only then does the daemon
  send a Stop for a replaced turn while a newer turn holds the session id; the agent should short-circuit its
  inference stream and `inference.stream.cancel` upstream. It should also
  release any approval it has parked and skip a goal check that has not
  run. The bundled `car do --serve` assistant is sent it as a request, and
  answers `{ "ok": true, "dispatched": bool }` (no `dispatched` when no turn
  of the session is in flight there), which the daemon relays in the
  `agents.chat.cancel` reply. It keeps the stopped turn in the
  session's thread: a call it never ran reads as stopped, and call ids
  on the same `session_id` continue from it. The
  cancel can arrive right behind the turn's `agent.chat`, before the agent has
  acked it, so register the turn as the request is read: the daemon
  client calls a request handler (`register_handler`) in frame order and
  only runs the future it returns on a task, so whatever the handler
  records before returning that future is in place when the cancel is
  handled. The Node and Python bindings do this for an agent that uses
  `registerChatHandler` / `register_chat_handler`: a cancel for a turn
  still waiting for that handler drops the turn before the handler sees
  it and sends its terminal `agent.chat.event { kind: "error", error:
  "cancelled" }`. Its own `agent.chat.cancel` notification handler hears
  the Stop unless a retained named ordering entry shows that its turn is
  newer; an absent, unseen or evicted identity permits session-wide delivery.
- The daemon also sends `agent.chat.cancel` (always as a notification)
  when it ends a turn's route without a Stop, because nobody can answer
  that turn's approvals or read its reply any more: the host that
  started the turn disconnected, or the agent did not acknowledge
  `agent.chat` within 5 s (for a conversational A2A turn, also when its
  180 s reply deadline runs out). Treat it exactly as a Stop.
- When the daemon ends an agent's connection (the agent disconnected or
  the daemon restarted), every route on it ends too, and no cancel can
  reach the turns the agent accepted on it. `car do --serve` stops all
  of them when its connection drops
  (`DaemonClient::register_connection_lost_handler`).
- At a Stop, `car do --serve` ends the turn at once, as stopped, even
  while a model call is in flight, and no further reply text is shown or
  acted on, even when the reply comes back together with the Stop.

Streamed tokens go up the same WS as `agent.chat.event`
notifications keyed by `session_id` (and, when echoed, the turn's
`turn_id`; see `agent.chat` above). The daemon's interceptor
rewrites the method to `agents.chat.event` before forwarding to the
originating host (see `try_forward_agent_chat_event` in
`car-server-core/src/handler.rs`).

The streaming-through-lifecycle-agent contract (below) applies:
agents MUST drain their internal inference stream into a bounded
channel + dedicated forwarding task. A slow downstream host must not
take an agent's recv loop down with it.

## Agent Shape

```json
{
  "id": "researcher-1",
  "name": "Researcher",
  "kind": "builtin",
  "capabilities": ["web_research", "summarize"],
  "project": "/Users/example/project",
  "status": "idle",
  "current_task": null,
  "pid": null,
  "metadata": {}
}
```

Status values are `idle`, `running`, `waiting_for_approval`, `paused`,
`completed`, `errored`, and `stopped`.

## Approval Shape

```json
{
  "id": "approval-...",
  "agent_id": "researcher-1",
  "action": "Run cargo test",
  "details": { "command": "cargo test --workspace" },
  "options": ["approve", "deny"],
  "status": "pending",
  "created_at": "2026-04-25T13:00:00Z"
}
```

## Browser sign-in attention (`browser.signin_needed` / `browser.signin_resolved`)

Two `host.event` kinds that say **an agent's browser is blocked waiting for a
human to sign in**, and then that the wait ended.

They ride the always-on `host.event` channel rather than the drawer's
`browser.view.event`, and that is the entire point. `browser_await_signin`
blocks the agent for up to 1800 s; `browser.view.*` requires a live
per-conversation subscription, so with the drawer closed — or another
conversation in view — a client watching only that surface learns nothing. A
host subscribes to `host.event` once, on connect, for the whole daemon, so
these reach it regardless.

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

`browser.signin_resolved` carries the same envelope with the summary message
`"The browser sign-in wait ended"`; its payload is only
`{ "conversation_id", "standing_session" }` and omits the prompt `message`.

- `conversation_id` — the browser-view key, the same one `browser.view.*`
  takes. The **empty string** is the standing session, matching the
  `conversation_id: null` convention on that surface. For CAR Chat this is
  the per-turn `agents.chat` `session_id`, not a durable conversation id.
- `standing_session` — `true` iff `conversation_id` is empty.
- `message` — the plain-words prompt the drawer's strip shows, e.g. `"Sign in
  at https://example.com/login"`. This is the string the sign-in tool itself
  composed; **nothing read off the page ever appears here** — no title, no
  live URL, no form contents, no cookies. A sign-in window is exactly when the
  privacy blackout is up.

**When they fire — the transition rule.** Both fire on the pending-sign-in
state transition, never on an apply or a push. The last row is the one
exception, and it is a route change rather than a state change:

| before | after | emitted |
|---|---|---|
| none | pending | `browser.signin_needed` |
| pending | none | `browser.signin_resolved` |
| pending A | pending B | `browser.signin_needed` when the prompt changed |
| pending A | pending A | nothing |
| none | none | nothing |
| pending on view X | still pending, X retired | `browser.signin_resolved` for X's `conversation_id`, then `browser.signin_needed` for a surviving view of the same browser |

The third row is load-bearing for a client: a supervised agent republishes its
presentation on every change and re-registers its known conversations every 10
seconds, so an emitter that fired per apply would notify once every few
seconds for a single sign-in.

`browser.signin_resolved` is guaranteed for every `browser.signin_needed` that
the daemon outlives — signed in, handed back, timed out or the run ending when
nobody engaged, the host disconnecting, the disconnect grace expiring, or the
supervised process dying. It is also emitted when a wait MOVES: one supervised
process backs several per-turn views, and retiring the view that was reporting
a wait produces `resolved` for that `conversation_id` immediately followed by
`needed` for a surviving view of the same browser. The browser is still
blocked; only the route changed. Ordinary per-key handling gets this right —
clear the old key, raise the new one — but do not special-case `resolved` as
proof the sign-in finished. When a person engaged during the wait, timer expiry
and run end deliberately do **not** clear it: hand-back or disconnect grace is
the truthful ending.

`host.subscribe` also returns `pending_signins`, an authoritative array of
`{ conversation_id, standing_session, message }`, plus `event_sequence`, the
latest monotonic host-event sequence observed before that snapshot was read.
Reconcile local attention against the snapshot after every reconnect **one
conversation key at a time**: the snapshot's verdict stands for a key — listed
means waiting, omitted means resolved — unless a live event with a strictly
larger `sequence` already arrived on that socket **for that key**. Do not
reject the whole snapshot because one key raced. The subscriber is registered
before the response is written, so another conversation's sign-in can
legitimately overtake it, and discarding the snapshot on that basis leaves the
conversation that is actually blocked with no banner and no badge. The bounded
`events` array remains useful history but is not a reliable
state-reconciliation source.

**Both producers emit.** For an in-daemon runtime (`assistant_start`) the
control reducer is in this process and the transition is observed at its
single mutator. For a **supervised agent process** (`car do --serve`, CAR
Chat) the reducer is in that process, and the daemon derives the transition by
comparing the process's previous presentation with the one arriving on
`browser.producer.presentation` — which already flows on every presentation
change while the producer is registered, and is not gated on anybody watching
the drawer. The process owns the comparison once even when it backs several
per-turn views. There is no extra agent → daemon method for this. Exactly one
of the two producer paths applies, so a single sign-in is never announced
twice.

The **standing session** never emits: it is reachable only through
`browser.view.*` user input, never through an agent's tools, so no agent
sign-in wait can arise on it.

## Browser hand-off attention (`browser.handoff_needed` / `browser.handoff_resolved`)

Two `host.event` kinds that say **an agent handed its page to the person**
(`browser_handoff`, for example to check an application and press Submit),
and then that the hand-off ended. They are the hand-off twins of the sign-in
kinds above: same envelope, same payload, same transition rule, same two
producers, same per-key reconnect reconciliation. They are separate kinds, not
a field on the sign-in kinds, so a host that predates hand-offs ignores them
instead of telling the person to sign in.

```json
{
  "jsonrpc": "2.0",
  "method": "host.event",
  "params": {
    "id": "event-...",
    "sequence": 1051,
    "timestamp": "2026-12-02T13:00:00Z",
    "kind": "browser.handoff_needed",
    "agent_id": null,
    "message": "Check the application and press Submit",
    "payload": {
      "conversation_id": "chat-6f2c...",
      "standing_session": false,
      "message": "Check the application and press Submit"
    }
  }
}
```

`browser.handoff_resolved` carries the summary message `"The browser hand-off
ended"` and the payload `{ "conversation_id", "standing_session" }`.

- `message` — the agent's own words to the person, from `browser_handoff`'s
  `message`. A host shows it in the drawer; like the sign-in prompt, it can
  repeat text from a chat, so keep it out of a system notification.
- A hand-off ends only when the person hands back or closes the last tab. The
  agent's call returning `url_reached` or `timeout` does not end it: the
  person still holds the page, so no `resolved` is sent then.
- `resolved` is also sent when the view that reported the hand-off retires,
  and as the first half of a wait moving between a supervised process's views,
  exactly as for a sign-in.

`host.subscribe` returns `pending_handoffs` beside `pending_signins`, the same
row shape (`{ conversation_id, standing_session, message }`) at the same
`event_sequence`, reconciled the same way per key.

## Built-In Eventing

The WebSocket multi-agent callback runner automatically registers each agent
run with the host, marks it `running`, and then marks it `completed` or
`errored` when the callback returns. Scheduler runs use the same runner, so
scheduled agents appear in the host UI without additional client work.

## Streaming through a lifecycle agent

A lifecycle agent that serves its own UX (e.g., a chat front-end forwarding
`inference.stream.event` notifications from the daemon to a browser via SSE)
sits between two streaming layers with **independent backpressure**:

1. Daemon → agent: WS notifications arriving on the agent's `DaemonClient`
   recv loop.
2. Agent → its own client: SSE / WS / whatever the agent serves.

The trap: the recv loop in `DaemonClient` invokes notification handlers
*synchronously*. If the handler forwards by writing directly to a slow
downstream consumer (a tab on a flaky link, a paused SSE reader), the
handler blocks, the recv loop stalls, and **every other in-flight JSON-RPC
call on this client times out** — including unrelated calls (state,
memory, `tools.execute` callbacks). One slow SSE client takes the whole
agent down.

The contract for streaming through a lifecycle agent:

- **Never call the downstream sink directly inside the notification
  handler.** Push the event into a bounded channel (tokio mpsc / async
  queue) and return. The recv loop returns to demuxing other frames. This
  is the same pattern PyO3's `voice.event` handler uses to bridge into the
  GIL-holding Python thread; same shape applies here.
- A **dedicated forwarding task** drains the channel and writes to the
  downstream sink. When the channel fills (slow client), choose a policy:
  drop the oldest delta (acceptable for partial-token text), apply
  backpressure to the daemon by closing the upstream stream, or surface a
  `streaming.degraded` event the agent's UI can render. **Never block the
  producer.**
- One drain task **per downstream client**, not per agent. Two clients of
  the same agent must not interfere with each other's stream.
- Set send timeouts on the downstream writer. A wedged socket should be
  closed, not held open until it OOMs the agent.
- When a downstream client disconnects, signal the drain task to stop
  forwarding for that client. If the agent issued the
  `inference.stream.start` upstream and no client remains, send
  `inference.stream.cancel` to the daemon to free per-stream resources.

In short: the lifecycle agent owns the impedance mismatch between the
daemon's reliable single-producer recv loop and an arbitrary fan-out of
unreliable downstream readers. Treat the daemon connection as the
**authoritative source of truth** for in-flight inference, and the
downstream connections as **best-effort projections** of it.

## Live agent-run trace (`runs.subscribe` / `runs.trace.event`)

The daemon applies the streaming contract above to **agent run tracing**
(per `docs/plans/2026-06-03-001-feat-agent-run-tracing-dashboard-plan.md`).
A CarHost dashboard watches a run unfold by subscribing to its trace:

```json
{ "jsonrpc": "2.0", "method": "runs.subscribe",
  "params": { "run_id": "9f1c…" }, "id": 7 }
```

Response — the **snapshot at a cursor**:

```json
{ "jsonrpc": "2.0", "id": 7, "result": {
  "run_id": "9f1c…", "agent_id": "bulldozer",
  "turns_so_far": [ { "record": "turn", "index": 0, "prompt": "…", … } ],
  "cursor": 1, "status": "in_progress" } }
```

Then one notification per record the daemon appends:

```json
{ "jsonrpc": "2.0", "method": "runs.trace.event", "params": {
  "run_id": "9f1c…", "agent_id": "bulldozer",
  "record": { "record": "turn", "index": 1, "prompt": "…", … },
  "cursor": 2, "status": "in_progress" } }
```

The contract that makes this reconnect-safe and daemon-safe:

- **Snapshot + register is atomic (no gap, no dup).** The daemon reads the
  run's turns-so-far AND registers the subscriber under the **same lock**
  the per-turn recorder holds when it appends. So the snapshot covers
  exactly the turns ≤ `cursor`, and every turn appended after registration
  is streamed — a turn in the snapshot/register window is never dropped or
  double-delivered. Subscribe mid-run at turn 7 → snapshot has turns ≤7,
  `cursor=7`; turn 8 arrives via the stream with no dup of turn 7.
- **Cursor monotonicity = gap detection.** A `turn` event's `cursor` is the
  run's turn count immediately after that turn (1-based). A subscriber at
  `cursor=n` expects the next `turn` event's `cursor` to be `n+1`. A jump
  means an event was dropped (slow socket) — re-subscribe to backfill.
- **Bounded channel + drain task per subscriber (never stalls the
  daemon).** Exactly the "Streaming through a lifecycle agent" pattern: the
  recorder only `try_send`s the event onto a bounded `tokio::mpsc` and
  returns; a dedicated drain task owns the WS write. A wedged CarHost
  socket therefore never blocks the recv loop, the runs lock, or any other
  in-flight RPC. A full channel drops the event (the client re-subscribes).
- **Explicit fanout, not the single-subscriber registry.** Each
  `(connection, run_id)` is its own subscriber, so two CarHost windows on
  one run both get every event. The notification handler registry is
  single-subscriber-per-method; the daemon runs the fanout itself.
- **Reconnect-durable, NOT drained-and-failed.** Trace subscriptions are
  exempt from the chat-style "drain pending requests and synthesize an
  error" path. On a WS reconnect the CarHost re-issues `runs.subscribe
  {run_id}` on the new connection and gap-fills from the fresh snapshot;
  the underlying run is **never** marked failed just because a subscriber
  dropped. On disconnect the daemon removes only that connection's
  subscriptions (and ends their drain tasks).
- **Authorization (R16).** A connection may `runs.subscribe` for a run only
  if it **owns** the run's `agent_id` (its `session.auth {agent_id}`
  binding matches) or it is the **CarHost host-client** (it has called
  `host.subscribe`). A caller-supplied `run_id` is not a transparent key —
  an unentitled subscribe is rejected. This stops any authenticated WS
  client from enumerating runs and reading another agent's prompts/outputs.

The full method/notification field reference is in
[`docs/websocket-protocol.md`](./websocket-protocol.md) under `runs`.

## Live browser view (`browser.view.subscribe` / `browser.view.event`)

The Command Deck's browser drawer applies the same streaming contract to a
**live browser** instead of a run's trace: a host watches and drives the
browser a CAR agent (or the shared standing session) is actually using.
It is built directly on `runs.subscribe` / `runs.trace.event`, point for
point, plus three properties that are new to this surface and that Task 6
and any external consumer must read as **contract**, not as bugs to route
around.

```json
{ "jsonrpc": "2.0", "method": "browser.view.subscribe",
  "params": { "conversation_id": "chat-8f2c…" }, "id": 9 }
```

Response — the **snapshot at a cursor**:

```json
{ "jsonrpc": "2.0", "id": 9, "result": {
  "conversation_id": "chat-8f2c…", "standing_session": false,
  "cursor": 41, "presentation": { "revision": 7, "owner": "agent", … } } }
```

Then one notification per event the daemon (or a relayed agent process)
produces:

```json
{ "jsonrpc": "2.0", "method": "browser.view.event", "params": {
  "conversation_id": "chat-8f2c…", "cursor": 42, "kind": "frame",
  "frame": { "jpeg_base64": "…", "width": 1920, "height": 1080,
             "device_pixel_ratio": 1.0, "captured_at": 3.417 } } }
```

The `runs.subscribe` contract carries over unchanged: **snapshot + register
is atomic** (no gap, no dup — both happen under the same lock every
emitter holds); **cursor monotonicity is gap detection** (a subscriber at
`n` expects `n+1`; a jump means re-subscribe to backfill — `presentation`'s
own `revision` is a *separate* change counter and is never the thing a
client gap-detects on); **bounded channel + drain task per subscriber**
(capacity 32, smaller than the trace stream's on purpose — a slot can hold
a full-viewport JPEG — so a wedged drawer socket never blocks the browser,
the agent, or the daemon); **explicit fanout** (two Command Deck windows on
one browser both get every event); **reconnect-durable** (a dropped
subscriber is not a failure — the client re-issues `browser.view.subscribe`
on its next connection and gap-fills from the fresh snapshot). Full
method/event field reference:
[`docs/websocket-protocol.md`](./websocket-protocol.md) under `browser`.

Eleven properties are **ruled and deliberate** — ship-blocking if an
implementation assumes otherwise:

- **Authorization is host-client-only, tighter than `runs.subscribe`.**
  Every `browser.view.*` method requires the connection to have
  authenticated as the **host-management client**
  (`session.auth { host_token }`) — full stop, with no second admission
  path for the run's owning agent the way `runs.subscribe` has one. This
  is deliberately stricter: frames on this surface ARE page screenshots,
  and the input methods drive a logged-in browser, so admitting an agent
  would hand it both perception and actuation outside the `full_access`
  `browse_*` tool tier, and would let it read the page during the very
  privacy blackout that exists to keep it out. Agents browse through
  their tools; this surface belongs to the person. `browser.producer.*`
  (the agent publishing its own browser) is the mirror-image gate —
  agent-session only, and an agent may claim only the conversation it is
  actually serving — so the two authorization domains never overlap: a
  connection is either the human's host client or a supervised agent's
  session, never both, and neither can do the other's job.
- **A view outlives the run that created it.** Ending a run hands the
  browser back to the user (`owner` becomes `"none"`, every control
  accepts input with no Take-control click) — **unless the user was
  already holding control**, in which case ownership and the privacy
  blackout both SURVIVE the run end and clear only on an explicit
  `browser.view.hand_back`, which then lands on `"none"` because there is
  no longer an agent to hand back to. A run ending underneath a person who
  is driving must not silently retract their control or resume feeding
  frames to a recording mid-window — nor take the page away from them: the
  holder keeps control, and keeps being able to type into it, until they
  hand back. **Every AGENT-side ending is settled by whether anyone engaged
  with the browser** — a sign-in timing out, the run ending, the turn being
  aborted. The agent is unblocked with the same result either way.
  If nobody took control and nobody drove the browser during that window, the
  strip clears and the blackout lifts — there is no person to protect, and
  nothing that could ever settle it otherwise on a one-shot CLI run. If someone
  DID engage, the strip and the blackout persist until a signal from the
  PERSON: hand-back, or the grace period expiring after their connection went
  away, each of which resolves it honestly as `signed_in: false`. A timer
  expiring is not evidence the person finished, and neither is a turn ending;
  the ordinary sign-in flow never involves Take control (the strip is the
  affordance), so ownership alone cannot answer the question, and page input
  counts as engagement too. In that state `owner` reads `"none"` — the run
  really did end — while `pending_signin` and `blackout_active` stay set, and
  the drawer's strip offers hand-back rather than Take control (there is no
  agent to take control from). The grace clock for it starts when the LAST
  connection watching that view goes away, and is cancelled if a drawer comes
  back inside the window. **The blackout also stops an observation that is
  already in flight**: a browse tool running when it starts is cancelled and its result
  discarded rather than returned, because a result computed from the page
  the person just took over is exactly the observation the blackout exists
  to prevent — the agent is told to wait and retry. `browser_await_signin`
  likewise stops reading the page (and stops naming it in its timeout) for
  as long as the user holds control. A pending sign-in somebody engaged with
  is likewise not settled by the run ending; hand-back settles it, honestly, as
  `signed_in: false`. **A run ending also STOPS any recording that run
  started**, finalizing the artifact with the frames captured up to run-end:
  the browser is deliberately not torn down at run end and the person keeps
  driving the page, so a recording the agent never stopped would otherwise
  write their own browsing to disk. The model still gets its video — a later
  `browser_record_stop` encodes exactly those frames — it simply ends where
  the run did. Ending a run does **not** unregister
  a view somebody is subscribed to — the drawer keeps showing the last page
  exactly as the agent left it, and agent-opened tabs stay usable.
  **Replacement, not run end,
  is the lifetime bound**: a *new* run for the same conversation key
  replaces the previous view and releases the previous browser (one live
  Chromium per conversation that has actually browsed, not per run).
  **For a supervised agent, "the same key" is weaker than it sounds** —
  `agents.chat`'s `session_id` is minted fresh per TURN, so a process
  registers a new key each time and would accumulate one view (and one
  conversation binding) per turn it ever served. A `browser.producer.register`
  therefore also RETIRES that producer's oldest views, keeping the most recent
  eight: the same number the agent process itself re-publishes, so nothing
  reachable is retired and nothing retired is reachable. A retired view that a
  drawer is still subscribed to is kept — retiring marks it releasable, it does
  not take it away from a watcher. A
  finished run's view that **nobody is subscribed to** is released instead
  of waiting for a replacement that may never come: a producer keyed per
  run rather than per conversation (the in-daemon `assistant_start` path
  mints `mcp-run-<uuid>`) never registers the same key twice, so the
  replacement bound is unreachable for it and each browsing run would
  otherwise leave an idle Chromium behind for the daemon's lifetime. Both
  halves of that condition matter: a live run's browser is never released,
  and neither is one a drawer is watching. The
  replacement hands the drawer over rather than resetting it — the new
  view inherits the previous view's subscribers **and its event cursor**,
  then emits one presentation event carrying the new browser's state, so
  a subscriber follows its conversation to the new browser without
  re-subscribing and the cursor **never moves backwards** (a decreasing
  cursor is uninterpretable to a gap-detecting client, which is strictly
  worse than the gap it already knows how to handle).
- **Control is held by a CONNECTION, and take/hand-back are gated on it too.**
  `browser.view.take_control` records the calling connection; the input
  methods, `browser.view.take_control` and `browser.view.hand_back` all
  accept only that connection —
  or any authorized connection when nobody holds it, which is the state
  after a holder disconnects (cleared immediately, since that connection
  is provably gone) and after a run ends with no user driving. A client
  that reconnects therefore gets a new `client_id` and can still drive and
  hand back; a *second* live connection cannot take control from the holder,
  and therefore cannot revert the browser to the agent underneath the person
  who took it. **A pending sign-in relaxes this for the AGENT's browser only.**
  It admits any authorized connection while `owner` is still the agent —
  that is what lets a person type credentials without pressing Take control —
  and it does NOT survive someone taking control: `take_control` leaves the
  sign-in pending, and from then on input answers to the holder like every
  other input, so a second connection cannot interleave into the field. `take_control` records a holder only when the transition
  actually moved ownership — on the standing session, where no agent holds
  the browser, it is a no-op and leaves the holder unset.
- **The tab strip lists the tabs CAR opened, not every tab Chromium has.**
  `presentation.tabs` mirrors the runtime's own tab registry, which is
  populated by launch and by `browser.view.tab_open` / the agent's own tab
  tools. A target Chromium creates on its own — a `window.open`, a
  `target="_blank"` link, a popup — is not in it, so it does not appear in
  the strip and cannot be selected; likewise a tab closed from inside the
  page is not removed. CAR keeps driving, capturing and reporting the tab it
  knows, which is the correct page for everything the agent does, but a
  popup the page opened is invisible to the drawer. Reconciling against
  `Target.targetCreated` / `targetDestroyed` is not implemented; treat the
  strip as "CAR's tabs", not "Chromium's tabs".
- **History navigation is a server-side op, not a keystroke.** The nav
  bar's Back, Forward and Reload are `browser.view.back` /
  `browser.view.forward` / `browser.view.reload` — no params, acting on
  the active tab's own history. A client MUST NOT synthesise them as
  ⌘←/⌘→ keypresses: those shortcuts are browser chrome, the CDP input
  domain reaches only the page, and the injected keystroke lands in
  whatever the page focuses instead of moving history — the failure is
  silent, which is why this is a contract line rather than a footnote.
  Whether each is available is already on the wire
  (`presentation.tabs[].can_go_back` / `can_go_forward`), so a nav bar
  disables its buttons from the snapshot it already has; calling one
  anyway answers `no page to go back to` / `no page to go forward to`
  rather than hanging or succeeding silently.
- **One Chromium profile per purpose, with an ephemeral fallback.**
  Chromium allows exactly ONE live instance per `--user-data-dir`; a
  second launch on the same directory does not degrade, it dies with
  `SingletonLock: File exists`. Two CAR browsers wanting persistence at
  once is ordinary — two agents in two conversations, or an agent while
  the person uses the drawer — so the purposes have separate
  directories: agent browsers use `~/.car/browser-profile` (unchanged),
  the standing session uses `~/.car/browser-profile-user`, and its
  sign-ins persist independently. `browser.run` and the `car browse` CLI
  keep NO persistent profile at all and stay fully independent
  browsers. When the same directory is genuinely wanted twice, the later
  launch **falls back to a throwaway per-instance profile and logs a
  warning** rather than failing: that browser works but **starts signed
  out**, and a sign-in performed in it does not persist. That holds in
  both shapes it takes. Within one daemon — two in-daemon assistant
  runs — an in-process claim registry catches it before launching. Across
  processes — **two supervised agent processes, which is the shape the
  shipped topology actually produces**, since each `car do --serve`
  derives the same `$CAR_HOME/browser-profile` and no in-process registry
  can see another process — the launch is attempted, Chromium reports
  `SingletonLock: File exists`, and the backend relaunches once against a
  throwaway directory. Deliberately no lock file: Chromium already reports
  the collision precisely, and a lock's post-crash staleness is a worse
  failure mode. `browser.run`, the FFI browser sessions and `car browse`
  pass no profile at all, so they collide with nothing — unless the
  operator has set `CAR_BROWSER_PROFILE_DIR`, which points every browser
  that does not name its own directory at the same one. **That variable
  still relocates the assistant and standing-session browsers too**: when
  it is set, they pass no explicit directory, so car-browser's own
  resolution (`explicit → CAR_BROWSER_PROFILE_DIR → ephemeral`) reaches it
  and the operator's choice wins — the per-purpose directories above are
  the DEFAULT, not an override. Pointing both at one directory is then the
  operator's own call, and the SingletonLock fallback above covers the
  collision it implies. CAR code never *writes* that variable, which is
  process-global and would repoint every other browser in the daemon.
- **The headless flip needs a surface that can actually SHOW this browser.**
  An agent browser launches headless when a host client is connected, because
  the drawer is then its face. That reasoning only holds for a browser the
  drawer can reach: a run whose view is registered under a key no client can
  subscribe to has no surface at all, so it launches HEADED regardless of host
  connectivity. In-daemon `assistant_start` runs are exactly that case today —
  their view key is the run's own `mcp-run-<uuid>`, and the drawer subscribes
  only to `agents.chat` session ids or the standing session. `CAR_BROWSER_HEADLESS`
  still overrides in either direction.
- **A finished run's browser is released when the last watcher leaves,
  however it leaves.** Closing the drawer or switching conversations is an
  ordinary `browser.view.unsubscribe` over a live socket, not a disconnect, and
  it releases a run-ended view just as a disconnect does. A relayed view is
  released on the same condition when its agent process goes away: unwatched
  views for a dead producer are dropped (with the producer and its socket),
  while a view a drawer is still subscribed to stays registered so a restarted
  process can replace it in place.
- **A supervised process is TOLD when the host comes and goes.** It has
  no read of the daemon's session set, so it caches host connectivity —
  and that cached answer decides whether `browser_await_signin` returns
  the "open the CAR app" result or waits out its full timeout in front of
  a drawer that is not there — and, on macOS, whether it opens its own
  visible sign-in window (only while a host is connected or before the
  browser has launched). The daemon pushes
  `agent.browser.host_connected { connected }` on every transition it
  observes; a producer must apply it rather than relying on the next
  `browser.producer.register` ack, which is only refreshed per turn.
- **Frames are dropped, never queued without limit, at every hop.** A
  full-viewport JPEG per frame is enough that an unbounded buffer in front of
  any consumer slower than Chrome is a real leak, so each hop is bounded and
  drops rather than stalling: the capture pump's per-consumer buffer, the
  agent process's frame push (newest-wins), and the daemon's per-subscriber
  fan-out channel. The pump never blocks on a slow consumer, because the CDP
  ack it would delay is shared by every OTHER consumer. For a recording this
  degrades smoothly rather than corrupting: durations come from real arrival
  timestamps, so a dropped frame extends the previous frame's duration and a
  slow disk simply yields a lower frame rate.
- **A slow subscriber loses events, not its subscription.** The documented
  failure mode for a full per-subscriber channel is to **drop the event**
  and leave the subscriber registered — it recovers the ordinary way, by
  detecting the cursor gap and re-subscribing for a fresh snapshot. It is
  not evicted. Treat "the daemon silently unsubscribes a slow client" as a
  bug report, not this surface's behavior.

## Supervised-agent browsers (`browser.producer.*` / `agent.browser.*`)

The Command Deck's CAR Chat runs through a **supervised agent process**
(`car do --serve`), not an in-daemon runtime — so its browser lives in a
different process than the daemon that serves `browser.view.*`. This
namespace is the relay that makes the drawer work anyway: the process
publishes its browser as a producer, and the daemon relays input/control
calls to it over the same persistent WS session `agents.chat` already
uses. Above the relay seam nothing differs — `browser.view.*`'s fanout,
cursors, snapshots, control machine, and blackout serve a relayed browser
identically to a daemon-local one, error strings included (the two ends
share one Rust implementation of the input/control logic). Two properties
here are **ruled for v1, not gaps**:

- **One browser per agent process, shared by that agent's conversations.**
  A supervised process builds one runtime and multiplexes every chat
  session it serves through it, so it has exactly one browser. Two
  conversations served by the SAME agent process therefore show the
  *same* browser in the drawer — that is not cross-conversation leakage,
  it is what "one browser" means for v1. Two conversations served by
  *different* agent processes are fully isolated (different processes,
  different browsers, and neither can see the other's pushes or issue the
  other's input) — that isolation is enforced and tested. Splitting one
  process's browser per-conversation is a real capability, and a real
  restructure of the assistant runtime's delegate chain; it is future
  work, not something a v1 consumer should assume already happened.
- **A conversation has no view until its first agent turn, and a full
  daemon restart clears the claim bindings that make between-turn
  recovery work.** `browser.producer.register` needs either a live chat
  turn for the calling agent or a binding it already established on an
  earlier turn — so a fresh conversation with no turn yet, and every
  conversation right after a daemon restart (bindings are in-memory,
  cleared with everything else), both resolve `browser.view.subscribe` as
  the ordinary unknown-conversation error. **The correct client behavior
  is not an error state**: fall back to rendering the standing session,
  and re-subscribe when the conversation's next turn starts (there is no
  push that announces a view coming into existence — the turn start is
  the client's own signal to try again). This is the same recovery shape
  as an ordinary cursor gap: the fix is always "ask again", never "treat
  this as broken".

## Daemon-restart and reconnection contract

`DaemonClient` (Rust, behind NAPI/PyO3) does **not** auto-reconnect on its
own. The connection is lazy and per-call:

- The client connects on the first `call()` and keeps the WS open across
  subsequent calls.
- On a send or recv error (including a daemon restart that closes the
  socket), the recv loop ends. `DaemonClient::reset()` clears the
  connection state and **drops every pending oneshot waiter** — in-flight
  calls return a clear `daemon connection at … closed before response`
  error.
- The next `call()` lazy-reconnects from scratch. There is no automatic
  retry of the failed call — the caller decides whether to retry, surface
  the error, or apply its own backoff.
- Notification handlers and server-request handlers (`register_handler`,
  `register_notification_handler`) **persist across reconnects**. The new
  recv loop picks them up from the same `Arc<HashMap>` registries — agents
  do not need to re-register after a daemon restart.

Lifecycle agents that need to survive a daemon restart should:

- Build a thin retry loop around `call()` for idempotent methods. Daemon
  restarts are rare (LaunchAgent / systemd respawn), so a simple
  exponential backoff with a jitter and a small bounded retry count is
  enough.
- For non-idempotent methods (anything that mutates daemon-side state),
  surface the error to the caller — the agent has to decide whether the
  partial work is recoverable.
- For long-lived subscriptions (notification streams), the drain task in
  the streaming section above doubles as the reconnect detector: when the
  channel goes idle for longer than expected and the next upstream `call()`
  errors with a connect-or-closed message, re-issue the
  `inference.stream.start` (or whatever subscribe call) to resume.

The "single-source-of-truth" framing applies here too — assume the daemon
is the authority on what's in flight and treat the agent's local view as
something that must be reconciled when the connection resumes.

{% endraw %}
