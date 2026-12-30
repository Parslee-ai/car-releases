{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### telemetry

The `telemetry.*` namespace holds the owner's controls for execution-data
collection (`car.experience/1`, see [telemetry](../telemetry.md)). These are the
same controls `car telemetry` runs, served by the same code
(`car_parslee::experience_controls`), so CarHost settings and the CLI never
disagree. **Every method is host-only:** a session bound to a supervised agent
is refused, because the methods change or reveal the owner's collected data.
Failures (an unknown tier, source or key, a missing run, an unreachable Parslee)
come back as ordinary JSON-RPC errors whose message names the cause. A result
field named `parslee` or `parslee_note` reports the remote half of a call. When
the device is not signed in, or Parslee does not offer the endpoint yet, it says
so and only this machine changed.

#### `telemetry.status`
- **Params**: `{}`
- **Returns**: `{ enabled: boolean, tier_max: "structure" | "conversation" | "repository", updated_by, updated_at, synced_at, pending_push: boolean, damaged: boolean, damage: string | null, env_override: string | null, org_policies, outbox: { episodes, pending_batches, pending_bytes, sent_batches, sent_bytes }, parslee_markup: { fraction, standard_fraction?, participant_rate: boolean, as_of } | null }`
- Reads the setting, where it came from and what is queued on this machine. Touches no network. `parslee_markup` is the markup in the Parslee price list this daemon fetched most recently (for example `fraction: 0.10` and `standard_fraction: 0.25` for a participating organization), or null until it has fetched one. When `damaged` is true the settings file could not be read, and collection stays off until `telemetry.set` with `enabled` writes the file again. Syncing with Parslee doesn't replace it.

#### `telemetry.set`
- **Params**: `{ enabled?: boolean, tier?: "structure" | "conversation" | "repository" }`, with at least one field
- **Returns**: `{ enabled: boolean, tier_max, deleted_unsent: boolean, parslee: string | null }`
- Changes the setting on this machine and pushes it to Parslee, so it follows the person to every device. If the settings file can't be read, a call without `enabled` is refused and the file is left alone; a call with `enabled` replaces it, using the `structure` tier unless `tier` is given. Turning collection off also deletes everything this machine has not sent (`deleted_unsent: true`). To delete what was already sent, call `telemetry.delete` with `all: true`.

#### `telemetry.preview`
- **Params**: `{ batch_id?: string, sent?: boolean = false }`
- **Returns**: without `batch_id`, `{ sent: boolean, batches: [{ batch_id, experience_id, bytes }] }`. With `batch_id`, `{ batch_id, bytes, batch }`, where `batch` is the batch exactly as it would be uploaded.
- Lists the batches waiting to be sent (or, with `sent: true`, the sent batches still kept for 30 days), after sealing any finished runs. Pass `batch_id` to read one batch. Batches are already scrubbed: what this returns is what Parslee receives.

#### `telemetry.delete`
- **Params**: `{ experience_id?: string, all?: boolean = false, local_only?: boolean = false }`. Give exactly one of `experience_id` or `all: true`.
- **Returns**: `{ deleted_local: true, parslee: string | null }`
- Deletes one run or everything on this machine, then, unless `local_only`, asks Parslee to delete the same. Data already used in published model weights cannot be removed from them, and the `parslee` note says so.

#### `telemetry.export`
- **Params**: `{}`
- **Returns**: `{ export }`, everything Parslee holds from this person: the parsed JSON body, or the raw text when the body is not JSON.

#### `telemetry.stats`
- **Params**: `{ local_coding?: boolean, coding_account?: string }`
- With `coding_account` the operator host requests one held login by account ID. This cannot be combined with `local_coding`. CAR resolves the original authority, checks the account before and after the read, and returns only `{ parslee: { coding } }` for a matching account. The optional `coding.usage` array contains conversation counters, separate from `coding.mine` delivery receipts. `usage_truncated` and `usage_conflicts` indicate partial history. Conversation counts never imply delivery or price.
- With `local_coding: true` the host reads only local persisted deliveries as `{sessions: [{work_context, comparison}]}`. Each comparison carries a hashed key, harness, outcome, start and end times in Unix seconds, charge basis, incremental USD micros and Parslee pool tokens. Missing charges are null. This mode omits task text, session IDs, paths and raw receipts. The ordinary response follows. Its `parslee.coding`, when available, includes the authenticated account's recent history and thresholded shared results.
- **Returns**: `{ local: { episodes, pending_batches, pending_bytes, sent_batches, sent_bytes }, parslee: object | null, parslee_note: string | null }`
- What this person has contributed, on this machine and as Parslee counts it.

#### `telemetry.rate`
- **Params**: `{ experience_id: string, up: boolean, reasons?: ["wrong" | "unsafe" | "slow" | "unfinished" | "great"] }`. `experience_id` may be `"last"` for the most recently started run.
- **Returns**: `{ experience_id: string, up: boolean }`
- Records the person's rating as a `rating` outcome (`judged` strength) on the run, and seals it into a follow-up batch. An unknown reason is refused.

#### `telemetry.outcome`
- **Params**: `{ key: string, source: string, passed?: boolean, strength?: "self_reported" | "inferred" | "judged" | "verified" = "verified", producer?: string = "daemon", detail?: object }`
- **Returns**: `{ key: string, runs: [string] }`, the canonical key and the runs it reached.
- Attaches an outcome that arrived after its runs ended to every run linked to `key`. Use it for a merge, a CI result, a swarm acceptance or a verify-merged receipt. `key` is `commit:<sha>`, `branch:<repo>#<branch>`, `pr:<repo>#<n>` or `id:<name>=<value>`, where `<repo>` is `host/owner/name` (the worktree path when there is no remote). A run links its join ids when it starts, and the commit and branch it leaves when it ends. `source` is an outcome source: `pull_request`, `ci`, `verify_merged`, `swarm_accept`, `collab_goal`, `board`, `ledger`, `durability`, `approval`, `rating`, `implicit`, `goal_evaluated`, `contract_check` or `run_status`. The index of keys stays on this device; a run that was pruned (30 days after its last batch was sent) can no longer be reached.

#### `telemetry.sync`
- **Params**: `{}`
- **Returns**: `{ setting, org_policies, sealed, uploaded, pending, deleted_local, upload_note }`
- Syncs the setting and organization policies with Parslee and uploads queued batches now, within the daily upload budget, instead of waiting for the daemon's hourly pass.

{% endraw %}
