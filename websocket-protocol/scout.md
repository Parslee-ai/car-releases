{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### scout

Cross-collaboration scouts (`docs/proposals/championship-swarm.md`,
"Cross-collaboration scouts"). A scout notices a problem worth working on and
opens a bounded exploratory collaboration about it. Then it stops at a
proposal: it has initiative, not authority. Every method requires
host-management authority, so only the owner can call them.

**The owner names what is watched; by default nothing is watched.** A watch is
a source, a measure, a bound, a persistence window and an exploration budget.
Only the owner names, changes or retires a watch: an agent session is refused,
so no agent can point a scout at a subject. The daemon takes the caller from
the authenticated session and refuses a watch that carries a `named_by` or
`accepted` field. History follows what a watch reads (its `source`, `subject`
and `measure`), not its `id`, so naming the same reading again under any id
inherits its unresolved exploration and its cooldown.

**Sources are telemetry this CAR already holds.** None needs a credential, and
none sends anything off the machine:

| `source` | `subject` | `measure` |
|---|---|---|
| `collab_usage` | a collaboration id | `assistant_tokens`: tokens this CAR's assistant journals recorded for it |
| `swarm_signals` | a collaboration id | a swarm signal's wire name, such as `resource_scarcity` or `blocked_work`: how many signals a participant with no restricted read access sees in the room, so observer-only and reader-restricted material never reaches a scout's posts |
| `board_staleness` | an organization id, or `personal` | `stale_items`: open board items not updated in a day, or marked stale |
| `build_governor` | `local` | `queued_builds`: builds waiting in the build governor's queue |

An `external` source is refused: no outside source is wired, and that
includes GitHub Actions billing.

**When a scout acts.** The daemon reads every watch every five minutes. A
scout acts only when a breach persists across the watch's `persistence_ms`
with no gap in coverage longer than `max_gap_ms`. Each of these opens nothing:
- one spike;
- an unknown reading;
- a breach that the owner accepted at a looser bound.

**What a scout opens is bounded:**
- at most one exploration per breach;
- at most one unresolved exploration per watch;
- a cooldown after each exploration ends;
- a cap on concurrent explorations;
- a cap on spend reserved per period.

An exploration goes dormant when it uses its budget or its time, or when it
goes `no_progress_ms` without a standing, passing acceptance in its room.
Spend is not measured yet. An exploration with unmeasured spend keeps its
whole budget reserved against the period cap, and never rests as spent.

**Identity.** The scout opens its collaboration as a session voice under the
owner's account. Two consequences follow:
- **The owner holds the constitution.** The owner's account starts the room,
  which is opened with no other members.
- **Every member's CAR reads the scout as an agent**, never as the person.
  Its posts carry a sealed session label beginning `car-scout`.

**What it posts, in order:**
1. the snapshot, as an evidence document holding only aggregates of the
   watch's own readings;
2. the measure;
3. a reading citing the snapshot;
4. a mission-scope goal proposal with the exploration's budget;
5. a plain message saying how the reading could be intentional.

A mission proposal needs a person to adopt it. Each start and post carries a
client id derived from the exploration, so a pass cut off midway resumes with
no second room and no repeated post. The scout's session key comes from the
account, the device and the program, never from a connection, so the same
holds after the daemon restarts.

#### `scout.watch`
- **Params**: `{ watch: { id: string, source: "collab_usage" | "swarm_signals" | "board_staleness" | "build_governor", subject: string, measure: string, unit: string, bound: { direction: "above" | "below", value: integer }, persistence_ms: integer, max_gap_ms?: integer, budget: { spend_micros: integer, elapsed_ms: integer } } }`.
  Constraints:
  - `max_gap_ms`, when set, is at most `persistence_ms`. Unset, it is a
    quarter of `persistence_ms`.
  - The daemon reads every five minutes, so the effective gap must be at
    least 600000 (two reads). A watch with no `max_gap_ms` therefore needs
    a `persistence_ms` of at least 2400000.
  - the budget's spend fits within the period spend cap;
  - a charter holds at most 64 watches.
- **Returns**: `{ status: "watching", watch }`. Naming the watch again with
  the same id changes it, keeps its first-named time and drops any
  acceptance. A watch another caller named is refused, and nothing changes.

#### `scout.retire`
- **Params**: `{ watch: string }`.
- **Returns**: `{ status: "retired", watch }`. Its readings are dropped.
  Explorations it opened stay in the ledger.

#### `scout.accept`
- **Params**: `{ watch: string, bound: { direction, value } }`.
- **Returns**: `{ status: "accepted", watch }`. This marks the watch known and
  accepted: scouts stay quiet until the reading passes `bound`. The bound
  must lie past the bound in force, on the same side.

#### `scout.disposition`
- **Params**: `{ exploration: string, disposition: "glad" | "neutral" | "unwanted" }`.
- **Returns**: `{ status: "recorded", exploration, ledger }`. A disposition
  ends an open or dormant exploration and starts its watch's cooldown. On an
  ended exploration it only changes the verdict.

#### `scout.configure`
- **Params**: `{ org?: string, caps?: { max_concurrent: integer, cooldown_ms: integer, period_ms: integer, period_spend_micros: integer, no_progress_ms: integer } }`.
- **Returns**: `{ status: "configured", org, caps }`.
  - `org` names the organization scouts open collaborations in. Unset, they
    use the working organization.
  - Every watch's budget must fit the new caps.
  - The defaults: two concurrent explorations, a one-day cooldown, a
    seven-day period with 20,000,000 micro-dollars of spend, and one day
    without verified progress.

#### `scout.status`
- **Params**: `{}`.
- **Returns**: `{ charter, org, explorations, latest_readings, would_do, holds, ledger, sources }`.
  - `would_do` and `holds` come from a dry tick at the current time. Each
    hold names why a watch waits: `no_readings`, `watching`, `no_coverage`,
    `accepted`, `unresolved`, `explored`, `cooldown`, `concurrency_cap` or
    `period_spend_cap`.
  - `ledger` reports:
    - the glad rate over rated explorations, with its sample size
      (unrated explorations never count as glad);
    - the median time a proposal waited on the owner;
    - `eligibility` for the next tier: at least 10 rated, at least 80% glad,
      at most 10% unwanted.

    Eligibility is a report. Only the owner widens the tier, and the wider
    tier is not built yet.

{% endraw %}
