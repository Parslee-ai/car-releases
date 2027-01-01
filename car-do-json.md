{% raw %}
# `car do --json` — the machine-readable run contract

`car do --json` is how another agent delegates work to CAR's assistant. It is
the contract behind the Claude Code subagent and the Codex skill described in
`docs/proposals/car-as-editor-plugin.md`, and it is a **public wire contract**:
anything parsing it is entitled to the guarantees on this page.

Current schema: **`car.do/1`**.

## Two streams

| Stream | Contents |
|---|---|
| **stdout** | Exactly one JSON document, written once, at the end. Nothing else, ever. |
| **stderr** | JSONL progress events, one object per line, written as they happen. |

`--json` suppresses human progress rendering, routes runtime tracing diagnostics
to CAR's private CLI log (`$CAR_HOME/logs/car-cli.log`) instead of `stderr`,
and suppresses plain-text daemon version-skew notices on `stderr`, so every
non-empty line `car do --json` emits on `stderr` parses as a JSONL event.

Third-party libraries or external tooling could still write unexpected text to
an inherited descriptor, so defensive callers may skip non-`{` lines. For every
run that reaches startup validation or normal/error termination, stdout is never
mixed and carries exactly one JSON document; an interrupted run (`SIGINT` or
`SIGTERM`) exits with the signal's status without emitting a terminal stdout
document or plain-text stderr notice.

Do not discard stderr with `2>/dev/null`. The event stream is the only record
of what happened during the run.

A one-shot `car do <goal>` runs as a harness session: its `run_id` is the
session id (`ses_…`), and the session journal
(`docs/proposals/session-journal.md`) keeps everything it needs to resume.
Continue a session with:

```bash
car do --resume <session-id>                   # finish an interrupted turn, or ask a waiting gate again at a terminal
car do --resume <session-id> "the next prompt" # a new turn in the same session
car do --resume <session-id> --approve <gate>  # approve the call the turn waits on and finish the turn
car do --resume <session-id> --deny <gate>     # deny it and finish the turn without that call
car do --resume <session-id> --pull-request [title] # ask to publish the work in the session's worktree
```

If the session saved a relative folder such as `.`, CAR cannot tell where it
started. `car do --resume` returns `WorkspaceMismatch` even with `--dir`.
ACP refuses to load or resume the chat just as it would in a different folder.
You can still read the chat with [`sessions.transcript`](websocket-protocol/sessions.md#sessionstranscript).
If you know the original folder, call `sessions.reconfigure` with the session's
`session_id` and its absolute `workspace` path, then call `sessions.release`
with the same ID before reopening the chat.

At a terminal, a call that needs approval is asked there. With nobody at a
terminal (`--json`, `-p`, or stdin not a terminal) the turn waits on a durable gate:
the call does not run, a `gate` event on stderr names the gate and the two
commands that answer it, and the process exits with code 4. The gate survives
the process. stdout still carries the one document, a failure document with
`"error": "NeededApproval"`, the session as `run_id`, and the same `gate`
object the event carries:

```jsonc
{
  "schema": "car.do/1",
  "status": "error",
  "error": "NeededApproval",
  "message": "'shell' is waiting for approval on gate gate_…",
  "run_id": "ses_…",
  "gate": {
    "id": "gate_…", "kind": "…", "tool": "shell", "summary": "…",
    "approve": "car do --resume ses_… --approve gate_…",
    "deny": "car do --resume ses_… --deny gate_…"
  }
}
```

`gate.summary` says what waits. For a tool that runs a command or script it shows
the text, up to 4,000 characters. For an AppleScript with an iMessage
declaration it also says who the script claims it will send to. If the recipient
cannot be shown whole, the summary says so. The declared message body stays
hidden. For other calls the summary can name the path, web host or recipients
and list the remaining parameter names. For a web request it can show a standard
HTTP method such as GET or POST. If the method is custom, the summary says it
is not shown. The reason, when there is one, appears on a separate line.

`--pull-request` runs the session's contract and, when it passes, waits the same way
on a gate whose `tool` is `pull_request`. Its `summary` lists the files. No model
runs. `--approve <gate>` then pushes the branch and opens the pull request, and the
document carries it:

```jsonc
{
  "schema": "car.do/1",
  "status": "success",
  "summary": "opened pull request #7: https://github.com/…/pull/7",
  "run_id": "ses_…",
  "pull_request": { "number": 7, "url": "https://…", "commit": "…", "updated": false }
}
```

`updated` is true when the work was added to a pull request that was already open.
`left_out` lists files that were not published, such as compiled output. `--deny
<gate>` publishes nothing, and `pull_request` is null. If publishing fails, the
error is `NotPublished`, the gate still waits, and approving it again finishes the
same delivery.

Every call gets a durable start before it runs and a durable result before the
model sees it. A resumed turn never runs a finished call again: it gets the
recorded result, with the same outside-read marking as when it first ran. A
call that started but has no recorded result may have run, so it is answered
as interrupted and not run again. `--resume` with a session cannot be combined
with `--serve`, `--until`, or `--infer-until`.

`--resume` also takes the id of a chat the built-in assistant answered through
`car do --serve` on this computer, such as `chat-…`.

`car do --resume <run-id>` still continues a run checkpointed through the
daemon's sync oplog before this change: an omitted goal is restored from the
checkpoint, and a different goal, working repository or model-visible tool set
is refused before inference.

Neither Claude Code nor Codex streams a shell call, so in practice you read the
events after the process exits. They are still what lets you explain a slow run
and report what was rejected mid-flight, rather than narrating from the final
document alone.

## Check `status` first

The success and failure documents have **different shapes**. A failed run —
`status: "error"` or `status: "auth_required"` — has no `summary` key — deliberately, so that a consumer reading `summary` without
checking `status` gets a missing key rather than quietly presenting a transport
failure as the run's answer.

```jsonc
// status: "success" | "success_substituted" | "max_turns"
{
  "schema": "car.do/1",
  "status": "success_substituted",  // "success" when nothing substituted (below)
  "run_id": "run-…",          // pass to car do --resume after an interrupted run
  "summary": "…",              // the assistant's final text
  "turns": 7,                  // the parent loop's own turns — a delegate's are not counted
  "delegations": 1,            // `delegate` calls issued (0 when none)
  "model_used": "mlx/qwen3-4b:4bit", // canonical model on the final turn
  "models_served": [             // every completed turn, in order
    { "model_id": "openai/gpt-5", "local_last_resort": false },
    { "model_id": "mlx/qwen3-4b:4bit", "local_last_resort": true,
      "substituted_from": "openai/gpt-5", "substitution_reason": "timed_out" }
  ],
  "substituted_from": "openai/gpt-5",  // only when a turn was answered by a substitute
  "substitution_reason": "timed_out",
  "receipts": { … },
  "ungrounded_claims": [ … ],
  "desktop_actions": [ … ],    // mail, calendar, message, browser and web changes
  "desktop_actions_omitted": 0,
  "sandbox": { … },
  "work_context": null,        // the bound org, or null for personal work (see below)
  "elapsed_seconds": 94.2,
  "goal": { … },               // --until / --infer-until runs, and sessions with a contract
  "not_saved": "…"             // only when the finished answer's last save could not be made
}
```

A run in an organization needs Parslee to confirm that you are a member. When
Parslee can't answer right now (it is slow, down or limiting requests), `car do`
waits and asks again, for up to five minutes at each point it needs an answer:
at the start, before a model call, and when a run that keeps its checkpoints in
the daemon (a resumed `run-…` id) saves. Each wait is reported on stderr, as an
`admission_wait` event or, before a model call, as `inference_retry` with
`data.reason: "organization_admission_rate_limited"`. Ctrl-C ends the wait. A
denial is never waited out. When the time runs out, the error says how long CAR
waited, and it is safe to run again. If that happens only to the last save of a
finished answer, the run still succeeds and `not_saved` says so: resuming that
run would repeat its last step.

**`car do` runs exactly one model per run.** A model you name with `--model`
or `CAR_DO_MODEL` runs exactly as named. When resuming a goal session,
`--model auto` keeps the session's saved model if it has one. With none named, `car do` takes the
first route that works, in this order, and every route must be able to use
tools:

1. A local model installed through CAR that fits this machine. No charge.
2. A reviewed free OpenRouter route, when an OpenRouter key is set and its free
   quota has room. No charge.
3. A ChatGPT subscription signed in on this machine. No additional charge. A
   Claude subscription is never used.
4. Paid Parslee inference (`parslee/advisor`), only after a person allows it.

Before the first answer, an automatically selected free OpenRouter route
can yield to another eligible no-charge route after a rate limit, quota
refusal or empty output at the token limit. A provider throttle or an
unclassified 429 leaves other free models eligible. A confirmed platform
free window or CAR's shared quota or minute refusal skips the remaining
OpenRouter free models. An included subscription can answer if it was in
the original eligible list. A no-charge run never escalates to paid inference.

Explicit model selections stay pinned. Once a model answers, the run stays
on that model. A mid-run free quota refusal ends the run with
`AssistantLoopFailed`. The `success_substituted` status and substitution
fields remain in the shared document schema for other callers.

**Paid inference needs a person.** When only the paid route can run the task,
`car do` checks the standing setting for the run's work context. `car paid-inference
always` allows paid inference without asking for personal runs only; `car
paid-inference ask` turns off every standing allowance, personal and
organization; `car paid-inference status` reads them. When CAR
can't read the saved setting, `car do` asks before any paid call, `status` says
which file it is and what to do, and `always` saves nothing over it. `ask` still
turns every allowance off when the file is damaged: CAR keeps the damaged file as
`paid-inference.json.corrupt.<milliseconds>.bak` and starts a new one. If the
file can't be opened at all, `ask` says that the choice was not saved. A run bound to an
organization uses paid inference without asking only when a person answered
"Yes, always" to an ask from a run in that organization, and that answer covers
that organization alone. Otherwise `car do` asks before any paid call, naming
the model, the organization when the run is bound to one, and the expected cost.
A bound run's cost comes from the catalog its organization's Parslee base
publishes, fetched before the ask; when that base does not answer, the ask says
no price is published rather than quoting a personal price. The ask has three
answers: a one-time yes, "Yes, always" and "Decline". The one-time yes is "Yes,
this task" for a run with a goal, "Yes, for this session" for an interactive
`car do` session, which covers every task given in that session, and "Yes, while
this agent runs" for `car do --serve`, which covers every task the agent runs
until it stops. When the daemon runs, the ask goes through CAR's approvals to
the Mac and the phone and the run waits; only an answer from a person counts,
and three failed reads of the ask in a row end the wait with
`PaidInferenceAskFailed`. With no daemon and a terminal, human `car do` asks in
the terminal; `--json` mode never prompts on the terminal and instead refuses
with `PaidInferenceNotAuthorized` when daemon approval is unavailable. With
neither, it stops at once.

Paid media the run makes with a tool asks the same way, whether or not a free
model could have made it. "Yes, always" and `car paid-inference always` never
cover media, so that question offers only the one-time yes and "Decline". It
names the price, or says it is not published, and the organization whose Parslee
balance pays. The yes covers that model and payer for the rest of the run, up to
the price shown. A refused media call is a failed tool result; the run goes on.

```jsonc
// status: "error"
{
  "schema": "car.do/1",
  "status": "error",
  "run_id": "run-…",          // resume handle; prior receipts remain in this run
  "error": "AssistantLoopFailed",
  "message": "…",              // NOT `summary`
  "turns": 9,                   // attempts consumed, including the failed turn
  "turns_completed": 8,         // primary model turns that returned successfully
  "failure": {                  // typed; branch on `cause`, not `message`
    "cause": "transient_inference",
    "status": 503                // provider HTTP status, or null for transport failures
  },
  "model_used": "…",
  "models_served": [ … ],      // completed turns before failure remain attributable
  "receipts": { … },           // work done before the failure is still reported
  "sandbox": { … },
  "work_context": null,
  "elapsed_seconds": 12.4,
  "suggestions": ["…"]
}
```

```jsonc
// status: "auth_required"
{
  "schema": "car.do/1",
  "status": "auth_required",
  "run_id": "run-…",
  "error": "AuthRequired",     // a string, like every other `error` value
  "reason": "signed_out",      // "signed_out" | "expired" | "no_workspace"
  "message": "…",              // NOT `summary` — the remedy, in plain language
  "turns": 1,
  "turns_completed": 0,
  "model_used": "…",
  "models_served": [ … ],
  "receipts": { … },
  "sandbox": { … },
  "work_context": null,
  "elapsed_seconds": 0.4,
  "suggestions": ["Sign in to your Parslee account, then re-run.", "…"]
}
```

A run that tried an action and never got it done also ends with
`status: "error"`, even when the model's final answer explains why politely.
`error` and `failure.cause` say which:

- `"ApprovalDenied"` / `"approval_denied"` — a person declined at the prompt,
  or a standing answer they saved said no.
- `"NeededApproval"` / `"needed_approval"` — nobody could be asked: no
  terminal (piped input, a CI job), the prompt could not be shown, or the
  request timed out.
- `"ActionFailed"` / `"action_failed"` — the action could not run, or
  the approval machinery around it failed. `failure.parslee_sign_in`
  (`"signed_out"` or `"expired"`) is present when a missing Parslee sign-in is
  the only reason.

`message` is the model's answer followed by a plain line saying the request did
not finish. A refused action is cleared only by a later successful call of the
same tool **with the same arguments**: approving a fetch of one URL does not
fetch the URL that was declined. A failed action is cleared by any later
successful call of the same tool, since that is how a model corrects arguments
it got wrong. A failed web lookup (`web_search`, or an `http_request` GET or
HEAD) is also cleared by any later web lookup that succeeded: a run that routes
around a failed search with another source still answered. No other success
clears a failure, so a failed `http_request` POST stays not done. A command that ran and exited non-zero (a `grep` that found
nothing) is a result the model reads, not a failed action.

**Exit codes for a batch run** follow whether the turn finished: `0` when it
did (`success`), `1` when it did not (`error`, `max_turns`, `stalled`,
`cancelled`, including a refused action), `3` for `auth_required`, and `2`
when the run never started. For goal runs, check `goal.passed` too. The model
can finish with `status: "success"` while the goal remains unmet and the
process exits 1.

On an `AssistantLoopFailed` inference error, `failure.cause` is
`"transient_inference"` when the remote retry budget was exhausted and
`"inference"` for another generation failure. A transient failure also carries
`failure.status`: the provider HTTP status when one exists, otherwise `null`
for a transport/body-read timeout. `message` remains explanatory text; do not
parse it to recover the cause. `turns_completed` deliberately differs from
`turns`: the latter includes the failed in-flight attempt, while the former
counts only primary model calls that returned. Receipts retain the same bounded
success shape, so inspect `receipts.total` rather than treating `sample` as the
complete list.

The first suggestion is chosen by `reason` and never contains a shell command —
this document is read by programs and by hosts with their own sign-in entry, and
a `no_workspace` account is not repaired by signing in at all. `signed_out`:
"Sign in to your Parslee account, then re-run."; `expired`: "Your Parslee
sign-in has expired. Sign in again, then re-run."; `no_workspace`: "Finish
setting up your Parslee account at parslee.ai, then re-run."

`auth_required` is the third terminal status. The out-of-the-box agent runs on
Parslee inference through a Parslee account, so a run with no usable account
ends here rather than on a local model: the turn was refused, not attempted.
It takes the failure shape — no `summary` — because it is not an answer, and
`reason` is what you branch on (`message` is for a person to read). A batch
run exits **3**; exit 2 still means the run never started. `reason` and `message` are additive fields
on the existing schema, so `car.do/1` is unchanged.

An explicit `--model` or `CAR_DO_MODEL` is not affected: naming a model keeps
the previous selection behaviour for it, including the on-device fallback.

`work_context` names the organization the run works in: `--org`, the
repository's declared org, or your default org. It appears on `started` and on
every terminal document as `{ "api_base", "account_id", "organization_id" }`,
and it is `null` for personal work. Runs started through the MCP endpoint's
`assistant_start` bind by the same rule and report it the same way. A bound
run keeps its memory and trajectories (and, for `car do`, its receipts) in that
org's private store and has only that org's own-account tools, so check the
field before treating a result as personal. It is an additive field, so
`car.do/1` is unchanged.

A flag error before the run starts (`--json` with `--serve`, `--json` with no
goal, `--until` and `--infer-until` together, a `--json-schema` file that is
unreadable, not JSON, or not a valid JSON Schema) produces the error shape with
`error: "InvalidArguments"` and no run fields. When no model can run the task
at all, the document is `error: "NoUsableModel"`. When only paid inference can
run it and nobody allowed it, the document is `error:
"PaidInferenceNotAuthorized"` (nobody to ask: daemon approval is unavailable and
`--json` never prompts on the terminal),
`"PaidInferenceDeclined"`, `"PaidInferenceNoAnswer"`, `"PaidInferenceStopped"` or
`"PaidInferenceAskFailed"`; each `message` says nothing was charged and names
how to allow paid inference without asking: `car paid-inference always` for a
personal run, or answering "Yes, always" in that organization for a run bound
to one. All of these exit 2 before any model call.
`--strict-model` with a format the model's protocol rejects produces `error:
"ResponseFormatUnsupported"`. A run that would work in an organization but
cannot be bound produces `error: "WorkContextUnavailable"`. That happens when
the daemon is not running, or when the org cannot be used, for example because
no signed-in login holds it, or when Parslee could not confirm membership for
five minutes. The stdout invariant holds across startup errors
and normal or failed completions: a `--json` invocation that isn't terminated by
a signal always writes exactly one document, so you never have to distinguish
"no output" from "no answer".

## Flags that change what the document says

- `--response-format json_object` / `--json-schema <file>`: `summary` is the
  assistant's final answer constrained to JSON — parse it, but still through
  the 4096-byte cap below (a large object is elided with the marker, not
  silently cut). The constraint applies to the final answer only: turns that
  offer tools are never JSON-constrained (that suppresses tool use), so the
  run's receipts look exactly as they would without the flag. The loop checks
  the final answer itself — for `--json-schema` it validates against the
  schema, so valid JSON of the wrong shape counts as a miss — and, only on a
  miss, re-asks the model once without tools and with the format on; that
  repair shows up as `[format repair: …]` `text` events (see the event
  stream), and an answer that already parses (and conforms) costs no extra
  call. The repair turn is provider-dependent: Anthropic-protocol models
  reject the format there, and a FAILED repair call returns the draft answer
  with a `[format repair failed: …]` `text` event — `summary` is then the
  draft, not JSON, so parse defensively. `car do` warns at startup when the
  named model's protocol is known to reject the format, and refuses with
  `error: "ResponseFormatUnsupported"` (exit 2) under `--strict-model`.
- `--strict-model`: only changes the `--response-format` / `--json-schema`
  check above from a warning to a startup error; every `car do` model is
  already pinned.
- `--context-window <tokens>`: bounds the running history to a smaller window
  than the registry's. A value above the model's known window is clamped and
  reported as a `[context window: …]` `text` event.

## `ungrounded_claims` — do not drop these

Operational claims the final prose makes that **no tool receipt from the same
run supports**: "I created X" with no matching write.

Test, build and check results are not covered. CAR does not judge a sentence
like "the tests passed": read `receipts` for the commands that ran and whether
they succeeded.

This is the mechanical half of the assistant's receipts-decide-completion rule.
It is a field rather than a note appended to the summary precisely so a
relaying agent cannot quietly drop it — surface every entry.

Negated file-operation statements such as "No files were edited" or "I have not
read the files" do not assert completed work. Separate affirmative clauses still
require receipts: "No files were edited, but I read the source" claims a read.

Two limits, and both matter:

- Detection is **lexical and conservative**. An empty array means *nothing was
  detected*, not *the summary is verified*. Never report an empty
  `ungrounded_claims` as a clean bill of health.
- A populated array does not mean the assistant lied. It means the wording
  claimed an operation the receipts do not show, which is worth saying out loud
  and is not the same as a false result.

## `desktop_actions` — was the change checked?

Every call that changed something through a mail, calendar, message, browser or
web tool, and whether a later read in the same session found it again. Success
and failure documents both carry it.

```jsonc
"desktop_actions": [
  {
    "action": "calendar_create_event",
    "ok": true,                  // the call itself succeeded
    "verified": true,            // a later read found the same event
    "target": "Review",
    "identifier": "event-7",
    "evidence": {
      "event_id": "event-7",
      "title": "Review",
      "calendar_readback": {     // what the later read returned
        "title": "Review",
        "start": "2026-12-03T19:00:00Z",
        "end": "2026-12-03T19:30:00Z",
        "all_day": false
      }
    }
  }
],
"desktop_actions_omitted": 0
```

- `ok: true, verified: false` means the tool reported success and nothing read
  the result back. Say so rather than calling it confirmed.
- A change sent with `http_request` always has `verified: false`, even when a
  later request fetched the item. CAR does not look for an id inside a web
  response's body. Read `receipts` for the requests that ran.
- `ok: false` on a mail send does not prove that nothing was sent. The tool also
  fails when it can't confirm delivery, so check before sending again.
- An empty list means that no such change was attempted. If `summary` says an
  email was sent or an event was added and the list is empty with
  `desktop_actions_omitted: 0`, the run made no such call. An email or event can
  still be created another way, such as by a shell command.

Reads are not listed. The list holds at most 8192 bytes: the newest changes are
kept, and `desktop_actions_omitted` counts the ones left out. Changes to local
files, spreadsheets included, are not in it.

## `receipts`

Counts plus a bounded sample, steps with an unknown result first and other
failures next — never a transcript.

```jsonc
"receipts": {
  "total": 23,
  "failed": 1,
  "by_tool": { "shell": 11, "write_file": 6, "recall": 3, "http_request": 3 },
  "sample": [ { "tool": "shell", "ok": false, "brief": "cargo test -q" } ],
  "sample_omitted": 15,
  "commands": [
    { "command": "cargo build", "runs": 1, "failed": 0, "last_ok": true },
    { "command": "cargo test -q", "runs": 3, "failed": 2, "last_ok": true }
  ],
  "commands_omitted": 0
}
```

Steps whose result isn't known come first in `sample`, then the other failures,
then the successes. That is what a caller diagnosing a run needs, and `by_tool`
already accounts for the successes. `sample_omitted`
states how many receipts did not make it in, because a sample that silently
drops 15 calls reads as a complete list to anyone who does not check `total`.

A step counted in `failed` may still have run, for example when a restart cut it
off or CAR couldn't record how it ended. Such a step carries
`"result_not_known": true` in `sample`, and `results_not_known` counts them all,
including any the sample has no room for. They are already in `failed`, so don't
add the two counts. Both fields are absent when CAR knows how the steps ended.
A `delegate` child's step that worked but couldn't be saved is `ok: true` here,
while its `tool_failed` event says the result isn't known. Don't repeat it.

**A script must not repeat a step whose result isn't known by itself.** The email
may have been sent, or the file changed. Check the current state first, or ask a
person. Use these fields for that decision, not the words in `error`.

The fields cover the steps this `car do` process ran, including a `delegate`
child's. After `--resume`, steps from the earlier process are listed without
them, so a missing field doesn't prove that a resumed step's result is known.

`commands` answers "did it run the tests?" without the sample's limit. It lists
each different command the run gave a tool once, ordered by when it last ran,
with how many times it ran, how many of those failed and whether the last one
succeeded. A `delegate` child's commands are included, under their own names
also after a long session is compacted and resumed. When that happens CAR keeps
about 4 KB of a call's parameters and cuts longer values, so runs of the same
longer command can be listed as separate items after a resume.

Only a command that started counts as a run. One that was refused, or cancelled
before it started, is not in the list; it still counts in `total`, `failed` and
`by_tool`, and can appear in `sample`. When CAR has no record of whether an
attempt started, as in a session from an older version, a call a restart
interrupted, or a container that returned an error instead of a result, the
item carries `unconfirmed` with the number of such attempts. They are not in
`runs` or `failed`, and `last_ok` is `null` when no run is confirmed.
`unconfirmed` is absent when it would be zero.

The list holds at most 4096 bytes: the newest commands are kept, and
`commands_omitted` counts the different commands left out. When it is above
zero, a command missing from the list may still have run; the `tool_called`
events on stderr name every command the assistant asked for, including any that
never started. A command longer than 320 bytes is cut, and says so. Text CAR
recognizes as a secret is replaced before the cut, here and in `brief`.

`brief` is a one-line gist drawn from the identifying parameter (`command`,
`path`, `url`, `query`, `goal`, `expression`, `subject`, `name`, `content`),
not the full parameter object. Parameters carry file contents, request bodies,
and whatever the model put in a shell command.

### Checked video outputs

Even on an `ActionFailed` run, `receipts.verified_videos` lists MP4 files that
`generate_video` or `assemble_video` wrote and checked during this invocation.
Match the requested path against the returned `path` and check the measured
`seconds` (null if unavailable). Each entry also gives the producing `tool`
and the file size in `bytes`. A clip at another path may be an intermediate step.

These receipts describe the file when the tool saved it. They do not establish
that the whole task succeeded or that a later command left the file intact.
The exit code and failed steps still reflect the run. The list excludes earlier
turns, delegated calls, shell output, unchecked videos and paths that need
redaction or exceed 320 bytes. It keeps the eight newest qualifying outputs in
order, independently of the receipt sample. `verified_videos_omitted` counts
older qualifying outputs. Both fields are absent when there are none to show.

### The `delegate` receipt

`delegate` is the assistant's fresh-context sub-agent: the parent hands it a
`goal` (and optionally a `tools` subset and a `max_turns` budget), the child
runs to completion in-process with an empty transcript, and the parent gets
back only the child's final text. In this document a delegation is **one
receipt** — `tool: "delegate"`, `brief` = the goal — with `ok: true` when the
child finished and `ok: false` when it hit its turn cap, stalled, was
cancelled, or errored (the parent sees the reason as the tool result, so an
unfinished delegation is never read as an answer). The child's own receipts
are ALSO merged into `receipts` — counted in `total` / `by_tool`, and marked
`"via": "delegate:<call id>"` when they appear in `sample` — so the evidence
for what a delegation actually ran is in the document, and a claim the child's
work supports ("I created notes.md") is grounded rather than flagged. The
child's turns are still not in `turns`; `delegations` counts how many children
were issued. A run may issue at most `--max-delegations` children (default 20,
plus a 300-cumulative-child-turn ceiling); past the budget a `delegate` call
is an `ok: false` receipt with a "delegation budget exhausted" result and no
child runs. A child inherits every gate the parent has and cannot delegate
further. The tool exists only on `car do` foreground runs — the MCP assistant
surface and `--serve` do not advertise it.

## `sandbox`

What the run was actually bound to, not what was requested.

```jsonc
"sandbox": {
  "mode": "docker",            // or "local"
  "image": "python:3.11",      // null when local
  "shell": "container",        // or "confined" (--local-confined), or "host"
  "network": "none",           // what commands can reach; "host" when shell is "host"
  "tier": "SandboxEdit",       // the session's permission mode: ReadOnly, SandboxEdit or FullAccess
  "root": "/work",             // where the run stands
  "mount": null,               // non-null ⇒ the container can reach MORE than root
  "fallback_notice": null,     // non-null ⇒ sandbox was requested and unavailable
  "missing_tools": ["bun"]     // left out unless a command's tool was missing
}
```

`missing_tools` names the tools that commands in this run looked for and the
sandbox `image` did not have. A tool is listed only when the container's own
shell reported the command as not found (exit code 127) and CAR confirmed the
tool is absent. A script that checks for a tool itself and exits with another
code is not listed, nor is a command whose exit code another command replaced,
as in `bun test | tail`. So a missing field does not mean every tool was there.
To give a run the tool, start it again with `--image` and an image that has it,
with `--local-confined` on a Mac, or with `--local`, which asks before each
command.

`shell` says where commands ran. `confined` means the person started the run
with `--local-confined`: commands used this Mac's own tools and had no network,
and the scripts and programs they ran could read most files the account can read. `mode` is `local` for those runs
too, so read `shell` to tell them from an unconfined one. A run that cannot be
confined, or that a supervised agent starts, ends with exit code 2 and
`ConfinementUnavailable` or `InvalidArguments`, and nothing runs. So does
resuming a session that once ran confined without passing the flag again, with
`ConfinedSession`.

A confined run can also make media, with no approval and no charge: pictures,
speech, clips and finished films, and it can look at pictures and clips. It uses
only models already on the Mac, and downloads nothing. The programs these tools
start are held to the shell's limits; the model server CAR installs is the one
exception. A model that is missing or cannot start is a failed tool call that
says why, not a request for approval. A confined run also ends with
`ConfinementUnavailable` when CAR cannot keep its own programs apart from the
ones in the repository.

`tier` is the mode the session runs at, set by `--mode`, the saved session or
`[permissions]` in `config.toml`. In `ReadOnly` every edit and command is
refused (`ceiling_exceeded` in the tool result) instead of waiting for approval.
In `SandboxEdit` with `"mode": "local"`, each edit and command waits for
approval. A `--mode` above a configured `ceiling` fails before the run starts
with `"error": "CeilingExceeded"`, and settings that cannot be read fail with
`"error": "PermissionSettingsUnreadable"`. ASSISTANT.md, "Permission mode",
describes the settings.

`fallback_notice` is the field to check. A run that *silently fell back* to the
local host is materially different from one that chose it, and a caller
reporting on an autonomous run should say which happened.

`mount` is non-null when the run started inside a subdirectory of a git
repository. The repository root is mounted — otherwise `.git` sits outside the
container and the run has no history, branch, or remote — while `root` stays the
subdirectory the caller asked for. A caller reporting on what an autonomous run
could *touch* must read `mount`, falling back to `root`; `root` alone answers
only where the run stood.

## `goal` — `--until`, `--infer-until` and sessions with a contract

If CAR cannot finish saving an `--until` or `--infer-until` session, it exits 1
with `status: "error"` and `error: "SessionStoreFailed"`. The `run_id`, receipts
and `goal` still describe the run. A check can pass even when the session
could not be saved. Inspect the session and the effects of the run before
retrying so you don't repeat an action.

```jsonc
"goal": {
  "check": "cargo test -q",
  "passed": true,
  "grounded": true,
  "iterations": 3,
  "halt": null                 // set when the governor stopped the run
}
```

For `--until` and `--infer-until`, a command that needs approval can stop the
run on the first check. For example, when nobody can be asked, the model
may have finished successfully but the goal was never checked.

```json
{
  "check": "make test",
  "passed": false,
  "grounded": false,
  "iterations": 1,
  "halt": "goal check could not run",
  "check_state": "not_run",
  "check_reason": "needed_approval"
}
```

Other reasons for `not_run` are `approval_denied`, `approval_unavailable`,
`action_failed` (the approval request failed) and `approval_held`. A held
request still needs an answer. Review it with `car do --resume <session-id>`.
If CAR’s rules reject or skip the command before execution, the state is
`not_run` and the reason is `refused`. If CAR has no usable result,
`check_state` is `unknown` and `check_reason` is `check_interrupted`. Both
states stop the loop without a command exit code.

A nonzero exit, a crash (including termination by a signal), or a known
shell timeout including a local silence cutoff permits another round within
the budget. CAR does not count a negative crash code as a verified exit.
The assistant shell has no remote silence watchdog for these goal checks.

`halt` is `"spend_refused"` when a model call was refused before anything was
sent, for example because a free route ran out of quota or nobody allowed a
charge. The run stops on the first such refusal instead of trying again each
iteration.

**`grounded` is reported separately from `passed` on purpose.** `passed: true,
grounded: false` means completion was established by a model judge rather than
the deterministic check. That is a weaker result, and a caller that collapses
the two will report it as verified when it is not.

A session that has a confirmed contract (see "Permission mode" in
[ASSISTANT.md](../release-mirror/ASSISTANT.md)) reports it here too. `check` is
the contract's command, `iterations` counts how often this run judged it (0 when
no file changed, so the earlier verdict stands), and `halt` says why it did not
pass. The run exits 1 while the contract does not pass. Each verdict is also a
`contract` event on stderr.

In a session that ran with `--local-confined` contracts are off. An earlier
contract is then reported with `check_state` `not_run` and `check_reason`
`confined_session`. `passed` is `false` because nothing was checked, and the
exit code is the run's own.

A run that stops to wait for an approval has no `goal` yet, with or without a
contract. It reports the `gate` it waits on.

## Event stream

Each stderr line is `{"type", "phase", "message", "data"}`.

| `type` | Meaning |
|---|---|
| `contract` | CAR ran the session's contract. `data.passed` is the verdict. |
| `started` | Run began. `data` carries the goal, model, sandbox posture, and `work_context` (the bound org, or `null`). |
| `inference_started` | A model call is about to begin, emitted before CAR awaits the generator. `data.model` is the requested model (or `(router)`), `data.attempt` is `1`, and `data.turn` is the assistant turn. It repeats every 60 s while the call is still awaited, with `data.waiting_ms` (how long it has waited, present only on a repeat) and `data.attempt` naming the attempt in flight. |
| `paid_question` | The model call waits for a person to allow a charge, or stopped waiting. `data.model` is the model, `data.state` is `waiting`, `queued` (another message's question about the same model is open) or `settled`, and `data.approval_id` names the host approval while `waiting`. |
| `admission_wait` | Parslee can't confirm the organization membership right now, so `car do` is waiting to ask again. `data.reason` is `organization_admission_rate_limited` whether Parslee limited the request or did not answer, `data.retry_in_ms` is the wait before the next try, and `data.limit_secs` is the most it waits in all. |
| `inference_retry` | A transient remote failure will be retried. `data.model` is the canonical model, `data.attempt` is the attempt about to start, `data.reason` is a generic failure class (`http_status` or `transport`, or `organization_admission_rate_limited` while Parslee can't confirm the organization membership), and `data.backoff_ms` is the delay before it starts. Provider response bodies are never copied into this event. |
| `model_served` | One model call completed. `data.model_id` is the canonical model that served the turn; `data.local_last_resort` is true only when CAR appended and then used an on-device model behind a remote-only chain, and on a substituted turn (last resort, or every turn after a startup substitution) `data.substituted_from` and `data.substitution_reason` name the model it stood in for and why. `data.route_class` (`local`, `free_open_router`, `subscription` or `paid`) is present only when CAR can tell what kind of route served; its absence means unknown, never free. Each entry of `models_served` carries the same optional field. |
| `text` | The model's prose for a turn — plus the loop's own bracketed notices (below). |
| `tool_called` | A tool is about to run. `data.call_id` is CAR-generated, `data.sequence` is its one-based position in the turn, plus `data.tool` and `data.brief` (the goal, for `delegate`). |
| `tool_result` | A tool succeeded. `data.call_id` and `data.sequence` match its `tool_called` event. |
| `tool_failed` | A tool failed, was denied, or was cancelled. A tool that returned normally but reported its own failure (`"ok": false`, a non-null `error`, `"success": false`, or `"status": "Failed"` in its top-level result) also emits `tool_failed`. When CAR doesn't know how the call ended, `data.result_not_known` is `true` (absent otherwise): the tool may have run, so a script must not repeat it by itself. Two kinds of step get no event saying so: a `delegate` child's step that needed no approval, and a step whose failure couldn't be saved, which ends the run with an error. Read `results_not_known` in the final [`receipts`](#receipts) too. `data.call_id` and `data.sequence` still close the matching request. |
| `todos` | The run's whole task list after a successful `todo_write`. `data.items` is `[{id, text, status}]`, where `status` is `open`, `done`, or `dropped`. Not emitted for a rejected write. |
| `goal_evaluated` | One goal-loop verdict. `data.iteration`, `data.met`, `data.grounded`. |
| `completed` | Run finished. `data.models_served` matches the terminal receipt. |
| `failed` | Run failed. `data.error`; completed calls remain in `data.models_served`. Mid-loop failures also carry `data.turns_completed` and the typed `data.failure` when known. |

**Exactly one of `completed` / `failed` terminates every run.** A stream that
carries `started` and neither terminator means the process was killed — say
that, rather than guessing at a result from the partial stream. A host can use
`inference_started` to distinguish an awaited model call from silence between
loop stages: its repeats keep a slow call from looking silent for longer than
a minute, and `inference_retry` resets that liveness window before each
remote backoff. Neither event is a success receipt; only `model_served` says a
call completed.

`Done` and `Error` from the internal loop are deliberately not emitted as
events: the terminal event is written alongside the stdout document, so the two
can never disagree about how the run ended.

Human-readable `car do` prints `model: <id>` on stderr for every completed model
turn. If the appended on-device last resort served it, the line is marked with a
warning and says `(on-device last-resort fallback in place of <requested>: <reason>)`. This attribution is per
turn. On an assistant-loop error, the terminal block goes to stderr and prints
the typed cause (when known), completed versus consumed turns, and preserved
receipt totals/by-tool counts before the error message. The terminal document's
`models_served` array retains every completed turn in order, including turns
before an error; `model_used` is the canonical model id for its final entry.
Durable assistant transcripts store the same `model_id` and
`local_last_resort` metadata on each assistant message, without sending that
metadata back to providers during replay.

These loop notices arrive as `text` events whose message starts with `[`, so a
consumer can tell them from the model's prose:

| message starts with | Meaning |
|---|---|
| `[delegate: <goal> — N turns, ok]` / `…, error]` | A `delegate` call returned; `N` is the child's turn count, never added to `turns`. |
| `[format repair: …]` | Under `--response-format` / `--json-schema`, the final answer was not the requested JSON (for a schema: did not conform) and the model was re-asked once with no tools. A second line says if the repaired answer still misses; it is returned as-is. |
| `[format repair failed: …]` | The repair call itself errored (e.g. the model's protocol rejects the format); the DRAFT answer is returned. |
| `[claim check] …` | Under `--response-format` / `--json-schema`, the check of the run's read-back against the request found a contradiction the answer does not acknowledge or did not complete, or a deterministic goal passed but an operational summary claim had no matching same-run tool receipt. Without a format the same note ends `summary`; with one it arrives here instead, so `summary` stays the requested JSON. |
| `[context window: …]` | `--context-window` asked for more than the model's known window and was clamped to it. |
| `[N interrupted tool call(s) were not replayed: <tools>]` | On resume, tool calls the stopped run asked for but never recorded a result for were answered as failed with an unknown outcome, and were not run again. |

## Truncation

Every bound states what it dropped rather than clipping silently:

```
…[truncated: 4096 of 8231 bytes shown; 4135 elided]…
```

The summary is capped at 4096 bytes and a `brief` at 160. This is a
correctness property, not cosmetics: **Codex has no plugin-authored subagent
surface**, so a `car do` delegation there runs as a skill on the main thread
and every byte lands in the user's primary context. An envelope sized for
Claude Code's isolated subagent poisons Codex sessions.

## What `--json` refuses

- `--serve` — a long-lived supervised agent has no terminal document.
- No goal (the interactive REPL) — an open-ended conversation has no single
  result to describe.

Both exit 2 with an `InvalidArguments` document. (`--response-format` and
`--json-schema` are likewise refused with `--serve`, `--json` or not: a
conversational agent has no single final answer to constrain.)

## The same envelope over MCP

`car do --json` is not the only producer. The daemon's MCP endpoint runs the
same assistant through `assistant_start` / `assistant_poll` /
`assistant_cancel` (car#972 §6), and a poll returns **these exact shapes**:

- `assistant_poll`'s `events` are the stderr JSONL events above, each with a
  monotonic `seq` added so a caller can resume from a cursor.
- Once the run is terminal, `assistant_poll`'s `result` is the stdout document
  above, verbatim — same keys, same truncation caps.

That is deliberate rather than convenient. The truncation exists because a
delegating caller pays for every byte in the user's context, and that reasoning
applies to an MCP tool result exactly as it applies to a Codex skill; a second
envelope would have been a second place to forget it. The builder lives in
`car_server_core::assistant::do_json` — it moved out of `car-cli` when the MCP
tools landed — and both callers construct their values with the same code,
which is what makes "the same envelope" a property rather than a promise.

Read `status` twice when polling: the poll's own `status`
(`running`/`ok`/`error`/`cancelled`) describes the run **handle**, and this
document's `status` describes the **work**. See `docs/websocket-protocol.md`
for the poll contract and its bounds.

## Compatibility

Additive fields are compatible and may appear without notice. Removing a field
or changing its type is not, and takes a new schema id. Pin on the `schema`
value if you need to.

{% endraw %}
