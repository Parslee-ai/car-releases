{% raw %}
# The CAR agent loop — verified API reference

This is the loop exported by `car-runtime/agent-loop` (Node) and
`car_runtime.agent_loop` (Python). Read it so that when you fill in the small
agent entry file you understand the contract and can debug failures during
self-heal. Every name here is real and taken from CAR source; don't invent
variants or copy the packaged loop into an agent repository.

## The cycle

```
1. PROPOSE   model → tool_calls          inferTrackedWithRequest / infer_tracked_with_request
2. VERIFY    static gate                 verifyProposal / verify   (never skip)
3. EXECUTE   runtime owns DAG/retries     executeProposal (Node) / submit_proposal (Py)
4. OBSERVE   read ActionResult[]          append tool_result turns
5. terminal? no → loop;  yes → return AgentOutcome
```

CAR owns steps 2–4. The package's language-level helper owns loop control (1
and 5): `runAgent(config, goal)` / `run_agent(config, goal)`. These are versioned
JavaScript/Python exports composed from existing FFI calls, not new FFI methods.

## Front half — model → proposal

`inferTrackedWithRequest` (NAPI) / `infer_tracked_with_request` (PyO3) is the
multi-turn, tool-aware call used by the packaged loop. Unlike `infer` (returns a
bare string), it returns JSON exposing the model's `tool_calls`. The older
positional equivalent is:

```
inferTracked(prompt, model?, maxTokens?, context?,
             toolsJson?, messagesJson?, toolChoice?, parallelToolCalls?, imagesJson?)
  -> Promise<string>   // JSON
```

The packaged loop always uses the request-shaped form so Node and Python take
one path. It sends `{model, params:{strict_model, max_tokens, tool_choice,
cache_ttl:"one_hour"}, tools, messages, cache_control:true}`. `strict_model` is
true only when the agent or host names a model; a null model keeps adaptive
routing. CAR's protocol layer places provider-specific prompt-cache breakpoints.
An inference error surfaces as an error — the loop never retries the same turn
through a second inference mechanism.

Returned shape (`InferenceResult`):

```jsonc
{ "text": "...",                    // empty when the model chose to call tools
  "tool_calls": [ { "id": "call_1", "name": "read_file", "arguments": { "path": "x" } } ],
  "usage": {...}, "model_used": "...", "trace_id": "...", "latency_ms": 0 }
```

The transcript is `messagesJson` — a JSON array of `Message`, tagged by `role`
(snake_case wire):

```jsonc
{ "role": "system",      "content": "..." }
{ "role": "user",        "content": "..." }
{ "role": "assistant",   "content": "",  "tool_calls": [ {id,name,arguments} ] }
{ "role": "tool_result", "tool_use_id": "call_1", "content": "<result json>" }
```

### The tool_call → action glue (the one bit of IR plumbing)

The model emits `car-inference` `ToolCall` `{ id, name, arguments }`. The executor
consumes `car-ir` `Action` `{ id, type:"tool_call", tool, parameters }`. Mapping
`name→tool`, `arguments→parameters` is glue the harness does for you:

```jsonc
{ "source": "<model>", "actions": [
  { "id": "call_1", "type": "tool_call", "tool": "read_file",
    "parameters": { "path": "x" }, "dependencies": [] } ] }
```

Only `actions` is required on a proposal. See the public
[Agent IR specification](https://car.parslee.ai/agent-ir-spec.md).

> Production option — **Route B / planner.** Instead of taking the first proposal, you
> can generate several and keep the best with `rankProposals(candidatesJson, tools?,
> costWeight?)` (pure-Rust scoring, no inference) and let mid-run replanning kick in via
> `setReplanConfig(maxReplans, delayMs?)`. The default harness uses the transparent
> Route A; reach for Route B only if the user asks for plan search.

## Back half — execute and observe

Execution call differs by binding:

- **Node:** `executeProposal(rt, proposalJson, toolFn, sessionId?, scopeJson?)` — a
  **standalone function**, not a method. `toolFn(callJson)` receives `{ tool, params }`
  (note: `params`, not `parameters`) and returns a JSON result string.
- **Python:** `register_tool_handler(handler)` once, then `submit_proposal(proposalJson,
  sessionId?)`. PyO3's `execute_proposal` is a **stub that raises** — do not call it.

Both return a JSON `ProposalResult`:

```jsonc
{ "proposal_id": "…",
  "results": [ { "action_id": "call_1", "status": "succeeded",
                 "output": {...}, "error": null,
                 "state_changes": {...}, "duration_ms": 12.3 } ],
  "cost": { "tool_calls": 1, "actions_executed": 1, "total_duration_ms": 12 } }
```

`ActionStatus` ∈ `proposed | validated | rejected | executing | succeeded | failed |
skipped`. Feed each result back into the transcript as a `tool_result` message
(matched by `action_id` → `tool_use_id`), then loop.

## Termination — `OutcomeStatus` (eight real variants)

The loop ends when you derive an `AgentOutcome` with the following public wire shape:

```jsonc
{ "status": "...", "summary": "...", "evidence": [ {kind, description, data} ],
  "metrics": { "turns":0, "tool_calls":0, "actions_succeeded":0, "actions_failed":0 } }
```

| `status` (wire) | Meaning | `is_completed()` |
|---|---|---|
| `success` | all goals met | true |
| `partial_success` | some goals met | true |
| `done` | model signaled done (neutral) | true |
| `give_up` | agent decided it can't finish | false |
| `timeout` | hit a step/time cap | false |
| `failure` | errored out | false |
| `stalled` | repeated calls made no progress | false |
| `no_terminal` | no required terminal call after a reminder | false |

`Evidence.kind` ∈ `self_assessment | tool_result | state_change |
external_verification | stop_reason | evaluator`.

When inference itself fails, the packaged Node and Python loops' `failure`
outcome also carries `error: { kind, code, status? }` (and the same object as
the `stop_reason` evidence's `data`), and sends it with `runs.complete`, which
stores it. `kind` is the daemon's own classification of the error variant —
`model_not_found`, `auth_rejected`, `quota_exhausted`, `rate_limited`,
`transient`, `timeout`, `content_refused`, `cancelled`, `unsupported`,
`resource_blocked`, `configuration`, `invalid_request` or `failed` — or
`spend_refused` for a spend refusal, or `unknown` when the failure carried no
kind (a dropped connection, or a daemon too old to send one). Branch on `kind`
to retry, park or stop using a model; `summary` is for people and can quote
model text. Node's `inferTrackedWithRequest` rejects with the same `.code` and
`.data`; Python's `infer_tracked_with_request` raises `RuntimeError` with
`code`, `data` and `spend_refused` attributes (car#1695).

**Critical gotcha:** `OutcomeStatus::is_terminal()` returns `true` for *every* variant.
Do **not** loop on `while (!status.is_terminal())` — it would never iterate. Loop on
*"have I derived an `AgentOutcome` yet?"* (i.e. `outcome === null`), and use
`is_completed()` to separate good endings from bad. `AgentOutcome` is **caller-built** —
the Rust constructors are not exposed; assemble the plain object above.

## Gotchas (these cost real debugging time)

- **`infer_tracked_with_request`, not `infer`** — `infer` has no `tool_calls`, useless for a loop.
- **Callback key is `params`** — inside `toolFn` / the Python handler the call JSON is
  `{ tool, params }`. Don't reach for `parameters` there.
- **Message order is load-bearing** — append `assistant` (with its `tool_calls`) → one
  `tool_result` per call (ids must match) → then the next `inferTracked`.
- **`tool_choice`** — `"auto"` lets the model stop calling tools (your natural
  done signal). `"required"` forces a call every turn; only use it with an explicit
  `finish` sentinel tool. Claude Opus 5.5, Sonnet 5.5 and Fable / Mythos 5.1+
  reject a forced choice, so CAR sends `"required"` to them as `"auto"`: on those
  models a reply with no tool call can still arrive, so treat it as a possible end
  rather than waiting for `finish`.
- **Everything crosses FFI as JSON strings** — stringify proposals/messages in,
  parse `inferTracked` / `verifyProposal` / execution results out.
- **`executeProposal` is standalone (Node); PyO3 uses `register_tool_handler` +
  `submit_proposal`.**
- **Daemon must be up first** — a loop that calls `inferTracked` / `submit_proposal`
  against a dead daemon rejects immediately (car #146).
- **If `submit_proposal`'s JSON nests under a `result` key**, unwrap once before reading
  `results` — it returns the raw daemon JSON-RPC response.
- **The root `car-runtime` export is CommonJS.** Import its default before
  destructuring native methods. The dedicated `car-runtime/agent-loop` subpath
  has both ESM and CommonJS entries, so generated `.mjs` agents may safely use
  `import { main } from 'car-runtime/agent-loop'`.
- **`registerAgentBasics` / `register_agent_basics` may be absent on a daemon** — it
  proxies to `agents.register_basics`, which some builds don't expose (`-32603 unknown
  method`). It only adds CAR's built-in utility tools, so wrap it in try/catch and
  continue; a tool-declaring agent doesn't need it.
- **Long-blocking work inside the executeProposal tool callback can stall
  `proposal.submit`.** The daemon holds the submit open while your callback runs; a
  callback that blocks many seconds on *another* daemon round-trip (e.g. awaiting a human
  approval over a second WS connection) intermittently trips the daemon's ~30s
  read-timeout. Keep tool callbacks fast; do anything that waits on the user (approvals)
  BETWEEN turns — after `executeProposal` returns — not inside the callback.

## Long-running packaged task loops

`runAgent` (Node) / `run_agent` (Python) supports these task-only settings:

| Node | Python | Meaning |
| --- | --- | --- |
| `terminalTools` | `terminal_tools` | Array of tool schemas (`name`, `description`, `parameters`) plus a host `validate(arguments)` function. Return `true`/`True` to accept, or a reason string to refuse. Async validators are awaited; exceptions become refusal reasons. |
| `requireTerminal` | `require_terminal` | Require a terminal call even with the default `finish` tool. Defaults off; declared terminal tools imply it. One text-only turn receives a reminder; a second ends as `no_terminal`. |
| `noProgressGuard` | `no_progress_guard` | Defaults on. Set false for intentional polling. Cumulative repeated signatures earn one nudge at repeat 3 and stop at repeat 6 as `stalled`; eight turns without mutation earn the same single nudge. A new successful mutating signature resets the guard. |
| `priorMessages` | `prior_messages` | Resume a JSON transcript. Prior system messages are removed in favor of the current identity. Unanswered calls are closed with an explanatory tool result without executing them. The new goal follows the prior messages. The guard starts fresh. |
| `maxTurns` | `max_turns` | Defaults to 8; raise it or set **0** for no cap. A finite cap still ends as `timeout`. |
| `maxTokens` | `max_tokens` | Defaults to **4096**, also for chat turns. |

Declared terminal tools replace `finish` in both the offered schemas and the
system instruction. A refusal becomes a tool result for the model to repair.
Two terminal calls in one turn are both refused. Ordinary tools execute first;
a terminal call alongside them is accepted only when all succeeded. In runs with terminal tools, independent ordinary tools continue after a sibling fails so terminal eligibility can be evaluated. Without terminal tools, the runtime's normal abort behavior stops the rest of the turn. A successful ending returns
`status: "success"` and `terminal_tool: {name, arguments}`.

Every returned task outcome includes `transcript`, an ordered JSON message array
with assistant tool calls and their results. Store it and pass it as prior
messages on the next invocation, including across Node and Python. Transcript
and `run_id` are return metadata added after `runs.complete`; the daemon run
record does not contain the transcript. Terminal identity is also in outcome
evidence. `stalled` and `no_terminal` are real daemon outcome statuses and both
cause the task CLI to exit non-zero, like `failure`. Other endings remain
`done`, `timeout`, `success`, `partial_success`, and `give_up`.

A successful tool whose schema declares `mutating: true`, or whose name is
`write_file` or `edit_file`, resets the guard only for a new signature. Failed
mutations and identical writes do not reset it. Distinct read calls never hit
the repeat stop. With no custom terminal tools, the legacy `finish` and `done`
paths remain. Chat retains its existing finish behavior and has no guard.


Terminal schemas are registered with the daemon before proposal verification, so invalid
arguments are returned to the model before the host validator runs. Exactly true/True
accepts; empty strings and other results use a default refusal reason. A thrown error's
message is the reason. Validators are awaited without an added deadline, like tools.
Duplicate names, finish beside terminal tools, invalid caps, and malformed resume lists
are rejected before runs.start. A task cap of zero or positive infinity lifts the cap;
null/None uses the config/default. These cap semantics do not change chat.


Task cap lifting (`0` or positive infinity) applies to `runAgent` / `run_agent`.
In chat, `maxTurns: 0` / `max_turns=0` performs zero model turns; it does not
remove the chat budget. Python chat rejects infinity before `runs.start`.
A refused task configuration throws an Error in Node or raises ValueError in
Python, rather than returning an outcome. A terminal name cannot collide with
an ordinary tool name. Node keeps main's missing-identity and numeric-string
cap behavior.

Python async validators are awaited with `asyncio.run` when no event loop is
running on the callback thread. If that thread already has an event loop, a
separate thread runs and awaits the coroutine; the synchronous caller waits
for its result. A validator that never returns therefore still hangs its run.
The validator receives a deep copy: mutations cannot rewrite the transcript or
the arguments checked and recorded by CAR. The daemon's full parameter check
runs before dispatch to that validator, including enum, nested, array and
additional-property constraints. Schema refusals count as failed tool calls.
Each task run restores its declared terminal schemas, including A/B/A reuse.

The initial occurrence is not a repeat: for one identical signature, the third
repeat is its fourth occurrence and the sixth repeat is its seventh occurrence.
Repeats of any previously seen whole-turn signature accumulate between resets;
for example A, B, A, B, A reaches the third repeat on turn five.
A typed success also includes an evidence entry shaped as
`{kind: "tool_result", description: "terminal_name", data: { /* original arguments */ }}`.

{% endraw %}
