{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### audit

The owner's exportable record of what each agent did and who approved it
(car#3399). One export joins the per-client event journals, the
`permission.approve` and `permission.reject` decisions in `approvals.jsonl`,
the host approvals with their resolvers (the daemon-stamped
`resolver: { principal, transport }` of [host](host.md#host), kept in
`host-approval-resolutions.jsonl`), the policy denials, the answers given in
saved sessions (`harness/`) and the record each managed agent keeps
(`lifecycle/`, car#16477).

The same document comes from two entry points that never fall back to each
other: `car audit export`, which reads the files directly and works with the
daemon down, and `audit.export`, which reads them through a running daemon.

#### `audit.export`
- **Params**: `{ since?: string, until?: string, agent?: string, principal?: string, format?: "json" | "jsonl" | "csv" }`.
  The times are RFC 3339; `since` is inclusive and `until` exclusive. `format`
  defaults to `"json"`.
- **Returns**:
  - When `format` is omitted or `"json"`: `{ generated_at, range: { since, until, agent, principal }, sources, journals: [{ path, work_context?, events_read, chain: { status } }], actions, denials, approvals, host_approvals, session_approvals, unit_events, records, export_chain: { algorithm, record_count, head_hash }, principals, notes }`.
  - When `format` is `"jsonl"` or `"csv"`: `{ format, content, manifest }` where `content` holds the rendered JSONL lines or RFC 4180 CSV table and `manifest` is the companion export manifest (`schema_version`, `format`, `generated_at`, `artifact_file`, `artifact_sha256`, `artifact_bytes`, `range`, `counts`, `export_chain`, `sources`, `journals`, `principals`, `notes`).
  - `actions`: the proposals, action transitions and policy violations in the
    per-client journals, with run content redacted (including the value of a field named like a credential, such as `password`) and derived `principal` / `transport` / `work_context` fields. `denials`: the rejected
    actions and policy violations only, with the kind, the subject and the
    reason, and no parameters or output.
  - `approvals`: every `permission.*` decision in append order (the ledger keeps
    only the last per fingerprint), each with its `resolver`, derived `principal` / `transport`, time,
    `fingerprint` and the `actions_admitted` it matched. `host_approvals`: the
    host approvals with their `resolver` (`principal`, `transport`).
  - `session_approvals`: every approval, denial or typed answer given in a saved
    session: `at`, `source`, `approval_id`, `session_id`, `agent`, `asked` (the
    words the person was shown), `decision` (`approved`, `denied` or `answered`)
    and `data: { question, tool, answer, answered_through }`. It covers
    `car do` in a terminal, `-p --approve` / `--deny`, `car do --serve`, an
    editor over ACP, and questions a managed agent put to its owner through CAR. `agent` is the managed
    agent or served assistant the session belongs to, and null for a plain
    `car do`. A decision CAR wrote down in several places is one row, at the
    earliest time any of them holds. The answer to a served chat that the host
    also recorded stays in `host_approvals`, which names who gave it, and its
    entry in `records` carries the session as `run_id`. A refused call also has
    its own row in `denials`: that one says the call did not run.
    `answered_through` is the CAR program that took the answer, such as `car do`,
    with ` (live)` when the run was waiting for it. Deleting a chat or session
    (`sessions.delete`) deletes its answers too, so a later export no longer has
    them; an export made before the delete keeps them. Sessions saved by an earlier
    release say `harness` or `live`, and it is null where nothing was recorded.
    It never says who answered: a script can pass `--approve`, and a permission
    saved earlier can answer for a person. A `denied` pull request or contract
    question may be one CAR withdrew because a newer one replaced it.
  - `unit_events`: the record each managed agent keeps, whether CAR's own agent,
    an outside coding tool or a service: `at`, `source`, `agent` (its unit id),
    `event` (such as `unit.created`, `unit.paused`, `migration.departed`,
    `unit.archived`) and `data: { kind, harness, title, detail }`. Its
    `gate.resolved` entry is left out when the answer is in `session_approvals`.
  - `records`: unified chronologically ordered rows across all six categories, each linked by an export-level SHA-256 hash chain (`seq`, `prev_hash`, `hash`) verifiable offline via `car audit verify <file>`. Verification is complete only when something trusted names the last record: the companion manifest, or `--expect-records <n>` / `--expect-head <hash>` taken from a copy you trust. With `--no-manifest` and neither of those, the records present are checked as a prefix only, since records removed from the end would leave a valid chain: the report says `verified: false`, `chain_intact: true`, `tail_check: "unverified"` and the command exits non-zero. A verified report carries `tail_check: "manifest"` or `"expected"`.
    A `car audit verify` from a release before these two record types refuses an
    export that holds one (`unknown record_type`) and never passes it. An export
    that holds neither verifies there, and exports made earlier verify here.
  - `sources` reports, for `journals`, `approvals`, `host_approvals`, `sessions` (the saved sessions) and `units` (the managed agents) each on
    its own: `earliest_record` (the oldest record that source could read, or
    null with `holds_no_records: true`), `range_starts_before_earliest_record`
    (true also for a source that holds nothing when `since` is set, because all
    of it may have been deleted), `rows_read`, `rows_skipped` (a journal
    file that could not be read counts as one skipped) and `read_error` (why a
    file or journals directory that exists could not be read at all, so it is
    never reported as empty). For `sessions`, `read_error` names every session
    whose record or journal could not be read. Reading takes no session or
    lifecycle lock and changes no file. Each
    source has its own earliest record because approval records are kept
    while a finished session journal is deleted after 30 days or past 1,024
    files; one time over all of them would hide a gap in the action history.
    `rows_skipped` counts a torn or malformed line that was read past, so it is
    never dropped without a word.
  - `chain.status` is `verified`, `broken` (with the loader's reason),
    `not_chained` or `unreadable`. New daemon session journals turn hash
    chaining on by default; the export itself never mutates existing journals.
    - With `agent`, only what belongs to that agent is returned. An event's agent
    is read from the run CAR stamped on it (`run_id`): the run's file sits
    under its agent's folder in `runs/`. An event whose run file is gone (run
    retention) is attributed only by an agent named in its own data (`agent_id`, `agent`, `caller`); one that names none is counted in
    `sources.journals.events_unattributed` and left out, never silently. A
    permission decision names no agent and is kept only when it matches the
    fingerprint of an exported action, gate decision or denial. The gate
    decisions (`admission_gate_decision`, `approval_recorded`,
    `permission_decision`) are exported with the actions.
    A saved session with no `agent` is counted in
    `sources.sessions.events_unattributed`. A managed agent is named by its unit id.
  - `principal` leaves out every `session_approvals` and `unit_events` row,
    because neither record says who acted. When it leaves any out, `notes` (in the
    document, or in the manifest for JSONL and CSV) gives how many of each, so an
    empty list is not read as none.
  - With `principal`, only records attributed to that caller principal (such as `dashboard:<key>`, `credential:<id>`, `conn:<client>`, or `agent:<id>`) are returned. A plain WebSocket client without a dashboard key or outside credential remains a connection id: the daemon cannot tell CarHost from `car-host` or iOS when each holds the host token. The caller principal and transport are stamped by the runtime from the session's authenticated identity and always replace a `principal` or `transport` the event's own data carried. A differing label the event supplied is kept, unauthenticated, as `supplied_principal` / `supplied_transport` in the journal, and attribution and the `principal` filter never read it.
- **Authorization**: the host-management session only. A session bound to an
  agent is refused, and a daemon with no host token installed refuses every
  caller with the single-principal notice (a host gate there would admit every
  authenticated client). A dashboard session is refused.
- Errors: `audit.export takes { since?, until?, agent?, principal?, format? }` for params of another
  shape, and `audit.export `since` is not an RFC 3339 time` for a time that does
  not parse.

{% endraw %}
