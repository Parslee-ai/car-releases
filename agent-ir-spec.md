{% raw %}
# Agent IR Specification

The **Agent Intermediate Representation** is the contract between models and the Common Agent Runtime. Models propose IR; the runtime validates and executes. Everything in this document is a stable wire-format guarantee — these shapes round-trip through the FFI bindings (NAPI, PyO3) and the WebSocket protocol unchanged.

> Source of truth: [`car-rs/crates/car-ir/src/`](../car-rs/crates/car-ir/src/). If this document drifts from the Rust types, the Rust types win — file a bug.

---

## ActionProposal

A batch of actions submitted to the runtime in one verify-then-execute round.

```jsonc
{
  "id": "abc123def456",                // optional; auto-generated if absent
  "source": "claude-opus-4-7",         // optional; defaults to "unknown"
  "timestamp": "2026-05-02T12:00:00Z", // optional; defaults to now
  "actions": [ /* see below */ ],
  "context": {                         // optional; freeform
    "rationale": "User asked for a deploy",
    "session_id": "..."
  }
}
```

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `id` | string | no | 12 hex chars from a UUIDv4 if omitted |
| `source` | string | no | who produced this proposal (model id, agent name) |
| `timestamp` | RFC3339 | no | when it was produced |
| `actions` | `Action[]` | **yes** | non-empty for the proposal to be useful |
| `context` | object | no | passed through to event log; not interpreted |

No proposal-level `reversibility` field exists, and that is deliberate — the
rollback contract belongs to an action, not to a batch. What a caller usually
wants is the batch's *derived* contract, `ActionProposal::rollback_contract()`:
the **worst** `reversibility` any of its actions declares, since a plan is only
as recoverable as its least recoverable step and partial execution is a real
outcome. An empty batch is `"reversible"` rather than the `"irreversible"`
default, because "there is nothing to undo" is a different statement from "the
author did not say". It surfaces on the wire as `permission.classify`'s
`declared_rollback_contract` (see `docs/websocket-protocol.md`); note that it
reads the **declared** IR fields, not `car-policy`'s classifier, so a proposal
written before this axis existed reports `"irreversible"` for every action.

---

## Action

A single unit of agent intent. Actions form a DAG via `state_dependencies`; independent actions execute concurrently.

```jsonc
{
  "id": "a1",                              // optional; auto-generated
  "type": "tool_call",                     // required: see ActionType
  "tool": "deploy",                        // required when type == "tool_call"
  "parameters": { "env": "staging" },      // tool-specific
  "preconditions": [
    { "key": "tests_passed", "operator": "eq", "value": true }
  ],
  "expected_effects": { "deployed": true },
  "state_dependencies": ["build_artifact"],
  "invocation_mode": "one_shot",          // default; "streaming" / "long_running" detach
  "reversibility": "compensable",          // default "irreversible"; can this be undone?
  "compensation": {                        // required in spirit when "compensable"
    "type": "tool", "tool": "rollback_deploy", "parameters": { "env": "staging" }
  },
  "idempotent": true,
  "max_retries": 3,                        // default 3
  "failure_behavior": "retry",             // default "abort"
  "timeout_ms": 30000,
  "metadata": { "rationale": "..." }
}
```

### Field reference

| Field | Type | Required | Default | Notes |
|-------|------|----------|---------|-------|
| `id` | string | no | UUID-derived | unique within the proposal |
| `type` | `ActionType` | **yes** | — | see below |
| `tool` | string | conditional | — | required when `type == "tool_call"` |
| `parameters` | object | no | `{}` | passed verbatim to the tool callback |
| `preconditions` | `Precondition[]` | no | `[]` | all must hold; otherwise action skipped per `failure_behavior` |
| `expected_effects` | object | no | `{}` | claimed state changes — used by verify/simulate to model the action without running it |
| `state_dependencies` | string[] | no | `[]` | state keys this action reads; informs DAG ordering |
| `read_set` | string[] | no | `[]` | explicit transactional **read set** (survey §5.2.4). When empty, derived from `state_dependencies` + assumption keys. Used by `transaction_check` to detect read-write hazards and stale reads across concurrent actions/agents |
| `write_set` | string[] | no | `[]` | explicit transactional **write set**. When empty, derived from `expected_effects` (+ a `state_write`'s `key` param). Used to detect write-write races |
| `assumptions` | `StateAssumption[]` | no | `[]` | assumptions about shared state this action did not produce — each `{ key, expected_value?, read_version? }`. A stale `read_version` (state moved past it) or mismatched `expected_value` is flagged by `transaction_check` as belief divergence |
| `invocation_mode` | `ToolInvocationMode` | no | `"one_shot"` | how a `tool_call` runs: `"one_shot"` (dispatch awaits the result inline — unchanged default), or a detached mode (`"streaming"` / `"long_running"`) where dispatch *starts* the tool, returns `{ tool_handle, status: "running" }` as the action's output, and the DAG proceeds without blocking. Chunks/status are consumed via the handle (`tools.poll` / `tools.cancel` / `tools.stream.subscribe` on the WS, `toolPoll`/`tool_poll` + `toolCancel`/`tool_cancel` in the FFI). Detached results bypass the result cache AND the idempotency cache (a handle is a live invocation — deduping would return a stale handle instead of starting the tool) but stay rate-limited; `timeout_ms` bounds only the `execute_stream` startup, not the stream itself; requires a configured tool executor implementing `execute_stream` (the daemon's WS-callback executor does not yet — see the support-status note in `docs/websocket-protocol.md`). Ignored for non-`tool_call` actions |
| `reversibility` | `Reversibility` | no | `"irreversible"` | the **rollback contract** for this action's effects — orthogonal to the permission tier, which answers *who may authorize this*. See below; note the conservative default |
| `compensation` | `Compensation` | no | absent | how to undo the action once it has run. Meaningful only when `reversibility == "compensable"`; omitted from the serialized form when absent. See below |
| `idempotent` | boolean | no | `false` | enables result caching and safe retry |
| `max_retries` | u32 | no | `3` | only consulted when `failure_behavior == "retry"` |
| `failure_behavior` | `FailureBehavior` | no | `"abort"` | see below |
| `timeout_ms` | u64 | no | unbounded | tool-call timeout |
| `metadata` | object | no | `{}` | not interpreted by the runtime |

### `type` — ActionType

Snake-case enum:

| Value | Meaning |
|-------|---------|
| `"tool_call"` | invoke a registered tool with `parameters` |
| `"state_write"` | set state keys directly (no tool dispatch) |
| `"state_read"` | read state keys; populate downstream actions |
| `"assertion"` | check that a state predicate holds — fail the proposal if not |

### `reversibility` — Reversibility

Snake-case enum. Answers **can this be undone?** — a separate axis from the
permission tier (`read_only` / `sandbox_edit` / `full_access`), which answers
*who may authorize this*. The two were conflated until this field existed:
`full_access` is documented as "externally-consequential **or** irreversible",
which puts a `git push` (recoverable by force-pushing the prior ref) and a
charged card (not recoverable at all) on the same rung.

| Value | Meaning |
|-------|---------|
| `"reversible"` | undone by restoring the scope the action ran in — state writes, sandboxed filesystem writes. No compensating work needed |
| `"compensable"` | undone only by running a compensating action — a DB `INSERT` needs its `DELETE`, a `git push` needs a force-push of the prior ref, a deploy needs a rollback deploy. Should carry a `compensation` |
| `"irreversible"` (default) | cannot be undone once it reaches the world — a sent email, a charged card, `rm -rf` outside a snapshotted tree. Only the gate *before* it runs is a lever |

Two things to know about the default:

- **It is `"irreversible"`, deliberately.** The default is what the runtime
  believes about an *unclassified* action, and the two directions fail
  asymmetrically. Defaulting to `"reversible"` and being wrong means silently
  believing a sent email can be unsent — a safety property failing quietly.
  Defaulting to `"irreversible"` and being wrong means over-asking for approval
  on something recoverable — annoying, visible, and locally fixable by
  annotating the action.
- **Nothing enforces on it yet.** This field is typed, classified, and audited;
  it is not a gate. Deferring the materialization of an irreversible effect
  needs machinery CAR does not have (a checkpoint coupled to the filesystem —
  today rollback restores the state map and leaves what a tool wrote to disk
  where it is). Do not read `"reversible"` as a promise that the runtime will
  undo anything for you.

### `compensation` — Compensation

Tagged by `type`. The action-level analogue of the saga-pattern
`CompensationHandler` `car-workflow` applies per *stage*, restated natively in
the IR (which depends only on serde, uuid, and chrono).

| Variant | Shape | Meaning |
|---------|-------|---------|
| `"tool"` | `{ "type": "tool", "tool": "db.delete", "parameters": { … } }` | invoke a tool that reverses the effect. `parameters` defaults to `{}` |
| `"action_ref"` | `{ "type": "action_ref", "action_id": "undo-a1" }` | run another action from the same proposal, identified by its `id` — use this when one tool call is not enough |

`reversibility == "compensable"` with no `compensation` is representable but
incoherent; `Action::missing_required_compensation()` is the check that flags
it. The pairing is not enforced by the type because `Reversibility` is
deliberately a plain string enum that every binding surface mirrors.

Declaring a compensation is a *claim*, not a proof: nothing in the runtime
checks that the named tool is a true inverse of the action, exactly as nothing
checks `expected_effects`.

### `failure_behavior` — FailureBehavior

Snake-case enum. What happens when this action's tool returns an error or a precondition fails:

| Value | Meaning |
|-------|---------|
| `"abort"` (default) | stop the proposal; downstream actions not executed |
| `"retry"` | retry up to `max_retries` times before aborting |
| `"skip"` | mark this action skipped and continue with the rest |

### Tool failure classification

A tool executor may return a typed `ToolFailure` with classification
`"ordinary"` or `"terminal"`. This is evidence produced by the tool during
execution, not a fourth `FailureBehavior`:

- `"ordinary"` follows the action's declared failure behavior. Existing string
  errors convert to this classification, so legacy errors keep their current
  retry, skip, or abort behavior.
- `"terminal"` stops retrying immediately and aborts and rolls back the
  proposal regardless of its declared failure behavior. The failed
  `ActionResult` carries `"terminal": true`; the field is absent for all other
  results and defaults to false when deserializing older results.

Terminality is strictly opt-in. CAR never infers it from words such as
"terminal" or "fatal" in an error message. This engine-level contract does not
halt a daemon session; session halting is a separate daemon-owned layer.

### Action lifecycle (informational)

The runtime tags each action with an `ActionStatus` as it moves through validation and execution:

```
Proposed → Validated → Executing → Succeeded
                    ↘ Rejected
                                  ↘ Failed
                                  ↘ Skipped
```

`ActionStatus` is observable through the event log, not part of the input contract.

#### Execution outcome event data

Every per-action `ActionFailed` event carries:

- `params_digest`: lowercase SHA-256 of the RFC 8785/JCS-canonicalized action
  `parameters` object. The event never copies raw parameters; consumers join
  through `proposal_id` + `action_id` to the authoritative `ProposalReceived`
  record and can use the digest to detect a mismatch.
- `expected_effects`: the action's declared expected-effects object, unchanged.
- `error_class`: one of `timeout`, `rejected_by_policy`, `tool_error`,
  `validation`, or `unknown`.

`ActionSucceeded` carries `params_digest` and `expected_effects` too, making the
success/failure join symmetric without adding an error classification to a
successful call.

The normalized error mapping is intentionally low-cardinality:

| `error_class` | Mapping |
|---|---|
| `timeout` | the engine's action deadline expired, or the daemon-to-host tool callback reported its own timeout |
| `rejected_by_policy` | a dispatch-time tool guard returned the stable `denied by policy:` or `rejected by policy:` prefix |
| `validation` | post-dispatch output or callback-state JCS/I-JSON, state-key-set, or serialization validation failed |
| `tool_error` | any other error returned while dispatching a tool action |
| `unknown` | a post-dispatch failure on an action with no tool |

Normal action/schema/policy admission failures happen before execution and are
`ActionRejected`, not `ActionFailed`, so this mapping does not reclassify them.

---

## Precondition

A state predicate that must hold before the action runs.

```jsonc
{ "key": "tests_passed", "operator": "eq", "value": true, "description": "" }
```

| Field | Type | Required | Default | Notes |
|-------|------|----------|---------|-------|
| `key` | string | **yes** | — | state key to evaluate |
| `operator` | string | no | `"eq"` | see operator table |
| `value` | any JSON | depends | `null` | compared per the operator |
| `description` | string | no | `""` | human-readable; surfaced in errors |

### Operator reference

| Operator | Semantics | `value` required? |
|----------|-----------|------------------|
| `eq` | `state[key] == value` | yes |
| `neq` | `state[key] != value` | yes |
| `gt`, `lt`, `gte`, `lte` | numeric ordered comparison; both must be numbers | yes |
| `exists` | `key` is present in state | no |
| `not_exists` | `key` is absent from state | no |
| `contains` | substring match (string) or membership (array) | yes |

Numeric operators silently return `false` if either side fails to coerce to `f64`.

---

## ToolSchema

Registered when a tool is added to the runtime. Carries everything the runtime needs to validate, cache, and rate-limit calls.

```jsonc
{
  "name": "deploy",
  "source": "user_defined",
  "description": "Deploys an artifact to a target environment.",
  "parameters": {
    "type": "object",
    "properties": {
      "env": { "type": "string", "enum": ["staging", "prod"] }
    },
    "required": ["env"]
  },
  "returns": { "type": "object" },
  "idempotent": true,
  "cache_ttl_secs": 60,
  "rate_limit": { "max_calls": 5, "interval_secs": 60.0 }
}
```

| Field | Type | Required | Default | Notes |
|-------|------|----------|---------|-------|
| `name` | string | **yes** | — | unique within a runtime |
| `source` | `builtin \| user_defined \| subprocess \| mcp` | no | `user_defined` | stable origin category assigned by the runtime; MCP server detail remains registry-private |
| `description` | string | no | `""` | human-readable; included in tool catalog |
| `parameters` | JSON Schema | no | `{}` | validated by the runtime before dispatch |
| `returns` | JSON Schema | no | none | validated against tool return value when set |
| `idempotent` | boolean | no | `false` | enables cache + retry safety at the runtime level |
| `cache_ttl_secs` | u64 | no | none | when set, results are cached for this duration |
| `rate_limit` | `ToolRateLimit` | no | none | `{ max_calls, interval_secs }` |

---

## CostSummary, CostTarget, CostBudget

`CostSummary` is the post-execution accounting attached to every `ProposalResult`:

```jsonc
{
  "tool_calls": 3,
  "actions_executed": 5,
  "actions_rejected": 2,
  "actions_skipped": 1,
  "total_duration_ms": 1240.0,
  "retries": 0
}
```

| Field | Counts |
|-------|--------|
| `actions_executed` | actions that actually ran — `succeeded` **plus** `failed`. A failed action invoked its tool and the tool errored, so it consumed real work. |
| `actions_rejected` | actions blocked **before** execution, by the validator (unknown tool, unsatisfied dependency) or by policy. Nothing ran. |
| `actions_skipped` | actions never attempted because an earlier action aborted the run or a cost budget was exhausted. |

`actions_rejected` is new (Parslee-ai/car#624). Before it, rejections were counted in
`actions_executed`, so a proposal where every action was blocked still reported
"N actions executed" with `tool_calls: 0`. Readers should treat the field as
optional (`serde(default)`) — a summary produced by an older CAR omits it.

`CostTarget` is the **soft** scoring target used by `car-planner` to rank candidate proposals. Default values:

```jsonc
{
  "target_tool_calls": 5,
  "target_duration_ms": 5000.0,
  "target_actions": 10,
  "cost_weight": 0.2
}
```

`cost_weight` is in `[0.0, 1.0]`. Score is computed as
`success_likelihood * (1 - cost_weight) + cost_efficiency * cost_weight`.

`CostBudget` (in `car-engine`) is the **hard** counterpart — proposals that exceed it are rejected at verification time. See `verify`'s `max_actions` parameter for the canonical entry point.

---

## ProposalResult

Returned by `proposal.submit` (WebSocket), `executeProposal` (NAPI), `execute_proposal` (PyO3).

```jsonc
{
  "proposal_id": "abc123def456",
  "results": [
    {
      "action_id": "a1",
      "status": "succeeded",
      "rolled_back": true,
      "output": { "deployed": true },
      "error": "proposal aborted; state effects were rolled back; external effects may remain and were not undone",
      "state_changes": {},
      "duration_ms": 1230.0,
      "timestamp": "2026-05-02T12:00:01Z"
    }
  ],
  "cost": { "tool_calls": 1, "actions_executed": 1, "actions_rejected": 0, "actions_skipped": 0, "total_duration_ms": 1230.0, "retries": 0 }
}
```

`status` is one of: `"proposed"`, `"validated"`, `"rejected"`, `"executing"`, `"succeeded"`, `"failed"`, `"skipped"`.

A failed action includes `"terminal": true` only when its tool returned
`ToolFailureClassification::Terminal`. The field is omitted otherwise. A
terminal result means the engine stopped retries and aborted this proposal; it
does not by itself describe daemon session state.

`rolled_back` is an independent commit marker. A successful action in an
aborted proposal remains `status: "succeeded"` because it executed, while
`rolled_back: true` reports that the enclosing state transaction was restored.
Its `state_changes` are empty and `error` may carry the warning that external
effects can remain. Consumers must use `rolled_back`, never compare that warning
text. The field defaults to `false` when absent and false values are omitted from
the serialized response for compatibility with older readers.

Each `state_changes` value is a tagged `StateMutation`: `{"op":"set","value":…}`
sets the key (including explicitly setting it to JSON `null`), while
`{"op":"delete"}` removes it. Rust consumers can encode and decode that stable
wire shape with `car_ir::StateMutation`; the `ActionResult` field remains a
JSON-value map for source and wire compatibility.

---

## Verification result

Returned by `verify` (FFI standalone, WebSocket `verify`).

```jsonc
{
  "valid": true,
  "issues": [
    {
      "action_id": "a1",
      "severity": "warning",
      "message": "expected_effects mentions key not in any tool's schema",
      "tier": "decision_procedure"          // how the finding was derived
    }
  ],
  "simulated_state": { "deployed": true },
  "execution_levels": [["a1"], ["a2", "a3"]],
  "conflicts": [["a2", "a3", "deployed"]]
}
```

| Field | Notes |
|-------|-------|
| `valid` | `false` if any issue has severity `"error"` |
| `issues` | flat list; severity ∈ `"error"` / `"warning"` / `"info"`, plus `tier` (below) |
| `simulated_state` | post-execution state if the proposal ran with no failures |
| `execution_levels` | DAG layered topological order — actions in the same layer are independent |
| `conflicts` | triples `(action_a, action_b, state_key)` where two actions write the same key without ordering |

### `tier` — EvidenceTier

Snake-case enum on every issue. Names which **kind** of check produced the
finding, so a consumer no longer has to recognise the message string to tell
them apart:

| Value | Meaning |
|-------|---------|
| `"decision_procedure"` | the check *decides* the property it reports over the inputs it was handed — set membership, graph reachability, the STRIPS-style forward walk |
| `"heuristic"` | a proxy signal over complete inputs. In `verify` this is exactly one rule: repeated-identical-call loop detection, where the repeat count is exact but the step from "three identical calls" to "runaway loop" is a guess, so a legitimate 3× poll trips it |
| `"sampled"` | an exact measurement over incomplete inputs — `equivalent`'s probe states, Monte Carlo rollouts. **Does not currently appear on a verification `issue`:** neither of those checks produces one, and their reports (`MonteCarloResult`, `equivalent`) carry no `tier` on the wire. The variant is defined and reachable in Rust; a client should not write a `"sampled"` branch expecting `verify` to emit it. |

Three things it is **not**, all easy to get backwards:

- **Not `severity`.** Severity is how bad the finding would be; the tier is how
  it was derived. They vary independently.
- **Not "does this block".** `car-engine`'s admission gate treats the
  precondition and state-dependency findings as advisory *even though both are
  `decision_procedure`*, because they are decided over a forward model that sees
  only **declared** `expected_effects`. Whether the inputs match runtime is a
  separate axis, carried by the `evidence` bundle's `assumptions` /
  `untested_regions` / per-check `cannot_verify`.
- **Not a ranking.** The Rust `EvidenceTier` derives no `Ord` on purpose — a
  proxy over complete inputs and an exact measurement over incomplete inputs
  fail in different directions, so neither is categorically stronger. Match on
  the value; do not filter down to `decision_procedure`.

`decision_procedure` is not a proof, not a soundness claim, and not a prediction
that the plan will run — there is no solver in this workspace. Older daemons
omit the field.

### What `verify` detects

| Category | Detection |
|----------|-----------|
| Impossible plans | preconditions that no action provides |
| Missing dependencies | state keys read but never written |
| Write conflicts | unordered actions writing the same key |
| Infinite loops | duplicate identical tool calls |
| Resource exhaustion | proposals exceeding `max_actions` |
| Missing tools | `tool_call` referencing a tool not registered |

`simulate` (also in `car-verify`) returns just the post-state. `equivalent(p1, p2, test_states)` returns `true` if both proposals produce the same final state across every *supplied* test state — two trivial defaults (`{}` and `{x:1,y:2}`) when you pass none. It samples; it does not decide equivalence over all starting states, and two proposals writing different values to a key no probe state reaches will compare equal. `optimize` prunes phantom `state_dependencies` so independent actions can land in the same DAG level; it does not reorder actions.

### `verify` and `simulate` treat blocked actions differently — on purpose

Both walk the DAG applying `expected_effects`, but they diverge on an action that **cannot run** — one whose preconditions fail, or whose state dependencies aren't available:

| | Blocked action's effects | Why |
|---|---|---|
| `verify` | **applied anyway** | It reports every problem in one pass. Withholding effects would bury the real findings under a cascade of knock-on "dependency not available" issues that are artifacts of the first failure, not independent defects. |
| `simulate` | **skipped** | It predicts what the executor leaves behind, and the executor rejects such an action *before* dispatch (`ActionStatus::Rejected`), so its effects never land. |

Under `simulate`, downstream actions then find their own dependencies missing and drop out in turn, so the cascade follows the data dependencies exactly as it does at runtime.

`simulate` models per-action gating, not `failure_behavior`. An *independent* action alongside a blocked one still contributes its effects, whereas the executor's default `FailureBehavior::Abort` may stop the run before reaching it. Read the result as "the state assuming execution proceeds as far as the dependency graph allows" — never as a claim that a provably-blocked action ran.

`simulate` used to share `verify`'s optimism, so it reported `deployed: true` for a deploy gated on a `tests_passed` precondition that provably could not hold (Parslee-ai/car#622). `equivalent` compares `simulate` output and inherited the same flaw — two proposals differing only in a gate gating one of them read as equivalent.

---

## Policies

Policies are runtime guardrails registered via `register_policy` (FFI) or `session.init` (WebSocket). Every action passes through every policy before execution; any non-empty return blocks the action with that string as the reason.

### Built-in policy rules

CAR ships four rule types that cover the common cases without needing a custom callback:

#### `deny_tool`
Reject any action whose `tool` matches `target`.

```typescript
rt.registerPolicy('no_shell', 'deny_tool', 'shell');
```

| Param | Required | Notes |
|-------|----------|-------|
| `target` | yes | tool name to deny |

#### `deny_tool_param`
Reject any action where `tool == target` AND parameter `key` contains `pattern` (substring match on the string-coerced value).

```typescript
rt.registerPolicy('no_rm_rf', 'deny_tool_param', 'shell', 'command', 'rm -rf');
```

| Param | Required | Notes |
|-------|----------|-------|
| `target` | yes | tool name to gate |
| `key` | yes | parameter name |
| `pattern` | yes | substring that triggers denial |

#### `require_state`
Reject any action unless `state[key] == value`. Use to enforce ordering or feature flags.

```typescript
rt.registerPolicy('require_tests', 'require_state', null, 'tests_passed', null, 'true');
```

| Param | Required | Notes |
|-------|----------|-------|
| `key` | yes | state key |
| `value_json` | yes | required JSON value, encoded as a string |

#### `deny_connector`
Reject every tool of a remote MCP connector. Connector tools are named `mcp_<slug>_<tool>`, so one rule covers the whole connector.

| Param | Required | Notes |
|-------|----------|-------|
| `target` | yes | connector slug |

No other rule kind is accepted by `registerPolicy` / `register_policy` / `policy.register`. There is no callback rule: `deny_tool_callback` is not accepted, because a callback cannot ride the daemon's JSON-RPC wire.

### Declarative project rules (`.car/policies/*.toml`)

The rules above are **registered by a caller** — `registerPolicy` over FFI, `session.init` over the WebSocket. The rules below are **loaded from files**: every `*.toml` in a `.car/policies/` directory is read in sorted filename order, merged into one rule set, and lowered onto the same `PolicyEngine`, so an operator can govern their own machine or project without patching CAR or writing host code.

Which `.car` depends on who is loading:

| Loader | Directory | Scope |
|--------|-----------|-------|
| The daemon, per session | `~/.car/policies/*.toml` | the operator's rules — the daemon serves whatever project a client happens to be in, so its rule set cannot be per-project |
| `car do` / the assistant | `.car/policies/*.toml` in the nearest `.car/` from the working directory up to the git worktree root | project-scoped; the working directory is `--dir` if given, otherwise `std::env::current_dir()` |

> **Discovery stops at the git worktree root.** `car do` looks for `.car/` from its working directory up to the repository root, so a run started in a subdirectory is governed by the repo-root `.car/policies/`. Nothing above the repository root is read, and CAR's own state root (`~/.car`, or `$CAR_HOME`) is never read as a project. Outside a git repository only the working directory's own `.car/` applies.
>
> `.car/connectors.toml` (`car-connectors::team_connectors_path`) has the same bound: the nearest team file from the working directory up to the repository root, and never the one in the state root. Outside a repository only the working directory's own `.car/connectors.toml` applies, as for policies.

Loading is strict. A missing `policies/` directory is not an error (most projects have none), but a present-but-malformed file **fails the session** — a security rule that fails to parse must surface rather than be silently skipped. The daemon refuses the WebSocket connection; `car do` prints the error and exits 2. In both cases the message names the offending file.

Two of these keys share a name with a `registerPolicy` rule type (`deny_tool`, `deny_tool_param`) and mean the same thing; they are simply the file-authored form. The others exist only here. Every rule is a *prohibition* — matching an action produces a violation — with one exception, `allow_tool_param`, which inverts the polarity and denies everything it does not permit.

A single file may set any combination of keys:

```toml
# .car/policies/security.toml
deny_tool    = ["deploy", "rm"]
deny_keyword = ["DROP TABLE", "rm -rf /"]

[[deny_tool_param]]
tool     = "http_request"
param    = "url"
contains = "169.254.169.254"
```

#### `deny_tool`
Deny every action whose `tool` is named in the list.

```toml
deny_tool = ["deploy", "rm"]
```

| Param | Required | Notes |
|-------|----------|-------|
| (list of strings) | yes | tool names that may never be invoked |

#### `deny_keyword`
Deny any action — any tool — carrying this substring in **any** string-coerced parameter value. The coarse "never let this text near a tool" guard.

```toml
deny_keyword = ["DROP TABLE", "rm -rf /"]
```

| Param | Required | Notes |
|-------|----------|-------|
| (list of strings) | yes | case-sensitive substrings; matched against every parameter of every action |

#### `deny_tool_param`
Deny an action when `tool` matches and its `param` satisfies the stated condition. Set `equals` for an exact JSON-value match, `contains` for a case-sensitive substring of the string-coerced value, or both (then both must hold). With neither set the rule is a *presence* deny — any call to `tool` that carries `param` at all is denied. A parameter that is absent is never a violation.

```toml
[[deny_tool_param]]
tool     = "http_request"
param    = "url"
contains = "169.254.169.254"   # block cloud metadata exfiltration

[[deny_tool_param]]
tool   = "shell"
param  = "command"
equals = "shutdown"
```

| Param | Required | Notes |
|-------|----------|-------|
| `tool` | yes | tool name the rule applies to |
| `param` | yes | parameter key inspected on the action |
| `equals` | no | deny when the parameter equals this JSON value exactly |
| `contains` | no | deny when the parameter's string form contains this substring |

#### `allow_tool_param`
The only **allowlist** in the format, and the only rule that denies an action for what it does *not* say. When an action calls `tool`, it is denied unless it carries `param` and that parameter's string form is exactly one of the entries in `allow`. Comparison is exact and case-sensitive. Actions for any other tool are untouched — one rule governs one tool.

It fails closed in all three ways it can fail: an absent parameter is denied (nothing proves the call is permitted), an empty `allow` denies every call to the tool, and a present-but-unlisted value is denied.

```toml
[[allow_tool_param]]
tool  = "deploy"
param = "target"
allow = ["staging", "preview"]   # any other target — or none at all — is denied
```

| Param | Required | Notes |
|-------|----------|-------|
| `tool` | yes | tool name the rule applies to |
| `param` | yes | parameter key that must be present and allowlisted |
| `allow` | no | permitted values; defaults to empty, which denies every call |

#### `deny_tool_param_matching`
The content counterpart to `deny_tool_param`, for conditions no fixed substring expresses — credential shapes, account numbers, an address family, or an open-ended trusted prefix. `matches` is a regex over the string-coerced parameter value. The match is **unanchored**, so the pattern fires anywhere in the value; anchor it with `^`/`$` when that matters.

By default a regex match denies and an absent parameter does not. Set `negate = true` for the "unless" form: a mismatch denies, and an absent parameter also denies because nothing proves the required pattern. The pattern is compiled once when the rule set is applied, not per action. A pattern that fails to compile **denies every call to that tool** rather than disappearing, matching the loader's loud-error posture.

```toml
[[deny_tool_param_matching]]
tool    = "http_request"
param   = "body"
matches = "sk-[A-Za-z0-9]{20,}"   # never let an API-key-shaped string leave in a body
reason  = "API keys never leave in a request body; send a key reference instead"

[[deny_tool_param_matching]]
tool    = "docker.rm"
param   = "name"
matches = "^parslee-"
negate  = true                     # deny unless the name has the trusted prefix
```

| Param | Required | Notes |
|-------|----------|-------|
| `tool` | yes | tool name the rule applies to |
| `param` | yes | parameter key inspected on the action |
| `matches` | yes | regex source; unanchored; an uncompilable pattern denies the tool outright |
| `negate` | no | defaults to `false`; when `true`, deny mismatch or absence instead of match |
| `shell_aware` | no | defaults to `false`; when `true`, statically resolves shell quotes, escapes, ANSI-C `$'...'`, tilde expansion, and local literal assignments before matching, failing closed on runtime-dependent parameter expansions, command/process/arithmetic substitutions, prompt expansion (`promptsubst`, `PS4`), `BASH_ENV`/`ENV`, a nested shell whose commands come from a file or standard input rather than `-c` (`--rcfile`/`-rcfile`, `--init-file`, an unrecognized shell option, `bash script.sh`, `cat x \| sh`, a here-document, including behind `exec`, `command`, `time`, `timeout`, `nice`, `stdbuf` or `env`, or any shell started by a runner such as `sudo` or `xargs`), or dynamic name-writing builtins (`set -A`, `printf -v`, `read`, `eval`, `source`, zsh command tables) |
| `reason` | no | operator-authored explanation appended to the refusal, so a file of several rules says which one fired and why; it is written to the event log, so never put the protected secret in it. Without one (or with a blank one) the refusal is unchanged |

A negated rule on a URL parameter is a destination allowlist: it refuses registering or posting on any site but the approved ones. Anchor the host and end it at `/` or the end of the value, so a host that only starts with an approved name doesn't pass. A check sees the call, not who made it, so a per-class allowlist needs each class to load its own folder. `car do`, the coder and the Claude Code/Codex hook read the project's `.car/policies/` after `~/.car/policies/`, and the rules from both must all pass. The daemon loads only `~/.car/policies/`, for every session, so there one allowlist binds every connected agent.

```toml
[[deny_tool_param_matching]]
tool    = "browser.navigate"
param   = "url"
matches = '^https://(docs\.example\.org|status\.example\.org)(/|$)'
negate  = true                     # any other site is refused
```

#### `allow_only_shapes`
A closed-list command-shape allowlist for shell parameters (and any other string parameter that must stay free of shell syntax). Each entry in `shapes` is a literal template with optional `{word}` placeholders, where `{word}` matches `[A-Za-z0-9._/@:=+,-]+`. Every rule compiles to one anchored regex (`\A(?:...)\z`). The loader fails closed if any shape literal is empty or contains a shell metacharacter (`$ ' " \ ; | & ( ) { } < > ` * ? [ ] ~ ! #` or a control character / newline) outside `{word}`. An absent parameter or an empty `shapes` list denies every call to the governed tool.

```toml
[[allow_only_shapes]]
tool   = "Bash"
param  = "command"
shapes = ["git status", "cargo test -p {word}"]
reason = "only read-only git status and scoped crate tests are permitted"
```

| Param | Required | Notes |
|-------|----------|-------|
| `tool` | yes | tool name the rule applies to |
| `param` | yes | parameter key inspected on the action |
| `shapes` | no | permitted literal command shapes with `{word}` placeholders; defaults to empty, which denies every call |
| `reason` | no | operator-authored explanation appended to the refusal; never put protected secrets in it |

#### `deny_stale_write`
Refuses a write to a file that changed since the caller read it. The caller passes the sha256 (hex, either case) of the file as it read it. The call is denied when the file at `path_param` exists and no digest was passed, the digest no longer matches, it isn't a regular file, it's over 16 MiB, or it can't be read. The only write allowed without a digest is a new file: the path names nothing, and its parent folder exists on the host that checks it. Denied as unknown: a missing path, a relative one, one with a `..` part (a writer that creates folders turns `missing/../isa.md` into an existing file), a symlink to nothing, and a missing file whose folder isn't on this host. The digest must be a parameter of the governed tool: Claude Code's `Write`/`Edit` and Codex's `apply_patch` carry none, so a rule on them refuses every overwrite. The check runs before the tool writes, so a write landing between the two, or two concurrent calls carrying the same old digest, isn't caught.

The rule reads the files of the host that runs the check, and a check sees the call, not which filesystem the tool writes. So `filesystem = "host"` is required, and it's the only value: the operator states that the tool writes this host's files. **Don't govern a tool that writes a sandbox, VM, container or remote MCP target with this rule.** A file there is invisible to the host, so a missing host file would pass as new. Matching is exact hex, with no spaces trimmed.

```toml
[[deny_stale_write]]
tool         = "write_file"
path_param   = "path"
digest_param = "base_sha256"
filesystem   = "host"
```

| Param | Required | Notes |
|-------|----------|-------|
| `tool` | yes | tool name the rule applies to; it must write this host's files |
| `path_param` | yes | parameter holding the path the tool writes |
| `digest_param` | yes | parameter holding the sha256 of the version the caller read |
| `filesystem` | yes | `"host"`; a rule without it, or with any other value, fails to load |

A check on a tool's **result** belongs outside policy. Every rule here judges a tool **call** before it runs, and none sees what it returns. Refusing a result that carries a secret back into an agent's context belongs to the code that produces or relays the result, not to a policy rule.

#### `rate_limit_tool`
A sliding-window cap on how often `tool` may be called. The call is denied when admitting it would make it the `max_calls + 1`-th call to `tool` within the trailing `interval_secs`. `max_calls = 0` denies every call. This bounds how much of a side effect an agent can produce in a stretch of wall-clock time, independently of whether any single call is legitimate.

Two behaviours are load-bearing:

- **Budget is consumed at admission, not at delivery.** A call this rule admits that later fails at dispatch still occupies its slot in the window. The cap bounds *attempts*, not confirmed successes — the conservative direction for a rule whose job is to bound blast radius.
- **Only a call denied *by this rule* consumes no budget.** Being refused for being over the cap does not push the window further out, so a caller that keeps retrying into a full window is admitted again as soon as the oldest admitted call ages out. A call refused by a *different* rule is not free: the policy engine collects every violation instead of stopping at the first, so the rate-limit check has already run and taken the slot. Size a cap on total attempts, not on the ones you expect to get through.

The window is per rule and per policy engine, starts empty, and is not persisted. **On the daemon that means per WebSocket connection, not per machine** — `create_session` builds a fresh runtime, and so a fresh engine, for every accepted connection. Two agents connected at once each get a full budget, and an agent that reconnects starts a new window immediately. Size a cap for one agent-session's blast radius; it is not a machine-wide quota. Under `car do` the assistant builds one runtime per run, so there the window is the run.

```toml
[[rate_limit_tool]]
tool          = "http_request"
max_calls     = 10
interval_secs = 60.0
```

| Param | Required | Notes |
|-------|----------|-------|
| `tool` | yes | tool name the rule applies to |
| `max_calls` | yes | calls permitted within the window; `0` denies every call |
| `interval_secs` | yes | window length in seconds |

A seventh key, `trace_rule`, expresses temporal constraints over the run's execution trace (`car-verify::trace_policy`). Unlike the six above it is **stateful** — evaluated against what has already run — so it cannot be registered as a per-action check and would have to be enforced at dispatch by a `TraceGate`.

**Nothing builds that gate outside tests, so loading a `[[trace_rule]]` is refused rather than accepted.** A policy file carrying one fails to load and names itself, instead of reporting a rule the runtime would never apply. The key is documented here so the error is recognisable, not because it is available: today, express the prohibition with one of the six enforced kinds above.

One more key turns on a built-in inspector instead of adding a rule: `inspectors = ["credential_access"]` runs the credential inspector CAR's assistant runs on its host calls (`coder.deny_credential_access`: credential paths, keychain tools, environment dumps) for the calls `car policy-check-hook` and the `policy_check` MCP tool judge. It is off unless named, an unknown name fails to load, and it counts as one loaded rule. CAR's own coder and assistant run this inspector on their host calls whatever the key says.

Violations from these rules carry a stable rule name derived from the rule itself: `deny_tool:deploy`, `deny_keyword:rm -rf /`, `deny_tool_param:http_request.url`, `allow_tool_param:deploy.target`, `deny_tool_param_matching:http_request.body`, `allow_only_shapes:Bash.command`, `rate_limit_tool:http_request`. Neither the offending value nor the regex-matched text appears in the message — the matched text is precisely the secret such a rule exists to catch, and violation reasons are written to the event log. A `deny_tool_param_matching` rule's operator-supplied `reason` is appended verbatim (trimmed) after the relationship and before the policy file name — `tool 'op' parameter 'command' matched a denied pattern: <reason> (deny_tool_param_matching in .car/policies/x.toml)` — and after the compile error on an invalid pattern's fail-closed denial; it reaches both the policy-check finding and the refusal the tool caller receives.

### Policy violations

When a policy denies an action, the runtime emits a `PolicyViolation`:

```jsonc
{ "policy_name": "no_rm_rf", "action_id": "a3", "reason": "param 'command' matches denied pattern 'rm -rf'" }
```

The proposal then proceeds per the action's `failure_behavior` — `"abort"` halts everything, `"skip"` continues, `"retry"` is treated as `"abort"` (retrying a denied action would loop).

### Inspector chain (advanced)

For dispatch-time guardrails — egress filtering, repetition detection, adversary review — `car-policy::inspectors` provides a short-circuiting `InspectorChain`. Inspectors evaluate `(tool_name, params)` and return `Allow` / `Deny(reason)`. Stops on first deny. This is a separate mechanism from the action-level policies above and runs at tool dispatch, not action validation.

---

## Stability guarantees

- **Field additions are non-breaking** — clients ignore unknown fields. CAR will add fields as capabilities grow.
- **Operator additions are non-breaking** — new precondition operators may appear; older runtimes treat unknown operators as failed checks.
- **Field removals are breaking** — any deprecation will go through CHANGELOG and a major version bump.
- **Default value changes are breaking.** Defaults appearing in this document are stable.

---

## Streaming / long-running tool contract (`car-ir/src/tool_stream.rs`)

Classic tool dispatch is one-shot: the executor awaits a single
`Result<Value, String>`. The streaming contract (EPIC C) describes tools
that produce output incrementally or run longer than a single request. All
types are `snake_case` on the wire and round-trip across every binding.

- **`ToolInvocationMode`** — capability marker: `one_shot` (default,
  unchanged behavior), `streaming`, `long_running`.
- **`ToolHandle { id }`** — opaque handle returned when a detached tool is
  started; passed back to poll / observe / cancel.
- **`ToolStreamChunk`** (tagged by `kind`): `text { text }`,
  `data { data }`, `progress { fraction, message? }`, `done { result? }`
  (terminal), `error { message }` (terminal).
- **`ToolControl`** — `poll` or `cancel` (cooperative).
- **`ToolStatus`** — `running` / `succeeded` / `failed` / `cancelled`.
- **`ToolStreamEvent { handle, chunk }`** — handle-tagged envelope streamed
  to a client.

Shape: **start → handle → (poll | stream chunks) → cancel**. C2 wires it
end-to-end: `Action.invocation_mode` selects a detached mode, the executor
starts the tool and returns `{ tool_handle, status: "running" }` as the
action's output (the DAG proceeds), and the handle is driven via the daemon's
`tools.poll` / `tools.cancel` methods and the `tools.stream.subscribe` →
`tools.stream.event` notification stream (see `docs/websocket-protocol.md`),
or the FFI `toolPoll`/`tool_poll` + `toolCancel`/`tool_cancel` proxies.
`tools.poll` returns a `ToolPollResult` `{ handle, tool, action_id, status,
chunks, result?, error? }` — chunks drain per poll; the terminal status is
observable at least once, after which the handle is consumed (`null`).

## Where to look in the source

| Concern | File |
|---------|------|
| `Action`, `ActionProposal`, `ActionResult` | `car-rs/crates/car-ir/src/actions.rs` |
| Streaming / long-running tool contract | `car-rs/crates/car-ir/src/tool_stream.rs` |
| `Reversibility` / `Compensation` | `car-rs/crates/car-ir/src/reversibility.rs` |
| `Precondition` operators | `car-rs/crates/car-ir/src/precondition.rs` |
| DAG ordering / `state_dependencies` resolution | `car-rs/crates/car-ir/src/dag.rs` |
| `verify`, `simulate`, `equivalent`, `optimize` | `car-rs/crates/car-verify/src/lib.rs` |
| `PolicyEngine`, built-in rules | `car-rs/crates/car-policy/src/lib.rs`, `car-rs/crates/car-ffi-napi/src/lib.rs` (rule dispatch) |
| Tool dispatch / DAG executor | `car-rs/crates/car-engine/src/lib.rs` |

{% endraw %}
