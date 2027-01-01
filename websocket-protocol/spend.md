{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### spend

Spend on model calls made through CAR, read from CAR's one spend meter
(`car-registry/src/spend.rs`; design: `docs/proposals/spend-caps.md`). Every
key the meter knows is counted by the calls it made: an agent, a worker, a
label (charged by its workers' calls), the operator (daemon-token and host
sessions), CAR's own background work (`car:<purpose>`), a declarative agent
run inside the daemon, or an outside credential. Only calls routed through
CAR are counted: a call made around it (`claude -p`, an agent's own provider
key, in-process FFI inference, or `agents.invoke_external`, which starts an
installed agentic CLI that calls its provider with its own credentials) is not
seen by the meter, is not counted here, and is not stopped by a cap.

**Caps.** An agent's bundle may declare caps, an amount per calendar period:
`[spend] caps = [ { usd = 2, per = "hour" }, { usd = 10, per = "month" } ]`
(the rules are in `docs/agent-bundle-spec.md`, "`[spend]`"). CAR caps that
agent's spend on model calls made through CAR: before each such call leaves
CAR it is admitted against the agent's caps, and at a cap it is refused with
the error below. No cap declared means no cap: an agent without a `[spend]`
table has no bundle cap; owner and class limits still apply. Periods are calendar hours, days and
months in the server's zone (`zone` below). A call already in flight finishes
and counts in full, in the period it was admitted in, so one call may overshoot
a cap. Local models count $0 and never reach a cap. Caps change only by
installing a new version of the bundle (`agents.install`); `agents.upsert`
refuses a non-empty `spend_caps` field (an absent, null or empty one, as an
`agents.list` row of an uncapped agent carries, is accepted and the installed
caps are kept). A refusal sends nothing to the provider and
costs nothing, and the agent's process is not stopped, restarted or paused:
its next call after the period resets goes through by itself. A capped
orchestrator's `[spend]` caps cap its own calls. Its workers' calls are capped
by its `[workers.spend] caps` (car#4339; the rules are in
`docs/agent-bundle-spec.md`): every worker call is also charged to the
orchestrator's workers total, key `workers:<orchestrator>`, an aggregate that is
never a payer and is left out of `spend.costs` `total`, and each call is
admitted against those caps on that total. A worker refused there gets the
shared refusal (`cap: "shared"`, below). Its `[workers.spend] per_label` caps
(car#4407) cap each value of a label key on its own: every worker call is
already charged to each label the worker carries, key
`label:<orchestrator>/label-<hmac>`, and a call is also admitted against the
caps on each label key the orchestrator caps, on that label's key. A worker of
a label at its cap gets the shared refusal, and workers of the orchestrator's
other labels keep being admitted. A label key that cannot be established (the
label secret or the label's folder cannot be read) refuses the worker's paid
calls rather than dropping the cap.

**Asking the owner** (car#3407). The first time an agent is refused at its own cap in a period, CAR opens one owner-facing `HostApprovalRequest` for that agent and period, id `spend-cap:<principal>:<per>:<reset unix seconds>`, with one option, `acknowledge`. Its text names the agent, the cap, the spend and the reset time, and says how to raise the cap: install a version of the bundle with a larger `[spend]` cap, since caps change only that way. Further refusals in the period open no more requests, and neither does one after a daemon restart: once the request is open, a marker under the meter's `spend/cap-approvals/` records the period. A request that could not be opened leaves no marker, so the next refusal asks again. Nothing resumes until the cap is raised or the period resets. An orchestrator's `[workers.spend]` cap asks the same way, once per orchestrator and period whichever worker reached it: the id is `spend-cap:workers:<orchestrator>:<per>:<reset>`, the request's `agent_id` is the orchestrator, and its text says to install a version of the orchestrator's bundle with a larger `[workers.spend]` cap (car#4339). A `[workers.spend] per_label` cap asks once per label and period: the id is `spend-cap:label:<orchestrator>/label-<hmac>:<per>:<reset>`, which names no label value, the `agent_id` is the orchestrator, and the text says to install a version of the orchestrator's bundle with a larger `per_label` cap (car#4407). Any other shared cap below a worker tree's root asks nothing, as it names no amount. A declarative agent's own `spend_caps` (`declagents.md`, `declagents.get`; car#4340) ask the same way, id `spend-cap:declarative:<id>:<per>:<reset>`, `agent_id` the agent's id, and the text says to save the agent with a larger spend cap, since caps are part of its definition.

**The refusal, error `-32018`.** Every refusal is a JSON-RPC error with
`code: -32018`, the exact text below as `message`, and a stable
`error.data.reason`:

| `data.reason` | `message` | When | `data` |
|---|---|---|---|
| `budget_reached` | `budget reached until 3:00 PM EDT`; when the reset falls on a later local date, `budget reached until 12:00 AM EST on Dec 1` | a cap that applies to the caller is reached. With several reached at once, the one that resets latest is named, so a retry time read from it is right | `{ reason, cap: { usd, per }, holding: "agent", spent_usd, resets_at, zone }` — `resets_at` is RFC3339 in the server's zone. Below the root of a worker tree a shared cap gives only `{ reason, cap: "shared", resets_at, zone }`, naming no amount (the shared case is wired by the workers design; the shape is fixed now) |
| `price_unknown` | `price unknown for <model>; this agent has a spend cap`; for a model the price list does price but whose price yields no estimate for this call (a voice stream, whose length is not known when it opens), `the cost of this call to <model> cannot be estimated before it is sent; this agent has a spend cap` | a caller with a bundle cap or an owner-set owner/class cap pins a remote model that has no list price and whose provider reports no cost, or whose call cannot be estimated. A router-chosen candidate refused this way is skipped for the next candidate instead, on `infer` and `infer_stream` alike, and leaves no refusal record; only the refusal the caller receives (a pinned model, or a request no other candidate could serve) is recorded | `{ reason, model }` |
| `unpriced_call_in_flight` | `<model> is priced only when a call finishes, and this agent already has one such call running; this agent has a spend cap, so it may make one at a time` | a capped caller asks for a second call to a remote model with no list price whose provider reports the cost (OpenRouter), while its first is still running. Skipped and recorded exactly as `price_unknown` is | `{ reason, model }` |
| `spend_unrecordable` | `spend could not be recorded` | the meter could not write the ledger row for a capped caller; an uncapped caller's call goes through and `heal.status`'s `spend_meter` names the cause. While another process holds the agents manifest, or taking the agents over fails, a daemon that is waiting to manage the agents refuses the paid calls of agents and workers with this reason, because it can't read their caps. A call that names no model goes to the next local or subscription model instead, when there is one. The message says which it is, and `heal.status`'s `spend_meter` reports it. Everyone else's calls are admitted as usual | `{ reason }` |

Where it arrives: as the JSON-RPC error of `infer`, of `infer_stream` (before
the stream opens), or of whichever method's model call was refused. In the
Node package it is an `Error` whose `name` is `SpendRefusedError`, with
`code`, `message` and `data`, plus `reason`, `cap`, `resetsAt` and `zone`
copied out of `data`; in Python it is `car_runtime.SpendRefusedError`, a
subclass of `DaemonRpcError`, with `code`, `message`, `data`, `reason`,
`cap`, `resets_at` and `zone`. Over MCP (`assistant_start` / `assistant_poll`)
the run's document carries `status: "spend_refused"` and
`refusal: { code: -32018, reason, message, data }`, and the poll reports
`status: "error"`. In CAR's own assistant loop (`car do`, chat) the turn ends
with the refusal message as its final text (the `done` frame), its outcome
status is `spend_refused`, and the loop makes no further model call that
turn.

What a refusal writes: a `model_call_refused` event (`EventKind::ModelCallRefused`,
data `{ agent: "agent:<id>", cause, reason, message?, model, cap: { usd, per },
holding, spent_usd, resets_at, zone }`, no metrics, because nothing was
spent) in the session's journal and in the principal's call ledger, so
`events.query { agent }` reads it from any owner connection; when the session
has a current run, a `{ record: "model_call_refused", … }` record (see
`runs.trace.event` in [runs](runs.md#runs)), one step of a run that
continued, never a failed run; and one more on `refused_calls` for the
principal's day and period.

**Prices.** A capped agent's admission holds the call's estimate (input
tokens plus `max_tokens`, at the list price) in flight against the caps,
which is what bounds a burst of parallel calls to one overshoot, so the price
list matters here. A remote model with no list price has no estimate. When
its provider reports the cost of each call (OpenRouter's `usage.cost`), a
capped agent may still use it, one call at a time (owner decision,
2026-10-26): while one such call is running for the agent, a second is
refused `unpriced_call_in_flight` and nothing is sent; calls to priced models
are not held up by it. The provider's figure is charged when the call
finishes. If the call ends with no figure but the provider named the
generation, CAR looks the figure up afterwards, however the call ended (a
success, an error, a cancelled or broken stream, a candidate the router fell
back from), and the agent's next such call stays refused until that figure
is applied to the call, or the lookup gives up, at most 11 minutes later; so the next call is admitted against a total that includes this one.
If no figure ever arrives, the call settles as any unpriced call does: cost
unknown, counted $0 against the cap and as a call that was not priced
(`unpriced_calls`). A period's total is at most the cap, plus one priced
overshoot, plus the one unpriced call in flight, plus whatever the calls with
no figure cost.

**Accepted gap: a cap cannot stop spending on a model whose provider never
reports the cost** (owner decision, 2026-10-26). A capped agent's
provider-priced call that ends with no figure stays at $0 against its cap,
and the agent may keep making such calls, one at a time. `unpriced_calls` in
`spend.status` (each period, and the day history) counts them: it is how an
owner sees spending a cap did not count.

A remote model with no list price whose provider reports nothing is refused
`price_unknown` when a bundle cap or an owner-set owner/class cap applies.
The automatic $300 owner ceiling alone preserves admission for such models:
missing cost counts $0 and one `unpriced_calls` on the caller, owner and class
keys, and later calls continue. Provider-priced models still use the
one-at-a-time slot under that default ceiling. The slot lives in the daemon's
memory, and a restart ends every call it had in flight. ElevenLabs Scribe
(speech to text) is priced in the built-in catalog at $0.22 per hour of audio. ElevenLabs text to speech
(`eleven-flash-v2.5`) is unpriced (it is credit-based per plan, with no single
list price), and so are the `parslee/*` models (`parslee/fast`,
`parslee/reasoning`, `parslee/advisor`): with a bundle cap or an owner-set
owner/class cap, a call to any of them is refused `price_unknown` until the
price list has them. Under only the automatic ceiling, it goes through with
its cost unknown, counted as a call that was not priced. A call that ends after it was sent but before its answer was read
(a stream the caller dropped or that broke off, a call the caller abandoned
or whose deadline elapsed, a request that timed out or was reset after it
was sent, a 200 whose body could not be read) is charged,
for a capped agent, its admission estimate: the
input it sent plus the `max_tokens` ceiling, at the list price, unless the
provider's own figure arrived. Most providers send output usage only in the
last chunk, so this is the upper bound that keeps the cap from under-counting
the output already generated. An uncapped agent's such stream settles on its
input tokens only, as before (PR 3).

#### `spend.status`
- **Params**: `{ agent }` — `agent` is required for host and operator sessions (a bare agent id, `invoice-bot`). A session bound to a supervised agent, or an outside credential's session, may omit it or name itself; naming any other id is refused `-32003` with `data.reason: "not_your_agent"`, and the refusal is recorded in that principal's own refusal rows. A host or operator session that omits it gets an invalid-params error, "spend.status requires `agent` on a host or operator session".
- **Role**: `operator` in the generated role table (the handler guards inside `spend_rpc`), and on the agent-usable list and Linux's walled-agent list, so every supervised agent may call it for itself. A principal reads its own spend and caps; no method an agent's credential can reach writes caps or spend.
- **Returns**: `{ agent, zone, zone_label, capped, periods: { hour, day, month }, declared, at_budget, caps_from_version, cap_history, meter }`.
  - `zone` is the IANA zone the periods are computed in, the server's; `zone_label` its current abbreviation (`EDT`).
  - `capped` is `true` when the agent's installed bundle declares at least one cap.
  - `periods.<hour|day|month>`: `{ start, resets_at, spent_usd, calls, unpriced_calls, refused_calls, cap_usd, left_usd, at_budget }`. `start` and `resets_at` are RFC3339 in `zone`. `spent_usd` is the period's spend rounded **up** to the cent from the meter's micro-dollars; `left_usd` is `max(0, cap - spent)` rounded down to the cent, and `null` with `cap_usd` when no cap is declared for that period. `calls` counts the period's admitted calls, `unpriced_calls` those nobody could price plus local-model calls, `refused_calls` the refusals. The three periods are returned for an uncapped agent too, so its figures are visible. The figures are the meter's own sums and equal the sum of the agent's ledger rows.
  - `declared`: the caps as written in the bundle, `[ { usd, per } ]`, the amount printed as declared (`2`, not `2.0`); `[]` for an uncapped agent.
  - `at_budget`: `null`, or `{ cap: { usd, per }, holding: "agent", resets_at, zone }` while a cap is reached. It is derived from the meter and the agent's current caps on every read (settled spend plus the estimates in flight has reached a cap, as the next admission would find it), never remembered: it holds across a daemon restart, and a new install that raises the cap clears it at once.
  - `caps_from_version`: the bundle version that declared the current caps, or `null`.
  - `cap_history`: every install that changed the caps, oldest first, `[ { at, version, by: "owner", from: [ { usd, per } ], to: [ { usd, per } ] } ]` (`at` is RFC3339 UTC). Read from `<CAR_HOME>/spend/agents/<id>.history.jsonl`.
  - `meter`: `{ healthy, last_error, clock, zone, zone_source }`, the same health `spend.costs` and `heal.status` report. An unknown agent id reads zeros, `capped: false` and an empty history; nothing is created.
- CLI: `car spend <agent> [--json]` prints this. Inside a supervised agent's own environment (`CAR_AGENT_TOKEN` set) `car spend` with no agent prints the agent's own.

For an exact run, `car spend <principal> --run <id> [--json]` reads metered
calls already linked to that run in the principal's durable call ledger.
Calls for other runs and ambiguous external reports are excluded from the
totals. The JSON view includes the underlying attribution and cost-source fields.

A successful generation receipt can include `data.routing_reason` in JSON. It records the model selection explanation from dispatch. If a fallback served the call, the receipt identifies it as a fallback alongside the recorded hops. The text report shows up to eight model selections or fallbacks. Older receipts and calls with no selection evidence omit the reason.

A receipt for a serving fallback includes `data.route_fallbacks` in JSON. The array preserves the order of the models CAR passed over, their classified reasons, and retry or local admission evidence when available. Older receipts and calls without recorded hops omit this field. The macOS agent settings and dashboard run cost views can expand up to eight recent model receipts with recorded routing, usage and price evidence. When an individual receipt includes `data.parslee_settlement`, these views also show its confirmed pool debit or no-debit, unconfirmed debit, or missing settlement report. Confirmed settlement includes a note when the gateway based its debit on estimated usage.

#### `spend.records`
- **Params**: `{ key?: string, limit?: number }`. `key` is a meter key id; it defaults to the worker's own, `worker:<handle>`. It may also name a key the worker's calls are charged to (`workers:<orchestrator>`, or one of its label keys), which reads the same records, because a worker's labels never change. Any other key (another worker's, an agent's, `operator`, …) is refused `-32003` with `data.reason: "not_your_agent"`, and the refusal is recorded in the worker's own `workers/<handle>/refusals.jsonl`. `limit` keeps the newest N, a positive integer.
- **Returns**: `{ worker, key, count, events }`. `events` are the worker's own call-ledger rows, newest first, in the same shape `events.query { agent }` returns (`inference_metered` and `model_call_refused` events whose `data.agent` is `worker:<handle>`). Only the worker's own ledger is read: a label or fleet key never reads another worker's calls.
- **Who may call it**: a worker's own session (`session.auth { agent_id: <handle>, token }`), and nobody else (`-32003`, `not_a_worker`). It is on the worker gate's list; `events.query` and `events.cost_by_agent`, which read any principal's ledger for the host, are not. An agent, credential or host session reads a principal's records with `events.query { agent }`.
- **Role**: `agent` in the generated role table: the handler reads `session.agent_id` and refuses every session that is not the worker itself, so it is on `reviewed_ungated_methods.txt`.

#### `spend.costs`
- **Params**: `{ include_receipt_costs?: boolean }` (default false).
- **Role**: `operator`. A session bound to a supervised agent gets the refusal every operator-only method gives it (`-32003`, `data.reason: "operator_required"`, "`spend.costs` is not available to a supervised agent …"); an outside credential's session is refused `-32003` with `data.reason: "car_wide_not_allowed"`, and that refusal is recorded in the credential's own refusal rows: a principal reads its own spend with `spend.status`, never everyone's.
- **Returns**: `{ zone, rows: [ { agent, kind, today_usd, last_7_days_usd, this_month_usd, calls, tokens_in, tokens_out, cost_not_reported_calls, usage, cache, capped, at_budget } ], total: { today_usd, last_7_days_usd, this_month_usd }, at_budget: [ { agent, cap, holding, resets_at, zone } ], external_invocation_usage?, meter: { healthy, last_error, clock, zone_source, prices: { refreshed_at, last_refresh_error, stale } } }`
  - `zone`: the IANA zone the periods are computed in, the server's (`America/New_York`).
  - `rows`: one per key that holds spend, sorted by key id. `agent` is the key's full id, so rows of every kind are unambiguous: `agent:<id>`, `worker:wk_<ULID>`, `label:<orchestrator>/label-<key>`, `operator`, `car:<purpose>`, `declarative:<id>`, `credential:<id>`, `owner:<id>`, `class:<owner>/<class>`. `kind` is `agent | worker | label | operator | car | declarative | credential | owner | class`.
  - `today_usd` is today's spend in `zone`; `last_7_days_usd` the last seven calendar days in `zone`, today included; `this_month_usd` the open month period, which is the same figure the key's own `spend.status` shows, so the two agree to the cent. All three are dollars rounded **up** to the cent from the meter's micro-dollars: a key that spent $0.00001 shows `0.01`, never `0`.
  - `calls`, `tokens_in`, `tokens_out` and `cost_not_reported_calls` count this month's calls. `cost_not_reported_calls` are calls nobody could price (no provider figure, no catalog price) plus calls to a local model; they count in `calls` and add nothing to the dollar figures, so a key whose every call this month was local shows calls with no spend rather than a false $0 of priced work.
  - `cache` reports monthly `read_input_tokens`, `creation_input_tokens`, and `recorded_calls`. The two token sums are nullable and cover positive counts actually recorded. `recorded_calls` counts calls with a recorded positive cache read or creation count. The current usage payload represents absent and explicit zero counts the same way. Cached input already contributes to `tokens_in`.
  - `reasoning` in each row and the payer-only total reports `{ tokens, recorded_calls }` for the open month. These tokens are already included in output usage. `tokens` is null without observations, and a reported zero counts toward coverage.
  - `usage` separates monthly `local_calls`, `subscription_calls`, `unpriced_calls`, and `calls_without_recorded_cost_source`. Older aggregate records may lack source classification. Those calls still count toward totals and are shown as source missing. An unpriced call can also be missing a recorded source. Subscription seat runs outside the spend meter are outside this view.
  - `capped` is `true` for an agent whose installed bundle declares caps, else `false`. `at_budget` on a row is `null`, or `{ cap: { usd, per }, holding, resets_at, zone }` while one of that agent's caps is reached, derived as `spend.status` derives it.
  - `total`: the three periods summed over payer rows, excluding `label`, `owner`, and `class` aggregates. Those aggregates repeat their payers' calls, so leaving them out counts every call once. The sum is taken in micro-dollars and rounded up once, so it can sit a cent or so under the sum of the rounded rows.
  - When Parslee-managed inference reports settlement, payer rows and the payer-only total include `parslee_settlement` for the open month. `confirmed_pool_tokens` sums applied debits and includes explicit zero-debit receipts. It is null when only unconfirmed receipts exist. The corresponding counters are `debited_calls`, `no_debit_calls`, `unconfirmed_calls`, `not_reported_calls`, and `estimated_usage_calls`. The missing-telemetry count covers calls where CAR recorded a successful managed gateway completion without usable settlement evidence. Older receipts may have no settlement classification. The estimate counter describes the model usage used by the provider for a confirmed settlement. This figure is denominated in Parslee's organization pool tokens. The dollar fields and the budget meter retain their existing meaning.

  - When `include_receipt_costs` is true, payer rows and the total include `monthly_receipt_costs`. It reports the latest provider dollar figures and estimates for calls without a provider figure. Priced receipts without source attribution appear in `unattributed_counted_usd`. A known zero stays zero. An amount with no observations is null. The receipt-backed `call_routes` counters are mutually exclusive: `on_device`, `subscription`, `verified_free` (verified zero-price OpenRouter), `hosted_api` (known provider or catalog price), and `unclassified` (insufficient route evidence or a missing receipt). Historical calls outside CAR's spend meter remain outside these counters. `state` is partial if a ledger is unreadable or `receipt_calls` differs from `meter_calls`. Payer receipts are counted once. The month follows admission in the meter calendar. `total.monthly_model_usage` uses the same receipts and groups calls, input and output tokens, recorded cache counts, and dollar provenance by the model identity stored on each call. A missing model identity is null. Missing receipts are covered by the parent `monthly_receipt_costs` coverage counts. The displayed budget total still includes any higher amount retained by the meter after a lower provider report.
  - When `include_receipt_costs` is true, `external_invocation_usage` reports retained Claude Code and Codex invocations from the daemon audit. The month follows completion in the server zone. Per-adapter token sums include a count of the invocations that supplied each field and distinguish a recorded zero from unavailable data. The API-equivalent estimates remain independent of the spend ledger. Audit retention, the read byte limit and unreadable rows can limit coverage.
  - `at_budget`: every principal currently at a cap, `[ { agent: "agent:<id>", cap, holding, resets_at, zone } ]`; `[]` when none is.
  - `meter.healthy` is `true` while `last_error` is `null`; a meter that could not record a charge reports `false` with the error. `clock` is `synchronized | held_until_synchronized | adopted_unsynchronized` (the meter's own clock after a reboot). `zone_source` is `TZ | system | utc_fallback`: whether `zone` came from `$TZ`, from the system, or from neither, in which case periods use UTC. `prices` is `{ refreshed_at: null, last_refresh_error: null, stale: [] }` until the price refresh arrives.
- CLI: `car spend --all [--json]` prints this as a table with spend, call counts, the usage breakdown, a total line with labels left out, and the zone and meter health or, with `--json`, the result as is. `car ls` shows "at budget until <resets_at>" in the status note of an agent whose `agents.list` row has `budget: "at_budget"`.

The CLI can add a read-only capacity snapshot and monthly receipt breakdown with `car spend --all --capacity [--json]`. It reads daemon inference slots, the local model memory policy, fleet inventory, subscription usage, and the personal OpenRouter quota and key credit usage through their existing interfaces. The OpenRouter section shows the personal key's credit cap and the effective paid budget when supplied. The key totals can include calls from other clients and are shown separately from CAR receipts. The command identifies stale subscription and paid budget windows and reports incomplete fleet inventories as unknown. An unavailable provider or an older daemon does not prevent the spend report. Failed capacity requests appear in `capacity.read_failures` in JSON, with a method name and a stable reason such as `timed_out`. The text report shows the method and recovery guidance. A successful reply containing unavailable or stale telemetry retains its provider state. Fleet machine load comes from the fleet sampler. Each row reports `machine_load_state` as `observed`, `stale`, or `unavailable` using the load sample time. JSON retains the last reported load for stale rows. Provider quota for fleet cloud routes is reported as unknown. The local machine entry uses [machine.capacity](machine.md#machinecapacity) for measured available RAM, memory pressure and contention reasons. Its sample timestamp distinguishes stale or unavailable readings from current measurements. Measured available memory and the configured model load ceiling are separate values. The `local_admission_memory` section shows the running daemon's resident and teardown charges, active reservations, and unused room under its active host model ceiling. An older daemon leaves this section unavailable.

Provider usage and CAR receipts cover different activity. Use receipt totals for calls made through CAR. Use provider readings for the account, key, or organization pool named by the corresponding interface.

| Inference route | Capacity and usage CAR can report | Where coverage ends |
|---|---|---|
| On-device and fleet-local models | Daemon inference slots, configured model memory ceiling, and measured memory pressure or contention when available. Fresh peers report their sampled machine load. Run receipts record local execution and token counts. | Capacity is per host. A stale or missing peer sample leaves current peer load unknown. |
| Claude Code and Codex subscriptions | Enrolled account quota windows and reset times when reported. Native Claude Code uses the latest eligible event from a signed-in run and expires it after five minutes or its reported reset. Native Codex can query its App Server for quota windows, included usage and any account token history that the protocol supplies. | Native readings apply to the local sign-in. CAR only sees receipt usage for retained invocations it supervised. Missing account-wide meters or reset times remain unknown. See [accounts.usage](accounts.md#accountsusage). |
| Personal OpenRouter | The provider's account-wide daily counter for free requests, with its UTC reset. The active key may also report credit use, BYOK use, a key credit limit, and an effective paid budget. CAR receipts keep provider-reported call charges separate from catalog estimates. | The daily counter gives no per-minute headroom. Key usage can include other clients. An unavailable key or reading leaves provider capacity unknown. See [OpenRouter status](secret.md#secretput). |
| Parslee-managed inference | The active organization's token-pool balance and any cumulative counters or overage estimate provided by [parslee.inference_usage](../websocket-protocol.md#parsleeinference_usage). A CAR receipt carries the pool debit when the gateway confirms it. | The pool covers organization activity, including calls outside CAR. The balance does not identify a single call's debit or establish a provider rate-limit window. |
| Other metered API providers | CAR receipts carry usage and charges when the serving provider reports them. A catalog price can supply an estimate. | This snapshot has no generic account quota, capacity reset, or spend feed for those providers. Fleet cloud quota is unknown. |


#### `spend.limits`
- **Params**: `{}`
- **Role**: `host`.
- **Returns**: `{ default_owner: "local", default_monthly_usd: 300, class_default, limits: { caps, assignments, warned_months, delivered_warnings, events }, periods }`. `caps` maps owner/class meter keys to monthly dollar amounts; `assignments` maps payer keys to `{owner,class}`. `periods` maps aggregate keys to the existing hour/day/month status objects. Audit events carry cap changes (`by: "owner"`), refused changes, class assignments, and monthly warnings.
- CLI: `car spend --limits [--url ws://127.0.0.1:<port>/]` uses the host credential and prints this JSON view. Node/Python: `HostClient.spendLimits(paramsJson)` / `HostClient.spend_limits(params_json)`.

#### `spend.set_limit`
- **Params**: `{ owner?: string, class?: string, usd?: number, shadow_average_usd?: number, unit?: string, remove?: boolean }`. `owner` defaults to `local`. Supply `usd`, or supply a class with `shadow_average_usd`; the latter stores twice the supplied average as the cap. Explicit dollar limits may be zero. The shadow average must be positive. Both use the existing spend amount range.
- **Role**: `host`, with no agent binding. Agent, credential, and ordinary daemon-token sessions are refused and recorded. This applies to every change, including a raise by Grace.
- **Returns**: the `spend.limits` view after the change. A missing class sets the owner's monthly ceiling; a class sets that class's monthly cap under that owner. An unset class cap means ceiling only; no shadow-run history or average is invented.
- **A managed unit's limit**: `{ unit, usd }` sets a monthly limit on one lifecycle unit, `{ unit, remove: true }` removes it; neither takes `class` or `shadow_average_usd`. Only a `native:claude` unit can have one, because Claude Code is the only outside tool CAR runs in a unit that says what a run cost. Every other unit is refused with the reason. CAR counts the `total_cost_usd` Claude Code reports, which is Claude Code's own estimate at API prices, also on a subscription. It is kept under the meter key `unit:<id>` and is not part of `spend.costs` or of the owner and class limits. The turn that reaches the limit finishes; the next one is held before it starts (see [lifecycle](lifecycle.md#lifecycle)). When Claude Code reported no cost for the last turn, CAR can't check the limit and holds the next turn until a person resumes the unit. If a resumed session reports a cumulative cost after a missing report, CAR counts the difference only when the missing turn and the new turn belong to the same billing month. Across months the new turn's cost stays unknown and its reported total becomes the baseline for later turns. A turn that was stopped on purpose doesn't hold the unit; its cost stays unknown, so the month's figure is a lower bound. The limit guards against overspending. It is not a security barrier against an agent with full access to your account. Changing or removing the limit checks a held unit again at once.
- Node/Python: `HostClient.spendSetLimit(paramsJson)` / `HostClient.spend_set_limit(params_json)`.

#### `spend.assign_class`
- **Params**: `{ principal: string, owner?: string, class: string }`. `principal` is the full payer key, such as `agent:invoice-bot`. Owner/class IDs are nonempty filename components, without separators, NUL, `.` or `..`, at most 255 bytes.
- **Role**: `host`, with no agent binding; unauthorized assignments are refused and recorded.
- **Returns**: the `spend.limits` view. The assignment applies to subsequent calls; already admitted calls keep their recorded keys. Unassigned principals charge owner `local`, class `unclassified`. Each call may supply `decision_class` to select its decision-ledger class instead of this fallback. The owner remains host-controlled.
- Node/Python: `HostClient.spendAssignClass(paramsJson)` / `HostClient.spend_assign_class(params_json)`.

**Call classification.** Supply `decision_class?: string` at the top level of a model-calling RPC, such as `infer` or `infer_stream`. MCP assistant starts and coder discussions retain their declared decision class across their spawned model work. It names the same class as the decision ledger, never a class inferred from the tool. The host-assigned owner cannot be overridden by a call.

**Who asked.** CAR's assistant answering a peer message sends `requested_by_message?: string` (the message id) on each model call its turn makes (`infer` and `embed` from `car do --serve`). The daemon reads it on any spend-scoped method. It files the sender it delivered that message from, to that same agent, as `requested_by` on the call's spend ledger rows; the caller still pays. An id the daemon did not deliver to the caller is ignored.

**Which login a chat's calls run as.** CAR's assistant serving a chat sends `requested_by_chat?: string` (the chat's `session_id` from `agent.chat`) on each model call its turn makes (`infer` and `embed`). The daemon reads it on any spend-scoped method. It runs the call as the Parslee login it bound to that chat's conversation when `agents.chat` first created it, on every later turn, over any connection and after a daemon restart, whatever account or organization is active by then. The binding is recorded once, as one line of `chat-logins.jsonl` under the CAR state root (the conversation id, the agent, and the account, organization and Parslee address; no secret). Once that account is removed the call is refused with the signed-out credential error; it never moves to another login. An id the daemon did not route to the calling agent is ignored, and the call runs as the active login.

**Owner/class paid limits.** Each paid admission adds `owner:<id>` and `class:<owner>/<class>` to the existing meter row. Aggregate keys use the same replay, clock, and period arithmetic as agent keys; they are excluded from `spend.costs.total` to prevent double counting. The default owner ceiling is $300 per calendar month. The check includes the new call's estimate, along with settled spend and existing reservations, before provider dispatch. A request that cannot fit is refused without sending it, with the existing `-32018 budget_reached` shape and `holding: "owner:<id>"` or `"class:<id>"`. The refusal ledger's keys retain both owner and class. Only bundle caps and explicitly stored owner/class caps require a known price; explicitly setting the owner ceiling to $300 also enables that rule. Provider-priced models without a list price are admitted one call at a time under either default or owner-set caps; missing reported cost counts $0 and one `unpriced_calls`, an accepted gap described above. The default ceiling alone also admits true Unknown models, preserving existing workers; their missing cost is counted the same way. Provider corrections can raise a settled charge above its estimate; that spend is kept and subsequent paid calls are refused. Local and exact `subscription` catalog rows bypass paid caps and never charge owner/class keys. Seat-pool CLI calls do not enter the paid meter.

At 80% of settled monthly spend, CAR durably reserves one warning for that owner/month in the meter's `spend/limits.json`, then opens an owner-facing `HostApprovalRequest` with one option, `acknowledge`, and month, spend, and ceiling in its text. The existing approval fanout handles paired iMessage/Slack delivery. A stable approval ID and persisted month prevent repeat requests; pending delivery is retried by the spend minute tick. `spend_gate::warn_owner` uses the existing `host.request_approval` need path. The warning is journaled as a `state_changed` event with `data.alert` in `spend/alerts.jsonl`; host `metrics.alerts` adds `monthly_spend_warning` rows from the durable warning events, including after reconnection. Acknowledging does not raise a limit. Cap changes have a pre-application entry in the existing decision ledger and a completed dispatch after application; an interrupted operation remains visibly pending or dispatched. Refused changes are also decision-ledger entries. Query them with host `ledger.list`.

#### `spend.changed` (server → client notification)
- A `host.event` with `kind: "spend.changed"` on the `host.subscribe` stream (see [host](host.md#host)): `{ kind: "spend.changed", agent_id, payload: { agent: "agent:<id>", at_budget, periods } }`. `agent_id` is the bare id for an agent; `payload.agent` is the meter key; `at_budget` is `null` or `{ cap, holding, resets_at, zone }`; `periods` is `spend.status`'s `periods` object (`hour`, `day`, `month`, each `{ start, resets_at, spent_usd, calls, unpriced_calls, refused_calls, cap_usd, left_usd, at_budget }`).
- Published when a principal enters "at budget" (on the refusal that reached the cap) and when the meter's minute tick clears it after the period resets, so a dashboard shows and removes "At budget" without reloading, within a minute of the reset. A principal refused at a cap its own key does not hold is published under the key whose cap was reached, and cleared under that key: a worker refused at its orchestrator's `[workers.spend]` total names `workers:<orchestrator>`, one refused at a `per_label` cap names that label's `label:<orchestrator>/label-<hmac>`, and a worker, the operator, an outside credential or CAR's own work refused at an owner or class limit names `owner:<owner>` or that class's key. An agent or declarative agent is published under its own key at every cap. A session bound to a supervised agent receives only its own.

{% endraw %}
