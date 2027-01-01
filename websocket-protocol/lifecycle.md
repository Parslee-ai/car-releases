{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### lifecycle

Unified Lifecycle Control Plane (`docs/proposals/unified-lifecycle-control-plane-architecture.html`).
Governs conversational threads and standalone supervised services through one
durable state store under `<CAR_HOME>/lifecycle`, a pure serialized Command
Decider with idempotent receipts, four isolated outbox lanes (`control`,
`turns`, `housekeeping`, `migrate`), deterministic boot reconciliation, OS
process cages, and zero-trust single-writer cross-machine migration. Every
method requires host-management authority.

**Your own linked computers need no setup.** Computers signed in to one
account that joined the same personal sync can move units to each other and
control units there, with no approval per computer. The request rides
`car/fleetSession`, signed with the device key each computer already shares
through sync and sealed both ways. The far daemon answers only a key on its own
roster, so removing a computer from sync ends its access, and restarting CAR on
either side changes nothing. It accepts the control methods listed below plus
the delivery of a moved unit, and records each change in `fleet-work.jsonl`. A
unit that arrives from a linked computer is accepted in the same step that saves
it, so it never waits for adoption. Its audit log says
`migration.accepted_automatically`; `migration.adopted_locally` means that
someone accepted it.

When the two computers can't reach each other directly, control requests go
through the Parslee relay instead (`car/ownerUnits`), with the same roster
check, the same sealing and the same list of methods. Each change recorded in
`fleet-work.jsonl` has a `route` of `direct` or `relay`.

- **Moving a unit needs a direct connection**: the same network, a VPN or a
  Thunderbolt cable. Without one, `lifecycle.migrate.package` is refused and the
  unit stays where it is.
- **A change is sent once, by one route.** Only the opening step, which changes
  nothing, tries the relay after the direct route. If a change was sent and no
  answer came back, the error says that it may still have happened.
- **A change sent through the relay carries a `command_id`.** CAR adds one when
  the caller gave none. The other computer refuses a change without one, and
  applies a repeated `command_id` once.
- **The other computer needs CAR with this route.** CAR 0.82 and later without it
  answers that it needs an update. Older versions don't answer, so the request
  fails after 45 seconds.
- A request over 128 KB doesn't fit through the relay and is refused before it
  is sent.

A computer outside that account is a registered peer in `a2a-peers.json`, with
its host token in `<CAR_HOME>/lifecycle/peer-host-tokens.json`. That token
changes whenever the peer's daemon restarts.

To control another computer, pass its permanent `owner_environment_id`
on a unit creation, get, list, pause, resume, stop, force stop, archive,
pause-all or bulk-resume request. The generic unit command permits remote
`send_turn`, `answer_gate` and `switch_config`. The daemon checks local
host authority, connects to the registered WebSocket endpoint and verifies
the peer's identity before forwarding the request without the routing field.
Unknown or unavailable targets return errors. No local action follows.
Forwarded unit commands preserve typed Foundation refusals from the owner.

Turns on a thread whose `harness_id` is `car` run on the daemon itself: CAR's
assistant loop answers each prompt on the unit's durable harness session
(under `<CAR_HOME>/harness`), in the unit's `workspace_path` (or a
folder of its own under `<CAR_HOME>/lifecycle/workspaces` when it has none),
with the unit's permission tier deciding which tools need approval. A prompt sent while the unit's turn is running waits for that turn and runs after it; the running turn is never replaced or replayed. Stopping, force-stopping, pausing, archiving or moving a unit first cancels its running turn: the tool already running finishes, no later tool or model call starts, and only then is the unit's process stopped, its ownership released or the move fenced. When a model or harness switch starts a fresh session (`fresh_with_handoff`), the switch completes only once the fresh session is stored with the portable recap of the earlier work, and the next turn's model input carries that recap as a note. Messages in `held_queue` are left out of the recap; the new agent gets one only when it is sent. Nobody can
approve a tool mid-turn, so a tool that needs approval is refused inside the
turn. Lifecycle turns never use paid inference. A unit that names a model gets
that model only when it charges nothing (on-device, a subscription, a reviewed
free route, or a route priced at zero); a unit whose model is empty or `auto`
gets the first route of CAR's free-first order. Otherwise the turn is refused
and its prompt held. Each model call is metered under the `car:lifecycle`
spend key. Threads on any other harness are refused with the reason
``this daemon has no adapter for the `<harness>` harness yet``, and their prompts
are held.

Each entry in a unit's `held_queue` says why in `held_reason`. A reason that
starts with `held: the turn didn't finish because` can follow a turn whose agent
already acted. Its first line is CAR's own words. When an agent on another
harness fails, what its program wrote (its error output or its own error) starts
on the second line and can contain private text, so a client should show the
first line and offer the rest on request.

A held message that is not wanted any more is dropped with
`{ command: "drop_held_prompt", unit_id, turn_id }` through
`lifecycle.unit.command`, `car lifecycle drop-held`, or **Held Messages…** in
CarHost. `turn_id` is the one in `held_queue`. Nothing is sent, the receipt
carries `{ turn_id, still_held }`, and the unit's `audit_log` gains a
`turn.held_dropped` entry with the first line of the reason. The message also
leaves the unit's transcript, so no later recap shows it to an agent. A message
that is no longer held is refused.

Stopping, force-stopping or archiving a unit drops every message it holds and
every one still waiting to run. Those stay in the unit's transcript, so the
person can still read what they typed, and their ids are listed in the unit's
`dropped_turns`. No recap shows them to an agent. `dropped_turns` is left out
when it is empty.

The four lanes run at the same time, and each unit's work runs apart from every
other unit's. A committed effect starts at once; one that failed is tried again
about every five seconds. A turn, an answered question or a network check that
hangs on one unit delays no other unit, no idle unload and no quota wake, and
it never delays a stop, force stop, pause or archive of its own unit. Within a
unit, prompts run in the order they were sent, and a new prompt or worker start
waits until an earlier stop, pause or unload of that unit has finished. A force
stop replaces the unit's unfinished polite stop.

A `car` unit's turn can leave a `shell` command running (`background: true`),
for up to two hours. The command runs on after the reply, and while it runs the
unit lists it in `active_background_jobs` and is not unloaded for idleness. A
pause lets it finish before the unit unloads; a stop, force stop, archive or
move ends it. Its exit is noticed within about five seconds. The result of a
command that had already ended can be read once by any later turn of the unit,
including after the unit unloads and reloads, until the daemon restarts. A unit with
nothing running unloads after 15 idle minutes and reloads on its next prompt.
`idle_unload_after_secs` under `[lifecycle]` in `<CAR_HOME>/config.toml` changes
that time, and `0` turns idle unloading off; the daemon reads it when it starts.

Reading a left-running command's result with `wait_for` runs nothing, so a turn
that has read outside content doesn't open an approval gate for it. A new
command still does.

A standalone service's worker is the process its manifest names: a CAR
manifest (`manifest.toml`) with `[transport] kind = "external_process"`, an
absolute `command` and optional `args`. The daemon starts it in a dedicated
process cage when the service starts, reloads or resumes. A manifest that is
not a CAR manifest, that declares no process, or whose `command` is not an
absolute path gets its worker effect refused with that reason; it is never
recorded as running.

A service finds its `state_mount` in the environment variable
`CAR_SERVICE_STATE_MOUNT`. Its triggers are set with the command
`{ command: "set_service_triggers", unit_id, triggers: ServiceTrigger[] }`
through `lifecycle.unit.command`, which replaces the whole list. A
`ServiceTrigger` is `{ on: "schedule", every_secs: integer }` (at least 1) or
`{ on: "channel", source_id: string }`, where `source_id` names a source from
`channels.list`; an item that arrived before the trigger was set produces no
event. Each event is one file in `<state_mount>/inbox/`, and the service
removes files it has handled. Names sort in event order, and the content is
`{ event_id, trigger, at_ms, item }`, with `item` null for a schedule. A file
appears there complete, once per event, and the worker is started if it was
not running. The daemon looks for due schedules about every five seconds.

While the service is paused, by itself or by `lifecycle.pause_all`, channel
events wait on the unit in `service_events` and arrive in order after a resume.
However many times a schedule came due meanwhile, or while the daemon was down,
it produces one event. Stopping or archiving the service drops what was
waiting and says so in its audit log. A move takes waiting events and triggers
along; an item that reaches only the source machine during the move is
delivered there if the move fails, and otherwise not at all. When a move is
refused, a service goes back to running, or to paused if it was paused; a
thread becomes `stopped` and starts again on its next prompt.

The daemon checks about every five seconds whether a service's worker has ended
by itself. An exit with status 0 means the service finished: it is recorded as
`service.finished` and not restarted, also not by a daemon restart; an owner's
resume runs it again. Any other exit is a crash: the audit log
gets `service.crashed` with the exit status, `consecutive_crashes` goes up, and
the worker starts again at the first check at least 1 second later, then 2,
doubling each time. At the
crash-loop cap (3) the unit becomes `crash_loop_paused` until its owner resumes
it. A crash at least a minute after the previous one starts the count again.
`service_restart_due_ms` says when a crashed service starts again. Where CAR
cannot confirm that every process of the crashed worker is gone
(`containment_status`), it does not restart the service until an operator
confirms.

When the daemon exits normally (an update, a restart, a quit or a sign-out of
the computer) it asks each worker it started to exit, then force-stops it,
while it still watches the worker's cage. The unit stays `active`, so the next
daemon starts it again and resets the service's consecutive crash count.
If the service already reached the crash-loop cap, it stays paused across
restarts until its owner resumes it with a fresh retry budget.
A worker the daemon could not stop in time, or one left by a daemon that was
killed, is torn down by the next boot instead.

#### `lifecycle.unit.create`
- **Params**: `{ command_id?: string, unit_id?: string, spec: CreateUnitSpec }`.
- **Returns**: `{ replayed: boolean, receipt, unit, new_effects: integer }`.
  For every supported conversational thread harness (`car`, `acp:*`, and
  `native:claude` / `native:codex` / `native:gemini`), the daemon clamps
  `spec.profile` (and the unit's containment) to the real adapter's
  `CapabilityProfile` so callers may narrow capabilities but cannot overstate
  them. Legacy units stored before this rule are normalized to the same ceiling
  when the daemon opens lifecycle state. `requested_tier`, held to the unit's
  `ceilings`, is the mode a `car` unit's session starts with. A later change to
  the session's saved mode, from `switch_config` or in a terminal, replaces it.
  Each turn runs at the lowest of the saved mode, the saved session ceilings
  when present, the unit's `ceilings` and the `ceiling` under `[permissions]` in
  `<CAR_HOME>/config.toml` and the workspace's `.car/config.toml`. In `read_only`
  every edit and command
  is refused (`ceiling_exceeded`) and nothing asks. In `sandbox_edit` edits run
  in the Docker sandbox, and each one opens a gate where no sandbox is
  available. The `[permissions]` rules apply at every tier. A turn whose
  settings cannot be read is refused.
  A `native:claude`, `native:codex`, `native:gemini` or `acp:` unit keeps to the
  same `ceiling`. Creating one above it is refused with `ceiling_exceeded`, and
  nothing is saved; so is a `switch_config` to one. If the settings cannot be
  read, both are refused with `permission_settings_unreadable`. Each turn reads
  the ceiling again and also respects any ceilings saved with the session,
  including when it resumes or restarts the CLI's session. The two refusals
  are JSON-RPC error `-32003` with the code in `error.data.code`, also when
  the request was passed on to the computer in `owner_environment_id`.

#### `lifecycle.unit.get`
- **Params**: `{ unit_id: string }`.
- **Returns**: `{ unit, pending_effects: integer, spending }`.
  `spending` is `{ this_month_usd: number|null, limit_usd: number|null,
  can_have_a_limit: boolean, why?: string, turns_at_unknown_cost?: integer,
  resets_at?: string, estimated_by?: string }`. `this_month_usd` is `null` when
  CAR doesn't know, and `why` says so: Codex, Gemini and `acp:*` agents don't
  tell CAR what a turn costs, and CAR can't see what a standalone service
  spends. It is never `0` for those. `turns_at_unknown_cost` counts the turns
  the figure leaves out, so with any the figure is a lower bound. After a switch
  to CAR, the unit still shows its Claude Code spending and any saved limit.
  `can_have_a_limit` is false because CAR's own turns are free. The limit is set with
  [`spend.set_limit`](spend.md#spend) or `car lifecycle limit`.
  Every `ManagedUnit` (here and in `lifecycle.unit.list`) carries
  `containment_status`: `clean`, `cleanup_unconfirmed` (CAR killed every
  process it could see, but its tracking had a gap: no kernel boundary off
  macOS, a Linux cage member found outside its cgroup before teardown, members
  that joined while the cage was torn down, a member record it could not
  update, or, on macOS, a worker that ran without the sandbox that forbids
  detaching), or `quarantined` (an earlier cage could not be checked).
  On macOS a stop is confirmed when every tracked member is verified gone,
  none survived and the worker ran under that sandbox, which refuses launchd
  jobs, opening apps, Apple events, writes where login or scheduled jobs live,
  and ssh or Docker connections. A service's worker runs under it unless the
  service manifest sets `needs_host_jobs = true` under `[transport]`; such a
  service's every stop stays `cleanup_unconfirmed` until an operator confirms
  it. In both
  states nothing new runs for the unit (no worker start or restart, turn, gate
  answer or config switch; such effects are `refused`) and it is not exported,
  until an operator confirms or the host restarts. A cage boot could not clear
  keeps its identity and gets a `containment.cage_not_cleared` audit entry. `cage_cleanups` lists each such cage:
  `{ cage_id, outcome: "cleanup_unconfirmed" | "quarantined", reason, root_pid, boot_id, recorded_at_ms, resolution }`,
  where `resolution` is `null` while it blocks export, or
  `{ at_ms, resolver: { by: "operator", confirmed_by, note } | { by: "host_restarted", recorded_boot_id, current_boot_id } }`.
  `lifecycle.migrate.package` fails while any record is unresolved.
  A `car` unit's turn records what its tools start outside the unit's cage,
  and a stop, force stop, migration or daemon boot tears it down (a polite
  stop or migration first lets the running tool finish within the stop grace;
  a force stop does not wait). Those
  records use `cage_id` `turn-processes-<unit>-<id>` (host `shell` process
  trees: cleared when every recorded process is verified gone on macOS,
  where they run under the sandbox below, and `cleanup_unconfirmed` when killed
  elsewhere without a kernel boundary) or `turn-container-<name>` (a Docker sandbox container; audited as
  `containment.turn_work_stopped` when the runtime shows it removed, and
  `quarantined` when the runtime cannot be asked). A host `shell` command's
  sandbox denies asking another service to start work: container runtime
  sockets, launchd and LaunchServices, cron and at, LaunchAgents and systemd
  user units, and SSH, Docker TCP and CAR's daemon ports on this host,
  whatever path or name is used. `docker`, `podman`, `open`, `osascript`,
  `crontab`, `at`, `systemd-run`, `brew services`, and the `launchctl`/`systemctl`
  subcommands that start work fail with a plain reason. In a lifecycle `car` turn,
  in-process and remote-only tools (`list_voices`, `m365_task`, `read_guide`,
  `generate_jingle`, `generate_music`, `generate_song`,
  `generate_studio_image`, `generate_voiceover`, `produce_commercial`,
  `classify_image`, and `read_image_text` when backed by in-process Apple Vision
  or Windows OCR) are allowed. On Linux `read_image_text` is allowed too: the
  Tesseract program it runs is recorded with the unit before it starts, and
  stopping the unit ends it. The Mac's Calendar tools (`calendar_events`,
  `calendar_create_event`, `calendar_update_event`, `calendar_delete_event`)
  are allowed too: each helper they start, and each step that builds that
  helper on first use, is recorded with the unit before it runs. Stopping the
  unit ends the helper but does not undo a change Calendar already saved.
  The Mac's Mail tools (`mail_inbox`, `mail_search`, `mail_message_body`,
  `mail_draft`) and Notes tools (`notes_find`, `notes_read`, which only read)
  are allowed the same way. Stopping the unit ends the helper, but Mail may
  still finish a request it has already accepted, so a draft being saved may
  still appear: check Mail's Drafts before saving it again.
  `mail_send` works there too, with the same approval as outside a managed
  turn. The account, recipients, subject and time are recorded with the unit
  before the mail is sent, and nothing is sent when that cannot be recorded.
  The record is deleted once the turn is saved, if Mail confirmed the mail or
  said it was not sent. Otherwise, for example when CAR stopped in the middle,
  the mail may have been sent and the session sends nothing more. When the unit
  is stopped, or CAR starts again, its cleanup is `quarantined` and says who
  the mail was to, its subject and when. Check Sent in Mail, then run
  `car lifecycle confirm-cleanup`. Restarting the computer also ends that wait.
  Either way, every later `mail_send` in that unit asks first, even with full
  access or an `allow` rule, and the model is told that the earlier mail may
  have been sent. That stays so after a restart and after the unit is moved to
  another computer: `cage_cleanups` always keeps the unit's newest `turn-mail-`
  record.
  On macOS and Linux the local media tools (`generate_image`,
  `generate_speech`, `generate_video`, `assemble_video`) and `look_at_media`
  are allowed: each image, video and speech program they run, and each `ffmpeg`,
  is recorded with the unit before it starts, and stopping the unit ends it. The
  model `look_at_media` asks belongs to the daemon, like the turn's own model,
  so it is not recorded with the unit. A managed turn does
  not install CAR's speech program: `generate_speech` with a local model asks
  for that to be done outside a managed turn first. When speech on this computer
  fails in a managed turn and no model was named, the turn gets that error; the
  text is not sent to a remote voice instead. A clip or image already
  ordered from a remote service is not cancelled by stopping the unit, and may
  still be billed.
  On macOS and Linux the browser tools are allowed. Each browser is recorded
  with the unit before it opens, and stopping the unit closes it. The `ffmpeg`
  that `browser_record_stop` runs to make a video, and the Tesseract that reads
  text in a page's picture on Linux, are recorded and stopped the same way, and
  an unfinished recording is lost. The one
  exception is a window the turn gave a person, with `browser_handoff` or
  `browser_await_signin`, and has not had back (a sign-in request that timed
  out counts): CAR leaves it open, also after
  a restart, until the person has closed its last page. The unit's cleanup is
  then `quarantined` with "a browser window was left open because a person is
  using it", never reported as stopped, and the unit runs nothing new until
  somebody runs `car lifecycle confirm-cleanup`. The same happens when CAR
  cannot tell whether a browser is still open or whose it is. While a person
  has a window open it keeps the browser profile, so another browser the unit
  opens may start signed out. A person who only types or clicks in an open
  window, without a hand-off or sign-in request, is not counted as using it.
  If a turn's Calendar, Mail, Notes, browser or local media tools, or a
  `read_image_text` that needs Tesseract, were set up without its record, they
  are refused.
  `run_applescript` is refused: a script can hand work to another app, and
  stopping the script does not stop work that app has already accepted.
  Tools whose work can spawn unrecorded local
  processes (`run_powershell`, and on Windows the host `shell` and a
  `read_image_text` that needs Tesseract) are refused with a reason that names
  the tool.
  `delegate` is allowed: a sub-agent gets only tools its parent turn may use,
  its processes are recorded with the same unit, and stopping the unit stops
  it. When a sub-agent's step needs approval, the approval opens on the unit
  and the parent turn waits with it. Answering it continues both.

#### `lifecycle.unit.list`
- **Params**: `{ state?: UnitState }`.
- **Returns**: `{ count: integer, units: ManagedUnit[] }`.
  A `state` of `{ state: "paused" }` lists the units whose `paused` field is
  set, whatever they are doing; any other state matches `state` exactly.

#### `lifecycle.unit.command`
- **Params**: `{ command_id?: string, command: LifecycleCommand }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: OutboxEffect[] }`.
  On `create_unit`, `switch_config` (including units created before this rule
  or switching across harnesses with `target_profile: null`), and
  `lifecycle.migrate.import`, the daemon clamps the unit's `CapabilityProfile`
  to the target harness adapter's real profile and evaluates `TransitionPolicy`
  against that clamped profile. `acp:*` threads switch model and permissions in
  place when active and restart and resume on their strong bookmark when paused,
  unloaded after a restart, or stopped — keeping the saved ACP session in all
  cases so the next turn reopens it with the new model and tier (falling back to
  a portable recap only when the agent refuses to reopen it), and in-place
  switches are replay-safe so a CAR restart before the outbox drains still
  applies the new model and tier; `native:*` threads restart and resume on their
  strong bookmark and reject switches while a gate is open. A Foundation refusal returns JSON-RPC error `-32003` with the serialized
  `FoundationError` in `error.data`. For example, a `switch_config` above a
  read-only ceiling returns `{"code":"ceiling_exceeded","requested":"full_access","ceiling":"read_only"}`
  when the caller requests full access. The daemon checks the current
  session's saved ceilings before accepting a switch. A refusal leaves the
  unit and session unchanged. A later ceiling change does not invalidate an
  accepted command's receipt on retry.
  A fresh session inherits any lower ceiling saved on its predecessor. CAR
  enforces it as soon as it accepts the switch, including before the first
  save of the new session and after a restart.
  The switch uses the limit it reads at admission. Lowering the old session's
  limit after that read applies to the old session only.
  Older queued switches without a target session ID still load and apply
  under their original rules unless a later switch has already assigned a
  replacement with its own inherited limit.
  When a switch starts a fresh session, the new agent gets a recap of up to
  16,000 characters. The first goal, the last message and its reply are always
  whole, so a longer exchange gets a longer recap, up to half the target model's
  context window at four characters a token (256,000 characters when CAR does not
  know the model). Past that the switch is refused with `budget_too_small`, whose
  `needed` and `budget` are in characters, and the unit keeps its configuration.
  A first goal that is itself a message still held, or one dropped unsent, is
  replaced by a sentence saying so.
  The recap an outside agent gets after it lost its saved session, or after the
  conversation moved to this computer, follows the same rule; there the message is
  held with that reason.
  A `switch_config` that changes the permission mode of a session it keeps also
  withdraws a contract waiting for an answer there, once the switch reaches the
  session, and adds a `config.contract_withdrawn` audit entry; one that changes
  only the model does not. A switch to the unit's current configuration is
  applied to the session too, whose saved mode a contract or `--mode` can have
  raised. A managed turn may run below the session's saved mode to respect
  a lower ceiling. The turn does not change the saved mode. While the session
  is open elsewhere the switch stays queued and is
  tried again until it is applied; the audit log says so once
  (`outbox.effect_error`), and `car lifecycle status --unit` shows it.
  Foundation I/O failures retain `-32603` and include their typed data.
  The operator's confirmation that an earlier worker is gone is the command
  `{ command: "confirm_cage_cleanup", unit_id, cage_ids?: string[], confirmed_by: string, note?: string }`
  (empty `cage_ids` confirms every open cage of the unit; `car lifecycle confirm-cleanup`
  sends it). Its receipt payload is
  `{ confirmed_cage_ids, confirmed_by, containment_status }`. It adds a
  `resolution` naming `confirmed_by` to each record and never changes a
  record's `outcome`.
  Once no record is open, a service that should be running (not paused, stopped,
  finished or moving to another host) is started, after the rest of its restart
  delay if it crashed; a conversation starts nothing until its next prompt or a
  resume.

Pause is its own field. Every `ManagedUnit` carries `paused: boolean` beside
its `state`, which says what the unit is doing (`active`, `waiting_on_user`,
`idle_unloaded`, and so on). Nothing but `lifecycle.unit.resume`,
`lifecycle.bulk_resume`, stop, force stop and archive clears `paused`: a
question opening, a turn completing or a drain ending leaves it set. A paused
unit runs no new prompt and holds what it is sent; a paused unit whose accepted
turn or background job is still running keeps that work going and unloads its
process when it ends. Pausing holds every prompt the unit has queued but not
started, in the order they were sent, and a prompt sent while the unit still
holds paused prompts queues behind them, so held prompts run once each and in
order after a resume. The `paused` and `draining` state values are no longer
reported; records written before this change load as `paused: true` with
`idle_unloaded` or `waiting_on_user` (was `paused`) or `active` (was
`draining`).

#### `lifecycle.unit.pause`
- **Params**: `{ command_id?: string, unit_id: string }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: integer }`.
  Fails for a unit that is stopping, stopped or archived.

#### `lifecycle.unit.resume`
- **Params**: `{ command_id?: string, unit_id: string }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: integer }`.
  Fails for a unit that is stopping, stopped or archived; send a stopped unit
  a new prompt to start it again. When the unit has no turn in flight and no
  open question, the owner's resume also sends what it held, including a
  prompt rewound after a crash for review. It also brings back a unit the
  crash-loop breaker halted (`crash_loop_paused`); bulk resume leaves that
  state alone. Resuming a rate-limited unit clears its owner pause but keeps
  the provider's saved reset timestamp and held prompts. No worker or turn
  restarts before the quota wake, including after a daemon restart. Typed provider refusals reach this state
  automatically. `reset_at_ms` is a provider-supplied Unix millisecond timestamp,
  or `null` when the provider supplied none. An unknown deadline never wakes
  automatically; an explicit owner `ResumeUnit` retries the same held turn.
  Bulk resume does not retry unknown deadlines. Completed tools remain in the
  turn journal and are not run again on quota recovery.
  A `native:claude` unit also reaches this state from its own monthly spending
  limit, before the turn starts. `reason` says so, `reset_at_ms` is the start of
  next month, and changing or removing the limit ends the wait. When the cost of
  the unit's last turn is unknown, `reset_at_ms` is `null` and the unit waits for
  an explicit `ResumeUnit`, except when that turn was stopped on purpose. The end
  of this wait sends only what the wait held: a message held for another reason,
  such as a recap too long for the model, stays held with that reason until
  `ResumeUnit`. Changing the model doesn't end the wait. While a unit has a limit, `lifecycle.migrate.package`
  and a `switch_config` to a tool whose cost CAR can't see are refused.
  A `native:claude` or `native:codex` unit reaches this state from the limit its
  CLI reports in structured form, and the retried turn tells the agent that its
  last run stopped partway. A `native:gemini` or ACP unit does not: CAR has no
  structured report of the limit to read, so the turn fails like any other
  failure of that agent.

#### `lifecycle.pause_all`
- **Params**: `{ command_id?: string }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: integer }`.
  Pauses every created, active, idle-unloaded or waiting-on-user unit that is
  not already paused. A unit waiting on its user keeps its open question and
  held prompts.

#### `lifecycle.bulk_resume`
- **Params**: `{ command_id?: string }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: integer }`.
  Clears `paused` on every paused unit that has not ended (those `pause_all`
  paused, or every paused unit when none are recorded). It never sends a
  prompt itself: prompts held while paused go out once each unit can run (no
  turn in flight, no open question), and a prompt rewound after a crash waits
  for the owner's `lifecycle.unit.resume`.

#### `lifecycle.unit.stop`
- **Params**: `{ command_id?: string, unit_id: string }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: integer }`.
  Stop, force stop and archive clear `paused`, drop the prompts the unit held
  or had queued and any gate answer not yet delivered, and decline its open
  questions and approvals. Nothing sent before the stop runs later, a question
  the stopped turn asks afterwards is not opened, and neither bulk resume nor
  a restart brings the unit back; only a new prompt starts it again.
  Read `lifecycle.unit.get` for the outcome. The unit rejects new prompts
  while `stopping`. A successful stop changes the state to `stopped`.
  For a registered ACP worker with a prompt in progress, CAR sends
  `session/cancel` once with the native session ID. CAR withdraws pending
  permission decisions and answers further permission requests with
  `outcome: cancelled` while the prompt shuts down. If Stop arrives during
  initialization, CAR does not send the prompt. An agent that ignores the
  request stays in its dedicated cage until it exits or the owner forces it to stop.
  If the running turn or dedicated worker outlives the grace period,
  the unit remains `stopping` with `force_stop_unlocked: true`. Repeating
  Stop leaves that decision available.

#### `lifecycle.unit.force_stop`
- **Params**: `{ command_id?: string, unit_id: string }`.
- **Returns**: `{ replayed: boolean, receipt, control_effects_drained: integer }`.
  Only an unresponsive stop unlocks this call. It terminates a dedicated
  cage and its descendants. A shared daemon receives a stop for the
  affected session alone. The unit remains `stopping` until the control
  worker completes teardown.

#### `lifecycle.unit.archive`
- **Params**: `{ command_id?: string, unit_id: string, delete_worktree?: boolean }`.
- **Returns**: `{ replayed: boolean, receipt, effects_drained: integer }`.

#### `lifecycle.reconcile`
- **Params**: `{}`.
- **Returns**: `ReconciliationReport` for the recovery done when this daemon
  opened its lifecycle state. Calling it repeats nothing and disturbs no running
  turn or service. `cleanups_resolved_by_restart` lists
  `[unit_id, cage_id]` pairs whose unconfirmed cleanup was resolved because
  the host booted again since the cage was created.
  `expired_undelivered_approvals` lists gates a person approved before the
  restart whose answer never reached the session: the approval expires and the
  turn asks again rather than acting on consent given before the crash. A
  durable tool approval still waiting for the person stays open, and the unit
  waits on it.

#### `lifecycle.drain`
- **Params**: `{ lane?: "control" | "turns" | "housekeeping" | "migrate" }`.
- **Returns**: `{ drained: integer, results: [{ seq, lane, unit_id, termination, refused }] }`.
  `termination.cleanup` says how a cage teardown ended:
  `{ result: "confirmed", boundary: "cgroup_v2" | "job_object" | "verified_members" }`
  when the kernel boundary holding every worker process reports itself empty
  (and, on Linux, no visible cage member was found outside the cgroup), or
  (`verified_members`, macOS) every tracked member was verified gone with no
  gap in tracking, `{ result: "unconfirmed", reason }` when CAR killed every
  process it could see but its tracking had a gap (including detecting a member
  that left its Linux cgroup), `{ result: "not_empty", reason }`, or
  `{ result: "unverifiable", reason }`.
  `refused` is `null` when the effect ran, or the reason it was not performed.
  The daemon never marks an effect done that it could not perform. An effect
  with no driver for the unit's harness, or whose driver failed, gets the
  terminal outbox status `refused`, an `outbox.effect_refused` audit entry, and
  any unstarted prompt it carried moves to the unit's held queue. A worker or
  turn effect for a unit that was stopped, paused, moved or archived after the
  effect was queued gets the status `superseded` and never runs. A failing
  effect delays only the later effects for its own unit.

#### `lifecycle.hosts.list`
- **Params**: `{}`.
- **Returns**: `{ environment_id: string, count: integer, hosts: RemoteHostView[] }`.
  `environment_id` is this daemon's permanent environment identifier (persisted
  under `<CAR_HOME>/lifecycle/environment-id`, adopting the daemon's sync
  `device-id` when present and never `"env-local"`). Remote WebSocket peers are
  challenged with `session.prove` to verify their permanent `environment_id`
  before `host_token` is sent; peers in `a2a-peers.json` may supply an explicit
  `environment_id` alongside a human-friendly `slug` (otherwise `slug` is
  checked as the peer's permanent `environment_id`). Each successful probe
  refreshes the live `last_seen_ms`. A change to host identity, name, reachability or cached units
  saves the snapshot immediately; a timestamp alone waits for the next snapshot,
  so after a restart the time can reflect an earlier verified contact until the
  next successful probe.
  A linked computer that has no direct connection is `online` when this daemon
  heard from it through the Parslee relay in the last 10 minutes. Calling this
  method then asks that computer for its units through the relay, in the
  background and at most once a minute for each computer (four relay messages
  each time). `cached` is `true` while the units shown are older than two
  minutes, so a computer can be `online` with `cached` units. Nothing is sent
  through the relay when nobody calls this method.

#### `lifecycle.migrate.package`
- **Params**: `{ command_prefix?: string, unit_id: string, handoff_id?: string, target_env: string, link_ceiling?: Tier, destination_root?: string }`.
- **Returns**: `MigrationPackage` when the caller handles delivery.
  Supplying `destination_root` requests direct delivery and returns an
  `ImportReceipt`. This form requires a stable `handoff_id`, checks the
  destination before fencing and derives its own command prefix from the
  request. Retry with the same handoff, unit, destination, root and ceiling.
  The source stages one snapshot before entering `confirming_import`.
  Direct delivery requires a destination advertising `chunked_import` on
  a missing handoff. The source rejects an older destination before starting
  a move. The serialized snapshot including history may be up to 320 MiB.
  The migration worker checks the destination on each retry, including
  after restart. It sends the saved snapshot only when the destination
  reports `not_found`. The source stays fenced until confirmation or
  durable refusal and then removes the staged snapshot.
  `target_env` is the destination's permanent `environment_id`. A known peer's
  name, slug, label or address also works and is replaced by that ID. Synced
  devices and `a2a-peers.json` are searched together. A name shared by several
  computers, or an address no known peer has, is refused and the unit is not
  fenced.
  The unit's running turn is cancelled and waited for before the unit is fenced. If it does not reach a stopping point within the stop grace (`LifecycleConfig::stop_grace_ms`, 5 s by default), the call fails and the unit is not fenced.

#### `lifecycle.migrate.import`
- **Params**: `{ package: MigrationPackage, destination_root: string, destination_admin_ceiling?: Tier }`.
- **Returns**: `ImportReceipt`.
  A conversation goes on from its transcript. The first turn here starts a
  session that holds every answered turn, so the model sees them. An `acp:` or
  `native:` agent gets them once, as a recap. What the earlier turns read on
  the other computer isn't known here, so CAR treats them as outside content
  when it decides whether a call needs approval. A prompt that was running,
  queued, waiting on a question or stopped at a provider limit when the unit moved is held, and
  `lifecycle.unit.resume` runs it here from its start. The question itself
  expires. A unit that was paused arrives paused. So does a service that was
  stopped, or halted after repeated crashes, and it starts only after a resume. The unit keeps its own permission ceilings. `link_ceiling` and
  `destination_admin_ceiling` can only lower them.
  If a switch assigned a fresh session before the move, its inherited lower
  ceiling travels with the unit. Moving it to an older version of CAR that
  ignores the field can lose that lower session limit.
  A peer can also send the serialized import request as consecutive
  `{ handoff_id, offset, chunk, last }` messages on one authenticated connection.
  Each `chunk` is base64 for up to 512 KiB. Start at byte offset zero, then
  use each reply's `next_offset`. Only `last: true` imports the package and
  returns a receipt. A disconnect discards an unfinished upload. Recheck
  handoff status before starting again at zero.

#### `lifecycle.migrate.confirm`
- **Params**: `{ command_id?: string, unit_id: string, handoff_id: string }`.
- **Returns**: `{ replayed: boolean, receipt }`.

#### `lifecycle.migrate.status`
- **Params**: `{ handoff_id: string }`.
- **Returns**: `{ handoff_id: string, environment_id: string, status: "confirmed", receipt: ImportReceipt }` | `{ handoff_id: string, environment_id: string, status: "refused", unit_id: string, reason: string, refused_at_ms: integer }` | `{ handoff_id: string, environment_id: string, status: "not_found", chunked_import: true }`.
  Queried by a migrating source host after verifying the destination's permanent
  `environment_id` via `session.prove`, so `ConfirmingImport` fences settle into
  `DepartedReadOnly` on confirmation or unlock into `Stopped` (`HandoffPhase::Failed`)
  on an explicit destination refusal without scraping unit audit logs.

{% endraw %}
