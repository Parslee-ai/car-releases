{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### sync

Multi-device sync (B6, `docs/proposals/multi-device-sync.md`). The daemon holds
**one `SyncSubsystem` per device** — a `car_sync::SyncSession` over an `FsRelay`
rooted at `~/.car/sync/relay/` (the single-user two-device case converges out of
the box) — lazily opened on first contact and shared across connections. All
methods are FFI-proxied (`syncStatus` etc. NAPI / `sync_status` etc. PyO3).

Domain wiring is an honest boundary: **Conversation** is wired end-to-end
(`sync.record_turn` → oplog → `sync.resume`), the **leased-intent** ledger is
wired (`sync.record_intent` + `sync.fence_check`), and `sync.append` is a generic
tee for any other surface. Auto-teeing the daemon's *internal* conversation /
knowledge write paths into the oplog is a documented follow-up. Both relay
backends require E2E payload encryption using `car_sync::crypto`
(ChaCha20-Poly1305). Payloads encrypt before their hash-chain identity is minted;
the session push boundary refuses plaintext and noncanonical envelopes, and
incoming ciphertext is verified, journaled, then decrypted before folding.
Undecryptable records remain on disk but contribute nothing to state and do
not earn an acknowledgment.

The filesystem backend reuses `PARSLEE_SYNC_PASSPHRASE` from the existing
secret resolver, deriving keys with subject `car-fs-relay` on every device.
Without it, local appends and reads still work, but `sync.pump` and
`sync.rebase` fail before relay access. Enabling encryption over an existing
plaintext journal or checkpoint is refused; the error explains how to preserve
the old journal and explicitly start a fresh device chain. It does not remove
plaintext already uploaded by older versions. The Parslee backend retains its
existing account-bound and org-key providers. Certificate enrollment does not
automatically distribute this sync passphrase.

No JSON-RPC parameters, reply fields, or wrapper signatures change.

**Personal sync without a host pumping it.** With a Parslee login and a sync
passphrase the daemon opens Parslee personal sync and pumps it itself every 60
seconds, so its own devices' endpoints arrive and their keys are trusted with no
client calling `sync.pump` (a phone host still pumps more often while in the
foreground). It starts only once the daemon holds a Parslee session, which only
an authoritative credential read installs (`auth.status`, a managed agent's
`parslee.auth`, a sign-in), so boot still reads no credential. Without a sync
passphrase it opens nothing, so it never starts a cleartext journal that would
later stop Parslee sync from opening. A sync opened before the daemon knew
of any login uses the separate pre-login journal; the first login the daemon
learns of closes that journal, and the next use opens Parslee sync with no
restart. `car auth status` and `car doctor` say when a signed-in CAR has no sync
passphrase, which is the one thing linking own devices needs from the person.

**Agent sessions bound to a work context** also reach `secret.get` (the agent's policy still applies, and reserved OAuth slots are still refused) and `browser.producer.register` (the agent's own browser stream). Daemon-global calls such as `models.list`, `host.devices` and `host.notify` stay refused.

**Sessions bound to a work context.** A connection authenticated as a supervised
agent whose `AgentSpec.work_context` is set keeps its own records in a private,
device-local store for that agent in that context:
- **Store:** under the journal directory, keyed by the context's storage key
  and the agent id, with no relay. Two agents enrolled in the same org never
  share one.
- **Which calls:** `sync.append`, `sync.record_turn`, `sync.transcript`,
  `sync.resume`, `sync.knowledge` and both `sync.assistant_checkpoint.*` and
  `sync.assistant_action.*`. None of these reaches the personal subsystem or an
  org's shared one.
- **Reads:** `sync.knowledge` returns only that store's facts.
- **Refused:**
  - naming a scope (`org` / `scope.org`) on these calls;
  - `sync.status`, `sync.pump`, `sync.checkpoint`, `sync.rebase`,
    `sync.record_intent`, `sync.fence_check` and `lease.*`, which act on the
    personal log. They stay refused by the context gate, like every other
    daemon-global route.
- **Unchanged:** an unbound connection behaves exactly as before.

#### `sync.status`
- **Params**: `{}`
- **Returns**: `{ device_id, state_hash, journal_frontier: { device: seq }, stable_frontier: Hlc | null, base_checkpoint: string | null, truncation_gaps: [{ device_id, dropped_below }], roster: RosterEntry[], legacy_recovery: { state: "held", error: string } | null, pump_health: { state: "pending" | "ready" | "failed", error?: string }, mode: "parslee" | "local", local_reason: string | null }`
- `legacy_recovery` reports preserved earlier personal history withheld because its API authority is unproven or differs from the current authority. Current data may sync while earlier history remains held. It is independent of `pump_health`.
- `pump_health` reports the most recent completed pump on this open sync store. It starts pending, including after restart. A failed pump supplies its error until another pump completes. It also reports failure when a pump holds unreadable records and withholds acknowledgement. Reading status does not run a pump.
- `credential_sync` is null before any provider-key sync pass. It then reports
  `{state: "ready"}` when this device has caught up, `{state: "pending", keys}`
  while selected keys are waiting for a device copy, or `{state: "held", reason}`
  when CAR cannot verify the enrolled devices or apply a copy. Ready and
  pending responses also include `devices: [{key_id, label, state, pending_keys}]`
  for active registered CARs. Device state is `awaiting_enrollment` before
  credential sync enrollment, `awaiting_application` until the device signs
  a receipt after applying each selected key's current revision, and
  `ready` after all current receipts arrive. It never returns credential values.
  A pending response can also carry `conflicts` (keys this CAR already held
  with a different value when the first synced copy arrived: CAR keeps its own
  key and applies nothing until the person sets the key they want here with
  `car secrets put`), `shared_by_removed_device` (keys whose current version
  was shared by a CAR since removed, so it can't be verified: setting the key
  again on any CAR resumes syncing it), and a `sentence` that says both.
- `connector_setup_sync: true` identifies an active personal journal that supports sharing connector setup. `shared_connectors` lists the current `{id, name, url}` entries.
- `portable_preferences: true` identifies a daemon that supports syncing
  assistant preferences and selected provider keys.
- `portable_chat_model: true` identifies an active personal journal that supports a shared remote Chat model. The `chat_model` field contains the shared ID, an empty string for an explicit reset, or null before a choice has been shared.
- The device roster, this device's journal frontier (per-device max seq), the relay's stable frontier, and the divergence-invariant fold `state_hash` two synced devices must agree on. FFI: `syncStatus` (NAPI) / `sync_status` (PyO3).
- `truncation_gaps` lists each other device whose ops below `dropped_below` the relay no longer holds and no usable checkpoint covers, so this device will never see them (car#5426). It is empty on a device that never met such a chain, and it survives a daemon restart (the record lives beside the journal). See `sync.pump`.
- `mode` is `"parslee"` when the journal syncs through Parslee and `"local"` otherwise; `local_reason` then says why and what to do. A journal whose own history is encrypted under the local key (history recorded on this machine only, such as one written before Parslee sync existed) stays local even with a sync passphrase and a Parslee login, and its `local_reason` names `car sync enable` (see `sync.enable_remote`). A journal with no history yet, or one already written under the Parslee key, opens Parslee sync; every successful Parslee open records itself as a `parslee-sync-enabled` file in the sync root. A missing `device-id` is not read as consent: a sync root that lost it but still holds another device id's history under the local key (its oplog folder, or its ops already in the journal) stays local with the same `local_reason`. A journal with history from before encryption keeps its own `local_reason`, which names its remedy.
- `can_enable_remote` is true when the host can ask the owner to start a synced journal despite existing local-only history. CarHost offers this in Settings → Sync and calls `sync.enable_remote` after confirmation.

#### `sync.enable_remote`
- **Params**: `{}`
- **Returns**: `{ enabled: boolean, was_local_only: boolean, restart_required: boolean, kept_journal: string | null, local_reason: string | null }`
- The owner's one-time choice to sync this machine through Parslee when its journal holds local-only history (car#4209). CAR never uploads such a journal on its own: with a passphrase and a login it stays local until this runs. Local-key history cannot be re-encrypted for Parslee, so the call moves the sync root's `device-id` aside (`kept_journal` names where it went; it is `null` when a repeat call before the restart finds the id already moved): the local journal stays on disk, but CAR no longer shows or syncs what is in it (knowledge, transcripts, coder conversations), and the next daemon start opens Parslee sync as a new device (`restart_required: true`). The choice is recorded as the `parslee-sync-enabled` file in the sync root, on a repeat call too. When the daemon is not holding a local-only journal nothing changes: `enabled` is whether Parslee sync is on, and `local_reason` says why it is not. Host-only: a session that did not prove the host token in `session.auth` is refused, so an agent cannot choose to upload. The CLI is `car sync enable`; package clients use the generated `HostClient` wrapper (no NAPI/PyO3 row). FFI: none.

#### `sync.append`
- **Params**: `{ surface: "knowledge" | "skill" | "declagent" | "conversation" | "routing" | "trajectory" | "run" | "intent" | "registry:<kind>", payload: object, scope?: "personal" | { org: string } }`
- **Returns**: `{ op_id, seq, hlc }`
- Record an op on any surface — the generic domain tee for wiring knowledge/registry/routing state into the oplog. FFI: `syncAppend` / `sync_append`.
- `payload` is opaque to the daemon, but each surface has a shape its readers expect. For `"knowledge"` — the assistant's synced `remember` facts — that shape is `{ subject: string, body: string, kind: "fact" | "preference" | "procedure" }`. There is no explicit id: the op is **content-addressed by the whole payload**, so on the grow-only Knowledge tier an edit appends a new entity (both survive the fold) while an identical re-remember dedups. `kind` is part of that address, which matters on upgrade: a fact synced before `kind` existed and then re-remembered folds as a second entity rather than deduping. That is harmless because readers reduce newest-per-subject first (see `sync.knowledge`), so only the newer, kinded entity is ever seen. A payload with no `kind`, or one this device does not recognize, reads as `"fact"`.

#### `sync.chat_model.set`
- **Params** `{model: string}`. A host sets a registered remote API route, or sends an empty string to reset the shared override.
- **Returns** `{model: string}`. Local model preferences stay on the selecting device.

#### `sync.assistant_checkpoint.put` / `sync.assistant_checkpoint.get`
- **Put params**: `{ checkpoint: AssistantCheckpoint }`; **returns** the oplog append receipt `{ op_id, seq, hlc }`.
- **Get params**: `{ session_id: string }`; **returns** the latest `AssistantCheckpoint | null`.
- A checkpoint contains the exact provider-facing `Message[]` (including multimodal input, tool calls/results, thinking signatures, and provider output items), repository root, monotone revision, goal/compaction state, and the stage-separated completion matrix. Put fails closed for an empty/mismatched session id or a non-increasing revision.
- FFI: `syncAssistantCheckpointPut` / `sync_assistant_checkpoint_put` and `syncAssistantCheckpointGet` / `sync_assistant_checkpoint_get`.

#### `sync.assistant_action.put` / `sync.assistant_action.get`
- **Put params**: `{ record: SupervisedActionRecord }`; **returns** the oplog append receipt `{ op_id, seq, hlc }`.
- **Get params**: `{ action_id: string }`; **returns** the latest `SupervisedActionRecord | null`.
- The record binds an exact canonical action digest to session, tool call, parameters, repository, target environment, and named credential capabilities. Its lifecycle moves forward only: `proposed -> approved|denied`, `approved -> dispatched`, and `dispatched -> completed|failed|indeterminate`. There is one replacement: an `approved` record whose receipt has a `grant` key (a saved answer gave the approval) may be replaced by `approved` with another receipt (an approval on the call's own card, or another saved-answer approval when the same call is decided again) or by `denied`. An `approved` record whose receipt has no `grant` key is never replaced, and `denied` never becomes `approved`. Invalid transitions and scope mutation fail closed. A resumed `dispatched` action becomes `indeterminate` and is never automatically replayed.
- FFI: `syncAssistantActionPut` / `sync_assistant_action_put` and `syncAssistantActionGet` / `sync_assistant_action_get`.

#### `sync.knowledge`
- **Params**: `{ pump?: boolean, org?: string | string[], working_dir?: string }`
- **Returns**: `{ facts: object[], skipped_orgs?: string[] }` — the folded `Surface::Knowledge` payloads, **ascending by `(hlc, op_id)`** within each scope
- Read the synced knowledge facts, optionally pumping the oplog first so the read reflects peers with no interleave window (the daemon pumps under the same lock it reads under). Payloads are returned verbatim, unreduced: the ascending order is the contract, and callers converge a subject by taking the **last** entry for it, never the first. Daemon-only — `car do --serve` uses it for cross-device assistant memory; there is no FFI wrapper.
- With org-scope sync on, the selected orgs' knowledge comes first, in sorted org-id order, and personal knowledge last, so personal wins a subject it holds and, between two named orgs, the later org id does. `org` names the org(s) to merge; each must be configured and open (an open in flight is waited for), or the read is refused rather than silently missing that org's facts. Without `org`: with one org configured, that org's knowledge is merged when it is open — the result is what it was before several orgs were possible; with several configured **no org is merged** — the reply carries personal knowledge only, plus `skipped_orgs` naming every configured org it did not read — because merging several orgs by position would let one org's fact silently shadow another's, and refusing would cost a caller that cannot choose its personal facts from other devices too. `working_dir` (absolute) lets the daemon pick for a caller that cannot: with several orgs configured and no `org`, the daemon resolves that directory's work context (its `[organization]`, else the default org — the `auth.resolve_context` rule; the directory's own declaration is read on each call, off the runtime and bounded to 2 s, while the held and default work contexts are cached as one entry for a minute, until sign-ins change, and until the default org changes — with an unknown credential-authority hint only the minute and the default-org file bound it) and, when it binds a configured org that opens, merges that org and skips the rest. `working_dir` reveals about one bit to its caller — whether that directory's work context binds a configured org — to an operator-role caller who could already name any configured org. `car do` sends its working directory, so its process never reads the credential store; serve usually runs outside any repository, which means the default org. Only the orgs a read merges are opened.

#### `sync.record_turn`
- **Params**: `{ conversation_id: string, role: "user" | "assistant" | "tool", content: string, tool_calls?: ToolCall[], tool_use_id?: string, timestamp?: number, provenance?: "external", ok?: boolean, scope? }`
- **Returns**: `{ op_id, seq, hlc }`
- For a tool turn, `provenance: "external"` marks content from outside the trust boundary, and `ok` records whether the call succeeded (it ran, a command exited 0, no `error` in its output). Both are carried through the oplog and come back from `sync.transcript` and `sync.resume`. Record `ok` whenever it is known: a tool result's `content` is the text a model read, so a reader of a resumed transcript without it has to re-derive the outcome from that text.
- Route a conversation turn **through the oplog** (a `Surface::Conversation` op) so `sync.resume` is a real, provider-valid transcript replay across devices. FFI: `syncRecordTurn` / `sync_record_turn`.
- **Validated** (fails fast rather than persist a malformed turn): `conversation_id` must be non-empty — it's the scoping key `sync.resume` folds on, so a blank one would pool unrelated conversations into one anonymous thread. A turn must also carry `content`, **unless** it's a tool turn identified by `tool_use_id` (or carries `tool_calls`), which may have empty content.

`sync.record_intent` and `sync.fence_check` carry an `agent_id` and are subject
to the same bound-identity rule as `lease.*` below.

#### `sync.record_intent`
- **Params**: `{ agent_id: string, run_id: string, epoch: number, status: "pending" | "committed" | "failed", scope? }`
- **Returns**: `{ recorded: boolean, op_id?: string, reason?: string }`
- Write the leased-execution intent ledger (`Surface::Intent`), **terminal-guarded**: a `pending`/`failed` write for an already-committed run is a no-op. Populates the committed-run oracle `sync.fence_check` reads. FFI: `syncRecordIntent` / `sync_record_intent`.

#### `sync.pump`
- **Params**: `{}`
- **Returns**: `{ pushed, push_deduped, folded, acked: Hlc | null, adopted, truncation_gaps: [{ device_id, dropped_below }], state_hash }`; with org-scope sync on, `{ user: <that>, orgs: { <org>: { result } | { error } } }`, plus `org` (the result) or `org_error` when exactly one org is configured — the single-org shape from before.
- With org-scope sync on, each configured org's delivery subsystem is pumped on its own; one org's failure never hides the personal result or another org's. An org whose subsystem failed to open is retried first.
- One reconciliation round against the relay: push journal-durable own ops → pull → verify → fold → ack. Returns `FrontierTruncated` (as an error) when the relay has GC'd past this device's frontier and a checkpoint could cover it — call `sync.rebase` and pump again. When the truncated chain belongs to another device this one holds no ops of, and no usable checkpoint exists (an end-to-end session refuses every relay checkpoint, so on the Parslee relay none ever is), the dropped ops are gone for every device: the pump records a durable gap for that device, pulls it from `dropped_below` on, and keeps syncing every other device. `truncation_gaps` lists every gap recorded so far, and `sync.status` and `fleet.composite`'s `roster_warning` report them. A truncation of this device's own chain, or of a chain it already holds part of, still fails the pump. FFI: `syncPump` / `sync_pump`. With the Parslee backend and more than one signed-in login (`car auth login --add`), the reply also carries `accounts: { <account_id>: <pump result | {error} | {error, setup_failed: true}> }` — one personal subsystem per login other than the one present at daemon start, pumped best-effort so one login's relay failure never hides another's. They exist only to carry this host's A2A endpoint to each login's other devices and read theirs back for `parslee` peer discovery and peer trust (fleet work keeps one shared budget for all of them); knowledge, transcripts, config and leases stay on the primary subsystem. `auth.remove_account` and `auth.logout` drop the affected login's subsystem and rebuild trust before replying. Every login's key is derived from the same `PARSLEE_SYNC_PASSPHRASE`; a device that used a different one simply does not appear. `setup_failed` marks a login whose subsystem could not be opened (a locked keychain, a full disk, the relay down); it is retried at most every five minutes. The login list is otherwise re-read when the credential-authority generation changes, and at most every five minutes when it has not — the hint is best-effort, and a sign-in change whose hint could not be published looks unchanged — so a login removed outside the daemon stops being trusted even then: on the first `sync.pump` once five minutes have passed since the last unprompted (fallback) listing attempt, provided that listing succeeds (a failed listing drops other logins' trust at once and also withdraws the boot login's devices until a later listing shows that login still held, and the next fallback listing waits another five minutes). A listing prompted by a generation change or a `setup_failed` retry does not reset that clock unless it fails, and a generation change can prompt an earlier listing; a prompted listing that fails restarts that five-minute clock, so a failing credential store is not re-read on every pump — though a pending `setup_failed` retry runs on its own five-minute clock and can still prompt a listing, and a newer nonzero generation still lists at once. Absent with one login, so that reply is unchanged. After the pull, the pump also runs one pass of org scope from the owner's other devices (see `lattice.org.status` `from_own_devices`): it announces this device's granter sets when they changed and adopts what the owner's other devices agree on. The reply carries `org_scope_from_devices` (the same shape, with `added` naming orgs adopted on this pump) only when something is adopted, in conflict, or the pass failed (`{error}`); a failed pass never fails the pump.

#### `sync.checkpoint`
- **Params**: `{}`
- **Returns**: `{ published: boolean, checkpoint_hash?: string }`
- Returns `{ published: false }` without uploading a snapshot. Checkpoint publishing and relay checkpoint GC remain disabled until per-audience encrypted snapshots are supported; encrypted cold devices replay the retained oplog. FFI: `syncCheckpoint` / `sync_checkpoint`.

#### `sync.rebase`
- **Params**: `{}`
- **Returns**: `{ rebased: boolean, base_checkpoint?: string }`
- With no relay checkpoint, returns `{ rebased: false, base_checkpoint: null }`; encrypted sessions refuse a legacy plaintext checkpoint. A keyless local store refuses before relay access. FFI: `syncRebase` / `sync_rebase`.

#### `sync.transcript`
- **Params**: `{ conversation_id?: string }`
- **Returns**: `Turn[]` `{ conversation_id, role, content, tool_calls?, tool_use_id?, provenance?, ok?, timestamp, hlc, op_id }`
- `provenance` is `"external"` on a tool turn whose bytes came from outside the trust boundary (a web page, an HTTP response, a remote MCP server); omitted otherwise, which means internal. Carried through the oplog so a resumed conversation does not silently re-trust fetched content (car#723).
- The ordered, role-threaded raw transcript projection of the conversation ops. FFI: `syncTranscript` / `sync_transcript`.

#### `sync.resume`
- **Params**: `{ conversation_id?: string }`
- **Returns**: `Message[]` (`user` / `assistant {content, tool_calls}` / `tool_result {tool_use_id, content, provenance?, ok?}`)
- `provenance` is `"external"` for retrieved content and omitted for internal results. Hosts that render or re-send these messages should preserve the field; CAR's own protocol handlers fence external content before it reaches a model.
- The **repaired, provider-valid** message sequence a host replays to continue the conversation — the verbatim resume path. FFI: `syncResume` / `sync_resume`.

#### `sync.fence_check`
- **Params**: `{ agent_id: string, run_id: string, epoch: number }`
- **Returns**: `{ decision: { decision: "proceed" | "already_committed" | "stale_epoch" | "not_held", .. }, may_dispatch: boolean }`
- The **executor dispatch fence** at the point of effect (B5's deferred exactly-once completion): the durable, fence-independent committed-run oracle read **first** (an already-committed run never re-executes, whatever the epoch), then the linearizable "am I still epoch N?" read (a stale-epoch zombie is refused). Only `may_dispatch == true` authorizes the external side effect. FFI: `syncFenceCheck` / `sync_fence_check`.


{% endraw %}
