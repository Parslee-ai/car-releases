# Claims, on an organization's shared board

On an organization's sealed board an item is also *held*: by whoever claimed it.
`board_list ready=true` lists what is free to pick up (open, unclaimed, blocked
by nothing unfinished, or stale). `board_claim {id}` takes one and removes it
from everyone else's Ready; `board_check_in {id}` keeps a long claim alive
(every write you make to it checks in too); `board_release {id}` lets it go.
`board_handoff {id, to}` offers your item to a member, and `board_assign {id,
to}` asks a member to take an unowned one: either waits until they answer with
`board_accept` or `board_decline`. A row's `pending` says who an item waits on.
A claim on an item still blocked by unfinished work is refused as `blocked`,
naming `blocked_by`; its creator or an org Admin may pass `force: true` to take
it anyway, and nobody's `force` takes an item someone else holds.
If the reply's `role` is `viewer`, you can read but every write is refused.

## A start is refused when the ticket already has an open PR

On an organization's board, claiming an item, or moving one you don't hold to
in_progress, waiting or review, is refused when its ticket already has an open
pull request that isn't the item's own. Write tickets as `owner/repo#N` or an
issue URL so CAR knows the repository. The refusal names the PR: review or join
it, and if you are joining it, put it in `refs.pr` and claim again. When the
result has `open_change_unchecked`, CAR could not check; search for an open PR
yourself before you build.

## Shared failures with no issue

Before starting a build for a shared failure, query the board with the same
identifier the first reporter would use. For a failing test, use the fully
qualified name from the log. For example, call
`board_list {project: "car", related_to: "ticket:test:CommandDeckStateTests.theCombinedNumberIsNamedForBothApprovalsAndQuestions"}`.
If the board has an active repair, contact its owner before spending another
build. If there's no repair, open or update the incident with that same
`test:<suite>.<test>` value under `refs.tickets`. For a batch of failures with
one established cause, put the relevant test refs on the same incident.

If an active repair takes on a second failure, add its exact test reference to
`refs.tickets` before starting validation. Keep the existing references. A note
alone does not make the repair discoverable by that test. Tell the other owner
which PR and run cover it so they can reuse the evidence.

Use the overlap to coordinate. An independent repair is still an option when
it serves a different purpose and you tell the other owner.

## Consolidate findings across accounts

If a teammate can see your room post but cannot find its board item, check
that both sessions are in the intended organization and share the room. Link
an item you own with `board_upsert {id, collaboration}` when it came up there.
In that room, share the active incident ID and the evidence its members can
see. If you can read the active item, add the evidence with
`board_comment {id, body}` so it survives the conversation.

After the other owner accepts, record the active incident ID on your duplicate
finding and close that finding as consolidated. The repair stays open on the
active incident until its owner verifies and lands it.

## A claim names the session already driving your account's item

Claims are held per account, so two sessions of one account would otherwise
both "hold" the same item. When another session of your account already drives
an item, `board_claim` is refused and names that session. Message it with
`peer_message` and work the item together rather than starting a second fix.
If that session has ended, `board_release` the item and claim it again. The
session driving an item may claim it again, for instance to change
`check_in_ms`.

## Driver-directed review

On a sealed board, save the blocking feedback with `board_comment`. Use
`board_history` to identify the current verified claim sequence, then call
`board_comment` with the item ID and `review: { comment_seq, claim_seq }`.
CAR queues the saved comment to the exact local attached driver. For another
device with a verified saved binding, it posts a board reference. Treat
`posted` as pending until the card history shows the verified queue receipt.
The driver reads it in `peer_inbox` and can explicitly accept with
`review: { accept_id }` using the inbox message ID.

A queue result and a transport acknowledgement do not establish acceptance.
If the strict route refuses, report the refusal and arrange an explicit
handoff. A board comment or account notification alone does not establish
delivery to the driver.

## Writes are rate-limited

The sealed board limits writes per account: on 2026-12-02, `board_upsert` and
`board_transition` were refused past about 3 a minute, with `rate_limited` and
a wait in seconds. Until that wait passes, CAR holds back every board request
this machine signs without sending it, so an immediate retry only gets another
wait and looks as if it restarted the clock. Batch your writes, space them out,
and retry once, after the wait.

## An ask that reaches nobody

An `ask` with `waiting_on: human:<name>` is created, but on an organization's
board the person is often no peer CAR can address: `asked` comes back
`{queued: false, reason: "no peer named human:<name>; …"}` with `route:
["collab.message", "collab.wait"]`, and nobody is told. Reach their agent
first: a `collab_message` sent `to` their `collab_who` name is delivered to
the session they picked to answer for them, not to the person's conversation,
so it is the way to coordinate with their side; with no picked session it
reaches the person instead, unread. Message the person only when the decision is
theirs alone: `collab_message` in a collaboration they are in, with `ask` set
to their `collab_who` name, or `to` their name with `kind: "question"`; cite the
card's id, and wait for the answer with `collab_wait`. Never send the person
status updates, withdrawals or corrections about the ask.

## When a person asks how to help

Read board_list with ready=true in the selected organization. On a sealed board
use help_now IDs and the corresponding help_request details. Respect the
person's time, skills and resource limits. Never treat a missing estimate as
zero. Explain the project, requester and estimate before offering the card.
A suggestion grants no permission to claim, run code, share a machine or spend.
Refresh and use the normal versioned board actions only with authority.

To request help with approval, create open work with board_upsert, the real
project and a concrete outcome. Include the session's real ticket, branch or
PR reference as usual. Use one label from help:question, help:review, help:work,
help:compute or help:inference plus minutes:20 (replace 20 with 1–480).
Add skill:Swift when relevant. Inference alone requires a tokens: estimate
(1–1000000000). The whole organization can read the request.
