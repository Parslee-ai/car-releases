{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### machine

What coding sessions leave on this machine: Docker containers, volumes, images,
build cache and buildx builders, the Docker VM's host memory, and long-lived
processes whose parent went away, each attributed to the coding session that
made it or marked unattributed with the reason
(docs/proposals/own-devices-everywhere.md §6a).

Docker is read through its local socket (`DOCKER_HOST` when it is a `unix://`
or `npipe://` endpoint, else Docker Desktop's per-user socket,
`/var/run/docker.sock`, or the Windows `docker_engine` pipe) with `GET` requests
only. No Docker is an empty inventory, not an error.

**Attribution never guesses.** A coding session is an agent enrolled with the
`coding-assistant` capability (`car claude`, `car codex`, `car session-enroll`);
the daemon records its start and working directory at `agents.upsert`, each
sign of life while it runs, and its end at `agents.remove`. A session swept as
abandoned ends at its last sign of life plus two minutes, not when the sweep ran.
A container is a session's only when its compose working directory
(`com.docker.compose.project.working_dir`) is the session's directory or inside
it, it was created while the session was live, and exactly one session matches;
a volume follows the first recorded container that mounted it. Containers
started with plain `docker run` carry no directory and are unattributed
(`no_working_directory`), as are objects CAR never saw (`not_recorded`) and build
cache, which records no directory at all. The daemon samples containers every
60 s so that a volume's creator is on record before `docker rm -f` removes the
only link; on macOS it reads Docker only while Docker Desktop's VM is running,
so it never wakes it from Resource Saver, and on Windows only when one of these
methods is called.

`machine.resources` and `machine.leftovers` are refused to a session bound to a supervised agent
(`machine.resources is not available to a supervised agent: …`): the machine
inventory is the operator's. Removal is host-only.

#### `machine.resources`
- **Params**: none.
- **Returns**: `{ sampled_at_ms, docker, containers, volumes, images, build_cache, builders, docker_vm, virtual_machines, containers_memory_bytes, containers_memory_unread, docker_sampling_paused?, orphans, leaks, unrecorded_anonymous_volumes, unrecorded_anonymous_bytes, findings }`.
  - `docker`: `{ status: "present", endpoint }`, `{ status: "absent", reason }` or `{ status: "unreadable", endpoint, error }`.
  - `containers[]`: `{ id, name, image, image_id, state, created_ms, compose_project, compose_working_dir, volumes, size_rw_bytes, attribution }`; `volumes[]`: `{ name, anonymous, created_ms, compose_project, size_bytes, ref_count, in_use, attribution }`. `attribution` is `{ kind: "session", id }` or `{ kind: "unattributed", reason: "not_recorded" | "no_working_directory" | "no_session" | "several_sessions" }`.
  - `images[]`: `{ id, tags, size_bytes, containers, dangling }`; `build_cache`: `{ entries, total_bytes, reclaimable_bytes }` (`null` when `/system/df` could not be read); `builders`: buildx builder names the CLI registered.
  - `docker_vm` / `virtual_machines[]`: `{ pid, footprint_bytes, owner: "docker" | "unknown", path }`. Memory is the physical footprint (macOS `ri_phys_footprint`, which counts compressed memory; Linux `VmRSS + VmSwap`), never RSS. `containers_memory_bytes` is what the running containers use, counted as `docker stats` does, for comparison. `containers_memory_unread` is how many running containers' stats could not be read; when it is above zero `containers_memory_bytes` is a lower bound and the finding says "at least".
  - `docker_sampling_paused` (macOS; present only while it applies): why the background sampler is not recording containers, today when a VM is running but none can be identified as Docker's. The sampler waits rather than read Docker, since a read could wake a stopped Docker VM, so short-lived containers made meanwhile are not recorded.
  - `orphans[]`: `{ pid, path, footprint_bytes, started_s, evidence }`, processes of at least 1 GiB whose parent is init or launchd. `evidence` is `{ kind: "observed", former_parent }` when the daemon saw the same process under another parent, or `{ kind: "candidate" }` for one older than an hour that is not an application, app extension or system service by its path (on macOS every application's parent is launchd too, so a candidate is not a finding).
  - `leaks[]`: `{ image, image_id, declared_volumes, volumes, containers, total_bytes, likely_cause }`, two or more anonymous volumes nothing uses that were made by removed containers of one image declaring `VOLUME`: the `docker rm -f` without `-v` pattern.
  - `findings`: the same, as sentences, most important first.
- Reads `/system/df` and each running container's one-shot stats, so it can take seconds. Records the listing it reads.
- CLI `car machine resources [--json]`; `car doctor` prints the findings without the daemon.

#### `machine.sessions`
- **Params**: none.
- **Returns**: `{ sessions: [{ host, host_name?, session_id, cwd?, branch?, state, tool?, error?, since_ms, activity_since_ms, last_ms, turns, pull_requests?, phone_unreachable?, agent_id? }], dispositions: [<decision>], delegates: [<delegate>], kept_ms, owned_processes? }`: what each coding session on this machine is doing now, folded from the CAR plugin's hook signals (the `work-patterns/hook-signals.jsonl` log `car sessions status` also reads), for every session with a signal in the last `kept_ms` (6 hours).
  - `owned_processes` is a local snapshot for the host with no acting agent. It never appears in synced machine rows or session notifications. The shape is `{ available, partial, daemon, rows: [{ source, pid, provenance, recorded_job_state, owner_end_recorded, tcp_listen_ports? }] }`. `available` and `partial` describe only the supervisor and job rows. Only an available, complete empty list establishes that no matching supervisor or job process was observed. Missing or unreadable records, unavailable probes and scan limits can leave the view partial. Concurrent or slow reads (over 500 ms) return unavailable. A scan visits up to 512 entries per directory and budgets 2 MiB of job journals.
  - On macOS, `car doctor` and the host show only non-zombie processes matching a launch PID and absolute kernel start time. Other platforms report unavailable. Linux launch records lack the boot ID needed to compare ticks across restarts. Sources are `supervised`, `job_wrapper` and `job_payload`. A recorded job state such as `exited` can coexist with a live wrapper. It is null for supervised processes.
  - Each row’s `tcp_listen_ports` is a sorted list of unique TCP listener port numbers held by that PID. Older hosts omit it. An empty list means a complete read found no listeners. Null means unknown and sets `partial`. A changed, unavailable or zombie process at the second lifetime check removes that row and sets `partial`. These observations cover open descriptors at sampling time. They do not establish reachability, exclusive ownership or listeners on descendants.
  - The macOS reader starts at most 256 descriptor-list and socket-info calls combined per snapshot, starting no new ones after 25 ms from scan start. It accepts up to 512 descriptors per process. A failed, truncated or ambiguous zero-byte read discards that PID’s ports. Other verified rows remain available. `car doctor` prints `TCP listeners: none`, `TCP listeners: unknown` or the list of ports.
  - `provenance.owner` is `"unknown"`, `"ambiguous"` or `{"harness_match": "<enrollment ID>"}`. Optional declared labels are `declared_purpose`, `declared_pr` and `declared_branch_sha256`. An exact, unique retained holder with an end marker sets `owner_end_recorded`. False leaves current owner activity unknown. No session is inferred from a seat successor, a path or a conversation. This snapshot confers no control authority.
  - `daemon` is absent on older servers. It is null for an unknown observation (no standalone launch, missing or conflicting PID, exact start token or host instance, busy probe or 500 ms timeout). This independent probe can succeed even when `available` is false. It compares the running daemon to its in-memory launch on macOS, Linux and Windows. Neither the token nor the host key is returned.
  - A match returns `{ pid, version, build_id, debug_assertions, source, watched_parent, provenance, owner_end_recorded, complete, listeners: [{ door, port }] }`. Version and nullable build ID come from the binary. Source describes layout (`app_bundle`, `development_install`, `debug_directory`, `release_directory`, `other`, `unknown`). A nullable watched parent PID and debug assertions identify neither a signer nor a launching app. Unix uses the original local launch provenance above. Windows returns unknown owner and null labels. The daemon end marker is null without a matched local session record, false without a conclusive end and true only for an exact recorded end. No value establishes owner activity or process termination.
  - Each listener is a held TCP binding (`websocket`, `dashboard`, `remote_dashboard`, `mcp`, `public` or `a2a`), including a refused public door. Ports can repeat across interfaces. Only `complete: true` with an empty array means none observed. False means startup or missing address evidence. Binding does not establish readiness. Job ports and historical sandbox denials are excluded.
  - `state`: `working` (a turn is in flight with no tool call open), `in_tool` (a tool call is open; `tool` names it), `needs_approval` (a permission prompt for `tool` waits on the person, from Claude Code's `PermissionRequest` hook or a CAR policy `ask`), `needs_input` (the session asked its person a question: `AskUserQuestion` or an elicitation), `idle` (no turn in flight), `failed` (an API error ended the last turn, from Claude Code's `StopFailure` hook; `error` is the harness's category, such as `rate_limit` or `overloaded`, never its details), `ended` (the harness reported the session ended; `/clear` and `/resume` do not end it).
  - `since_ms` is when the session entered this state and tool; `last_ms` is its latest signal; `turns` counts the prompts submitted while the daemon watched.
  - `activity_since_ms` is when the session entered its coarse activity (`needs_person` for `needs_approval`/`needs_input`, `working` for `working`/`in_tool`, `idle`, `failed`, `ended`). A tool call starting or finishing inside a turn moves `since_ms` but not this. It is the clock a collaborator sees (`collab.list`'s session member `live.since_ms`).
  - `pull_requests` lists links to the pull requests the session created, edited or merged, as its tool calls reported them (up to 8).
  - `phone_unreachable` (car#8923) is present only while the session is `needs_approval` on a prompt `car session-permission-hook` raised for the phone and every enabled messaging channel gave up on it (the approval row's `delivery.released_at_ms`, `host.approvals`). It names those channels (`imessage`, `slack`), never their reasons; the reasons are on the approval row. CarHost's session row then says the phone may not have the prompt: an `unconfirmed` send that timed out may still have arrived. It applies only to the prompt for the same `tool`, and clears when the session leaves `needs_approval` or waits on another tool.
  - `dispositions` lists what the person decided about sessions: each one settled or snoozed now, or one that came back on its own (`woke`), described under `machine.session_disposition`. A decision outlives the session's row here.
  - `machines` (present when this CAR has personal sync open): `[{ device_id, name?, offline, last_seen_ms?, sessions: [{ id, device, host, host_name?, session_id, folder?, branch?, state, tool?, since_ms }] }]`, the person's coding sessions on each of their OTHER machines, as each machine last synced them through the end-to-end-encrypted personal sync oplog (car#8575). Each machine writes only its own sessions, and only on a transition: `state` is `needs_approval`, `needs_input`, `working` (an open tool call is `working` here), `idle` or `ended`; `tool` appears only with `needs_approval`; `folder` is the checkout's folder name, never a path; `since_ms` is the coarse activity's start. A row written by any device other than the one it names is ignored. Rows older than six hours are dropped. `last_seen_ms` is when the sync relay last heard from that machine (refreshed with each personal sync pump, every 60 s); `offline` is true when that is more than three minutes ago or unknown, and its sessions then show their last synced state, never a newer guess. A machine with personal sync off, or in another person's account, contributes nothing. Latency: the writing machine pushes within about 10 s of a change; the reading machine pulls on its 60 s personal sync pump, so another machine sees a change in about a minute.
  - `agent_id` is the CAR agent enrolled for the session's conversation (`CAR_SESSION_CONVERSATION`), the id `collab.who`'s own rows carry as `agent`; absent when none is.
  - Claude Code reports no hook when its person answers a prompt at the keyboard, so the plugin's hook starts a detached watcher that records the answer: the call's result appearing in the session's transcript ends the wait (`idle`: refused, or answered and finished), and for `Bash` the approved command's process starting under the harness moves it to `in_tool`. An approved call the watcher cannot see running (an MCP tool, for one) shows `needs_approval` until its result.
  - Every state comes from a signal the harness sent or the watcher observed, never from a timer: a session whose hooks go quiet keeps its last state. Whether it still runs is `collab.who`'s `running`, not this. A session started without the CAR plugin, or by a harness with no such hooks, has no row or fewer states (Codex sends no permission or question signal).
  - Rows name a tool, an error category and pull-request links at most, never a command, a prompt, an error's details or a file body: the hooks do not record them.
  - `delegates` (car#8928): work a session handed to someone else, from the delegated-work records under `work-patterns/delegated-work/`: `[{ id, kind, title, started_ms, progress_ms, state, ended_ms?, outcome?, owner_session?, owner_agent?, session_id?, organization_bound? }]`, newest start first, every unfinished one plus those that finished in the last `kept_ms`.
    - `kind`: `assistant_run` (an `assistant_start` run on the daemon's MCP endpoint), `subagent` (a Claude Code subagent, written by the CAR plugin's `SubagentStart`/`SubagentStop` hooks with the session as `owner_session`; its transcript's last write counts as progress, and a write after its stop reopens it as `running`, because a background subagent's stop can end only a turn; a stop with no start, such as Claude Code's internal prompt suggestions, records nothing, and a subagent of a session that is not known to be personal work keeps no title or outcome) or `car_do` (a one-shot `car do` run, with the coding session it ran under as `owner_agent` when CAR can tell; the interactive REPL and `--until` runs are not recorded).
    - `state`: `running`, `stalled` (running, but no progress for 15 minutes; the next progress makes it `running` again, and nothing stores it), `done`, `failed` or `abandoned` (an assistant run nobody polled for an hour or that was cancelled, one the daemon stopped while it ran, or a `car do` run stopped by a signal). `outcome` is at most 600 characters saying how it ended.
    - `session_id` is the session row it belongs under: `owner_session` when its writer knew the session, else the session enrolled as `owner_agent`, the CAR agent the daemon verified as its caller. Absent when neither is known.
    - An `organization_bound` record has an empty `title` and no `outcome`. Records that ended, or stopped making progress, more than seven days ago are removed when the daemon starts.
- **Notification** `machine.session_changed` `{ session: <row> }`, sent to host subscribers (`host.subscribe`) within about half a second of the hook signal that changed a row. It is addressed to the row's `agent_id`, so an agent-scoped subscriber receives only its own session's rows and the operator's host receives every row. It is not kept in the host event ring and does not advance `event_sequence`: a client that missed one reads `machine.sessions`.
- Refused for a connection bound to an agent: what every session is doing is the operator's.

#### `machine.session_disposition`
- **Params**: `{ session_id: string, disposition: "active" | "settled" | "snoozed", until_ms?: number }`: settle a session, snooze it until `until_ms` (required for `snoozed`, and in the future), or bring it back (`active`). `session_id` must be a row of `machine.sessions` or a session with a kept decision.
- **Returns**: `{ disposition: <decision>, previous: { disposition, at_ms?, until_ms?, settled_by?, pull_request? } }`. `previous` is the decision this one replaced; to undo, send it back (its `disposition`, and its `until_ms` for a snooze). A snooze must end in the future, so an undo of one whose time has passed sends `active`.
- A **decision** is `{ session_id, agent_id?, disposition, at_ms?, until_ms?, settled_by?, pull_request?, woke?, pull_requests?, settled_for?, touched_ms }`:
  - `settled_by`: `person`, or `pull_request_merged` when CAR settled it because `pull_request` merged.
  - `woke` `{ reason, at_ms }`: the latest time a settled or snoozed session came back on its own. `reason`: `needs_you` (a permission prompt or a question), `failed` (its turn ended on an error), `time` (the snooze ran out) or `working` (a settled session started working again).
  - A snoozed session comes back at `until_ms`, or earlier when it waits on its person or its turn fails. A settled session comes back when it waits on its person, fails, or starts working again. Only a state entered after the decision counts, so a session snoozed while it waits stays snoozed until something new happens.
  - Auto-settle: while a session is active and idle or ended, the daemon asks GitHub (`gh pr view` under the machine's own `gh` login, never CAR's stored credentials, at most two pull requests every 30 seconds, each at most every 5 minutes) whether a pull request in its `pull_requests` merged, and settles it if so. A session the daemon no longer has a row for is watched for 7 days after its decision last changed. Each pull request settles a session at most once (`settled_for`), so bringing it back sticks. Only links naming their repository count; a closed or unreadable link is not asked about again this run.
  - Decisions are kept in `work-patterns/session-dispositions.json` under the CAR state root and survive a restart; one untouched for 30 days is forgotten. If that file does not parse, it is left in place and every change is refused until it is moved aside.
- **Notification** `machine.session_disposition_changed` `{ disposition: <decision> }`, sent to host subscribers whenever a decision changes, by this method or on its own; addressed to the decision's `agent_id` like `machine.session_changed`, and not kept in the host event ring.
- Host-only: refused for any connection that is not the operator's host client.

#### `machine.leftovers`
- **Params**: `{ session?: string }`: one recorded session, ended or not. Without it, every ended session that left something.
- **Returns**: `{ docker, sessions: [{ session, cwd, started_ms, ended_ms, items, total_bytes, removable_bytes }], note }`. `items[]`: `{ kind: "container" | "volume", id, detail, size_bytes, removable, kept_because }`. Offered for removal (`removable: true`): a stopped container, or an anonymous volume no container uses, of an ended session. Never offered: running containers, named volumes (reported only), anything of a live session.
- Refused with `no recorded coding session` when `session` names none.
- Without `session`, the reply also carries `folders` and `folders_note`: the folders CAR made for coder runs (`<coder state>/worktrees/<run id>`) and CAR Link incident checkouts (`<state root>/link/checkouts/incident-*`). `folders[]`: `{ kind: "coder_run" | "link_incident", path, run, size_bytes, last_write_ms, safe_to_reclaim, saved_as, kept_reason, kept_because }`. `size_bytes` is allocated disk space; `last_write_ms` is the newest file change outside `.git` and build output, `null` when the folder holds no such file. With `session`, `folders` is empty.
  - `safe_to_reclaim: true` needs all of: for `coder_run`, the run's saved coder session is in a final state (`merged`, `reported`, `failed`, `abandoned`) with its execution recorded as stopped and no active session lease; for `link_incident`, CAR Link's `<state root>/link/link.db` records the incident in a terminal state (`complete`, `superseded`, or `abandoned`) with a recorded close time; no process has its working directory in the folder (checked per candidate and re-checked immediately before deletion); the tree is clean, with no uncommitted, untracked or ignored non-build file and no unfinished rebase or merge; no stash holds work from its branch; nothing in it was written for 60 minutes; and every commit is on its branch's upstream or, with no upstream, on some remote branch (or, for an ended `coder_run` only, its parent repository is gone with no process inside and all entries readable). `saved_as` then says where the commits are.
  - Otherwise `kept_reason` is one of `run_live`, `no_run_record`, `incident_active`, `incident_lifecycle_unknown`, `process_inside`, `processes_unknown`, `uncommitted_changes`, `stash`, `unpushed_commits`, `no_upstream`, `recently_written`, `other_checkouts`, `submodules`, `object_borrowers_unknown`, `not_a_checkout`, `repository_gone`, `symlink`, `outside_root`, `not_incident_checkout`, `unreadable`, and `kept_because` is the same reason as a sentence. A run recorded as live (or holding an active session lease) is `run_live` whatever its files look like, and an active, `handed_off`, unclosed, missing, or unreadable CAR Link incident is kept with `incident_active` or `incident_lifecycle_unknown`. `other_checkouts` is a folder that is itself a repository other checkouts are linked to: removing it would break them, whatever state they are in. `submodules` is a folder with an initialized or retained submodule, whose own commits and stashes are not read. `repository_gone` is kept for `link_incident` checkouts and worktree pool slots.
  - `machine.leftovers` itself is report-only and `machine.leftovers.remove` removes only offered Docker objects. To reclaim safe folders, run `car machine reclaim [--dry-run] [--idle-minutes <N>] [--json]` (also called by `scripts/sweep-build-output.sh --reclaim`). Non-`incident-*` directories under `<state root>/link/checkouts` are never listed or reclaimed.
  - Sizing walks every file in each folder, so the reply takes longer the more the run folders hold: about 3 seconds for 29 folders holding 15 GB on an operator Mac.
- Nothing is removed by this method; `machine.leftovers.remove` removes offered Docker leftovers and `car machine reclaim` reclaims safe coder run and incident folders.
- CLI `car machine leftovers [--session <id>] [--json]` and `car machine reclaim [--dry-run] [--idle-minutes <N>] [--json]`.

#### `machine.leftovers.remove`
- **Params**: `{ ids: string[], session?: string }`. `ids` are the container ids and volume names `machine.leftovers` offered (`removable: true`).
- **Returns**: `{ removed: [{ session, kind, id, detail, size_bytes, outcome: "removed" | "skipped" | "refused", reason? }] }`.
- **Host-only**: the one method that changes Docker, on the owner's explicit request.
- The offer is recomputed from a fresh listing. An id not on offer now refuses the **whole** request and nothing is removed: not a running container, not a named volume, not anything of a live session, not an object of no session. Build cache is never attributed, so never offered.
- Each item is read again immediately before a single `DELETE /containers/{id}` or `DELETE /volumes/{name}` with no `force` and no `v`: one that started running, or that a container took up, is `skipped`; Docker refusing (409) is `refused`. No prune endpoint is used.
- CLI `car machine leftovers --remove [--session <id>] [--yes]` lists exactly what it will remove and asks first.

#### `machine.session_turns`
- **Params**: `{ session_id: string, limit?: number }`. `limit` defaults to 20 and is at most 200.
- **Returns**: `{ session_id, checkout, in_progress_since_ms, unreadable_turns, failed_snapshots: [{ at_ms, phase: "start" | "end", reason: "git_timed_out" | "git_failed" | "scratch_unavailable", git_step? }], turns: [{ started_ms, ended_ms, ended_by_next_prompt, files: [{ path, status: "added" | "modified" | "deleted" | "type_changed", added, removed }], also_changed_by_git, brought_in_by_git, head_move_untraced, skipped_untracked, skipped_untracked_count, other_sessions_in_checkout }] }`, newest turn first. `added` and `removed` are line counts, `null` for a binary file.
- **Host-only**: it reads the session's checkout.
- Recorded for Claude Code and Codex sessions, the two whose CAR hooks report both a turn's start and its stop. When a turn starts and when it stops (not a stop CAR holds), the hook writes a snapshot of the checkout's working tree (tracked files and untracked files git does not ignore) as a commit on `refs/car/turns/<session_id>/<checkout>` in that repository (one ref per session and worktree, so a session that moves between worktrees never pairs their snapshots), built in a copy of the index so the user's index and files are untouched. Each git command it runs is cut off after 3 seconds; a folder outside git, a repository with no commit, or an invalid session id records nothing. A snapshot that fails for another reason, including a git probe that times out, cannot start, or exits with any other error, writes a `snapshot_failed` hook signal instead. The kind's own fields are fixed tokens: the phase, the reason, and for a git failure the step (`rev-parse`, `symbolic-ref`, `read-tree`, `add`, `ls-files`, `write-tree`, `commit-tree`, `update-ref`, or `other` for any other command), never git's output or a remote URL. Like every hook signal, its envelope also carries the session's `cwd` and `branch`. `failed_snapshots` lists this session's failures from the hook log, newest first, at most 20. Refs not updated for 14 days are deleted when a session's turns are next read. Untracked files in a snapshot stay as git objects in the repository while a ref keeps them, so a `git push --mirror` would send them.
- An interrupted turn gets no stop; the next prompt ends it, with `ended_by_next_prompt: true`, so edits made between the interruption and that prompt count as its own. A turn whose snapshots can no longer be read is left out and counted in `unreadable_turns`. An untracked file over 1 MiB, or every untracked file when there are more than 2,000, is left out and named in `skipped_untracked` (at most 20; `skipped_untracked_count` counts them all).
- A turn's `files` are the difference between its two snapshots, less what git itself brought in during the turn, read from HEAD's reflog: a pull, merge, rebase, checkout, reset or cherry-pick. A path only such a move changed is counted in `brought_in_by_git` and left out. A path a move changed that a commit of the turn also touched, or that had uncommitted edits at either end, is in `also_changed_by_git` instead of `files`. When the reflog no longer covers a move of HEAD, `head_move_untraced` is true and every path the move touched is in `also_changed_by_git`.
- `other_sessions_in_checkout` names the other sessions whose hooks reported from inside the same checkout during the turn. A snapshot cannot tell their edits from this session's, so a turn with any may include their changes.
- Refused with `no recorded coding session` when the hook log has no folder for the session, or `is not in a git checkout`. When the session's folder or repository cannot be read but the session has recorded snapshot failures, the reply is not refused: it carries those `failed_snapshots`, no `turns`, and the recorded folder as `checkout`, so the saved reason reaches the owner.

#### `machine.session_turn_diff`
- **Params**: `{ session_id: string, started_ms: number, path: string }`. `started_ms` names the turn, as `machine.session_turns` gives it; `path` is one of its files.
- **Returns**: `{ diff, truncated, binary }`: the unified diff of that file between the turn's two snapshots, at most 256 KiB (`truncated` when cut), run with no external diff driver and no text conversion. `binary` is true when git reports the file as binary, and `diff` then holds only that line.
- **Host-only**. Refused when no finished turn of the session started at `started_ms`.

`machine.capacity` answers a different question: how much room this machine has right now. The daemon samples its own load every
30 seconds — load average per core, the OS memory-pressure verdict, bytes
swapped out since the previous sample, swap in use, free disk on the state root,
and any registered capacity inputs — and folds them into one rating:

| Rating | Meaning |
|---|---|
| `plenty` | takes heavy work |
| `tight` | takes light work only |
| `overloaded` | swapping, memory pressure critical, or the disk nearly full: declines new work |

Nothing is configured. Each threshold is a ratio of something the machine
reports about itself (cores, memory, disk size), and the `car-fleet` crate's
`capacity` module documents each one and why. Load alone never makes a machine
`overloaded`, and swap is judged by what was swapped *out* during the last
interval, never by swap in use, which macOS keeps long after the pressure has
passed.

The same rating, without the numbers, appears as `capacity` on this instance's
row in `fleet.inventory` / `fleet.composite`. A fleet worker that rates itself
`overloaded` declines dispatches with `busy`, `foreman.run`'s pool leaves
overloaded peers out, and `car policy-check-hook` reads the copy the daemon
writes to `<state root>/run/capacity.json` to warn about or refuse heavy
commands.

#### `machine.capacity`
- **Params**: none.
- **Returns**: `CapacityAssessment { rating: "plenty"|"tight"|"overloaded", sampled_at_ms, findings: [{ signal, rating, reason }], sample: { sampled_at_ms, interval_ms, cores, memory_total_bytes, load_average?: [number, number, number], memory_pressure?: "normal"|"warning"|"critical", thermal?: "nominal"|"moderate"|"heavy"|"critical", thermal_state?: "nominal"|"fair"|"serious"|"critical", memory_available_bytes?, swap_used_bytes?, swapped_out_bytes?, disk_free_bytes?, disk_total_bytes?, contributions?: [{ source, rating, reason }] }, sample_interval_ms, stale_after_ms }`. On macOS, available memory uses the physical headroom probe used by model admission, measured to MiB precision and expressed in bytes.
  - `findings` lists what made the rating worse than `plenty`, worst first; it is empty for `plenty`. `signal` is `load`, `swap`, `memory`, `disk`, `thermal`, or a contribution's `source`. On macOS, `thermal_state` is `ProcessInfo.thermalState`, the verdict Apple gives applications, and `thermal` is the `com.apple.system.thermalpressurelevel` notify level. A `serious` or `critical` thermal state, or a `critical` (trapping or sleeping) pressure level, rates `overloaded`; a `fair` state or a `moderate` or `heavy` pressure level rates `tight`. Heavy pressure alone never refuses work: on an M5 Max it held at heavy for hours under an ordinary build load while the thermal state read `fair` (car#10492). The thermal finding's `reason` names each reading and where it came from.
  - A measurement the platform cannot make is absent, never guessed: Windows has no load average or swap-out counter, and its memory signal is the available-memory ratio.
  - When the daemon has not sampled yet, or its last sample is older than `stale_after_ms`, the call samples once before answering.
- Local only: peers see the rating in the fleet inventory, never these numbers.
- **FFI**: `machineCapacity()` (Node) / `machine_capacity()` (Python).

#### `machine.processes`
- **Params**: none.
- **Returns**: `{ sampled, sampled_at_ms?, interval_ms?, sample_interval_ms, total_cpu_cores?, sessions?: [SessionLoad], outside?: [{ name, process_count, cpu_cores, footprint_bytes }], leftovers?: [Leftover] }`. A cached read: the daemon samples the process table every 5 s and this call never samples. `sampled: false` until the first sample.
  - `SessionLoad`: `{ session_id, live, process_count, detached_count, cpu_cores, footprint_bytes, heaviest?: ProcessRow, processes: [ProcessRow] }`; `ProcessRow`: `{ pid, start_s, name, path, cpu_cores, footprint_bytes, detached }`. A session owns the process tree under the harness pid its hooks reported, plus every process seen in that tree that later detached. Ownership is keyed by pid and start time, so a recycled pid never inherits it; it is in memory only, and after a restart a detached process the daemon never saw under a session is not attributed. `cpu_cores` is cores busy over the last interval (`1.0` is one core); the first sample reports `0`.
  - `outside` groups processes by application bundle or executable, CPU first, at most 12. It includes processes with no known session and those whose remembered session no longer has a retained local row. A missing row leaves the session status unknown. Only retained sessions appear in `sessions`, even when their harness cannot be resolved.
  - `Leftover`: `{ pid, start_s, name, path, session_id, footprint_bytes, cpu_cores, ports: [number], cwd?, kind: "orphan"|"server", stoppable, refusal? }`. `orphan`: a process whose session ended, at least 32 MiB or a known server. `server`: a dev server or build daemon a live session started that detached and listens on a port. `refusal` names the safety boundary that blocks a stop.
- Operator reads, refused to a supervised agent.

#### `machine.process.stop`
- **Params**: `{ pid: number, start_s: number }`, as `machine.processes` reported them.
- **Returns**: `{ pid, start_s, outcome: "stopped"|"survived"|"refused", reason?, signalled: [number], survivors: [number] }`.
- HOST-ONLY. The process table is read again first. A pid that exited or now names a process with another start time is `refused`. So is a process no session was seen starting, another user's process, an application or system process, a shell, terminal multiplexer, SSH or sudo, CAR itself, or anything in a live session's tree other than a detached server it launched. A remembered owner with unknown status blocks the stop even under a detached server. One refusal anywhere in the tree refuses the whole request. Every process in the tree gets SIGTERM, children first, each re-checked against its start time just before the signal. A process still running (not a zombie) after 5 s is reported in `survivors` and is never sent SIGKILL.

#### `machine.worktrees`
- **Params**: `{ refresh?: boolean }`.
- **Returns**: `{ scanned_at_ms, idle_limit_minutes, repos: [string], worktrees: [Verdict], errors: [string] }`. `Verdict`: `{ path, repo, branch?, reclaimable, kept_because?, detail?, size_bytes, idle_minutes?, fingerprint? }`. A cached read of a scan that runs every 10 minutes; `refresh: true` scans first.
  - Repositories come from coding sessions' working folders, remembered in `<state root>/machine/repos.json`.
  - A linked worktree is `reclaimable` only when every check passes: not the main checkout, bare or locked (`main_checkout`, `bare`, `locked`); no live session or process works in it (`live_session`, `process_inside`); no edit for `idle_limit_minutes` (`recently_written`); no paused rebase, merge, cherry-pick, revert or bisect (`paused_operation`); no submodules (`submodules`); a clean tree (`dirty`) with no skip-worktree or assume-unchanged files (`hidden_edits`); HEAD contained in the remote base branch (`not_merged`, `no_base`) and no reflog commit held only locally (`reflog_commits`); and every ignored file that is not build output also present, byte for byte, in the main checkout (`unique_ignored_files`). A check that cannot be read keeps it (`unreadable`).
- Operator reads, refused to a supervised agent.

#### `machine.worktree.reclaim`
- **Params**: `{ path: string, fingerprint: string }`, as `machine.worktrees` offered them.
- **Returns**: `{ path, outcome: "removed"|"refused", reason?, freed_bytes, archived_message? }`.
- HOST-ONLY. Every check runs again, and the worktree's fingerprint (HEAD, index time and full status, ignored files included) must equal the scan's; any change refuses with nothing removed. An unsent `COMMIT_EDITMSG` is copied to `<state root>/machine/commit-drafts/` first. Removal is `git worktree remove` without `--force`.

#### `machine.sweep.preview`
- **Params**: none.
- **Returns**: `{ orphans: [Leftover], servers: [Leftover], worktrees: [Verdict], counts: { orphans, servers, worktrees }, estimated_ram_bytes, estimated_disk_bytes, warnings: [string], worktrees_scanned_at_ms? }`. Built from the cached reads; it changes nothing. `warnings` name each server a live session still owns.

#### `machine.sweep.apply`
- **Params**: `{ processes?: [{ pid, start_s }], worktrees?: [{ path, fingerprint }] }`: the items the person confirmed.
- **Returns**: `{ processes: [<machine.process.stop result>], worktrees: [<machine.worktree.reclaim result>] }`.
- HOST-ONLY. Each item goes through its own method's checks; nothing is removed that the person did not name.

A folder containing its common Git object store is always kept with the machine-readable reason `object_borrowers_unknown`: Git has no reverse index of external repositories borrowing its objects through alternates. A pushed parent does not make retained submodule repositories safe; any non-empty `modules` directory under its Git or common directory keeps it with `submodules`, including deinitialized and nested modules. Neither reason authorizes deletion.

{% endraw %}
