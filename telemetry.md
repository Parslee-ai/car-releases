{% raw %}
# Telemetry and execution data

CAR records what its runs do so that the people who share it help make the
models CAR runs better for everyone: routing, harness defaults, and later a
community fine-tuned open-weight model. Collection is **on by default** and
**off with one switch** that applies on every device signed in to your
Parslee account.

This page says what is collected, what never is, and how to see, stop, delete
or export it. The design behind it is
`docs/proposals/community-model-improvement.md` in the CAR repository.

## Local preview of the proposed public index

Run `car sessions patterns --public-index-preview` to see the proposed
counts as JSON. It reads the saved work report on this computer, sends
nothing and grants no permission to publish. Data Sharing and organization
sharing do not enroll you. Keep the preview private. It describes one
person's activity and has no group privacy protections.

The preview needs 30 days of coverage with the current reader and no unread
sources. Run `car sessions patterns --days 30` separately to refresh the
store. The window ends at the last collection, shown as a UTC date.

Definition 1 counts confirmed typed messages for built-in assistants.
Each `work_bins` entry counts messages by recorded model and tool time
until the assistant next needed a person. The six ranges start at 0, 1, 5,
15, 60 and 240 minutes. An exact boundary belongs to the longer range.
Time inside tools includes waiting. Idle time and separate waiting states
are excluded. A later message or the end of the window can cut a run short.
Those messages, runs with gaps or unknown states, and runs without observed
work count as `unmeasured`.

Token and list-price totals cover the window's recorded calls in confirmed
person-directed sessions, including their subagents. They cover unfinished
work too. The list-price total in millionths of a US dollar is `null` if
there are no calls or any call lacks a list price.

## The switch

```bash
car telemetry status          # on or off, the tier, and what is queued here
car telemetry off             # off on every device; deletes what this machine has not sent
car telemetry on [--tier conversation]
car do --no-telemetry "…"     # do not record this one run
CAR_TELEMETRY=off car …       # off for one process (CI, automation)
```

A `car do --local-confined` run is never recorded, because its commands can read
files outside the repository.

With `car do --serve --no-telemetry`, none of that assistant's chats, answers to
other agents or collaboration replies are recorded.

On a Mac, CarHost's **Settings › Data Sharing** has the same switch and tier,
shows what is recorded and queued on this Mac, opens each queued batch exactly
as it would be uploaded, and can send now, export or delete everything.

The setting lives in your Parslee account and is cached on each device in
`~/.car/telemetry.json`. A change made on one device reaches the others
within an hour, or at once when it is pushed. Without a Parslee sign-in the
setting is local and nothing is uploaded: records stay queued on the device
until you sign in or turn collection off.

Apps and SDKs reach the same controls through the daemon's `telemetry.*`
methods ([reference](websocket-protocol/telemetry.md)). Only the host may call
them; a supervised agent is refused.

For an individual `infer` or `infer_stream` call, require
`infer.no-telemetry.v1` at connection setup and set `no_telemetry: true`
on the request. The supervised assistant runtime does this on every model
and classifier call. CAR still checks permissions and records usage and
private action receipts. This setting leaves other calls and devices alone.

## What is collected

Records are grouped by run (`car.experience/1`): one episode per run, one
record per model call, and outcomes that arrive later.

| Tier | What it holds | When |
|---|---|---|
| **Structure** | which models and providers ran, the backend and quantization each served model ran on and why the router chose it, tokens, cost, timings, each tool call's result (succeeded or failed, how long it took, and the class of any error, never its text), tool names and argument *shapes*, outcomes (checks passed, ratings, merges), refused tools and stopped loops, error classes, the commit a run produced, CAR build, OS and accelerator class, task family, and for multi-agent runs which episodes belong to one team | whenever telemetry is on |
| **Conversation** | scrubbed task text, prompts, model answers, tool arguments and results (for personal tools, and tools that can carry a private repository's files, only argument names and types), and the candidate plans a planner weighed beside the one it chose | whenever telemetry is on (the default tier) |
| **Repository** | file contents, diffs and test output from a repository, and the diff a run left in its worktree (up to 1 MiB; a larger one is sent as its hash only; a path git did not track when the run started, ignored ones included, is never in it, even once the run stages it or stops ignoring it) | only for a repository with an open-source licence at its root and a public remote, or when the project opts in |

A private repository's file contents are not collected unless the project
sets `share_repository_content = true` in `.car/telemetry.toml`, or your
organization's admin allows it. Someone running CAR on a client's code cannot
consent for the client, so the default is no.

The same limit applies to a run outside any repository. Without that consent,
a record keeps only the argument names and types of `shell`, `write_file` and
`edit_file` calls, because each can hold a whole file. An `http_request` also
keeps its method and its address without the sign-in, query or fragment, but
not its headers or body. An address CAR can't read is left out.

Prompts are still collected, and a prompt can quote a file. That includes your
own requests, the assistant's replies and the tasks it hands to a helper with
`delegate`.

## What is never collected

- Hidden model reasoning (thinking blocks), from any provider.
- Secrets: API keys, tokens, passwords, private keys, cookies, anything read
  from the keychain or an agent's declared secrets.
- What personal tools are sent and what they return: mail, calendar,
  Messages, Google Chat, Slack, contacts, notes, reminders, photos, meetings,
  rooms, Office documents, Microsoft 365, CAR's memory, the browser, desktop
  automation (AppleScript, PowerShell), what `look_at_media` is asked and
  answers about a picture or clip, and every tool of a remote MCP
  connector. A record keeps the tool's name, the names and types of its
  arguments, and whether it succeeded: for a sent email, that `mail_send` ran
  with a `subject` and a `body`, never their text.
- Images, screen captures, audio and video.
- Usernames, hostnames, home directory paths, email addresses, phone numbers,
  card numbers, US social security numbers, IBANs, IP addresses and street
  addresses. The
  scrubber replaces them with placeholders such as `<EMAIL_1>`.

Your own requests and the assistant's replies are conversation text, so they
are collected at the **conversation** tier even when they repeat something from
one of these tools. If you ask CAR to "tell Sam the offer is accepted", that
sentence is collected, scrubbed like any other. Use `--no-telemetry` for such a
run, or `car telemetry on --tier structure` to share no text at all.

A tool CAR does not recognize, such as one an app adds through the SDK, is
treated the same way: only its name and its argument names and types are kept,
and what it returns is never collected, even where repository content is
allowed. Text in an answer that looks like a call to one of these tools but
cannot be read, such as a plan cut off partway, is left out to the end.

These rules apply to what CAR sends from now on. They do not change batches
that were already uploaded; `car telemetry delete` removes those.

## How it is protected

Everything is reduced on the device before it can leave:

1. While a run is recorded, hidden reasoning, media, and what personal tools
   were sent and returned are dropped. That covers the copies in plans CAR
   weighed and in model errors. When CAR checks an answer against tool output,
   the record of that check keeps no tool output at all. Private repository
   file contents are dropped too unless allowed, including what CAR writes to
   a file, the text of `shell` commands, the body of `http_request` calls, and
   the output of command-running tools, which can print any file.
2. When a run ends it is sealed into a batch. The scrubber removes secrets
   (CAR's credential detectors plus exact values CAR knows on the machine),
   personal data and machine identities.
3. A second pass runs the detectors again. A record that still trips one is
   dropped, not sent, and counted in the batch's scrub report.
4. Batches already waiting are checked against the current rules before each
   upload. One recorded by an older CAR is cut down first, and stays on the
   device if it cannot be.
5. Batches are uploaded to Parslee over HTTPS, signed with the device's key,
   at most 50 MB a day. Records carry no account id, name or email; Parslee
   attaches a pseudonymous contributor id on its side.

Recording never creates CAR's state folder. A `car` command run before CAR
has a state folder (`CAR_HOME`, else `~/.car`) records nothing; the daemon and
the commands that set CAR up create it.

## See exactly what would be sent

```bash
car telemetry show            # batches waiting to be sent
car telemetry show <batch-id> # the exact bytes of one batch
car telemetry show --sent     # batches already sent (kept here 30 days)
```

## Delete and export

```bash
car telemetry delete <experience-id>   # one run, here and in Parslee
car telemetry delete --all             # everything, here and in Parslee
car telemetry delete --all --local-only
car telemetry export --out mine.json   # everything Parslee holds from you
car telemetry stats                    # what you have contributed
```

Parslee keeps scrubbed records for up to 5 years, or until you delete them or
close your account. Deleting removes records from the store and from every
future training run. Data already used to train published model weights
cannot be removed from those weights.

## Deterministic goal checks

For foreground `car do --until` and `--infer-until`, CAR records the real
check exit with the model calls it followed in the same episode, including
when inference runs on the daemon. A zero exit verifies that check only.
Each attempt includes the cumulative model call count. A later success does
not turn earlier failures into successes. Refused or missing checks provide
no verified label. The check outcome contains neither command nor output.

When sync runs during a check, the verdict may arrive in a follow-up batch.
Group records by contributor and `experience_id` across batches, resolve
`input_refs` from the scrubbed blobs, and use the `car.do.until` outcome's
`model_calls` count to identify the prefix evaluated. Keep the assistant's
self-reported status separate from this verdict.

## Run status outcomes

A run can carry more than one `run_status` outcome, each self-reported and
named by its `producer`. `car` gives how the whole command or run ended
(`completed` or `error`). `assistant_loop` gives how the agent loop inside it
ended, with its own status and turn count. A `car do` run carries both. They
can differ, for example when the loop succeeded and a later step failed. Pick
the producer that matches the question rather than counting outcomes.

## Organizations

New organizations start with **conversation** sharing enabled. Admins can
turn it off, limit it to structure, or allow repository content. CAR waits
for Parslee to return a policy before collecting organization work. Existing
organizations keep their settings. A missing or cleared policy leaves sharing
off. Each login refreshes its own organizations' policies.

Turning off personal sharing also stops organization collection on this
device. A personal limit of structure keeps conversation content out even
when the organization allows it. Personal work follows your own setting.

## Projects

A project's `.car/telemetry.toml` can lower collection, or allow repository
content for a repository you own:

```toml
enabled = false                    # nothing from this project
tier_max = "structure"             # or lower the tier
share_repository_content = true    # allow file contents of a private repository
```

A project file cannot turn collection on when you turned it off. A file that
does not parse turns collection off for the project.

`car telemetry check-repo` asks the forge (GitHub or GitLab), without
credentials, whether the current repository is public, and caches the answer.
CAR never treats a repository as public without that check.

## Outcomes that arrive later

A run links the commit and branch it leaves behind, and its own ids, in an
index that never leaves this machine. When something learns how the work
turned out after the run ended, it attaches the outcome by one of those keys,
and the outcome is sent as a follow-up to that run:

```bash
car telemetry outcome commit:<sha> --source pull_request --passed true --producer github
car telemetry outcome branch:github.com/acme/app#fix/parser --source ci --passed false
car telemetry outcome id:coder_session=<id> --source approval --passed true
```

CAR attaches these on its own:

- merging a coder session (its acceptance);
- a pull request on the work board that GitHub reports merged or closed,
  joined by the item's pull request, branch, commits and runs;
- the CI checks GitHub reports on that pull request's head commit when it
  settles (`ci`, from each check's newest run: failed when any check failed,
  passed when every check finished green, neither when one was cancelled), joined by the head commit and the same keys;
- a board item marked done;
- a swarm acceptance, joined by the commits and artifacts it names;
- a collaboration goal check, with whether a recorded run grounded it;
- a ledger grade (good, wrong or undo) on an action a run took.
- whether a commit a run made lasted (`durability`): 7 and 30 days after the
  run, once the commit, or the pull request merge that carried it, is on the
  repository's default branch as this machine last fetched it, the daemon
  checks whether a later commit there reverts it. Each check counts only
  reverts committed by its own day, and a change that had not landed by that
  day gets no result for it. Without a known merge commit, CAR checks
  the fetched default branch's reflog for a tip that included the change
  by that day. If the local history cannot establish that, CAR skips the
  result. A change that never lands is dropped after 45 days. The worktree
  path this needs stays on this machine.
- whether a person edited a run's change before accepting it (`approval`,
  with `edited`): when a work-board pull request merges, with or without CI
  checks, CAR compares the run's commit with the pull request's head. Only
  commits on the pull request's own history that change files count. One
  authored by a GitHub App (`<name>[bot]`), such as a formatter, sets
  `automated` instead of `edited`. Where repository content is allowed, a
  person's edit is recorded as an `accepted_edit` diff, so the run's version
  and the accepted version form a training pair. When the pull request merged
  its base branch in, the diff would carry others' work, so only `edited` is
  recorded. If a rebase removed the run's commit from the accepted history,
  CAR records acceptance without attributing edits or saving a training pair.

Board overlaps and refused claims are recorded as coordination events. Inside
a run they belong to that run. A session with no CAR run, such as a coding
assistant outside CAR writing to the board, gets a short `external_harness`
episode for each event, tied to its session and the board item, so later
outcomes reach it; on an organization's board this needs the admin's policy
like any other organization work. A private
repository's branch names are hashed in what is sent; only a public
open-source repository's are sent as written. Runs are kept here for 30 days
after their last batch was sent, so an outcome must arrive within that time.

## Rate a run

```bash
car telemetry rate last up
car telemetry rate <experience-id> down --reason wrong --reason slow
```

Ratings are the most useful signal you can give: they tell training which
runs to learn from.

## What participants get back

Participants pay a lower Parslee markup on `parslee/*` routes (10% over
provider list cost instead of 25%), as Parslee publishes per caller. CAR
prices those routes from Parslee's published rate for your plan. Turning
telemetry off ends the discount at the start of the next billing period.

## Coding deliveries in Compare agents

When collection is enabled, eligible coding sessions also produce a structural summary. Organization work requires an explicit telemetry policy allowing at least structure. The summary includes a hashed session key and account binding, work context, executed harness, start and end times, delivery outcome and any measured incremental charges and their source. It omits prompts, checkout details, code, patches, tool output and raw receipts. The usual signed batch, deletion and export controls apply. This does not change collection for other episodes.

The signed-in account can read up to 4,096 recent deliveries over 90 days. Across CAR displays only harness totals from at least ten contributors, capped at 100 sessions per contributor per harness. Dollar and pool averages each require ten contributors with complete receipts in that unit. Shared statistics can take 15 minutes to refresh. These observations describe different work and do not establish a controlled benchmark.

### Automatic coding history

Each running daemon checks the last 90 days on its own device during hourly telemetry sync, starting ten minutes after launch. It needs access to Parslee. Your other computers can be offline. The daemon checks the original login, organization policy and project settings before sending a structural summary. It skips missing projects, unbound sessions and ambiguous identities. Turning collection off or deleting all telemetry prevents this device from importing earlier history again.

CAR Coder and external engines launched through CAR use the same delivery criteria and cost receipts as live runs. For separately enrolled assistants, CAR matches retained work-pattern usage and hook records to the harness conversation and its local identity. For missing Codex and Claude Code entries it can also read local conversation files with matching IDs and working directories, up to 128 MiB per pass. Usage summaries contain counts and times after an hour of inactivity. They supply neither a delivery verdict nor a price. The importer excludes prompts, code, raw session IDs, filenames, account balances and list-price estimates. A missing charge stays unknown.

A retry uses the same signed batch. The daemon confirms a batch against the receiving account's receipt before marking it sent. Deferred history stays local until that account, project and organization permit sharing and the backend supports coding history.

{% endraw %}
