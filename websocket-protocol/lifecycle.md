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

Turns on a thread whose `harness_id` is `car` run on the daemon itself: CAR's
assistant loop answers each prompt on the unit's durable harness session
(under `<CAR_HOME>/lifecycle/harness`), in the unit's `workspace_path` (or a
folder of its own under `<CAR_HOME>/lifecycle/workspaces` when it has none),
with the unit's permission tier deciding which tools need approval. A prompt sent while the unit's turn is running waits for that turn and runs after it; the running turn is never replaced or replayed. Stopping, force-stopping, pausing, archiving or moving a unit first cancels its running turn: the tool already running finishes, no later tool or model call starts, and only then is the unit's process stopped, its ownership released or the move fenced. When a model or harness switch starts a fresh session (`fresh_with_handoff`), the switch completes only once the fresh session is stored with the portable recap of the earlier work, and the next turn's model input carries that recap as a note. Nobody can
approve a tool mid-turn, so a tool that needs approval is refused inside the
turn. Lifecycle turns never use paid inference. A unit that names a model gets
that model only when it charges nothing (on-device, a subscription, a reviewed
free route, or a route priced at zero); a unit whose model is empty or `auto`
gets the first route of CAR's free-first order. Otherwise the turn is refused
and its prompt held. Each model call is metered under the `car:lifecycle`
spend key. Threads on any other harness are refused with the reason
``this daemon has no adapter for the `<harness>` harness yet``, and their prompts
are held.

A standalone service's worker is the process its manifest names: a CAR
manifest (`manifest.toml`) with `[transport] kind = "external_process"`, an
absolute `command` and optional `args`. The daemon starts it in a dedicated
process cage when the service starts, reloads or resumes. A manifest that is
not a CAR manifest, that declares no process, or whose `command` is not an
absolute path gets its worker effect refused with that reason; it is never
recorded as running.

When the daemon exits normally (an update, a restart, a quit or a sign-out of
the computer) it asks each worker it started to exit, then force-stops it,
while it still watches the worker's cage. The unit stays `active`, so the next
daemon starts it again and does not count that boot toward the crash-loop cap.
A worker the daemon could not stop in time, or one left by a daemon that was
killed, is torn down by the next boot instead.

#### `lifecycle.unit.create`
- **Params**: `{ command_id?: string, unit_id?: string, spec: CreateUnitSpec }`.
- **Returns**: `{ replayed: boolean, receipt, unit, new_effects: integer }`.

#### `lifecycle.unit.get`
- **Params**: `{ unit_id: string }`.
- **Returns**: `{ unit, pending_effects: integer }`.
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
  in-process and remote-only tools (`list_voices`, `m365_task`,
  `generate_jingle`, `generate_music`, `generate_song`,
  `generate_studio_image`, `generate_voiceover`, `produce_commercial`,
  `classify_image`, and `read_image_text` when backed by in-process Apple Vision
  or Windows OCR) are allowed; tools whose work can spawn unrecorded local
  processes (browser, local media generation, mail/calendar/notes helpers,
  script interpreters, the Tesseract OCR fallback for `read_image_text`,
  `delegate`, and the host `shell` on Windows) are refused with a reason that
  names the tool.

#### `lifecycle.unit.list`
- **Params**: `{ state?: UnitState }`.
- **Returns**: `{ count: integer, units: ManagedUnit[] }`.

#### `lifecycle.unit.command`
- **Params**: `{ command_id?: string, command: LifecycleCommand }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: OutboxEffect[] }`.
  The operator's confirmation that an earlier worker is gone is the command
  `{ command: "confirm_cage_cleanup", unit_id, cage_ids?: string[], confirmed_by: string, note?: string }`
  (empty `cage_ids` confirms every open cage of the unit; `car lifecycle confirm-cleanup`
  sends it). Its receipt payload is
  `{ confirmed_cage_ids, confirmed_by, containment_status }`. It adds a
  `resolution` naming `confirmed_by` to each record and never changes a
  record's `outcome`.

#### `lifecycle.unit.pause`
- **Params**: `{ command_id?: string, unit_id: string }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: integer }`.

#### `lifecycle.unit.resume`
- **Params**: `{ command_id?: string, unit_id: string }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: integer }`.

#### `lifecycle.pause_all`
- **Params**: `{ command_id?: string }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: integer }`.
  Pauses every created, active, idle-unloaded or waiting-on-user unit. A unit
  waiting on its user keeps its open question and held prompts, and
  `lifecycle.bulk_resume` or `lifecycle.unit.resume` puts it back to waiting,
  without sending them.

#### `lifecycle.bulk_resume`
- **Params**: `{ command_id?: string }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: integer }`.

#### `lifecycle.unit.stop`
- **Params**: `{ command_id?: string, unit_id: string }`.
- **Returns**: `{ replayed: boolean, receipt, new_effects: integer }`.

#### `lifecycle.unit.force_stop`
- **Params**: `{ command_id?: string, unit_id: string }`.
- **Returns**: `{ replayed: boolean, receipt, control_effects_drained: integer }`.

#### `lifecycle.unit.archive`
- **Params**: `{ command_id?: string, unit_id: string, delete_worktree?: boolean }`.
- **Returns**: `{ replayed: boolean, receipt, effects_drained: integer }`.

#### `lifecycle.reconcile`
- **Params**: `{}`.
- **Returns**: `ReconciliationReport`. `cleanups_resolved_by_restart` lists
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
- **Returns**: `{ count: integer, hosts: RemoteHostView[] }`.

#### `lifecycle.migrate.package`
- **Params**: `{ command_prefix?: string, unit_id: string, handoff_id?: string, target_env: string, link_ceiling?: Tier }`.
- **Returns**: `MigrationPackage`.
  The unit's running turn is cancelled and waited for before the unit is fenced. If it does not reach a stopping point within the stop grace (`LifecycleConfig::stop_grace_ms`, 5 s by default), the call fails and the unit is not fenced.

#### `lifecycle.migrate.import`
- **Params**: `{ package: MigrationPackage, destination_root: string, destination_admin_ceiling?: Tier }`.
- **Returns**: `ImportReceipt`.

#### `lifecycle.migrate.confirm`
- **Params**: `{ command_id?: string, unit_id: string, handoff_id: string }`.
- **Returns**: `{ replayed: boolean, receipt }`.

{% endraw %}
