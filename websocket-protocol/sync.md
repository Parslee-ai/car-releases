{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### sync

Multi-device sync (B6, `docs/proposals/multi-device-sync.md`). The daemon holds
**one `SyncSubsystem` per device** — a `car_sync::SyncSession` over an `FsRelay`
rooted at `~/.car/sync/relay/` (the single-user two-device case converges out of
the box) — lazily opened on first contact and shared across connections. All
methods are FFI-proxied (`syncStatus` etc. NAPI / `sync_status` etc. PyO3).

Personal sync remembers the login whose journal opened successfully. Adding a
login or changing `car auth default-org` leaves that choice in place while the
login is held. On first use, or at the next daemon startup after the saved
login is removed, CAR prefers the default organization's held login and then
the active login. It leaves each account's journal and device ID in place.
Failure to read the login list does not clear the saved choice.

A setting changed before CAR has opened the login's synced data, for example
without a network, takes effect on this computer at once and is synced later. So
does a change to who may message CAR, or changing or deleting a saved agent,
while the synced data is busy: the request answers, and the change is synced within about a minute. No
sync writes over a change that still waits (car#16013).
This covers changes made in CarHost, with `harness.prefs.set`,
`messaging.config.set`, `assistant.identity.set` and the `declagents.*` methods,
by pairing a phone number or Slack member by code, and with `car identity set`
while CAR runs. A name the assistant gives itself in a conversation, or one set
with `car identity set` while CAR is stopped, is written only to this computer's
file, so the next sync can still undo it (car#15944). A later change to the same
setting on another of the person's computers wins. The waiting change belongs to the login
this computer last synced with. If another account's data syncs here first, the
waiting change is dropped: it reaches neither account's synced data. CAR also
does not keep a change made while a different account is signed in.

A saved agent can hold settings that only a newer CAR knows. CAR sends them on
with its own changes to the agent. When a synced copy lacks one, CAR keeps its
own, unless the copy says its sender knows that setting and so cleared it.
When the list of test cases changes, CAR keeps settings it cannot read on
a case whose input, expected output and starting files match exactly once
in both lists. Changing the order of the cases preserves those matches.
An agent with "Don't allow" answers, connector tools, picked files or monthly
spreadsheets is not replaced by a copy from CAR 0.82 or earlier, which can't
hold them. If that copy is paused or switched off, the agent here stops too.

Removing a sync device and distributing its certificate revocation are separate
operations. CAR discovers device IDs through held organization directories and
uses `DELETE sync/user:{account}/device-cert/{device}` to revoke each discovered
device across organizations. Once revocation succeeds across all held
directories, CAR records that confirmation in the durable removed-device
journal so the revoked certificate's expected absence on later refreshes settles
cleanly instead of retrying forever. A removed key that has never been confirmed
revoked and is absent from those directories remains unresolved, produces an
error rather than successful zero-revocation completion, and is retried from the
durable removed-device journal. Complete discovery for a key certified only in
an unheld organization still requires an account-scoped key-to-device lookup
from the backend; this client has no such endpoint.
Other key lines learn revocations through their own directory refreshes. Network
availability, retry backoff and refresh timing introduce propagation lag with no
promised deadline. During that lag a certificate alone is insufficient recovery
evidence: relay recovery requires authenticated rotation evidence and refuses
missing copies, explicit removals and unresolved history. Local removal knowledge
immediately blocks the removed key. These guarantees require updated devices;
older recovery implementations may still trust a certificate alone.

Domain wiring is an honest boundary: **Conversation** is wired end-to-end
(`sync.record_turn` → oplog → `sync.resume`), the **leased-intent** ledger is
wired (`sync.record_intent` + `sync.fence_check`), and `sync.append` is a generic
tee for the other surfaces. Auto-teeing the daemon's *internal* conversation /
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

**Personal sync after sign-in.** The first device creates a random account
key. A new device with no key waits for a linked device online on the same
Parslee account. After the journal opens, personal sync is due every 60 seconds.
The background pass starts with 45 seconds. A successful primary relay request
renews that window up to 105 seconds from the start of the pass. See
`sync.pump` below for the separate limits on individual requests. When the
caller stops waiting, the pump finishes the request already in flight and
stops before another relay request.
The filesystem relay passphrase is unnecessary for this path. Existing local
history still requires explicit migration. A new sign-in can read personal
history, so sign out lost devices and revoke their credentials. Updating all
devices is important because earlier versions can still redistribute legacy
provider keys. Explicitly share a key again from an updated CAR to bind a new
revision to the current set of devices.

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

**Native harness profiles**

Permission sharing starts automatically on enabled personal devices. Use `car harness share-permissions --instructions` only after reviewing the full contents of your global `~/.codex/AGENTS.md`, `~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md`. This option shares those files verbatim, including any sensitive text they contain. Referenced files stay local. To stop publishing, run `car harness share-permissions --stop` on the source. Past journal records remain.

Each active device publishes its own signed settings through encrypted personal sync. Imported fields stay out of its publication. Followers verify account membership, the signature and the device binding before merging. New installations receive the profile once their settings directory exists. Changes on the source follow on subsequent successful syncs. A different local choice takes precedence. When remote values disagree, CAR uses stable device key order. The optional `car harness share-permissions --prefer NAME` gives that active device priority here. Restart an open harness if it reads settings only at launch.

Supported fields are Codex approval policy, read-only or workspace-write sandbox mode and per-tool connector approval modes, Claude Code permission default mode and unscoped rules for selected built-in tools and Gemini CLI default approval mode. On macOS a single Codex Desktop automatic-review choice supplies the workspace-write, on-request and automatic reviewer defaults when those are absent from TOML. CAR only reads the Desktop database and never changes a local Desktop selection. Full sandbox bypass, project trust, arbitrary command rules, hooks, environment variables, MCP credentials, and OS grants stay local. CAR skips custom harness homes and disabled CAR integrations. Changing the personal account or sync device identity requires selecting the source again.

#### `sync.status`

On personal accounts with durable recovery, both `sync.status` and `sync.pump`
report `quarantined_ranges` keyed by foreign author ID. Each entry gives
`first_seq`, the last inspected `head` (`seq`, `op_id`, `hlc`), and `reason`.
`foreign_plaintext` means that history contained a cleartext operation.
`missing_prefix` means that a retained suffix followed a gap recorded by a
previous client. An optional `first_shared_seq` marks a different encryption
audience that a personal checkpoint cannot replace. Only this metadata is
saved for the withheld range. Its operations stay out of the journal and
materialized state. Other encrypted chains keep syncing. While a gap or
quarantine remains, the client withholds the durable receipt and defers
rejoining, compaction and publication. It retries recovery from a verified
encrypted checkpoint on later pumps. A new truncation with no verified
coverage still fails recovery.
- **Params**: `{ include_state_hash?: bool }`
- **Returns**: `{ device_id, state_hash?: string, journal_frontier: { device: seq }, pushed_through: number | null, stable_frontier: Hlc | null, relay_check: { state: "current" | "earlier" | "never", checked_at_ms: number | null, error: string | null }, local_check: { state: "current" } | { state: "earlier", read_at_ms: number, busy: { what: string, doing: string | null, since_ms: number } | null }, base_checkpoint: string | null, truncation_gaps: [{ device_id, dropped_below }], quarantined_ranges: { <author device id>: { first_seq: number, head: { seq, op_id, hlc }, reason: "foreign_plaintext" | "missing_prefix", first_shared_seq?: number } }, relay_checkpoint: null | { state: "failed", error: string } | { state: "pending" } | { state: "waiting", waiting_on: string[] }, history_cleanup: { state: "off" | "ready" | "waiting" | "held" | "failed", log_bytes: number | null, log_records: number, set_aside_records: number, held_by?: object[], waiting_for?: string, error?: string }, roster: RosterEntry[], legacy_recovery: { state: "held", error: string } | null, pump_health: { state: "pending" | "ready" | "failed", error?: string }, unreadable_settings: [{ path: string, at_ms: number }], mode: "parslee" | "local", local_reason: string | null }`
- `relay_check` says how fresh `stable_frontier` and `roster` are, the two fields that come from the relay (car#12001). Each call asks the relay in the background and waits at most half a second for it, so a relay that is slow or busy with an upload does not hold up the answer. One check runs at a time.
  - `"current"`: the relay answered this call.
  - `"earlier"`: it hasn't answered yet. The two fields are its last answer, asked for at `checked_at_ms`. Don't show them as current.
  - `"never"`: it hasn't answered since CAR opened this login's sync data. `stable_frontier` is null and `roster` is empty, which doesn't mean that there are no devices.

  With `"earlier"` or `"never"`, `error` is why the last finished check failed, or null. A check that fails within the half second fails the call, as before. The other fields come from this device; `local_check` says how fresh they are.
- `local_check` says whether CAR could read this device's own sync data for this call (car#16445). A long sync pass or a cleanup of a large log keeps that data in use, and `sync.status` doesn't wait for it. It answers within about two seconds.
  - `"current"`: everything was read for this call.
  - `"earlier"`: the data was in use. The reply is the last known health and progress, read at `read_at_ms`, including why the log isn't shortened (`history_cleanup`). It leaves out everything a person may have changed since: `chat_model`, `portable_chat_model`, `shared_connectors`, `connector_setup_sync`, `credential_sync`, `harness_profile` and `state_hash`. Keep what you already have when they are missing. A missing field doesn't mean that nothing is shared. `relay_check` is then never `"current"`. `busy.what` names what is using the data, such as `"a personal sync pass"`. `busy.since_ms` is when that pass or that piece of work began. During a pass, `busy.doing` is `"sending and receiving changes"`, `"shortening the log"` or `"sending a checkpoint"`. `busy` is null when CAR can't tell what is using the data.

  When CAR has no known state yet, because it's still loading the data or nobody has read it since it was loaded, the call fails with the error code -32022 and reason `still_starting`. The message says what CAR is doing and for how long. An older CAR has no `local_check` and waits instead.
- `journal_frontier` maps each device ID to the highest sequence number this device holds for it. It starts from the checkpoint the journal was compacted onto (`base_checkpoint`), so a device whose operations were all folded into that checkpoint is still listed at the sequence the checkpoint covers. Operations kept in the journal then raise their author's entry.
- A relay that refuses to retire an earlier writer does not stop this device publishing its checkpoint. CAR logs the refusal once for each writer and asks again on later attempts. Until the relay retires it, history cleanup waits for its inactivity timeout.
- `relay_checkpoint` is the outcome of the most recent attempt to publish this device's encrypted checkpoint to the relay and have the relay collect covered history, whether a pump or `sync.checkpoint` made it. It is `null` before any attempt, after the relay changes, and after an attempt that finished with nothing outstanding. `{ state: "failed", error }` carries the error of an attempt that did not finish. The next pump tries again without waiting for the five-minute interval. `{ state: "pending" }` means the relay has more covered history to collect, and the next pump continues. `{ state: "waiting", waiting_on }` lists the active roster devices that have not yet recorded that they open sealed relay checkpoints. Nothing is published or collected while any remain, and the pump tries again after five minutes, after its next local compaction, or sooner while a checkpoint transfer is in progress. A pump makes an attempt only for a personal journal that syncs through Parslee. One that holds unreadable records, or that still has a truncation gap or quarantined range, makes no attempt and leaves the previous value. This field is separate from `pump_health`: a failed publication does not fail the pump.
- `history_cleanup` says whether CAR can shorten this device's personal sync log, and how big the log is (`log_bytes` on disk, `log_records` in it). `"off"` means this log isn't one CAR shortens. `"held"` means cleanup is skipped on every sync until something changes, and `held_by` lists each reason:
  - `unencrypted_records`: older records written without encryption, with the count for each device in `devices`
  - `missing_records`: history the relay no longer holds, by device
  - `quarantined_records`: records set apart until a checkpoint verifies them, by device
  - `unreadable_records`: records the last sync couldn't decrypt, with their count in `records`. Records that were set aside don't count here
  - `earlier_history_not_carried_over`: records from this device's earlier sync identity

  `"waiting"` means the last try had nothing it could shorten, and CAR tries again on later syncs. `waiting_for` says what it needs:
  - `every_device_to_confirm`: an active device hasn't confirmed what it received. One that never comes back holds this up until its inactivity timeout or its removal
  - `records_every_device_has`: no record has reached every device yet
  - `records_it_cannot_fold_yet`: every device has some records, but this device must still keep them
  - `own_records_to_upload`: this device has records to upload first
  - `checkpoint_transfer`: a checkpoint is being moved

  `"failed"` carries the last attempt's `error`.

  `set_aside_records` counts the records in the log that this device can't read and that were set aside (`sync.remove_device` with `set_aside_only`, or CAR itself). They don't stop cleanup. Each author's log is shortened up to its first such record, and that record and everything after it by the same author stay.
- `pushed_through` is the highest local sequence confirmed on the current relay in this session. It starts at null on open or relay change and advances during a push, even when the full pump later times out. Peer delivery and acknowledgement are separate.
- The daemon reads the remote frontier and roster without holding the local journal lock. It then reads the local state, which can include records written during the request. If the relay binding changed in between, retry the status read.
- `legacy_recovery` reports preserved earlier personal history withheld because its API authority is unproven or differs from the current authority. Current data may sync while earlier history remains held. It is independent of `pump_health`.
- `pump_health` reports the most recent completed pump on this open sync store. It starts pending, including after restart. A failed pump supplies its error until another pump completes. It also reports failure when a pump holds unreadable records and withholds acknowledgement, or when post-pump local personal journal compaction fails (holding that failure across pumps during the compaction retry cooldown until a later compaction attempt succeeds, waits on peer acknowledgements, or is no longer due). Reading status does not run a pump.
- `unreadable_settings` is normally empty. CAR keeps a list of settings changed on this device that are not synced yet. If CAR can't read that list, it puts the file aside at `path` and the synced values win, so a recent change here may be undone. Each entry is reported for seven days after `at_ms`, or until its file is deleted.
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
- `state_hash` is present only with `include_state_hash: true` (car#16103), and only when `local_check` is `"current"`: ask again when it is `"earlier"`. Computing it can take longer than two seconds. Two devices that hold the same records have the same hash. Computing it opens the whole history while other sync work waits, so ask only when someone needs to compare devices. When it's absent, nothing is wrong: don't show that as "not in sync". A CAR from before this option ignores it and always sends the hash. While `local_journal_auth_paused` is true the hash can be missing even when asked for.
- The device roster, this device's journal frontier (per-device max seq) and the relay's stable frontier. FFI: `syncStatus` (NAPI) / `sync_status` (PyO3).
- `truncation_gaps` lists each other device whose ops below `dropped_below` the relay no longer holds and no usable checkpoint covers, so this device will never see them (car#5426). It is empty on a device that never met such a chain, and it survives a daemon restart (the record lives beside the journal). See `sync.pump`.
- `mode` is `"parslee"` when the journal syncs through Parslee and `"local"` otherwise; `local_reason` then says why and what to do. A journal whose own history is encrypted under the local key (history recorded on this machine only, such as one written before Parslee sync existed) stays local even with a sync passphrase and a Parslee login, and its `local_reason` names `car sync enable` (see `sync.enable_remote`). A journal with no history yet, or one already written under the Parslee key, opens Parslee sync; every successful Parslee open records itself as a `parslee-sync-enabled` file in the sync root. A missing `device-id` is not read as consent: a sync root that lost it but still holds another device id's history under the local key (its oplog folder, or its ops already in the journal) stays local with the same `local_reason`. A journal with history from before encryption keeps its own `local_reason`, which names its remedy.
- `can_enable_remote` is true when the host can ask the owner to start a synced journal despite existing local-only history. CarHost offers this in Settings → Sync and calls `sync.enable_remote` after confirmation.

#### `sync.enable_remote`
- **Params**: `{}`
- **Returns**: `{ enabled: boolean, was_local_only: boolean, restart_required: boolean, kept_journal: string | null, local_reason: string | null }`
- **Errors**: `-32022` (`still_starting`) while CAR is still loading the synced data after a start; nothing was sent or changed. See [Error codes](../websocket-protocol.md#error-codes).
- The owner's one-time choice to sync this machine through Parslee when its journal holds local-only history (car#4209). CAR never uploads such a journal on its own: with a passphrase and a login it stays local until this runs. Local-key history cannot be re-encrypted for Parslee, so the call moves the sync root's `device-id` aside (`kept_journal` names where it went; it is `null` when a repeat call before promotion finds the id already moved): the local journal stays on disk, but CAR no longer shows or syncs what is in it (knowledge, transcripts, coder conversations). When the daemon already holds a Parslee session and sync passphrase it switches live to Parslee sync as a new device (`restart_required: false`); otherwise Parslee sync starts once signed in or on the next daemon start (`restart_required: true`). The choice is recorded as the `parslee-sync-enabled` file in the sync root, on a repeat call too. When the daemon is not holding a local-only journal nothing changes: `enabled` is whether Parslee sync is on, and `local_reason` says why it is not. Host-only: a session that did not prove the host token in `session.auth` is refused, so an agent cannot choose to upload. The CLI is `car sync enable`; package clients use the generated `HostClient` wrapper (no NAPI/PyO3 row). FFI: none.

#### `sync.join_status`
- **Params**: `{}`
- **Returns**: `{ joins: Array<{ role: "joining", account: string, automatic: boolean, code: string | null, since_ms: number, last_failure: string | null } | { role: "approving", account: string, device: string, name: string, fingerprint: string, received_ms: number }>, heal: { healing: boolean, needs_join: boolean, key_id: string | null, last_refusal: { at_ms: number, side: "grant" \| "take", error: string } \| null } }`
- `heal` reports this device's own repair of a split between sync keys (car#11995). `healing` is true while it asks another device for the account's key because that device writes records it cannot read. `needs_join` is true when this device turned such a repair down because the records of an earlier key change are missing or do not match, so a person has to settle it: run `car sync join` on the other device, then approve the code it shows on this one. The other device then takes this device's key. A refusal that can pass on its own, such as an unreadable device directory, does not set it. Only the device that refused knows, so the other one can still report `false`. `key_id` is the id of the sync key it holds, the identifier used to prefer the higher eligible live key; it is not the key and opens nothing. `last_refusal` is the most recent heal this device turned down, as the device asked to seal its key (`grant`) or as the device offered one (`take`), with the reason. Grant refusals distinguish local journal or roster eligibility, proof of a shared key and authorization by the current rotation. A rate-limited directory refresh defers a grant separately from a certificate mismatch. A recovery request claiming the current key ID needs no grant and consumes no directory refresh. This comparison only skips work and never authorizes a device. These reasons stay local and contain no device identifiers or key material.
- A grant refused at the rotation check reports whether the requester appears in this Mac’s sync device list. For multiple records targeting the current key, the local error gives the furthest check reached across candidates. A matching record still has to pass every authorization check. The error contains no device identifiers, key material or raw certificate errors and is never sent to the requesting peer.
- A third device can sign the rotation shared by two recovering peers. For that case both peers require a verified directory for the relay organization less than five minutes old. The signer and every recipient must still have a matching, unexpired account certificate and an announced sealing key. Recovery still requires proof of a shared key, the signed rotation to the current key and a sealed copy for the peer. A missing or stale directory cannot authorize a third signer.
- Each automatic repair request includes the current key proof and up to seven earlier proofs. Retries cycle through the retained keys for that offer. The reply includes the page that proved shared history. The existing enrollment, revocation and rotation checks still apply. Restarting the daemon resets the page to the first group.
- Joining a device to the owner's personal sync without a sync passphrase (car#8766). The first device signed in to an account whose stream is empty creates the account's sync key and keeps it in the secret store. A later device asks the devices already syncing for it. A device that syncs under a different key (an older passphrase) asks to join when the owner runs `sync.join_start` there. It then re-encrypts what it wrote under its old key into the account's stream and marks its old chain retired, so other devices stop reporting that chain as unreadable.
- A `joining` row with `automatic: true` waits for a linked device on the same Parslee account. Its code is null. A linked device checks both certificates against the current directory and seals the journal key to the joining device over encrypted own-device mail. A compromised sign-in can therefore receive history. Provider key sharing is separate. New shares bind the eligible device IDs and public keys in the signed version. Later devices require a new explicit share. Older versions can still open existing copies.
- For manual recovery (`automatic: false` or absent), `code` is the six-digit one-time code to type on a device that already syncs. It never leaves this device and is not logged. `null` means it has not been drawn yet (the next relay pass draws it). A wrong code spends the request, and the device draws a new code (`last_failure` says so). After three wrong codes it stops asking until `sync.join_start`.
- A reply to a join request is opened only after this device has located the account's sync folder, from the signed-in session, a held login, or the sign-in its device certificate belongs to. Until it has, the reply stays on the relay, the `joining` row stays as it was (same `code`), and `last_failure` says the key was received and cannot be kept yet. The next relay pass tries again. A device that already had a journal under another key sets that journal aside through a recorded move before it writes under the granted key, and keeps the old key as a retired key.
- A manual rejoin may include one optional `journal_id` in the authenticated
  `car/syncJoinRequest` payload when the open personal journal for that
  account has local writes. It is `device-` followed by a lowercase hyphenated
  UUIDv4. Older senders omit it and unknown or malformed hints are ignored.
  Only `host.fixes` uses the claim for display. It does not establish who
  wrote the records or change enrollment, request selection or key grants.
  The `device` below remains the certificate ID.
- An `approving` row is another device signed in as the owner asking this one for the key, kept in memory for 30 minutes, at most four per account. `fingerprint` identifies the asking device's key.
- Host-only. The CLI is `car sync join` (and `car sync approve` with no code lists approving rows). FFI: none.

#### `sync.join_start`
- **Params**: `{}`
- **Returns**: `{ joins: … }`, the same rows as `sync.join_status`.
- Starts this device asking for the signed-in account's sync key, or asking again after three codes failed to match. A device with no key for an account whose stream already has devices asks on its own. A device that holds a key the account's other devices cannot read (an older passphrase) asks only when this runs, and stops once the stream reads again. This also frees a device that made a second key after a removal and reports `no authenticated key rotation opens the pending account snapshot`: approve its code on another device, and it moves to that device's key and keeps what it wrote. Host-only. The CLI is `car sync join`. FFI: none.

#### `sync.approve_join`
- **Params**: `{ code: string, device?: string }`
- **Returns**: `{ sent: true, account: string, device: string, name: string, readmitted: boolean, warning: string | null }`
- **Errors**: `-32022` (`still_starting`) while CAR is still loading the synced data after a start; nothing was sent or changed, and the code is still good. See [Error codes](../websocket-protocol.md#error-codes).
- Gives this device's sync key for the asking device's account to the device that shows `code`. Spaces and dashes in `code` are ignored. `device` (a device id or key from `sync.join_status`) is needed only when several devices are asking. The key travels sealed to the asking device's certified key and bound to the code by SPAKE2. A device that does not show this code gets nothing, and the request is spent whatever the code was, so each request allows one guess. Approving a device the owner removed earlier lifts that removal (`readmitted: true`), so the next move to a new sync key keeps it; removing it again counts as before. With several logins on this device, CAR checks and updates only the list of the account the device asked for. If CAR has not opened that list, it says so, sends nothing, and the code is still good. A device that holds the key but has never synced has no such list: the approval goes through, and `warning` says that CAR could not check for an earlier removal. Otherwise `warning` is null. Host-only. The CLI is `car sync approve <code> [--device <id>]`. FFI: none.

#### `sync.decline_join`
- **Params**: `{ device: string }`
- **Returns**: `{ declined: boolean }`
- Drops a pending join request without answering it. Host-only. FFI: none.

#### `sync.inactivity.get`
- **Params**: `{}`
- **Returns**: `{ timeout_ms: u64, minimum_ms: u64, maximum_ms: u64, cached: boolean, auth_generation: u64 }`
- Reads the active Parslee login's saved inactivity timeout and the minimum and maximum Parslee allows for a new one, all in milliseconds. `minimum_ms` is at least 1 and never above `maximum_ms`. It is 1 when the relay publishes no minimum. `timeout_ms` can be below `minimum_ms` on an account whose timeout was saved before Parslee set a minimum. That value stays readable, and only a value from `minimum_ms` through `maximum_ms` can replace it. One setting applies to all devices on that personal account. An authenticated operator or host with no agent, tenant, work context or consumer binding can use these methods.
- CAR asks Parslee on every read. If the service is unavailable, CAR can return the last confirmed values for this account, credential authority and relay with `cached: true`. A missing cache, a refused login or an invalid policy produces an error. Reading this setting does not count as device sync contact.
- The CLI is `car sync inactivity get`. The generated Node and Python methods are `syncInactivityGet` and `sync_inactivity_get`.

#### `sync.inactivity.set`
- **Params**: `{ timeout_ms: u64, expected_auth_generation?: u64 }`
- **Returns**: `{ timeout_ms: u64, minimum_ms: u64, maximum_ms: u64, cached: false, auth_generation: u64 }`
- Send the `auth_generation` from the preceding read as `expected_auth_generation` to reject a change of login between requests. CAR fetches the current minimum and maximum before writing and sends Parslee no write for a timeout outside them. It rejects a non-integer, zero or negative timeout, one below `minimum_ms` or above `maximum_ms`, and any extra fields, including `minimum_ms`, `maximum_ms` and device or account selectors, with `-32602`. The message for an out-of-range timeout names both bounds.
- A successful response confirms Parslee saved the requested value. Offline changes fail without queuing a write. If confirmation fails, read the setting again. The timeout controls when an absent device stops holding up compaction. It leaves device authorization and local work intact.
- The CLI is `car sync inactivity set <timeout_ms>`. The generated Node and Python methods are `syncInactivitySet` and `sync_inactivity_set`.

#### `sync.devices`

The optional `unlisted_unreadable` count reports unreadable records from
unlisted writers with known timestamps. CAR sets records aside after a day
without a write from their author. This does not resolve a separate
`history_held` condition.


- A failed `pump_health` can include `history_held: true` when the last durable sync pass found earlier history without verified coverage. When the hold is on other devices' history, even alongside unreadable records, its `error` counts the held records and the other devices they came from, and says whether that history includes unencrypted records (`foreign_plaintext`) or is missing its start (`missing_prefix`, or a truncation gap). A count covers every record from the first held one on, so an encrypted record written after an unencrypted one is included. A computer that replaced its sync identity counts once per identity. That message names no device; `quarantined_ranges` in `sync.status` does. When this device also holds records it cannot decrypt, `error` describes those instead, naming the devices that wrote them, and leaves out the held counts. Match on `history_held`, not on the wording. This signal is independent of `recovery`, which describes requests for a key. Resolving an unreadable chain leaves any separate history hold in place. An absent signal does not prove coverage. A device with complete history can supply an encrypted snapshot. Rejoining with the same key cannot replace missing history.

- Includes the last `pump_health` from `sync.status`, the account and peer fingerprint `profile_scope` (stable across journal writer rotations, null until the local peer identity is available) and the latest `harness_profile` result. An enrolled device can still have a failed pump.

- **Params**: `{}`
- **Returns**: `{ syncing: boolean, devices: Array<{ key: string, device_id: string, name: string, this_device: boolean, removed: boolean, fingerprint: string, replaced_by: string | null, heard_recently: boolean, last_heard_ms: number | null }>, unlisted_identities: Array<{ key: string, name: string, fingerprint: string, replaced_by: string | null, heard_recently: boolean, last_heard_ms: number | null }>, removed_from_sync: boolean, moving: string[], last_error: string | null }`
- `unlisted_identities` are identities that announced an address on this login but aren't on the sync device list (car#10285). Those CAR can match to a Mac come first. The list is empty when this device can't remove one: it doesn't sync through Parslee, was removed from sync, or has no device list yet. Reading it changes no trust and removes nothing. Pass the exact `key` to `sync.remove_device` to remove one. A daemon from before this change omits these fields.
- `replaced_by` names the current identity of the same Mac, when both announced the same machine tag. `null` means CAR has no match, so don't present the identity as an earlier one of any Mac.
- `heard_recently` is true when mail from the identity arrived over the Parslee relay in the last 10 minutes. It doesn't cover contact over the local network, so false doesn't mean the identity is unused. `sync.remove_device` refuses to remove an unlisted identity while it is true. `last_heard_ms` is the latest time CAR knows of, from relay mail since the daemon started or the identity's own last address announcement.
- After an unlisted identity is removed, it is listed again, with no new approval, if CAR starts on that device and syncs. A CAR that is already running announces its address again only when it reopens sync or its address changes, not on each sync pass.
- The devices that sync this account, as they announce themselves inside the account's encrypted stream: each device's key and the key a new sync key is sealed to. A new sync key is sealed only to a device that is both listed here and certified by Parslee for this account with the same keys, so neither Parslee nor a removed device holding the old key can add a recipient. `moving` names the sync device ids that still write under the account's previous sync key after a removal; they move on their own when they next sync, and until then sync reports them here rather than as a failure. `removed` marks a device the owner removed whose removal the remaining devices have not yet acted on. `removed_from_sync` is true on a device the other devices removed. `last_error` says why the last move to a new sync key did not finish. Host-only. The CLI is `car sync devices`. FFI: none.
- `recovery` reports only this login’s pending request. Values are `none`, `automatic` (waiting for a reply), `reply_pending` (processing a reply), `reply_unusable` (this device could not use a reply and retries automatically), `needs_join` (see `sync.join_status` `heal.needs_join`), `manual`, or `unknown`. Treat an absent field as unknown. Listing devices leaves the request in place. A missing reply does not establish that another device refused it.

#### `sync.remove_device`
- **Params**: `{ device: string, set_aside_only?: boolean }`
- **Returns**: `{ removed: string, name: string, rotates: string, retired_identity?: true, set_aside_records?: number, trust_pending?: true, still_listed_under?: string[], certificate_revoked?: boolean | { error: string } }`
- **Errors**: `-32022` (`still_starting`) while CAR is still loading the synced data after a start; nothing was sent or changed. See [Error codes](../websocket-protocol.md#error-codes).
- Removes a device from this account's personal sync (car#8766). `device` is a key, a device id, a name from `sync.devices`, or a prefix that names one device. When `device` names none of those but names an identity whose endpoint your account announced and whose key is not on `sync.devices` (its key, device id, announced name, or at least the first 8 hex digits of its fingerprint as `car fleet show` prints it), it retires that identity instead and returns `retired_identity: true`. This login stops listing that identity and no sync key moves. Another login can still list its key under a different device ID. This is for an earlier identity of a Mac that now syncs under a new key (car#10252). A CAR that still runs as that identity is listed again when it next announces itself. When `device` is an id whose records do not decrypt here and that no device on `sync.devices` or the announced endpoints is (`host.fixes` `sync_unlisted_writer`, and `car fleet show` names it), it sets those records aside through the last one it holds and returns `set_aside_records`: they stop failing personal sync, nothing is deleted (acknowledgement stays withheld and the journal is not compacted while they remain, as before), no key moves, and a record that id writes later is reported again. It refuses while that id wrote anything in the last day, since a device may still be using it. With `set_aside_only: true` it only ever sets records aside: when `device` is not such an id (for example it joined since `host.fixes` listed it) it refuses and removes nothing, rather than removing or retiring a device. `host.fixes` sends it in the `sync_unlisted_writer` action so a click on a stale row cannot remove a device. A device id from `sync.devices` `moving` instead stops this account's devices waiting for what that device wrote under the previous sync key (use it for a device that will not come back). Nothing moves to a new key while this device cannot read Parslee's device directory; `sync.devices` `last_error` says so. A device cannot remove itself. The remaining devices then move to a new sync key without being asked: the remaining device with the lowest key makes it (any remaining device does once the removal has waited an hour). It makes the key only after a sync pass that received everything the relay held, so a device that missed a key another device already made does not make a second one; while the relay does not say what it supports, the device waits. A relay without durable recovery is the exception: there the device does not wait, and it can still make a second key. The device that makes the key seals one copy to each remaining device, and signs the record. Each device adopts it about two minutes after it first sees it, carries what it wrote into the new key, and stops waiting for the removed device's records. The removed device finds no copy for itself, so it cannot read what is written after the move. It can still read what it already held. A device that was offline adopts the new key when it next syncs. A device moves only after a sync pass that received everything the relay held; until then `sync.devices` `last_error` says it is waiting for a complete sync pass. On the new key a device never adopts a relay snapshot sealed under a retired key: it restores from what its own previous journal held through that snapshot's author heads, then publishes a successor sealed under the new key. From the removed device's history it reads only as far as the device that made the new key recorded holding it; anything the removed device wrote later is left out. If the device that made the key was asleep or offline before it could upload the change, and has since had to restore history that reaches further, it first records that further point and uploads on its next sync pass (car#15584). Older versions queued removals without a sequence number the uploader could check. After an update, if the snapshot includes the removed device, CAR records the latest point it holds before uploading that pending removal (car#17732). What the removed device wrote up to then stays, because every device had already received it. Until then its sync pass fails, saying the removed device's history is recorded again before anything is published. When that upload stops partway, another device can move to the new key before the further point reaches it. Once it has the further point, it reads those records from its own earlier journal and saves them again under the new key (car#16611). A record that can be replaced or withdrawn (saved chats, saved agents, skills, agents' own memories, settings and notes) keeps its original time, in the reserved registry `bead_restored_record`. A newer edit or deletion from another device therefore wins, even one that syncs later, and the restored copy is then emptied. What the removed device said about itself (its entry on `sync.devices`, its address, its organization keys) and about which devices belong to the account does not come back. A removal it made itself does. A CAR that does not know `bead_restored_record` ignores it. A redaction that hides a chat is written again as an ordinary redaction instead, before the chat's messages, so every CAR version keeps that chat hidden. That record keeps applying after the device that wrote it compacts its journal and after later removals change the key again. When a record names the removed device and this device holds no key that opens it, a journal holding that device's history is not rebuilt from. A retired-key snapshot that covers history the device did not hold is refused and changes nothing: a sync pass that needed it fails with that reason, and a publication that met it sets `sync.status` `relay_checkpoint` to `failed`. When the reason is history the device cannot cover, the error names the device id that wrote it and the first sequence number not covered, and says whether this device holds that record without a key to open it (as when it joined after an earlier removal had already changed the key) or has no usable copy. No record is skipped to make the restore pass. The device restores on a later sync pass, without being asked, once another device that has the history publishes a snapshot under the current key. That can take up to the relay's inactivity limit, 30 days by default: publishing waits for every active device to report that it can read relay snapshots, and a device that cannot restore cannot report it, so the snapshot waits until the relay stops counting that device as active. Joining again with the same key does not bring the records back. Each device checks which logins still list the key for local network and cable connections. This Mac checks when it removes or retires the device. Other devices check when they sync.
- If another Parslee login on this Mac still lists that key, this Mac continues to accept the device through that login. The reply names each matching login once in `still_listed_under`, using its email when available or its account ID. These labels are for local display only. Remove the device under those logins too, or sign those logins out on this Mac. The field is absent if no other login lists the key.
- If the check takes longer than five seconds, the removal still succeeds. The reply includes `trust_pending: true` and omits `still_listed_under`. This Mac may still accept the device. CAR requests another sync pass. Check the other logins separately. Removing a `moving` ID or setting records aside changes no trusted key and returns neither field. CAR requests revocation of the removed device’s Parslee certificate (car#11995). `certificate_revoked` is `true` when at least one certificate was revoked, `false` when the checked directories listed none, or `{ error }` if the request failed or timed out. Removal still stands. Devices holding the removal retry revocation for certificates visible in their organizations, with a one-minute to one-hour backoff on failure. Other devices may still see a current certificate until revocation reaches them. Until then, a relay that withholds the key change from one of them can leave it writing under a key the removed device still holds (car#15446). A current certificate and an earlier shared key cannot replace a missing rotation record or a missing sealed copy after removal. If automatic recovery stops, use the existing owner-approved join flow. Re-adding a removed device needs it to sign in to Parslee again and one code approval. Also sign the removed device out of Parslee, so it leaves the relay too. Host-only. The CLI is `car sync remove <device>`. FFI: none.
- Foreman work, direct or relayed, is stricter than `still_listed_under`: a device removed under any login open on this Mac gets none until it is readmitted there, even if another login still lists it (car#15022).

#### `sync.append`
- **Params**: `{ surface: "knowledge" | "skill" | "declagent" | "conversation" | "routing" | "trajectory" | "run" | "registry:<kind>", payload: object, scope?: "personal" | { org: string } }`
- **Returns**: `{ op_id, seq, hlc }`
- Record an op on one of these surfaces — the generic domain tee for wiring knowledge/registry/routing state into the oplog. FFI: `syncAppend` / `sync_append`.
- `registry:<kind>` is for an app's own records. Kinds CAR keeps for itself, such as its settings, approvals, agents, devices, organization access and agent memory, are refused for every caller. Change those with their own methods.
- The assistant sends each `remember` save on the `"knowledge"` surface with `{ id: string, subject: string, body: string, kind: "fact" | "preference" | "procedure" }`. Use a fresh UUID for each save, even when the text is identical. Reuse that id when retrying the same save. The sync log keeps one entry per id. Older payloads without an id still deduplicate by their entire content. Readers take the newest surviving entry per subject and treat missing or unknown kinds as `"fact"`.
- The `"intent"` surface is refused. Record an agent's runs with `sync.record_intent`, which checks whose runs they are.

#### `sync.chat_model.set`
- **Params** `{model: string}`. A host sets a registered remote API route, or sends an empty string to reset the shared override.
- **Returns** `{model: string}`. Local model preferences stay on the selecting device.

#### `sync.assistant_checkpoint.put` / `sync.assistant_checkpoint.get`
- While a previous writer's journal awaits adoption, assistant checkpoint and action reads and writes return a sync error. Wait for sync to finish before checking the history again. An empty result after sync means no matching record.
- Supervised applications on the personal journal use their agent ID or a session under `<agent_id>/`. A supervised assistant can also use the session of a chat that `agents.chat` handed to it, until the daemon stops, the in-memory owner cache evicts it at its cap, or the chat's next turn hands it over again. When another agent started that chat, this holds only if it left out `session_id`, so that CAR created the id; if a connection bound to an agent supplies a `session_id` the target assistant does not currently own (after a restart, eviction, or for any other id), `agents.chat` refuses up front with `chat_session_cannot_continue` before dispatching or granting records, telling the caller to start a new chat by leaving out `session_id`. This also applies to `sync.assistant_action.*`. CAR hides every other record on reads and rejects every other write. A bound work context already has a separate store per principal. The local operator retains access for recovery. The two registries require their dedicated methods and cannot be populated through `sync.append`.
- **Put params**: `{ checkpoint: AssistantCheckpoint }`; **returns** the oplog append receipt `{ op_id, seq, hlc }`.
- **Get params**: `{ session_id: string }`; **returns** the latest `AssistantCheckpoint | null`.
- When a superseded, unpublished checkpoint exceeds the relay document limit even after compression, the pump stores a manifest at its original sequence and appends encrypted, content-addressed parts. The journal change is atomic and retains the previous encrypted file. A reader requires every part, verifies each hash and checks the expanded checkpoint identity and revision. A missing part fails the read. New writes still need to fit in one record.
- A checkpoint contains the exact provider-facing `Message[]` (including multimodal input, tool calls/results, thinking signatures, and provider output items), repository root, monotone revision, goal/compaction state, and the stage-separated completion matrix. Put fails closed for an empty/mismatched session id or a non-increasing revision.
- FFI: `syncAssistantCheckpointPut` / `sync_assistant_checkpoint_put` and `syncAssistantCheckpointGet` / `sync_assistant_checkpoint_get`.

#### `sync.assistant_action.list`
- **Params**: `{ session_id: string, since_ms?: u64, before_ms: u64, after_id?: string }`
- **Returns**: `{ actions: [{ at_ms, record: SupervisedActionRecord }], next: string | null }`
- The local host can audit one supervised session. A page includes up to 200 current records or a 512 KiB soft limit in action ID order. A larger record is served alone. The interval includes the start (default zero) and excludes the end. Supply the returned `next` as `after_id` for another page with the same bounds. An in-flight action can change during a read. Run again after it settles. CLI `car sync actions SESSION --before-ms MS`. Generated host bindings only.
- `at_ms` is the wall time in CAR's append receipt for the winning action transition. A new transition gets a new time. Moving an existing transition to another writer or sync key preserves its time. Older copies without this metadata retain the time of the last known ledger write. CAR cannot reconstruct dates lost before this change. Invalid copy metadata fails the read.

#### `sync.assistant_action.put` / `sync.assistant_action.get`
- **Put params**: `{ record: SupervisedActionRecord }`; **returns** the oplog append receipt `{ op_id, seq, hlc }`.
- **Get params**: `{ action_id: string }`; **returns** the `SupervisedActionRecord | null` this device may act on.
- **An approval starts its call only on the device that saved it, and only until compaction.** Otherwise `get` answers an `approved` record as `proposed` with `receipt: { "approved_earlier": true }`, and `put` refuses `dispatched` until a new approval is saved on this device. The built-in assistant then asks again. Compaction counts because it keeps only the last record and may have dropped one showing that the call ran. An approval saved before this device's writer or sync key changed is asked about again too. `sync.assistant_action.list` still reports it as `approved`.
- A saved `completed` or `failed` outranks every other state, whichever device wrote last, and a recorded `dispatched` or `indeterminate` outranks an approval. A device that recorded `dispatched` can still save the result after another device marked the call `indeterminate`. After compaction only the last record is left, so a call whose result was replaced by a later approval is asked about again.
- The record binds a canonical action digest to the session, tool call, parameters, repository, target environment and named credential capabilities. Normal transitions are `proposed -> approved|denied`, `approved -> dispatched` and `dispatched -> completed|failed|indeterminate`. A saved answer leaves a `grant` key on its approval. Another decision may replace that approval with a new approval or a denial. A person's decision on an approval card cannot be replaced. A denial cannot become an approval.
- An unused, receipt-free `ask_jev` approval for the assistant's own private mail routing batch can move directly to `failed` with exactly `{"phase":"before_dispatch","reason":"missing_triage_decisions"}`. This records lost input without claiming dispatch. CAR rejects this failure after dispatch. Invalid transitions and scope changes fail closed. Recovery never repeats a dispatched external operation. A private routing receipt can be published from verified committed decisions.
- FFI: `syncAssistantActionPut` / `sync_assistant_action_put` and `syncAssistantActionGet` / `sync_assistant_action_get`.

#### `sync.knowledge`
- **Params**: `{ pump?: boolean, org?: string | string[], working_dir?: string }`
- **Returns**: `{ facts: object[], deleted: object[], skipped_orgs?: string[] }` — the folded `Surface::Knowledge` payloads, **ascending by `(hlc, op_id)`** within each scope
- Read the synced knowledge facts, optionally pumping the oplog first so the read reflects peers with no interleave window (the daemon pumps under the same lock it reads under). Payloads are returned verbatim, unreduced: the ascending order is the contract, and callers converge a subject by taking the **last** entry for it, never the first. Daemon-only — `car do --serve` uses it for cross-device assistant memory; there is no FFI wrapper.
- **Deleted notes** are left out of `facts`. `deleted` holds the newest delete record of each subject in personal knowledge (or in the bound work context's own store). A delete record is a `"knowledge"` payload with `note_deleted_at_ms`: `{ subject, body: "", kind: "fact", note_deleted_at_ms: number }`. It withdraws the earlier notes of its subject within the same scope, so it never hides an organization's note. A note that another device wrote after `note_deleted_at_ms`, but before the record was appended, stays. A fresh save id preserves this ordering even when the writer has yet to see the deletion. Older writers that use `after_deletion_at_ms` can distinguish identical text only once they know about the deletion. An older CAR reads the record as a note with an empty body, which hides the withdrawn text there too.
- With org-scope sync on, the selected orgs' knowledge comes first, in sorted org-id order, and personal knowledge last, so personal wins a subject it holds and, between two named orgs, the later org id does. `org` names the org(s) to merge; each must be configured and open (an open in flight is waited for), or the read is refused rather than silently missing that org's facts. Without `org`: with one org configured, that org's knowledge is merged when it is open — the result is what it was before several orgs were possible; with several configured **no org is merged** — the reply carries personal knowledge only, plus `skipped_orgs` naming every configured org it did not read — because merging several orgs by position would let one org's fact silently shadow another's, and refusing would cost a caller that cannot choose its personal facts from other devices too. `working_dir` (absolute) lets the daemon pick for a caller that cannot: with several orgs configured and no `org`, the daemon resolves that directory's work context (its `[organization]`, else the default org — the `auth.resolve_context` rule; the directory's own declaration is read on each call, off the runtime and bounded to 2 s, while the held and default work contexts are cached as one entry for a minute, until sign-ins change, and until the default org changes — with an unknown credential-authority hint only the minute and the default-org file bound it) and, when it binds a configured org that opens, merges that org and skips the rest. `working_dir` reveals about one bit to its caller — whether that directory's work context binds a configured org — to an operator-role caller who could already name any configured org. `car do` sends its working directory, so its process never reads the credential store; serve usually runs outside any repository, which means the default org. Only the orgs a read merges are opened.

#### `sync.record_turn`
- **Params**: `{ conversation_id: string, role: "user" | "assistant" | "tool", content: string, tool_calls?: ToolCall[], tool_use_id?: string, timestamp?: number, provenance?: "external", ok?: boolean, executed?: boolean, scope? }`
- **Returns**: `{ op_id, seq, hlc }`
- For a tool turn, `provenance: "external"` marks content from outside the trust boundary, `ok` records whether the call succeeded (it ran, a command exited 0, no `error` in its output), and `executed` records whether the tool actually ran (`false` for pre-dispatch refusals such as policy denial or unknown tool). All three are carried through the oplog and come back from `sync.transcript` and `sync.resume`. Record `ok` and `executed` whenever they are known: a tool result's `content` is the text a model read, so a reader of a resumed transcript without them has to re-derive the outcome from that text.
- Route a conversation turn **through the oplog** (a `Surface::Conversation` op) so `sync.resume` is a real, provider-valid transcript replay across devices. FFI: `syncRecordTurn` / `sync_record_turn`.
- **Validated** (fails fast rather than persist a malformed turn): `conversation_id` must be non-empty — it's the scoping key `sync.resume` folds on, so a blank one would pool unrelated conversations into one anonymous thread. A turn must also carry `content`, **unless** it's a tool turn identified by `tool_use_id` (or carries `tool_calls`), which may have empty content.

`sync.record_intent` and `sync.fence_check` carry an `agent_id` and are subject
to the same bound-identity rule as `lease.*` below.

#### `sync.record_intent`
- **Params**: `{ agent_id: string, run_id: string, epoch: number, status: "pending" | "committed" | "failed", scope? }`
- **Returns**: `{ recorded: boolean, op_id?: string, reason?: string }`
- Write the leased-execution intent ledger (`Surface::Intent`), **terminal-guarded**: a `pending`/`failed` write for an already-committed run is a no-op. Populates the committed-run oracle `sync.fence_check` reads. FFI: `syncRecordIntent` / `sync_record_intent`.

#### `sync.pump`
- **Params**: `{ include_state_hash?: bool }`
- **Returns**: `{ pushed, push_deduped, push_confirmed, folded, acked: Hlc | null, adopted, relay_checkpoint: null | { state: "failed", error: string } | { state: "pending" } | { state: "waiting", waiting_on: string[] }, truncation_gaps: [{ device_id, dropped_below }], quarantined_ranges: { <author device id>: { first_seq: number, head: { seq, op_id, hlc }, reason: "foreign_plaintext" | "missing_prefix", first_shared_seq?: number } }, state_hash?: string }`; with org-scope sync on, `{ user: <that>, orgs: { <org>: { result } | { error } } }`, plus `org` (the result) or `org_error` when exactly one org is configured — the single-org shape from before.
- `state_hash` is present only with `include_state_hash: true`, as in `sync.status`. The option also applies to each result in `orgs` and `accounts`.
- `relay_checkpoint` and `quarantined_ranges` have the same meaning as in `sync.status`. `relay_checkpoint` is the value after this pump, so it is the previous attempt's outcome when this pump made none. `quarantined_ranges` is an empty object when nothing is withheld.
- `push_confirmed` counts the subset of `push_deduped` that CAR confirmed by reading back a matching encrypted chain after a restart or relay change. The roster clock only guides the read. A missing match leaves the normal upload in place and a conflicting record stops the pump.
- The Parslee client allows 40 seconds for each journal push or pull, including the reply. A relay may need to read a long history even for a small batch. Connections still have a 10-second limit and other sync requests keep their 30-second limit. A timeout leaves the missing receipt unconfirmed.
- A push reply must account for the whole batch as accepted or already held. If the transport becomes unavailable during a multi-record push, the next pass halves the batch size for that unconfirmed range. Subsequent failures can reduce it to one record. The relay deduplicates records by ID. Later records keep their normal limits. A denial or invalid reply leaves the confirmed sequence and batch size unchanged.
- With org-scope sync on, each configured org's delivery subsystem is pumped on its own; one org's failure never hides the personal result or another org's. An org whose subsystem failed to open is retried first.
- One reconciliation round against the relay: push journal-durable own ops → pull → verify → fold → ack. Returns `FrontierTruncated` (as an error) when the relay has GC'd past this device's frontier and a checkpoint could cover it — call `sync.rebase` and pump again. When post-pump local personal journal compaction fails (for example a checkpoint write or roster read error), `sync.pump` returns that actionable error and `sync.status` reports it in `pump_health` (including across retries during the compaction cooldown until a later compaction attempt succeeds, waits on peer acknowledgements, or is no longer due). On a relay that advertises sealed checkpoints (see `sync.checkpoint`), an end-to-end session first opens the relay's latest checkpoint and, when it covers the truncated range, rebases onto it and keeps pumping instead of recording a gap; a checkpoint that does not open under this login's key fails the pump with nothing folded or recorded. When the truncated chain belongs to another device this one holds no ops of, and no usable checkpoint exists (on a relay without the capability, an end-to-end session uses no relay checkpoint), the dropped ops are gone for every device: the pump records a durable gap for that device, pulls it from `dropped_below` on, and keeps syncing every other device. `truncation_gaps` lists every gap recorded so far, and `sync.status` and `fleet.composite`'s `roster_warning` report them. A truncation of this device's own chain, or of a chain it already holds part of, still fails the pump. FFI: `syncPump` / `sync_pump`. With the Parslee backend and more than one signed-in login (`car auth login --add`), the reply also carries `accounts: { <account_id>: <pump result | {error} | {error, setup_failed: true}> }` — one personal subsystem per login other than the one present at daemon start, pumped best-effort so one login's relay failure never hides another's. They exist only to carry this host's A2A endpoint to each login's other devices and read theirs back for `parslee` peer discovery and peer trust (fleet work keeps one shared budget for all of them); knowledge, transcripts, config and leases stay on the primary subsystem. `auth.remove_account` and `auth.logout` drop the affected login's subsystem and rebuild trust before replying. Every login's key is derived from the same `PARSLEE_SYNC_PASSPHRASE`; a device that used a different one simply does not appear. `setup_failed` marks a login whose subsystem could not be opened (a locked keychain, a full disk, the relay down); it is retried at most every five minutes. The login list is otherwise re-read when the credential-authority generation changes, and at most every five minutes when it has not — the hint is best-effort, and a sign-in change whose hint could not be published looks unchanged — so a login removed outside the daemon stops being trusted even then: on the first `sync.pump` once five minutes have passed since the last unprompted (fallback) listing attempt, provided that listing succeeds (a failed listing drops other logins' trust at once; it withdraws the boot login's devices too, until a later listing shows that login still held, unless a listing showed that login held under the same credential-authority generation less than ten minutes earlier, so one failed listing keeps them and the next consecutive one withdraws them; a newer published generation refuses that allowance, and a tolerated failure withdraws them on the first `sync.pump` with no listing due once those ten minutes pass, or on any after fifteen (and the next peer-trust rebuild after fifteen minutes drops them even when no `sync.pump` reaches the listing); a successful listing without the boot login, `auth.logout` and `auth.remove_account` withdraw at once, and the next fallback listing waits another five minutes). A listing prompted by a generation change or a `setup_failed` retry does not reset that clock unless it fails, and a generation change can prompt an earlier listing; a prompted listing that fails restarts that five-minute clock, so a failing credential store is not re-read on every pump — though a pending `setup_failed` retry runs on its own five-minute clock and can still prompt a listing, and a newer nonzero generation still lists at once. Absent with one login, so that reply is unchanged. After the pull, the pump also runs one pass of org scope from the owner's other devices (see `lattice.org.status` `from_own_devices`): it announces this device's granter sets when they changed and adopts what the owner's other devices agree on. The reply carries `org_scope_from_devices` (the same shape, with `added` naming orgs adopted on this pump) only when something is adopted, in conflict, or the pass failed (`{error}`); a failed pass never fails the pump.
- When the pull brings the deletion of a chat, the pump also removes this device's readable copies of it: the saved session, its goal, its tool output and its entry in the search of past sessions. This happens with nobody signed in too.

#### `sync.checkpoint`
- **Params**: `{}`
- **Returns**: `{ published: boolean, checkpoint_hash?: string, more?: true, waiting_on?: string[] }`
- `checkpoint_hash` is present only with `published: true`. `more: true` is present only when the relay reported more covered history to collect than this call removed. Call again, or let the next pump continue. It can accompany either value of `published`. `waiting_on` is present only when it is not empty. It lists the active roster devices that have not yet recorded that they open sealed relay checkpoints, and then nothing was published or collected. The call also records its outcome as `relay_checkpoint` in `sync.status`, including the error when it fails.
- Publishes this device's local encrypted checkpoint (the one the pump compacts the personal journal onto) to the relay, sealed under the account's relay checkpoint key (derived from the sync secret, distinct from the key ops are encrypted under) with this device named as publisher, then asks the relay to collect what it no longer needs (car#8761). Returns `{ published: true, checkpoint_hash }` (the relay record's address) only when all of these hold: the relay answers `GET {scope}/capabilities` with `sealed_checkpoints`, `gc_by_receipt` and `single_lineage`; every active device on the relay roster has written its own personal-key record saying it opens sealed relay checkpoints; and this device's checkpoint contains the relay's latest one. Otherwise returns `{ published: false }`. The relay's reply to that capabilities request decides this, not the relay's name. As of 2026-12-23, the Parslee relay's code advertises all three for personal sync, plus `durable_recovery`, and Parslee-ai/parslee#2371 records production running that code since 2026-12-16; this was read from the code and that issue, not checked against the live relay. Against a relay that does not advertise the capability, nothing is uploaded or collected and the only request is the capability read; encrypted cold devices replay the retained oplog. Trust is account-level: any device signed in to the account may publish a checkpoint the others accept. The pump makes the same attempt after it compacts, and at most every five minutes otherwise. FFI: `syncCheckpoint` / `sync_checkpoint`.

#### `sync.rebase`
- **Params**: `{}`
- **Returns**: `{ rebased: boolean, base_checkpoint?: string }`
- With no relay checkpoint, returns `{ rebased: false, base_checkpoint: null }`. An encrypted session rebases only onto a checkpoint from a relay that advertises sealed checkpoints, and only one that opens under this login's relay checkpoint key and whose sealed frontier, scopes and publisher match what the relay shows; the checkpoint is kept on disk only in encrypted form. Anything else fails with nothing folded or recorded: a legacy plaintext checkpoint, any checkpoint from a relay without the capability, one sealed under another key, or, on a device that already has a base, one older than that base or one naming a different op at a seq the base holds. The rebase installs the checkpoint without pulling; the next pump pulls the tail. A keyless local store refuses before relay access. FFI: `syncRebase` / `sync_rebase`.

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
- The **executor dispatch fence** at the point of effect (B5's deferred exactly-once completion): the durable, fence-independent committed-run oracle read **first** (a run this device can see as committed is refused, whatever the epoch), then the linearizable "am I still epoch N?" read (a stale-epoch zombie is refused). Only `may_dispatch == true` authorizes the external side effect. FFI: `syncFenceCheck` / `sync_fence_check`.
- **Limit:** the check sees only the records this device holds and can read. If another device's `committed` record hasn't arrived, or this device can't open it, the answer can be `proceed` for a run that is already done. No error or field in the reply says so.
- **What to do before an effect that must not happen twice:** don't rely on `proceed` alone. Send `run_id` with the agent's id as the idempotency key if the other service supports one, or check there whether the work is already done. If your client can call them, also call `sync.pump` and then read `pump_health` in `sync.status`: a `state` other than `ready` means records may be missing or unreadable. `ready` doesn't prove that every record is here: a removed device's unreadable records, for example, aren't counted.


{% endraw %}
