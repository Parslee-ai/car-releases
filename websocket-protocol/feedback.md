{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### feedback

The `feedback.*` namespace is CAR's in-app feedback intake (Parslee-ai/car#1137):
compose a redacted diagnostic bundle, preview it, durably spool it, and read the
local outbox, then export or remove a saved report. **All six methods first require the connection to negotiate the
optional `feedback.v1` capability in `server.handshake`**; protocol version
alone is not consent to this surface. They also require the exact current
protocol version (`car-proto::PROTOCOL_VERSION`) and return `-32005` (`protocol
handshake required:`) until that handshake succeeds, because a legacy host has
no consent UI for feedback. They are *not* host-management-gated: any
authenticated client that negotiated the current protocol and `feedback.v1`
may call them. Failures (spool I/O, invalid params, unknown ids, the throttle)
surface as ordinary JSON-RPC errors whose message names the cause.

**Closed world by construction**: no method that composes a bundle accepts a
path parameter, and unknown params are ignored — a client-sent `path` or
`log_tails` field is inert. The one path on this surface is `feedback.export`'s
destination, which only receives a saved bundle and never selects a file to read. The log set is built daemon-side: the supervised
agents' log files, as below (ids read from the `agents.json`
registry manifest — only the `id` field; env maps never enter the bundle) plus
the daemon stderr-tee file (`<CAR_HOME>/logs/car-server.stderr.log`). A client
cannot name a file to include. Each agent contributes the newest file of each stream that is safe to read
(see `agents.tail_log`, Per-run log files): the redacted `.log` of its newest
finished run, which holds no value CAR handed it, or, for the run still
writing, its raw file when CAR knows every value it could hold. The running
daemon includes the raw file of a run it began, or adopted while holding every
value its record names, with the values it holds replaced with `[REDACTED]`
in the log tail and in the dedup line, since no redaction pattern recognizes
them. `car feedback`, and the daemon when no supervisor is running, know no
values, so they include a raw file only when its run record says the run was
handed none. Nothing else is read: not a raw file an earlier daemon left, and
never a withheld file. An agent with no file to include gets a manifest note
saying its logs were left out and why. The compose asks again after
collecting and composes again if the answer changed (the daemon tries three
times, the last with finished runs' redacted logs only), so a run that ended,
or a value handed out, while it ran never puts an unredacted value in the
bundle. A value printed in a form no text match finds (encoded or
transformed) is not redacted by either path.

**Consent semantics (toggles are authoritative)**:

- `include_logs` defaults to false, even with diagnostics enabled. Structured
  diagnostics contain health flags, versions, OS and counts. They exclude
  local paths, session IDs, agent names and free-form errors. To attach recent
  logs, set both flags to true, show the complete redacted preview (including
  overflow), then submit the same inputs with its `preview_id`. A missing or
  mismatched handle refuses the log submission.
- `include_diagnostics: false` (the default) collects **no** log tails, no
  doctor report, and no runtime context — the bundle carries an explicit
  `diagnostics` manifest item noting the exclusion.
- `include_screenshot: false` (the default) drops any supplied
  `screenshot_b64` bytes entirely: no screenshot item exists anywhere in the
  bundle, not even a manifest note. With the toggle on, the host-captured
  JPEG (base64, ≤5MB decoded — the ChatAttachments per-image cap) rides
  `bundle.runtime_context.screenshot` as `{jpeg_b64, byte_len}` and is
  accounted as a `screenshot` manifest item.

A current-protocol session without `feedback.v1` gets the standard `protocol capability mismatch:` refusal and nothing is composed or spooled.

#### `feedback.compose_preview`
- **Params**: `{ description: string, include_screenshot?: boolean = false, include_diagnostics?: boolean = false, include_logs?: boolean = false, screenshot_b64?: string }`
- **Returns**: `{ preview_id: string, bundle: RedactedBundle, manifest }` — `manifest` is the bundle's own manifest echoed top-level for cheap rendering; `preview_id` is an opaque handle to the exact composed bytes
- The consent preview: assembles the exact post-redaction bundle `feedback.submit` would spool — both run the one compose path — and **persists nothing to the spool**. The composed bundle is held in a small in-memory daemon cache (5 entries per CAR home, 10-minute TTL) keyed by `preview_id` and the composing WebSocket session, so another session cannot redeem a leaked handle. `feedback.submit { preview_id }` from the owning session enqueues the PREVIEWED bytes byte-for-byte (the same-bytes consent handoff). A supplied screenshot that fails validation (base64 decode, JPEG SOI/EOI magic, ≤5MB decoded) never aborts: it soft-fails to an omitted manifest item with a why-note. A `feedback.submit` carrying an invalid/expired/foreign-session `preview_id` returns a `PREVIEW_EXPIRED` error instead of silently composing unseen bytes — the host re-previews and asks the user to submit again; only a submit without logs or a `preview_id` composes fresh.

#### `feedback.submit`
- **Params**: the `feedback.compose_preview` params **plus** `{ lane: "authenticated" | "anonymous", org_id?: string, preview_id?: string }` — with a valid `preview_id` the daemon enqueues the stored previewed bundle byte-for-byte; an expired/unknown `preview_id` is a `PREVIEW_EXPIRED` error (re-preview and resubmit); omitting `preview_id` composes fresh only when `include_logs` is false. For the authenticated lane, `org_id` is optional compatibility input and never authority: the daemon derives the organization from its signed-in Parslee session (or, when that session is not loaded yet, names a different org than the caller after an org switch, or the caller sends no `org_id` because it could not confirm the account, from the stored sign-in's `active_org` claim when it is readable — a local read that works offline) and rejects a supplied mismatch.
- **Returns**: `{ submission_id: string, client_submission_id: string, state: { state: "queued" }, source: "local", lane: "authenticated" | "anonymous", sign_in_unconfirmed: boolean }` — `lane` is the lane the report was actually saved on.
- Composes the same bundle and durably enqueues it in the local spool (`<CAR_HOME>/feedback-outbox`), then wakes the upload drain. The identity lane is bound at enqueue — the consent moment — into durable spool state with no rewrite API, so a signed-out submission can never later drain with a bearer: `lane: "authenticated"` requires a signed-in Parslee account with an active organization (the loaded session, else the stored sign-in's `active_org` claim); that daemon-derived id is persisted, and any client-supplied `org_id` must match it. When the daemon cannot confirm any organization for an authenticated submit (no session and no readable stored sign-in, or a caller org that differs from the session while the stored sign-in is unreadable), the report is still saved — on the anonymous lane — and the result says so with `lane: "anonymous"` and `sign_in_unconfirmed: true`; it is never refused for that reason. `org_id` alongside `lane: "anonymous"` is ignored. `client_submission_id` is the immutable idempotency key. A client-side per-install throttle (10 submissions per rolling hour, checked before enqueue) rejects the call with a message naming `retry in <n>s`.

#### `feedback.status`
- **Params**: `{ submission_id?: string, limit?: integer }`
- **Returns**: `{ entries: [SpoolEntryRow], has_more: boolean, staleness: { pending_count, oldest_age_days } | null }` — filtered to the one entry when `submission_id` is given (unknown id → error; `limit` ignored), otherwise the same bounded local rows as `feedback.list` before its server merge: every row is `source: "local"` and no network is touched. Use `feedback.list` for the merged view with server rows. If the selected bundle is corrupt, its durable summary still returns with `description: null` instead of failing the RPC.

#### `feedback.export`
- **Params**: `{ id: string, path: string, replace?: boolean = false }` — `id` is an outbox entry's `submission_id`; `path` must be absolute
- **Returns**: `{ id, path, bytes }`
- Writes the SAVED redacted bundle of that outbox entry to `path` — the bytes `car feedback --export <id> <path>` writes, never a fresh collection of diagnostics. The file is created owner-only: mode `0600` on Unix, and on Windows a protected ACL granting only the current user, set before anything is written, so the file never takes the access of the folder it is saved in. If that ACL cannot be set, the new file is removed and the call fails. An existing file at `path` is refused with an error saying so, unless `replace` is true (the host's save panel has already asked the user); `replace` writes a new file beside it and renames it over `path`, so a failed write never leaves the old file half-overwritten. An unknown `id` is an error (`unknown report id:`), and a relative `path` is refused. A session bound to a supervised agent is refused: this writes a file the caller names.

#### `feedback.remove`
- **Params**: `{ id: string }` — an outbox entry's `submission_id`
- **Returns**: `{ removed: string }` — the id that was deleted
- Deletes that one outbox entry (its saved bundle and state) on the user's request, whatever its state, so a report that cannot send can be cleared. An entry the drain is sending right now is refused (`is being sent right now`): it can be removed once it settles or returns to the queue. An unknown `id` is an error (`unknown report id:`) that touches nothing. A session bound to a supervised agent is refused.

#### `feedback.list`
- **Params**: `{ limit?: integer }`
- **Returns**: `{ entries: [SpoolEntryRow], has_more: boolean, staleness }` — the newest `limit` merged local/server rows, kept in oldest-first order. `limit` defaults to 100 and is clamped to the hard maximum of 200; `has_more` says whether older rows were omitted.

A `SpoolEntryRow` is
`{ id, client_submission_id, state, lane, title, created_at, age_days, source: "local" | "server", note?, hold_reason?, server_status?, server_updated_at? }` for a local row (a local row whose acknowledged server counterpart was found also carries `source: "server"`, `server_status`, `server_updated_at` and a `note` of `server status: <status>`):
`state` is the tagged spool lifecycle object — `{ state: "queued" }`,
`{ state: "sending" }`, `{ state: "acknowledged", server_id }`,
`{ state: "terminal_actionable", reason: "auth_required" | "reconsent_required" | "forbidden" }`
(waits for the user; never retried automatically), or
`{ state: "terminal_rejected", message }` (server 400-class; never retried).
`lane` is `{ lane: "anonymous" }` or `{ lane: "authenticated", org_id }`.
`created_at` is unix seconds at enqueue; `age_days` is whole days since, at
list time. `source` distinguishes local spool rows from server rows: for the
authenticated lane, `feedback.list` merges the signed-in user's rows from
CAR's own Parslee feedback intake (`GET /api/v1/orgs/{orgId}/car-feedback/mine`,
fetched via the Parslee session; any fetch failure degrades to
local-only, never an error) by acknowledged server id — a local row whose
server counterpart advanced shows the server state. Authenticated queued
entries drain to `POST /api/v1/orgs/{orgId}/car-feedback`, through the login
that saved them, only while the anonymous capability probe
(`GET /api/v1/car-feedback/capability`) advertises `authenticatedIntake`.
They also hold while the Parslee session cannot be checked (a rate limit, an
outage, or a failed renewal); they are retried, not marked `auth_required`.
Anonymous entries never drain: this version sends signed-in reports only,
whatever the probe says, and the lane is never rewritten.

A server row (a report filed from another Mac, or one whose local copy was pruned) is
`{ id: <server id>, title, source: "server", state: { state: "acknowledged", server_id }, created_at?, server_status, note: "server status: <status>", updated_at? }`:
`created_at` is the server's creation time (its update time when absent) in unix seconds and is left out when the server sent no readable time. It has no `client_submission_id`, `lane` or `age_days`. The app shows `server_status` as a triage label: New is "Received"; Confirmed, Triaging and NeedsHuman are "In triage"; PrCreated and RevisionRequested are "Fix in progress"; Deployed is "Fixed & deployed"; any other status stays "Received" with its `server status:` note.

`hold_reason` is present on a `queued` or `sending` local row that cannot send
as things stand; `state` stays `queued`, nothing about the entry changes, and
the field is absent on every other row:

- `"anonymous"` — saved on the anonymous lane (signed out, or the sign-in's
  organization could not be confirmed). Signing in later does not send it;
  export is how it reaches anyone.
- `"login_removed"` — saved under a login that is no longer signed in on this
  machine. The drain tries it again if that same account signs in again.
- `"sign_in_required"` — saved under a login that is still on this machine
  but cannot renew without a new sign-in: the stored record has no refresh
  token and nothing unexpired for it. The drain tries it again once that
  account signs in again. A refresh token the issuer has revoked is not
  visible locally, so that case is not marked.
- `"login_unrecorded"` — saved signed in by an older version that did not
  record which login saved it. The drain never guesses a login, so it stays.

The daemon reads the machine's signed-in logins (a local credential-store
read, no network) only when some pending row was saved under one. When they
cannot be read, or an environment bearer stands in for them, no row is
marked `login_removed` or `sign_in_required`. `note?` is set only on server rows, as `server status: <status>`. The
drain's upload-time omission notes ride the `message` of a
`terminal_rejected` state instead; for successful uploads, omissions surface
at submit time in the manifest/UI warning, not as a persisted row note.
`staleness` is non-null when any pending entry that can still send (no
`hold_reason`) has waited 2 days or more; held entries are never counted.


{% endraw %}
