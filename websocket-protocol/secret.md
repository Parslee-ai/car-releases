{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### secret

#### `secret.put`
- **Params**: `{ service?: string, key: string, value?: string, sync_with_my_devices?: boolean }`
- **Returns**: success indicator
- A successful personal-sync mutation includes `sync_queued: true`.
- Uses the OS keychain (Keychain on macOS, Credential Manager on Windows, Secret Service on Linux). On a Linux machine with no Secret Service, it keeps one owner-only file per key under `~/.car/secrets/` (directory `0700`, files `0600`); a key file with wider permissions is refused with the fix `chmod 600 <file>`.
- For `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, and `OPENROUTER_API_KEY` under
  service `car`, an operator can set `sync_with_my_devices: true` to opt in
  a key while personal sync is enabled. Supply `value` to store a new key,
  or omit it to opt in the value already stored locally. Later edits in
  CarHost Secrets for a synced key also sync. Each copy is encrypted to the
  recipient device before it enters the encrypted personal journal. CAR uses
  the active account’s current Parslee device directory for each pass. A
  newly enrolled CAR may wait for another enrolled CAR to send its copy.
  The native CLI exposes the same operation as
  `car secrets put NAME --sync-with-my-devices`, with the new value on stdin
  or with empty input to share a locally stored key.
- `car keys set`, `car keys remove`, and the regular `car secrets put` and
  `car secrets delete` commands send every key to the local daemon when it is
  reachable, so the value lands in the store the daemon reads (car#9769).
  With no reachable daemon the CLI stores the key itself and exits non-zero
  if it cannot read the value back. A provider key already selected for sync
  keeps syncing through these edits. A local projection of a previously
  synced provider key requires the daemon before a terminal write or deletion
  can proceed.
- `key: "openrouter"` is a convenience alias for `OPENROUTER_API_KEY` on put/get/delete/status. Values are never returned by list/status; changing this pasted slot supersedes any pending OpenRouter OAuth flow but never deletes the separate OAuth credential. A synced change counts too: storing or opting in the key with `sync_with_my_devices`, a later edit of a synced key, and a copy received from another enrolled CAR. Each publishes a new OpenRouter `authority_generation`, and a `secret.put` or `secret.delete` reply includes it, as for a local paste.
- The exact daemon-owned OAuth slot (`service: "car"`, `key: "OPENROUTER_OAUTH_API_KEY"`) is reserved on the generic surface: `secret.put`, `secret.get`, and `secret.delete` fail with `reserved_private_secret`. Use `openrouter.auth_start` / `openrouter.disconnect`; status/list remain metadata-only and never return its value. The authenticated local-operator broker described below is an internal exception so the CLI's own provider resolver can load this credential.
- Host callers may pass `{"include_quota": true}` to `openrouter.status` to fetch the active personal credential’s account-wide OpenRouter free-request counter. The optional `free_quota` object reports `state: "available"` with `used`, `limit`, `remaining` for the current UTC day and `observed_at`, or `credential_unavailable` / `unknown`. The default status call makes no provider request. `car keys openrouter-quota` prints the quota object and returns a nonzero exit status when the count is unavailable. The daemon also schedules a nonblocking refresh at most every 30 seconds while handling automatic text inference eligible for personal remote inference. No credential means no provider request. A successful quota read lets automatic text inference consider CAR’s reviewed free OpenRouter routes for the next minute within the same UTC day. A daemon-managed credential change expires the previous reading and discards any reply still in flight for that revision. CAR rechecks the actual credential and reserves a request before sending. Explicitly named free models can still ask the provider to admit a call, including when the published counter does not apply to that route.
- The same provider request can populate `key_usage` independently of the account-wide counter. It reports `state: "available"`, `observed_at` and optional `usage_credits` and `byok_usage_credits` with any observed `daily`, `weekly`, `monthly` and `lifetime` numbers. These are OpenRouter totals for the active key across clients. BYOK usage is shown separately from the usage total. Missing fields are omitted. `credential_unavailable` and `unknown` are reported independently of `free_quota`.
- `credit_limits` reports `state: "observed"` with `observed_at`, per-key `key_limit`, and optional `effective_budget`, or `credential_unavailable` / `unknown`. The key limit distinguishes `configured` (limit in credits plus remaining credits and reset period when supplied), `not_configured`, and `unknown`. The effective paid budget reports dollar limit, remaining dollars and the provider's reset instant when supplied. These are provider limits. The account's credit balance and CAR spend authorization are separate.
- The Parslee-owned service-`"car"` slots are reserved by the same generic boundary:
  `PARSLEE_ACCESS_TOKEN`, `PARSLEE_REFRESH_TOKEN`,
  `PARSLEE_ACCESS_TOKEN_EXPIRES_AT`, `PARSLEE_API_BASE`,
  `PARSLEE_AUTH_STATE_V2`, `PARSLEE_ACCOUNTS`, every
  `PARSLEE_TOKENS_*` stash key,
  `PARSLEE_ACTIVE_ACCOUNT_ID`, `PARSLEE_AUTH_GENERATION`, and
  `PARSLEE_AUTH_COMPLETION`. Manage them only through `auth.*`; generic
  `secret.put`, `secret.get`, and `secret.delete` return
  `reserved_private_secret`.
- **Credential-destination slots are operator-only** (car#3072). Two service-`"car"` slots choose where CAR sends a credential rather than holding one: `PARSLEE_STUDIO_BASE` (the host `parslee.capabilities` sends the Parslee bearer to) and `PARSLEE_CAR_SYNC_BASE_URL` (the host Parslee sync sends the account bearer to). `secret.put` and `secret.delete` on them fail unless the caller is the operator — a host-role session, or an unbound client of a daemon started without a host token — with an error saying to set it from the CAR app or `car secrets put`. The key and service compare without regard to ASCII case, because Windows reads names that way. Every other slot, and the same names under any other service, is unchanged.

#### `secret.get`
- **Params**: `{ service?: string, key: string, operator_broker?: boolean }`. `operator_broker` is reserved for CAR's local host and CLI clients; external callers should omit it.
- **Returns**: `{ value: string }`
- A connection authenticated as a supervised agent is the credential-read broker path. The daemon derives `agent_id` from `session.auth` (never from params), constructs a `secret.get` tool action carrying the canonical service/key and that identity, and evaluates it through the connection's policy engine before reading. A supervised agent may read only the names its manifest declares in `secrets` (service `car`); any other name, or any other service, returns an error whose JSON message has `code: "not_declared"` and is journaled as a `policy_violation` with `outcome: "not_declared"`. This check runs after the inference-consumer and work-context rules, which are unchanged, and a declaration never widens either. A policy denial returns an error whose JSON message has `code: "policy_denied"`; clients must not fall back to direct storage after any daemon response.
- The native CLI and CarHost use `operator_broker: true` only on a loopback connection authenticated with the owner-only local host-token file (CarHost omits `operator_broker` on remote or `--no-auth` sessions without the host role). The ordinary daemon token is available to loopback dashboard clients and therefore is not sufficient proof of the daemon user's filesystem identity; the cross-host `CAR_AUTH_TOKEN` override is never used for this role. The daemon accepts operator mode only from an authenticated host session with no supervised-agent identity and only while daemon auth is enabled. This allows `car keys`, provider resolution, Parslee auth, and CarHost credential reads to reuse the daemon's already-approved credential-store identity, including their private provider/auth slots, while recording each read in the daemon event log. A supervised agent cannot set this flag to bypass policy, and a `--no-auth` daemon cannot grant it.
- Every broker attempt appends one redacted event. Reads the daemon makes for an agent at spawn (its declared `secrets`) are journaled to `agent-secret-reads.jsonl` beside the peer-message journal with the same fields plus `via: "spawn"`. Supervised events are `action_succeeded` with `outcome: "read"`, `action_failed` with `outcome: "secret_store_error"` (or `"log_record_failed"`, below), or `policy_violation` with `outcome: "policy_denied"`; their data contains `tool`, `service`, `key`, authenticated `agent_id`, and outcome (plus denying policy names). Operator events contain `tool`, `service`, `key`, `caller_role: "operator"`, and outcome. Values and backend error text are never journaled.
- **Recorded before it is handed** (car#3637): a supervised agent is handed a value only after the value's salted fingerprint has been durably written into the record of every run of the agent this daemon holds and has not finished, and, while it holds one, of every other run of the agent whose raw log is still on disk (see `agents.tail_log`, Per-run log files). A process that outlived an earlier daemon and was not adopted holds the agent's token, so it may be the one asking: its own run's record names the value too (car#3677). Otherwise the call fails with `code: "log_record_error"` (journaled as `action_failed` with `outcome: "log_record_failed"`) and nothing is handed over. That includes: this daemon holding no run of the agent (a process that outlived an earlier daemon and is not adopted, or not adopted yet, still holds the agent's token; its record is not this daemon's to write into), a run with no record, a record that cannot be read or parsed right now (it is left as it is), and one the value cannot be written into (it is removed or emptied in place, so no reader, `car feedback` included, takes that run's raw file as holding no value). No other exceptions. On Windows the record is put in place with `MoveFileExW` and `MOVEFILE_WRITE_THROUGH`, which Microsoft documents as not returning until the file is actually moved on the disk. When another handle holds the old record open, so one move cannot replace it, the old record is removed and the new one moved onto the freed name the same way; until it lands the run has no record, which is read as one that names values. A move or removal that fails refuses the value with `log_record_error` (car#4330).
- Environment-keyed resolution still checks a non-empty process environment value before this RPC. Every daemon refusal is terminal but one: a `log_record_error` whose `context.pending_adoption` is `true` (this daemon holds no run of the agent and a run's raw log is on disk, so the asking process may be a survivor of the last daemon not adopted yet) is asked again every 250 ms for up to 30 seconds by a supervised agent's broker, and refused after that (car#3670). A supervised process also fails closed on transport failure; the operator CLI falls back to its existing direct store only when no daemon response arrives within the two-second broker bound. This keeps standalone CLI use working while preventing an answered denial from becoming a local read.
- **A worker** (see [workers](workers.md)) reads the same way, for its declared names only. For a name its orchestrator handed over in `workers.start` `values`, it reads that value, and for any other declared name the store's. The read is journaled as above, in the worker's own folder, with the name and no value. No other agent has a per-agent value: an installed agent reads the one CAR-wide value for each name.
- Host and ordinary authenticated callers that omit `operator_broker` retain the existing generic `secret.get` behavior. Daemon-private slots remain unavailable on that generic path.
- **The Microsoft 365 files sign-in is operator-only** (car#16402). The service-`"car"` slots `CAR_MSGRAPH_FILES_TOKEN` and `CAR_MSGRAPH_FILES_REFRESH` can open the person's own files, so an ordinary caller's `secret.get` on either fails; only a session with the host role reads them. A daemon without a host token has no such session, so nothing reads them there. The key and service are compared the way CAR compares its other reserved names. The daemon still uses the sign-in itself for the files an agent was granted. A coding check that names one of these slots, or one of the daemon-private slots, as its credential is told that it is missing.

#### `secret.delete`
- **Params**: `{ service?: string, key: string }`
- **Returns**: `{ service, key, deleted }`. `deleted` is `false`, with no error, when nothing was stored under that name; earlier versions always answered `true`. Deleting a provider key that syncs between devices answers `deleted: true` and `sync_queued: true` whether or not this machine still held the key.
- The reserved and credential-destination slots under `secret.put` are refused here the same way.
- Deleting a synced provider key from CarHost Secrets queues a deletion for
  the enrolled CARs that applied that key. The native CLI supports
  `car secrets delete NAME --sync-with-my-devices`. Revoke a credential at its
  provider to invalidate copies that a device already received.

#### `secret.status`
- **Params**: `{ service?: string, key: string }`
- **Returns**: status / metadata

#### `secret.available`
- **Params**: `{}`
- **Returns**: `boolean` — whether the OS keychain is reachable

#### `secret.list`
- `synced_provider_keys` lists the names of selected provider keys on this
  account without their values. Use `sync.status` for local catch-up status.
- **Params**: `{}`
- **Returns**: `{ secrets: [{ service: string, key: string, exists: boolean | null }] }`
- Lists the **names** of secrets stored through the FFI/CLI/WS surface — never the values. Backed by the `~/.car/secret_index.json` name index (the OS keychain has no portable enumeration), with each name joined to a live existence check (`exists` is `null` when the backend couldn't be probed). CAR-internal secrets written directly to the keychain (connector OAuth tokens, browser session refs) are deliberately absent. If the index can't be read, the call fails with code `backend` instead of returning an empty list, and CAR leaves the file alone; the secrets themselves are still saved.


{% endraw %}
