{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### inference (additional)

The authenticated personal built-in assistant's fixed collaboration transport may add
`collaboration_context: { api_base, account_id, organization_id }` to `infer`.
The daemon validates this complete tuple against the currently held certificate
before assigning trusted inference ownership. `GenerateRequest.work_context`
remains serde-skipped: serialized clients and model arguments cannot set it.
Scoped calls reject personal `context_query`, do not inject or learn from the
connection's personal memory/chat history, and partition inference caches by the
validated context. The private governed turn supplies its own context memory.
The registry, connection binding, declared models and custom method scopes do
not change; a missing/replaced context fails instead of falling back.

When organization admission is temporarily unavailable before an `infer`
dispatch, the daemon returns `-32603` with `error.data.reason` set to
`infer_organization_admission_busy`, `dispatched: false`, and `retry_after_secs`
set to the issuer's delay in seconds or null. A bound `car do` run waits up to
five minutes for admission on that same connection and tells the person it is waiting. A missing marker, an
unknown delivery outcome or a denial stops this retry.

The CLI assistant preserves `error.data.parslee_sign_in` through both a
supervised agent's scoped inference consumer and an organization-bound
foreground run. `signed_out` and `expired` retain their distinct typed reasons;
as in the top-level error contract, an unknown string means `expired`, while a
missing, null or non-string field is not a sign-in marker. Provider refusals,
missing API keys and transport failures do not request a Parslee sign-in based
on their message text. This does not change routing, consumer grants or the
JSON-RPC error shape.

**Borrowed from your other Mac.** When a buffered `infer` names a local model
(`model` or `model_id`) that this device's admission refuses for lack of
memory, CAR asks the owner's other devices instead of failing: one that has
the model's weights on its disk, room for it and is not overloaded serves it,
preferring one with the model already loaded, then a Thunderbolt link. The
result then carries `served_by: { device, link: "thunderbolt" | "lan" | "parslee_relay",
attempt_id?, coordinated_here?, sentence }`, for example "Using Maximum Effort's GPU over Thunderbolt.". The
request and answer are sealed end to end, the serving Mac runs it local-only
from weights already on its disk (it never downloads, never calls a paid
route and never borrows again), and it stays awake until the request ends.
When no device can serve it, the error is the local refusal followed by why
each device declined. A model this device has never registered (model
registrations do not sync between devices) is borrowed the same way when
another own device holds and admits it, but only over direct links
(Thunderbolt or the network, never the Parslee relay), so a mistyped id
still fails in seconds with "model not found" followed by why no device
could serve it (car#10349). A request pinned to a local model whose weights are not on this Mac yet is first offered to an own device that holds them and has room, over direct links, before this Mac starts downloading them; when none takes it, the download goes ahead as before (car#10562). Only the owner's own devices take part (see
`car/fleetInfer` in the fleet reference). `infer_stream` borrows the same way; a borrowed stream delivers the answer as one `text` event and one `usage` event rather than token by token, and its result carries `served_by` too. When no single device can hold the model, CAR splits it across this Mac and the owner's other Macs that hold the same weights and are joined to it by a Thunderbolt cable (never over Wi-Fi), each holding a share of the layers under its own allocation; `served_by.sentence` then reads, for example, "Split across this Mac and Maximum Effort over Thunderbolt." (see `car/fleetSplitRank`). A Mac whose live memory just refused the whole model takes part with the room it reports, even when its fixed budget would hold the model. A Mac whose own disk lacks the weights, or that has no row for the model, cannot be a member of that ring. It asks the own Mac with the largest model budget among those holding the weights to coordinate the split instead, over a direct link, and `served_by.sentence` reads, for example, "Maximum Effort split it across your Macs, reached over Thunderbolt." (car#10388). `coordinated_here: true` marks a split this Mac coordinated; it is absent for an answer another Mac served or coordinated. A refusal from a split names the Mac it came from. When the Macs together cannot hold the model, the refusal also names the memory each Mac offered the split right now: a Mac offers the smaller of its allocation and its free memory less a reserve, so apps and builds in use lower it. A split stays loaded on its Macs for up to ten minutes after its last request, so the next request reuses it. When local inference is refused for memory, CAR tries to stop splits this Mac coordinates that have no request running and have been idle for at least 30 seconds. When the only such split was used less than 30 seconds ago, the request waits out the rest of that window and then stops it, instead of being refused for memory the split still holds. CAR retries local inference once before borrowing only if every Mac in at least one split confirms shutdown. An incomplete shutdown takes that split out of reuse. CAR logs the reason and retries cleanup on later memory refusals until the lease expires. Check the affected Mac and its Thunderbolt connection or wait for the lease to expire. CAR can also choose a Thunderbolt cluster when recent comparable requests predict it will finish sooner than the best measured eligible whole-device route. A ready cluster is checked before reuse. Starting a cold cluster requires measurements for the same signed devices, links, model snapshot and layer assignment, and the estimate includes startup. CAR can reuse that measured layout if it still fits, including when one of its devices has since gained enough headroom to run the model whole. The estimate includes request-size-adjusted model time and observed time outside the backend, such as transfer and relay delivery. When multiple connections reach the same authorized device, CAR keeps separately verified Thunderbolt and LAN routes and can choose either from recent completion evidence. A relay with comparable evidence is verified before submission. A connection failure before delivery permits another route. An uncertain dispatch stops fallback until its outcome can be confirmed. Without comparable measurements, CAR uses the whole-device ranking and builds a new ring only if no individual route can serve the model. A model family MLX cannot split is refused with that reason.

For a buffered `infer` call, pass `explain_route: true` to include the
optional `routing_reason` in the result when the daemon recorded the
selection of the model that answered. A result obtained by fallback uses
the existing typed `fallback_from` hops and local last-resort indicator. OpenRouter rate-limited hops can include `rate_limit_source` and `retry_at`.
When OpenRouter includes provider details in its usage response, CAR adds
`usage.openrouter` to the inference receipt. It can contain `provider`,
`is_byok` (whether a caller-supplied upstream key served the request), and
`upstream_inference_cost_usd`. Missing fields are omitted. The upstream cost
is OpenRouter's figure for inference at that provider and can differ from an
upstream invoice. The OpenRouter charge remains in `usage.reported_cost_usd`.
For a 429 from an exact reviewed free route without a provider retry time, CAR
sets a 30-second cooldown for that endpoint, model, and credential. This blocks
repeat dispatch to that route while another eligible route can be tried.
When available, `routing_exclusions` lists up to eight distinct
`{ lane, reason, until }` records from automatic routing before dispatch.
Reasons include `rate_limited`, `circuit_open`, `openrouter_quota_unobserved`,
`openrouter_quota_exhausted`, `openrouter_local_minute_limit`,
`openrouter_free_price_unverified`, and `local_capacity_blocked`. `until` is a Unix timestamp for the end
of the cooldown or quota window, or null if unavailable. CAR's local minute
window paces automatic reviewed free routes after 20 recorded dispatches for
the current credential in 60 seconds. This process-local guard is independent
of the provider's daily counter and cannot see activity from other clients.
Only the currently observed key and credential source can admit a request.
The process tracks reservations and dispatches by key fingerprint. Returning
to a key through another credential source preserves its daily balance and
rolling minute. A late cancellation or dispatch settles against its original
key even while another key is active. After midnight UTC, pending requests
still count against the key's newly observed allowance. Dispatch spends
one request and cancellation releases the hold. Requests sent before the
reset leave the new daily balance intact. A refresh discards past-day
entries after their minute window clears and pending reservations settle.
After a transient HTTP response, an automatically selected free route must
qualify again before another POST. CAR checks the price, original credential
and remaining requests after backoff. A connection retry before the provider
receives a request uses the existing reservation.
CAR checks the exact reviewed free route's public text prices separately from
the account quota. The router skips it when there are no advertised endpoints,
a price is nonzero or unknown, or the check is unavailable or more than five
minutes old. CAR starts a background price refresh on demand, at most once per
minute. An unpinned cloud-eligible request with a configured OpenRouter key
can wait up to 750 ms for current quota and pricing before choosing a route.
Explicit latency-first, quality-first, and high-stakes requests skip the wait.
If the evidence is still missing at that point, CAR skips automatic free
routes. An explicit pin can still ask OpenRouter to admit the request.
`car models openrouter-zero-cost --json` can also report public
`zero_price_provider_selectors` for standard text models. CAR only lists
selectors whose matching published endpoints all name the exact model and
advertise zero rates. This is public pricing evidence. Accounts with their
own provider credentials can incur separate provider charges.
Automatic text routing compares the routes it can reach right now: on-device
models, a direct OpenRouter key, a Parslee session, and other configured
providers. It tries the routes that add no charge first, in the order
`car do` uses: an on-device model, then a free route (a reviewed free
OpenRouter route or one listed at $0), then an included subscription. Among
several of one kind it takes the one that scores best. A no-charge route has to
be good enough for the work, against a fixed bar and not against the strongest
model signed in: graded quality of at least 0.70 for ordinary text, or 0.80 for
code, reasoning and long analysis. A lower grade is also enough when it is
within 0.08 of both the paid route that would otherwise answer and the best
no-charge route on offer. A request that keeps its
text in `messages` is judged by the hardest thing asked in them, counting only
messages marked `from_person` when there are any. A model whose weights are not
installed is never chosen under these rules, and is left out of the fallbacks
when one of them is. When no paid route is on offer it is left out altogether
while a ready model fits the request and scores at least 0.25. CAR can still
choose to download a model when no ready model does both, when quality comes
first, or when a paid route is on offer and no no-charge route is chosen under
these rules, which includes speed-first work and text that has to be shortened
to fit. A model that is not installed and has no record
of good answers does not compete with a trusted paid route. An on-device or free route also needs a
measured score (a judged benchmark, or two grades on that kind of task), and
for latency-sensitive work an average answer of at most 30 seconds. When no
no-charge route is good enough and a charge is allowed, CAR picks the
paid route with the lowest estimated cost among those within 0.08 of the
top-scored route's quality and at most twice its latency (1.25 times, and at
most 4,000 ms, for latency-sensitive work). A route with no price is never
counted as the cheapest. When a paid route omits a cache-read or cache-write
rate, comparison prices those cached tokens at the route's input rate instead
of $0. Without a direct OpenRouter key, the free
OpenRouter routes are unreachable, so a Parslee `parslee/openrouter/*` route
is billed by Parslee and is never treated as free.
A route whose catalog or `models.json` row prices input and output at exactly
$0, with no nonzero cache or prompt-size rate, gets the same preference even
when its id has no `:free` suffix. A missing price is unknown, not $0, so a
route without a price never qualifies. CAR sends an OpenRouter route of this
kind with a zero `max_price` provider limit, so OpenRouter refuses the request
instead of serving it at a price. For any other provider, the $0 is the
catalog's statement and nothing on the provider side enforces it.
For simple text prompts without tools or images and with sparse live evidence, CAR can use two distinct
basic text benchmark cases run against the exact model within the past seven
days. The benchmark can still qualify the route after live grades arrive
if the observed grades and latency meet the same thresholds and the route
has no recorded task failures. The benchmark's mean latency must stay within
the same 30-second limit for latency-sensitive work.
Run `car models benchmark --models <exact-id> --cases basic_exact,basic_extract_color`
to publish measurements. The running daemon refreshes exact-model text evidence on
demand, at most once every five seconds. Requests with tools or images follow
the same order. Requests that prioritize quality or latency explicitly, are
high stakes, or need context compaction do not. The preview reports
`paid_fallback_requires_authorization` for routes the zero-cost chain would
otherwise use after an error. With a configured OpenRouter key, the same
preference can choose a good enough local or subscription route when quota,
provider cooldown, or absent price evidence excludes the OpenRouter free route.
A paid route can still be requested explicitly under the existing spend controls.
When CAR counts both passes from a retry with reasoning off, the optional
`reasoning_recovery` explains which pass supplied the response. The two model
calls can share one user request. `car infer --explain` presents this
information on stderr.

**Binary decisions through `infer`**

Use non-streaming `infer` with the `binary_decisions` required capability and a
JSON string in `prompt`. Include text `state` and 1–12 `noul` questions with
string instructions and explicit `true` and `false` criteria. The complete
prompt is limited to 16 KiB. For example, the prompt string may contain:

```json
{"state":"The customer says the parcel arrived.","questions":{"arrived":{"type":"noul","instructions":"Did the customer report that it arrived?","criteria":{"true":"They say it arrived.","false":"They do not say it arrived."}}}}
```

Use `intent: { "require": ["binary_decisions"] }` to let CAR select a compatible
model, or pin `openrouter/respan/span-01-lite-20260925` by `model_id`. CAR
checks the published model snapshot and exact provider prices before dispatch,
sets the provider's price cap to $0, and disables provider fallback. If the
provider still returns a non-zero charge, BYOK charge, or non-zero upstream
cost, CAR invalidates its price cache, records the reported usage, and refuses
the response. The result
contains the typed JSON response in `text`, with model identity, latency and
usage in the normal inference result. Each answer has a `decision` Boolean.
Hosted answers also retain the provider's `noul` probability and report a
null `decision` when it is exactly 0.5. An installed on-device text model can
serve as the fallback when OpenRouter credentials, pricing, or capacity are
unavailable. Local answers identify `decision_source` as `on_device` and omit
probabilities. An `on_device_only` request sends no state to OpenRouter. A
provider content refusal ends the request. This standard route does not use
the `:free` chat counter. Ordinary chat and `classify` use their existing routes.

#### `rerank`
- **Params**: full `RerankRequest` JSON: `{ query, documents: [...], model?, top_n?, instruction? }`
- **Returns**: `{ ranked: [{index, score, document}, ...], model_used }`
- Rerank candidate documents against a query using a cross-encoder.

#### `transcribe`
- **Params**: full `TranscribeRequest` JSON: `{ audio_path?, audio_b64?, model?, language?, prompt?, timestamps? }`
- **Returns**: transcription result JSON
- **Sandbox-crossing escape hatch** (closes [Parslee-ai/car-releases#31](https://github.com/Parslee-ai/car-releases/issues/31)): pass `audio_b64` (standard base64 of the audio bytes) instead of `audio_path` when the caller can't share a filesystem view with the daemon — typical for an unsandboxed WS client talking to a sandboxed daemon. The server decodes to a tempfile (auto-cleaned on response), then runs transcribe normally. `audio_b64` wins if both are set.
- **Filesystem caveat** (when using `audio_path`): the path is interpreted on the daemon's filesystem, not the caller's.

#### `synthesize`
- **Params**: full `SynthesizeRequest` JSON. Optional WS-only field: `return_b64: bool` (default false).
- **Returns**: synthesis result JSON `{ audio_path, media_type, ..., audio_b64? }`. The `audio_b64` field is included when `return_b64: true` is set OR when `output_path` was omitted (typical sandbox-crossing case where the caller has no shared path to pick).
- Same filesystem caveat as `transcribe` for `output_path` and `reference_audio_path` when supplied.
- Closes [Parslee-ai/car-releases#31](https://github.com/Parslee-ai/car-releases/issues/31) on the synthesize side.

#### `search`
- **Params**: `{ query: string, max_results?: number }` (`max_results` clamped to 1–20, default 5).
- **Returns**: `{ query, source, results: [{ title, url, snippet, score, published_date? }] }`, where `source` is `"parslee"`, `"tavily"`, or `"duckduckgo"`. Each `title` and `snippet` carries no control or invisible format characters; a `title` is at most 300 characters and a `snippet` at most 1,000.
- **Backend resolution** (daemon-side, from its environment): a signed-in Parslee session (`PARSLEE_ACCESS_TOKEN`) → Parslee's hosted search (`/api/v1/orgs/{org}/search`); else `TAVILY_API_KEY` (env or keychain) → Tavily direct; else the keyless DuckDuckGo fallback (zero-config, lower quality). No params control the backend — it's environment-resolved.
- Results cached ~60s; rate-limited 10/min (per the `search` ToolSchema).
- **DuckDuckGo pacing**: DuckDuckGo throttles by address, so the daemon asks it with a form POST and spaces its requests to it at least 2.5 s apart (shared with Parslee Core's `web_search` in the same process). Pacing and back-off are per process: another CAR process on the machine keeps its own, and neither survives a restart; one search waits and requests for at most 60 s; and after DuckDuckGo throttles a request it is not asked again for 60 s. A throttled search (HTTP 202, 403 or 429, or its challenge page), a search inside that window, and one whose turn would come after its 60 s return an error saying so, never an empty `results` list. DuckDuckGo's own ad links (paths under `duckduckgo.com/y.js`) are not returned as results.

#### `web_fetch`
- **Params**: `{ url: string }`.
- **Returns**: `{ url, status, content_type, title?, text }` — `url` is the final URL after redirects; `text` is extracted readable text (HTML reduced to title + visible text, one line per content block, a block nested in another counted once, scripts/styles dropped; non-HTML returned as sent). `title` and `text` carry no control or invisible format characters, and `title` is at most 300 characters.
- Only the first 8 MiB of the response body are read, and of an HTML page only the first 128 KiB are parsed; the `text` of a longer page is of that part and ends in `…[truncated]…`.
- Keyless (plain HTTP GET). Cached ~300s; rate-limited 20/min. Companion to `search`.

#### `speech.prepare`
- **Params**: `null`
- **Returns**: managed speech runtime root path as JSON string — the same root
  `speech.health` / `car speech doctor` report, on every platform.
- Provisions the managed `mlx-audio` runtime (a `uv` venv + pip install, so the
  first call on a fresh machine can take minutes). Idempotent: a no-op once the
  runtime is ready.
- The returned path is **not** a success signal. On Apple Silicon the managed
  runtime is a fallback behind the native MLX backends, so a bootstrap that
  can't run (no `uv`, no usable Python) is logged and the root is still
  returned; everywhere else it is the only local speech path and the call
  errors. Read `speech.health.runtime.installed` for the real state
  (Parslee-ai/car#649).

#### `models.route`
- The preview uses the daemon's current routing and observed OpenRouter quota. A live inference route can claim a circuit-breaker probe. Automatic free inference reserves quota at dispatch. The CLI labels a preview from its own process when the daemon is unreachable.
- `car models route --workload background --json "Summarize the report"` previews a background request. The CLI reports the requested class as `workload`. Existing intent and session restrictions still apply.
- When policy or intent changes the workload used for adaptive scoring, the decision's `reason` names the requested class, effective class and cause. For example, an intent with `high_stakes` set makes a background request use quality scoring. This does not grant permission to spend.
- The response includes `requested_workload` to acknowledge the requested class. Clients must reject a mismatch or a missing acknowledgement for a non-interactive preview. Older daemons can only confirm the default interactive behavior.
- **Params**: `{ prompt: string, workload?: "interactive" | "batch" | "background", intent?: IntentHint }` (omitting workload selects interactive). `intent` is an
  optional routing hint; notably `exclude_models: string[]` ("any capable
  model that is NOT one of these") for adversarial-reviewer separation so a
  model never grades its own work (car#358). Each entry may be a catalog
  `model_id` **or** a `model_name` — the two differ for most models, and
  `model_name` is what a result reports as the model it used, so the identifier
  you have in hand always works (car#889). Exclusion is soft — if it leaves
  no candidate it is dropped rather than failing. `on_device_only: true`
  routes only to models CAR runs on this machine and returns no route when
  none is left (see `IntentHint` in the top-level reference).
  `never_download: true` routes only to models usable without a download (a
  local model must already be installed) and returns no route when none is
  left. Absent `intent` routes exactly as before.
- **Returns**: route decision JSON for the adaptive router —
  `{ model_id, model_name, task, complexity, reason, strategy,
  predicted_quality, fallbacks: string[], context_length, needs_compaction,
  candidates: RouteCandidate[], price_preview?, routing_exclusions? }`. `fallbacks` is the ordered retry chain
  (in-band models first under outcome-first routing). `candidates` is the
  advisory ranking: every scored model the router considered, each
  `{ model_id, reliability, score, selected, in_band }` — `reliability` is the
  cost-free outcome-derived band key, `score` is the full blended score
  (reliability plus cost/latency/context tie-breakers), `selected` flags the
  chosen model, `in_band` marks models inside the outcome-first reliability band
  (the eligible set). A candidate that outside sources graded through
  `outcomes.record_external_grade` also carries `external_grades: [{ source,
  quality, observations, evidence }]`, the grades pooled into its
  `reliability` for the routed task (`source` is the stored key, `agent:<id>/<name>`
  for a supervised agent's report; `evidence` is `observations` capped at 8,
  or `0` for a source not updated in 90 days, before the per-reporter and total
  caps); the field is absent otherwise. An unselected verified free route also
  carries `free_route_loss_reason` (a plain-English reason why it lost
  selection, such as missing graded task observations or a missing/stale
  basic-text benchmark) and, when gathering basic-text benchmark evidence could
  make it eligible, `benchmark_refresh_command` (the `car models benchmark`
  command a person can run; previews never run generation automatically). Lets a UI/operator see *why* a model won and what the
  alternatives cost in reliability terms. Empty on explicit-model and
  cold-start/error paths where no ranking occurred. The FFI `route_model()`
  (NAPI/PyO3) returns this same JSON as a string and takes an optional
  `intentJson` / `intent_json` carrying the same `IntentHint`.
- `routing_exclusions` reports the same bounded availability evidence as `infer` with `explain_route`. Each row contains the skipped catalog lane, the reason, and the reset or cooldown end in Unix seconds when known. Reviewed OpenRouter free lanes can be skipped for a missing credential, an unverified endpoint, unavailable quota evidence, or exhaustion. Automatic preferred free lanes use the same quota checks. A preview does not reserve a request or initiate a provider quota read.
- `price_preview` describes the selected route from the same catalog snapshot. Its `kind` is `on_device`, `subscription`, `open_router_free`, `catalog`, `provider_reports`, or `unknown`. An exact reviewed OpenRouter free route includes its observed automatic-routing `quota` state. Catalog pricing includes base token rates and any prompt-size tiers. For a direct `openrouter/*` route, the rates come from OpenRouter's public `/models` list when CAR fetched it in the last five minutes, and `openrouter_as_of` gives the fetch time. Without a current fetch, or for a row whose listed price is missing or malformed, the rates are CAR's catalog rates and `openrouter_as_of` is omitted. A fetch never prices a route at $0 unless OpenRouter lists every charge for it as zero. The reviewed `:free` routes keep their separate per-provider check. For a `parslee/*` route, the rates are the debit prices Parslee publishes at `GET /api/v1/orgs/{orgId}/inference/models`, in dollars with this caller's markup applied (a row still published in pool tokens is converted at the caller's plan, or the highest per-pool-token price in Parslee's public plan list), and `parslee_as_of` gives the as-of time Parslee publishes for that price. `parslee_markup` gives that markup as `{fraction, standard_fraction}`: `fraction` is what this caller pays over provider list cost (`0.1` for an organization that contributes execution data) and `standard_fraction`, when Parslee publishes it, is what a non-participant pays (`0.25`); it is omitted with `parslee_as_of`. CAR fetches them after a Parslee call has resolved the signed-in account, at most every ten minutes, and uses a fetch for an hour. Without a current fetch, or for a row Parslee leaves unpriced, the rates are CAR's catalog rates and `parslee_as_of` is omitted; a Parslee route is never priced at $0. The preview does not grant dispatch authorization. `car models route --json` includes the full decision and the preview source. Text output shows the first five fallback IDs.
- **Where `reliability` and `score` come from.** `reliability` is a quality
  estimate in `[0, 1]`: a per-model *prior* from the catalog, shrunk toward
  the model's observed quality EMA as graded evidence accumulates.
  `score` is that quality blended with cost and latency, plus the
  local-model bonuses. Neither comes from a measurement made at route
  time. The prior is the first rule that applies:
  1. **Published benchmarks** on the catalog row (`public_benchmarks`, today
     `car-judged`), normalized onto one tier scale so a
     benchmark's best-in-class score lands near the top of the measured band
     `[0.40, 0.92]`. A local's self-measured score on a suite no frontier
     model anchors maps into the local band `[0.30, 0.60]` instead.
  2. **A prediction from the Artificial Analysis intelligence index**, for a
     row with no `car-judged` score. OpenRouter's `/models` list, fetched
     with the price check described above, carries the index for many
     models. Each fetch fits a straight line from the index to `car-judged`
     on the builtin catalog rows that have both. Local rows join on their
     Hugging Face repository with the quantization suffix removed. Remote
     rows join on their id, with `4-5` read as `4.5`, `openai-codex/` as
     `openai/`, and a date suffix dropped. The line is used only when it
     covers at least five distinct models, its Pearson r is at least `0.5`,
     and the 2.5th percentile of a fixed-seed bootstrap of r is above zero.
     The 2026-12-06 list against the current catalog gives 8 models,
     r = 0.85 and `car-judged ≈ 0.538 + 0.00803 × index`. The predicted score then goes
     through the same normalization as a measured `car-judged` score, so the
     reviewed free Gemma route (index 4, predicted 0.57) gets a prior of
     about `0.70`. A row whose index is null, a fit that does not pass, or no
     fetch in the last five minutes (for example, no OpenRouter key) leaves
     the next rule in place. `car infer --explain` names the index, the
     fit's n and r, and the list's fetch time. When the fit does not pass,
     it shows the index as evidence only.
  3. **Unmeasured curated remote rows**, any provider: a reviewed `frontier`
     tag gives `0.85`, a `balanced` tag `0.72`, an untagged row `0.60`. These
     are tier claims made when the row was curated, not measurements, and
     they stay below the measured ceiling, so a benchmarked frontier model
     still outranks them. Before car-releases#105 the tag priors applied to
     OpenRouter rows only, and every native frontier row (for example
     `openai/gpt-5.6-sol:latest`) sat at `0.60`.
  4. **Community rows** (auto-discovered, unreviewed): `0.48`. A discovered
     row inherits its template's tags, so it never takes a tag prior.
  5. **Local models without a benchmark**: a size proxy from `0.30` (0.6B) to
     `0.60` (30B+), capped below the measured band.

  The EMA is the model's quality average that graded outcomes move, kept
  per task once the model has task-level history. It enters with confidence `e / (e + 4)`, where `e = n + 2g` (`n` benchmark
  cases behind a `benchmark_priors.json` entry, `g` graded live outcomes).
  External grades join the same shrinkage as a second observed mean: with `x`
  external cases (capped at 8 per source, 8 per reporter and 16 in all) at
  mean `q`, the target is
  `((n + 2g) * ema + x * q) / e` and `e = n + 2g + x`.
  With no evidence, `reliability` is exactly the prior: a model with no
  history is never pulled toward a neutral `0.5`. Ungraded completions credit
  success counts only and never move the EMA.
- **Reporting graded outcomes from outside the daemon.** Three channels:
  - **Live, per call:** run the call through `infer_tracked` (or
    `infer_tracked_with_request`), keep its `trace_id`, and send
    `outcomes.resolve_pending` with one tuple
    `[trace_id, success, confidence, output]` (operator role). A single
    successful tuple with non-empty `output` records quality `confidence`,
    and a failed one records `(1 - confidence) * 0.3`. The trace must still
    be pending: it stays gradeable for 900 seconds after the call **ended**,
    however long the call ran, and a call still in flight is not swept. A
    report that matches no pending trace is refused with `-32019`
    (`trace_not_pending`) naming the dropped trace ids, instead of being
    counted (see [`outcomes.resolve_pending`](outcomes.md#outcomesresolve_pending)).
  - **A model CAR did not serve:** `outcomes.record_external_grade` with
    `{ model_id, task, quality, n?, source }` (operator role) records a graded
    result that no trace stands behind, such as a head-to-head run outside
    CAR. It is pooled as above, bounded per source, per reporter and in
    total, and listed on the
    candidate's `external_grades` (see
    [`outcomes.record_external_grade`](outcomes.md#outcomesrecord_external_grade)).
  - **Offline, at startup:** a car-bench `BenchmarkResult` JSON
    (`{ model_id, overall_score, cases: [{ category, score }] }`, or an array
    of them) in `<state>/models/benchmark_priors.json`,
    `<state>/benchmark_priors.json`, or the file `CAR_BENCHMARK_PRIORS_PATH`
    names. It is loaded when the daemon starts and seeds the EMA only for a
    model with no recorded calls yet.

#### `models.stats`
- **Params**: `null`
- **Returns**: `{ profiles: ModelStat[] }` where each `ModelStat` is
  `{ model_id, total_calls, success_count, fail_count, success_rate,
  avg_latency_ms, ema_quality }`. `success_rate` is `number | null` — `null`
  until something resolves (never a fabricated 0.5 prior). The FFI
  `model_stats()` (NAPI/PyO3) returns this same JSON as a string.

### inference

Closes [Parslee-ai/car-releases#24](https://github.com/Parslee-ai/car-releases/issues/24). When a model schema declares `source: { type: "delegated", ... }`, CAR routes the request through the registered WebSocket session. The host owns the wire format (Anthropic, OpenAI, Vercel AI SDK, etc.); CAR observes events and stays in the policy / replay path.

#### `inference.register_runner`
- **Params**: `{}`
- **Returns**: `{ registered: true }`
- Marks this WebSocket session as the inference runner host. Idempotent — re-calling overwrites any prior registration. Only one runner can be registered per process.

#### `inference.runner.event`
- **Params**: `{ call_id: string, event: object }`
- **Returns**: `{ emitted: true }`
- **Optional.** A runner that has nothing to stream may go straight to `inference.runner.complete`; see below.
- Called by the runner host for every chunk its provider streams back. `event` must be one of the shapes below — **this list is exhaustive**, and any other shape is rejected with `unrecognised runner event shape`:
  - `{ type: "text", data: string }`
  - `{ type: "tool_start", name: string, index: number, id?: string }`
  - `{ type: "tool_delta", index: number, data: string }`
  - `{ type: "usage", input_tokens: number, output_tokens: number, cache_read_input_tokens?: number, cache_creation_input_tokens?: number }`
    CAR books the runner's reported `output_tokens` as the turn's output and records the usage on the generation span; a missing usage event or `output_tokens: 0` falls back to an estimate of ~4 bytes per token over the text and tool calls.
  - `{ type: "provider_output_item", item: object }`
  - `{ type: "error", message: string }`
  - `{ type: "done", text: string, tool_calls: ToolCall[] }`
- The tags above are the wire vocabulary and deliberately do **not** match the internal `StreamEvent` variant names (`TextDelta`, `ToolCallStart`, …). Use the tags, not the variant names.

#### `inference.runner.complete`
- **Params**: `{ call_id: string, result: { text: string, tool_calls: ToolCall[] } }`
- **Returns**: `{ completed: true }`
- Called by the runner host once the upstream call finishes successfully. Resolves CAR's awaiting future for `call_id` with `result`.
- **Terminal on its own.** A runner that emits no `inference.runner.event` at all and answers with `complete` is fully supported — a delegated model returning a short non-streaming answer has nothing to stream. `result.text` / `result.tool_calls` are used whenever no events were emitted; when events *were* emitted, the accumulated stream is authoritative and `result` supplies only what the stream did not. (Before car-releases#76 an event-less completion returned empty text and was silently retried, doubling latency.)

#### `inference.runner.fail`
- **Params**: `{ call_id: string, error: string }`
- **Returns**: `{ failed: true }`
- Called by the runner host on upstream failure (HTTP error, auth failure, provider rate limit). Surfaces as `InferenceError::InferenceFailed(error)` to the original caller.

##### `inference.runner.invoke` (server → client notification)

When CAR needs to dispatch a delegated model, the server sends:

```json
{
  "jsonrpc": "2.0",
  "method": "inference.runner.invoke",
  "params": {
    "call_id": "uuid-string",
    "request": { /* GenerateRequest */ }
  }
}
```

The client correlates events back via `call_id` through the three methods above.

**Correlating an invoke with your own request.** `call_id` is minted by the daemon *after* the caller issued `infer`, so a host with several calls in flight cannot use it to find its own request state. Set `client_ref` on the `GenerateRequest` — an opaque string CAR never reads, routes on, or interprets — and it is echoed verbatim inside `params.request.client_ref`:

```json
{ "method": "inference.runner.invoke",
  "params": { "call_id": "…", "request": { "client_ref": "your-uuid", "…": "…" } } }
```

Do not smuggle an identifier through `prompt`. That worked only because delegated models ignore `prompt` for prompt construction, and breaks silently the moment one stops ignoring it (car-releases#78).

##### `voice.turn.*` event taxonomy

`voice.event` notifications fired during a turn carry one of:

| Event `type` | Additional fields |
|--------------|-------------------|
| `voice.turn.fast_delta` | `turn_id: number`, `text: string` |
| `voice.turn.fast_done` | `turn_id: number`; when the on-device last resort answered the fast track, also `local_last_resort: true`, `substituted_from?: string` (the model the request was routed to) and `substitution_reason?: string` (`credential_rejected` \| `credential_absent` \| `rate_limited` \| `quota_exhausted` \| `timed_out` \| `failed`) |
| `voice.turn.bridge` | `turn_id: number`, `kind: "email"\|"calendar"\|"search"\|"unknown"`, `phrase: string` |
| `voice.turn.sidecar` | `turn_id: number`, `text: string` |
| `voice.turn.error` | `turn_id: number`, `error: string` |
| `voice.turn.cancelled` | `turn_id: number` |

The host plays audio (or otherwise renders) from these events — CAR does NOT own the speaker on this path. Bridge phrases are handed to the host as `voice.turn.bridge` for the host's TTS to synthesize.


{% endraw %}
