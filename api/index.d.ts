/** Common Agent Runtime — native Node.js bindings.
 *
 * Most methods that return structured data return a JSON-encoded string; the
 * caller is expected to `JSON.parse` the result. This keeps the FFI surface
 * small and avoids coupling the native binding to any specific TS shape.
 *
 * Collaboration summaries accept `view: "members_and_asks"` in paramsJson.
 * This additive view returns full member activity and open asks, with opaque
 * next/cursor pages and explicit omitted-item counts. Existing compact output is unchanged.
 *
 * ## Daemon-only
 *
 * Every method talks to the singleton car-server daemon over WebSocket
 * JSON-RPC. There is no embedded-engine fallback (the v0.7.x
 * `CAR_FFI_MODE=embedded` knob is retired). Start `car-server` before
 * using the bindings — on macOS the SwiftUI menubar app launches it for
 * you; on Linux start it manually or via systemd.
 *
 * The following methods are **not exposed in the FFI bindings** and throw
 * with a clear message — connect to the daemon's WebSocket directly
 * for the equivalent flow (see `docs/websocket-protocol.md`):
 *
 * - `executeProposal` — use `proposal.submit` JSON-RPC + a `tools.execute`
 *   handler on the WS connection
 * - `inferStream`, `transcribeStream`, `dispatchVoiceTurn` — daemon
 *   streams events over WS notifications
 * - `openSession`, `closeSession`, `registerPolicy(sessionId)` — use
 *   `session.policy.open` / `session.policy.close` JSON-RPC methods
 * - `stateSnapshot`, `stateKeys` — daemon-side endpoints pending
 *
 * (`registerModel` was re-exposed in #39 — it now proxies to the
 *  daemon's `models.register` JSON-RPC. See its docstring for
 *  the visibility caveat.)
 *
 * Daemon URL override: `CAR_DAEMON_URL=ws://...` (default
 * `ws://127.0.0.1:9100`).
 */

/** Agent-loop tool declaration. `timeoutMs` becomes the action budget. */
export interface AgentToolSchema {
  name: string;
  description: string;
  parameters: Record<string, unknown>;
  timeoutMs?: number;
  /** Successful new signatures count as state changes for the task guard. */
  mutating?: boolean;
}

export interface AgentToolContext {
  signal: AbortSignal;
  timeoutMs?: number;
}

export type AgentTool = (
  params: Record<string, unknown>,
  context: AgentToolContext,
) => unknown | Promise<unknown>;

/** stalled: repeated actions without progress; no_terminal: second text-only turn when a terminal is required. Both are unsuccessful endings. */
export type AgentOutcomeStatus =
  | 'success' | 'partial_success' | 'done' | 'give_up' | 'timeout' | 'failure' | 'stalled' | 'no_terminal';

export interface AgentOutcome {
  /** Durable trace key, or null when runs.start was unavailable/unacknowledged. */
  run_id: string | null;
  status: AgentOutcomeStatus;
  summary: string;
  evidence: Array<{ kind: string; description: string; data: unknown }>;
  metrics: {
    turns: number;
    tool_calls: number;
    actions_succeeded: number;
    actions_failed: number;
  };
  tools_called: string[];
  timestamp: string;
  transcript: AgentMessage[];
  terminal_tool?: { name: string; arguments: Record<string, unknown> };
  /** Raw provider/CAR stop reason from the terminal model turn when present (e.g. 'end_turn', 'length', 'max_tokens'). */
  finish_reason?: string;
  /** True when the terminal turn ended because the model exhausted its output token budget. */
  truncated?: boolean;
  /**
   * Set when inference failed (car#1695) or the model exhausted its output token budget (car#10354). `kind` is the daemon's
   * classification of its error variant (`'unknown'` when the failure
   * carried none, such as a dropped connection); branch on it, not on
   * `summary`. Newer daemons may add kinds, so handle an unlisted one. `code` is the
   * JSON-RPC code, null without a daemon response; `status` is the
   * provider's HTTP status when there was one.
   */
  error?: { kind: InferenceErrorKind; code: number | null; status?: number };
}

export type InferenceErrorKind =
  | 'model_not_found' | 'auth_rejected' | 'quota_exhausted' | 'rate_limited'
  | 'transient' | 'timeout' | 'spend_refused' | 'content_refused' | 'cancelled'
  | 'unsupported' | 'resource_blocked' | 'configuration' | 'invalid_request'
  | 'output_budget_exhausted' | 'failed' | 'unknown' | (string & {});

export type AgentMessage = Record<string, unknown> & { role: string };
export interface AgentTerminalTool extends AgentToolSchema {
  /** A refused terminal call returns to the model as a tool result so it can repair the call.
   * Runtime validates the schema first. Exactly true accepts; all other results refuse. Empty strings use a default reason; throws use the error message (default if empty). */
  validate(args: Record<string, unknown>): boolean | string | Promise<boolean | string>;
}

/** Declarative input consumed by `car-runtime/agent-loop`. */
export interface AgentLoopConfig {
  agentId?: string;
  agentName: string;
  identity: string;
  toolSchemas?: AgentToolSchema[] | null;
  tools?: Record<string, AgentTool>;
  policies?: Array<[string, string, string?, string?, string?, string?]>;
  defaultModel?: string | null;
  /** Output budget; defaults to 4096 for task and chat turns. */
  maxTokens?: number;
  /** Task default 8; null uses the default, 0 or Infinity removes the task cap. Chat retains its existing cap semantics. */
  maxTurns?: number | null;
  /** Task-only validated endings; replace finish and imply requireTerminal when nonempty. */
  terminalTools?: AgentTerminalTool[] | null;
  /** Task-only; defaults false. One text-only turn gets a reminder; the second ends as no_terminal. */
  requireTerminal?: boolean;
  /** Task-only; defaults true. Repeat 3 nudges, repeat 6 stalls; 8 turns without mutation only nudges. False disables it. */
  noProgressGuard?: boolean;
  /** Old system messages are replaced; unanswered calls are closed without rerunning them; the guard starts fresh.
   * Prior tool calls must include arguments as a JSON object; absent or non-object arguments are refused before runs.start, after JSON serialization. */
  priorMessages?: AgentMessage[];
  targetOutcome?: string;
  standingGoal?: string | null;
  intervalSecs?: number;
  /** Reuse this daemon connection across sequential task and chat runs. */
  runtime?: CarRuntime;
}

export interface AgentLoopOptions {
  maxTurns?: number | null;
}

export interface AgentChatTurnOptions {
  /** Return `{ text, run_id }` instead of the backward-compatible bare text. */
  includeRunId?: boolean;
  /**
   * The daemon's `turn_id` from the turn's `agent.chat` params. When set (and
   * the runtime has `chatTurnEvent`), every event of the turn names it, so the
   * daemon drops the events of a turn it already ended. `serveChat` passes it.
   */
  turnId?: string;
}

export interface AgentChatTurnResult {
  text: string;
  /** Durable trace key, or null when runs.start was unavailable/unacknowledged. */
  run_id: string | null;
  /** Raw provider/CAR stop reason when the terminal model turn reported one. */
  finish_reason?: string;
}

/** The kind of a `spend.costs` row's meter key. */
export type SpendKeyKind =
  | 'agent'
  | 'worker'
  | 'label'
  | 'operator'
  | 'car'
  | 'declarative'
  | 'credential';

/**
 * Where a `collab.message` send stands (`status`), and in a
 * `collab.read` delivery update. Exactly these four. `delivered` and
 * `refused` never change; a `queued` or `unconfirmed` send whose status
 * or reason changes later (to `delivered`, to `refused`, or from one held
 * reason to another) comes back as a {@link CollabDeliveryUpdate}.
 */
export type CollabSendStatus = 'delivered' | 'queued' | 'unconfirmed' | 'refused';

/**
 * Why a send stands where it does (`reason`; `null` exactly when
 * `delivered`). A closed list: reasons are only ever added, never renamed
 * or reused. Each belongs to one status: queued not_on_car, recipient_offline, parslee_unreachable, parslee_busy, signed_out, awaiting_key, holders_unknown, sending, directory_unreadable;
 * unconfirmed no_receipt; every other one is refused. `needs_resend` is a
 * refused send that is kept: call `collab.message` again with the same
 * `client_id` to send it again.
 */
export type CollabSendReason =
  | 'not_on_car'
  | 'recipient_offline'
  | 'parslee_unreachable'
  | 'signed_out'
  | 'awaiting_key'
  | 'holders_unknown'
  | 'sending'
  | 'directory_unreadable'
  | 'parslee_busy'
  | 'ambiguous_name'
  | 'not_in_org'
  | 'secret_detected'
  | 'too_large'
  | 'rate_limited'
  | 'conversations_unavailable'
  | 'duplicate'
  | 'invalid_options'
  | 'invalid_surface'
  | 'same_owner'
  | 'personal_context'
  | 'not_bound'
  | 'not_signed_in'
  | 'account_changed'
  | 'org_required'
  | 'undeliverable'
  | 'parslee_refused'
  | 'not_saved'
  | 'directory_unavailable'
  | 'needs_resend'
  | 'not_reachable'
  | 'not_member'
  | 'not_in_thread'
  | 'audience_changed'
  | 'vote_changed'
  | 'no_receipt';

/**
 * The answer of `collab.message` (JSON-parse `collabMessage`'s result).
 * For a person's room post or a direct message with the direct_expected_account
 * capability, echo the draft's `collab.list` account as
 * `expected_account`. An `account_changed` refusal covers this call only.
 */
export interface CollabSendResult {
  status: CollabSendStatus;
  reason: CollabSendReason | null;
  /** One sentence, safe to show a person as it is: no ids, tokens or secrets. */
  sentence: string;
  /**
   * The caller's id for this send: the `client_id` given, or a UUID minted
   * for it. `collab.message` again with it returns this send's current
   * state (that is how a retry works); it never sends twice.
   */
  client_id: string;
  /** The backend's id for the message; `null` when nothing was kept. */
  message_id: string | null;
  /**
   * On a collaboration post sent with `surface` that went without it: why
   * (a member's CAR can't read surface records yet). The body was posted.
   */
  surface_sentence?: string;
  /** Local sessions addressed by the post that CAR knows are offline. */
  offline_sessions?: string[];
  /**
   * Current joined rows on an initial `audience_changed` refusal.
   * CAR checks membership at every new seal and before retrying saved
   * bytes. Later refusals omit these rows and stop retries. An earlier
   * attempt may have arrived even if the sender cannot see it.
   * Ask the original members whether it arrived.
   */
  members?: Array<Record<string, unknown>>;
  /**
   * On a refusal by the content check (`secret_detected`, `too_large`): the
   * part refused, `body`, `attachment` (its contents or size) or
   * `attachment_name`.
   */
  part?: 'body' | 'attachment' | 'attachment_name';
}

/** A later change to a send the caller made, in `collab.read`'s `delivery_updates`. */
export interface CollabDeliveryUpdate {
  type: 'delivery_update';
  /** The `client_id` `collab.message` returned. */
  client_id: string;
  /** The backend's id for the message, while this CAR still holds it. */
  message_id: string | null;
  status: CollabSendStatus;
  reason: CollabSendReason | null;
  sentence: string;
}

/** A membership warning raised to every member of a conversation. */
export type CollabNoticeKind = 'history_failed' | 'unexplained_member' | 'checkpoint_conflict';

/** A membership warning, in `collab.read`'s `notices` and in `collab.conversation`. */
export interface CollabNotice {
  type: 'notice';
  kind: CollabNoticeKind;
  /** Who the conversation is with, as `collab.who` names them. */
  with: string;
  sentence: string;
  at_ms: number;
}

/**
 * Raised only to the person who started a collaboration when someone named
 * in `collab.start`'s `members` couldn't be invited, in `collab.read`'s
 * `notices`.
 */
export interface CollabInviteNotSentNotice {
  type: 'notice';
  kind: 'invite_not_sent';
  /** The collaboration's handle. */
  collaboration: string;
  /** Who wasn't invited, as `collab.who` names them. */
  person: string;
  account: string | null;
  /** Parslee's refusal, as a sentence. */
  reason: string | null;
  sentence: string;
  at_ms: number;
}

/**
 * Raised only to the person who started a collaboration when the `title` or
 * `purpose` given to `collab.start` couldn't be saved, in `collab.read`'s
 * `notices`.
 */
export interface CollabStartFieldNotSetNotice {
  type: 'notice';
  kind: 'title_not_set' | 'purpose_not_set';
  /** The collaboration's handle. */
  collaboration: string;
  /** Why it couldn't be saved, as a sentence. */
  reason: string | null;
  sentence: string;
  at_ms: number;
}

/**
 * What `collab.invite` decided happened to the invitee, decided once from who
 * the collaboration's signed membership history says is in it after the
 * write. Exactly these six; decide from `status`, never from `sentence`.
 * `invited`: this call invited them. `already_invited`: invited before and
 * not yet in it; no second invitation is sent. `already_member`: already in
 * it. `added`: this call added them directly (one of your sessions, or your
 * assistant). `failed`: nothing was invited, and `reason` says why.
 * `unknown`: Parslee took the write but who is in it can't be established,
 * and `reason` says why.
 */
export type CollabInviteStatus =
  | 'invited'
  | 'already_invited'
  | 'already_member'
  | 'added'
  | 'failed'
  | 'unknown';

/**
 * One collaboration's outcome when CAR posts a session's name into it
 * (`collab.rename`'s `other_collaborations`, and `carried_names` on
 * `collab.invite`, `collab.accept` and `collab.start`). A posted rename is a
 * send result (`client_id`, `message_id`, `reason` when not delivered) with
 * `was`; a rename CAR did not post has `status` `unchanged` or `refused`.
 */
export interface CollabRoomRename {
  collaboration: { id: string; title: string | null };
  status: string;
  /** The name shown in that collaboration now, with owner and place. */
  member: string;
  sentence: string;
  was?: string;
  reason?: string | null;
  client_id?: string;
  message_id?: string | null;
}

/**
 * The answer of `collab.invite` (the `collabInvite` wrapper returns it as a
 * JSON string). `reason` is present exactly when `status` is `failed` or
 * `unknown`. `carried_names` is present when the session added already had a
 * name CAR posted into the collaboration.
 */
export type CollabInviteResult =
  | {
      /** The collaboration's handle. */
      collaboration: string;
      status: 'invited' | 'already_invited' | 'already_member' | 'added';
      sentence: string;
      carried_names?: CollabRoomRename[];
    }
  | {
      collaboration: string;
      status: 'failed' | 'unknown';
      /** Why nothing was invited (`failed`) or why the result can't be told (`unknown`), as a sentence. */
      reason: string;
      sentence: string;
    };

/** A message from the other side, in `collab.conversation`. */
export interface CollabReceivedEntry {
  type: 'received';
  /** `null` only for the `not_yet_available` entry. */
  message_id: string | null;
  from: string | null;
  kind: string | null;
  body: string | null;
  options: string[];
  in_reply_to: string | null;
  sent_at_ms: number | null;
  state: 'opened' | 'not_yet_available' | 'unopenable' | 'for_another_session' | 'from_newer_car';
  /** Present for every state but `opened`. */
  sentence?: string;
  authority?: 'owner' | 'none';
  /**
   * Absent while the writer is a current member. `left`: left the
   * conversation or the organization (their name stays on what they wrote);
   * `removed`: removed from the conversation. `former_member` is reserved for a
   * writer erased from it; nothing produces it yet.
   */
  writer?: 'former_member' | 'removed' | 'left';
}

/**
 * A person left the organization, in `collab.read`'s `notices` and in
 * `collab.conversation`. Shown once per reader.
 */
export interface CollabDeparture {
  type: 'departure';
  /** Who the conversation is with, as `collab.who` names them. */
  with: string;
  /** Who left, as `collab.who` names them. */
  person: string;
  /** Their account. */
  account: string;
  /** The accounts of their assistants that ended with them. */
  agents: string[];
  sentence: string;
  at_ms: number;
}

/** A message the caller sent, in `collab.conversation`, with where it stands now. */
export interface CollabSentEntry {
  /** Outbox owner. Echo as `expected_account` on a person’s retry when supported. */
  account?: string;
  type: 'sent';
  attachment?: { name: string; media_type: string };
  message_id: string;
  client_id: string;
  from: string;
  kind: string;
  body: string;
  options: string[];
  in_reply_to: string | null;
  sent_at_ms: number;
  status: CollabSendStatus;
  reason: CollabSendReason | null;
  sentence: string;
  /**
   * On a collaboration post sent with `surface`: the finished A2UI surface
   * (`car_a2ui::post_surface`'s, as `a2ui.get` returns one) drawn under
   * `body`. Stored posts and `collab.read` messages carry it the same way.
   */
  surface?: Record<string, unknown>;
}

/** Additive session-member fields in parsed `collab.list` JSON. */
export interface CollabSessionLifecycle {
  /** Warm/reclaimable seat; absent on older CARs means false, regardless of presence. */
  ended?: boolean;
  /** An unanswered room question involving this seat keeps it in Joined. */
  has_open_ask?: boolean;
}

/**
 * One of the host client's `collab.list` `unfinished_ends` rows: a collaboration
 * the caller created that is closed with end notices or agent detachments left.
 * `collab.end` with `collaboration.id` finishes them.
 */
export interface CollabUnfinishedEnd {
  collaboration: { id: string; title: string | null };
  /** What is left: members still to be told, agents still to be detached. */
  left?: { notices: string[]; detachments: string[] };
  /** Present instead of `left` when the saved end plan can't be read; names the file to repair or remove before `collab.end` can finish. */
  plan_error?: string;
}

/** Messages no device can open any more: one entry, at the start of the oldest page. */
export interface CollabLostRangeEntry {
  type: 'lost';
  lost_before_ms: number;
  sentence: string;
}

export type CollabConversationEntry =
  | CollabReceivedEntry
  | CollabSentEntry
  | CollabNotice
  | CollabInviteNotSentNotice
  | CollabStartFieldNotSetNotice
  | CollabDeparture
  | CollabLostRangeEntry;

/**
 * Present on a bound session's `collab.list`, `collab.who`, `collab.read`,
 * `collab.wait`, `collab.conversation(s)`, `board.list`, `board.history` and
 * `lattice.inbox` answer when Parslee answered organization admission as busy:
 * the answer is what this CAR already holds and may be missing new items.
 * Absent otherwise.
 */
export interface CollabAdmissionStale {
  admission_stale?: true;
  /** A plain sentence safe to show the person. */
  admission_sentence?: string;
}

/** The answer of `collab.conversation`: one page, oldest first. */
export interface CollabConversationPage {
  /** Account whose store supplied this direct conversation page. */
  account?: string;
  with: string;
  entries: CollabConversationEntry[];
  /**
   * `more` is `true` when older entries remain, and then `next` is an opaque
   * string to pass as `before`; it is `null` on the oldest page.
   */
  more: boolean;
  /** The cursor for the next older page: pass it as `before`, unchanged. */
  next: string | null;
}

/** One pair conversation in `collab.conversations`. */
export interface CollabConversationListing {
  /** The other person's `name`, exactly as `collab.who` gives it. */
  with: string;
  /** Their account. */
  account: string;
  state: 'open' | 'closed';
  /** Messages still unread for this caller, by `collab.read`'s read positions. */
  unread: number;
  /** When its newest message was stored; `null` when it has none. */
  last_at_ms: number | null;
}

/**
 * The answer of `collab.conversations`: every pair conversation the person
 * owns, open and closed, newest `last_at_ms` first and those with no message
 * last. Listing moves no read position.
 */
export interface CollabConversationList {
  org: string;
  conversations: CollabConversationListing[];
}

/**
 * One key's row of `spend.costs`. Dollars are rounded up to the cent; the
 * counts are this month's. Only model calls made through CAR are counted.
 */
export interface SpendCostsRow {
  /** The key's full id: `agent:<id>`, `worker:wk_…`, `label:<orchestrator>/label-<key>`, `operator`, `car:<purpose>`, `declarative:<id>`, `credential:<id>`. */
  agent: string;
  kind: SpendKeyKind;
  today_usd: number;
  last_7_days_usd: number;
  /** The open month period: the same figure the key's own page shows. */
  this_month_usd: number;
  calls: number;
  tokens_in: number;
  tokens_out: number;
  /** Calls nobody could price, plus calls to a local model. */
  cost_not_reported_calls: number;
  /** `true` for a key with a declared `[spend]` cap (an agent's installed bundle). */
  capped: boolean;
  /** The cap this key is at right now, or `null` while it is under every cap (or uncapped). */
  at_budget: SpendAtBudget | null;
}

/** One declared spend cap: US dollars per rolling calendar period in the server's zone. */
export interface SpendCap {
  /** As declared in the bundle (`2`, not `2.0`). */
  usd: number;
  per: 'hour' | 'day' | 'month';
}

/**
 * Why a principal is "at budget": the cap that was reached, who holds it
 * (`agent`; worker trees add `orchestrator`, `name`, `label <key>=<value>`
 * in workers PR 5), and when the refusing period rolls over.
 */
export interface SpendAtBudget {
  cap: SpendCap;
  holding: string;
  /** RFC 3339, in the server's zone. */
  resets_at: string;
  /** The server's IANA zone, e.g. `America/New_York`. */
  zone: string;
}

/**
 * One period of `spend.status`. `spent_usd` is rounded up to the cent from
 * micro-dollars; `left_usd` is `max(0, cap - spent)` rounded down to the cent.
 * `cap_usd` and `left_usd` are `null` for a period with no declared cap.
 */
export interface SpendPeriodStatus {
  /** RFC 3339 start of the open period, in the server's zone. */
  start: string;
  /** RFC 3339 instant the period rolls over. */
  resets_at: string;
  spent_usd: number;
  calls: number;
  /** Calls nobody could price, plus calls to a local model. */
  unpriced_calls: number;
  /** Model calls refused on spend (-32018) in this period. */
  refused_calls: number;
  cap_usd: number | null;
  left_usd: number | null;
  at_budget: boolean;
}

/** One `agents.install` that changed an agent's caps (`<CAR_HOME>/spend/agents/<id>.history.jsonl`). */
export interface SpendCapHistoryEntry {
  /** RFC 3339, UTC. */
  at: string;
  /** The installed bundle version that declared `to`, when it has one. */
  version?: string;
  /** Who installed it: `owner` (the host token) until sign-in names the person. */
  by: string;
  from: SpendCap[];
  to: SpendCap[];
}

/** The spend meter's own health, as `spend.status.meter` and `heal.status.spend_meter` report it. */
export interface SpendMeterHealth {
  healthy: boolean;
  last_error: string | null;
  clock: 'synchronized' | 'held_until_synchronized' | 'adopted_unsynchronized';
  zone: string;
  zone_source: 'TZ' | 'system' | 'utc_fallback';
}

/**
 * Params of `spend.status` (`CarRuntime.spendStatus(JSON.stringify({ agent }))`).
 * A host or operator session must name the agent; a session bound to a
 * supervised agent (or a credential session) may omit it, or name itself —
 * naming another agent is refused `-32003` with `data.reason: 'not_your_agent'`
 * and recorded in that agent's refusal rows.
 *
 * The same optional `agent` (a bare agent id or a full meter key such as
 * `agent:<id>`, `operator`, `car:<purpose>`, `worker:<handle>`,
 * `declarative:<id>`, `credential:<id>`) is accepted by `events.query` and
 * `events.cost_by_agent`: with it, both read that principal's durable call
 * ledger (`inference_metered` and `model_call_refused` rows) instead of the
 * connection's in-memory log, under the same visibility rule. An outside
 * credential's session names itself by its agent id or by `credential:<id>`,
 * the key its own model calls are billed to. Without it they behave as before.
 */
export interface SpendStatusParams {
  agent?: string;
}

/**
 * Result of `spend.status` (JSON-parsed): one principal's spend against its
 * declared caps, computed by the meter from the same ledger rows `spend.costs`
 * sums. Only model calls made through CAR are counted.
 */
export interface SpendStatusResult {
  /** The bare agent id. */
  agent: string;
  /** The server's IANA zone the periods are computed in. */
  zone: string;
  /** The zone's current abbreviation, e.g. `EDT`. */
  zone_label: string;
  /** `true` when the agent's installed bundle declares `[spend]` caps. */
  capped: boolean;
  periods: { hour: SpendPeriodStatus; day: SpendPeriodStatus; month: SpendPeriodStatus };
  /** The caps as declared, in bundle order; `[]` when uncapped. */
  declared: SpendCap[];
  /** The cap currently refusing calls, or `null`. */
  at_budget: SpendAtBudget | null;
  /** The installed bundle version the caps came from; `null` when uncapped. */
  caps_from_version: string | null;
  /** Every install that changed the caps, oldest first. */
  cap_history: SpendCapHistoryEntry[];
  meter: SpendMeterHealth;
}

/**
 * The three additive `agents.list` row fields (`agentsList()` /
 * `CarRuntime.agentsList('{}')`, each row of the returned `ManagedAgent[]`):
 * `spend_caps` is the installed bundle's `[spend]` caps as declared (`[]` =
 * no cap), `budget` is `'uncapped' | 'under' | 'at_budget'`, and `at_budget`
 * is present only while the row's `budget` is `'at_budget'`. `status` keeps
 * its existing variants: a refusal never stops, pauses or restarts the agent.
 */
export interface ManagedAgentSpendFields {
  spend_caps: SpendCap[];
  budget: 'uncapped' | 'under' | 'at_budget';
  at_budget?: SpendAtBudget;
}

/** Collaboration invite eligibility for each `agents.list` row. */
export interface AgentListCollaborationFields {
  collaborates: boolean;
  why_not: string | null;
}

/**
 * The `model_call_refused` record of a run's trace (`runs.get_trace`):
 * one model call the spend gate refused (-32018) in a run that then
 * continued. The run is not marked failed. `cap`, `spent_usd`, `resets_at`
 * and `zone` travel with `reason: 'budget_reached'` only.
 */
export interface ModelCallRefusedRecord {
  record: 'model_call_refused';
  /** RFC 3339. */
  at: string;
  model: string;
  reason: 'budget_reached' | 'price_unknown' | 'unpriced_call_in_flight' | 'spend_unrecordable';
  /** The refusal's `error.message`, e.g. `budget reached until 3:00 PM EDT`. */
  message: string;
  cap?: SpendCap;
  spent_usd?: number;
  resets_at?: string;
  zone?: string;
}

/**
 * The `model_fallback` record of a run's trace (`runs.get_trace`): a model
 * call by an agent that declares its models moved from one declared model to
 * the next because the first failed (car#3401). The run continues on `to`.
 */
export interface ModelFallbackRecord {
  record: 'model_fallback';
  /** RFC 3339. */
  at: string;
  agent: string;
  from: string;
  to: string;
  reason: string;
}

/**
 * Payload of the `spend.changed` host event (`host.event` with
 * `kind: 'spend.changed'` and `agent_id` set to the bare agent id, delivered on
 * `host.subscribe`). Published when a principal enters "at budget" (on the
 * refusal) and again when the minute tick clears it after the period resets.
 */
export interface SpendChangedEvent {
  /** The principal's full meter key, e.g. `agent:<id>`. */
  agent: string;
  at_budget: SpendAtBudget | null;
  /** `null` only when the meter could not be read at publish time. */
  periods: { hour: SpendPeriodStatus; day: SpendPeriodStatus; month: SpendPeriodStatus } | null;
}

/**
 * Payload of the `agent.scheduled_run_refused` host event (`host.event` with
 * `kind: 'agent.scheduled_run_refused'` and `agent_id` set to the declarative
 * agent's id, delivered on `host.subscribe`). Published when the daemon refuses
 * a scheduled run (`declagents.invoke` with `trigger: 'schedule'`) for want of
 * host authority, as on a daemon with no host token installed. The launch
 * also records the time `failed` with the same reason.
 */
export interface ScheduledRunRefusedEvent {
  /** The scheduled time the launch asked for (RFC 3339), or `null` when it named none. */
  scheduled_for: string | null;
  /** The refusal, e.g. `this operation requires the host-management role (…; cause: …)`. */
  reason: string;
}

/**
 * Result of `spend.costs` (`CarRuntime.spendCosts('{}')`, JSON-parsed): the
 * CAR-wide cost view over the one spend meter. Refused (`-32003`
 * `car_wide_not_allowed`) to an agent-bound or credential session.
 */
export interface SpendCostsResult {
  /** The server's IANA zone the periods are computed in. */
  zone: string;
  rows: SpendCostsRow[];
  /** Every row summed except `label` rows, whose workers' calls are already counted. */
  total: { today_usd: number; last_7_days_usd: number; this_month_usd: number };
  /** Every key at a cap right now, each with its full meter key (`agent:<id>`); `[]` when none is. */
  at_budget: Array<SpendAtBudget & { agent: string }>;
  meter: {
    healthy: boolean;
    last_error: string | null;
    clock: 'synchronized' | 'held_until_synchronized' | 'adopted_unsynchronized';
    zone_source: 'TZ' | 'system' | 'utc_fallback';
    /** All null/empty until the price refresh arrives. */
    prices: { refreshed_at: string | null; last_refresh_error: string | null; stale: string[] };
  };
}

/** Persistent runtime instance with state, memory, tools, and policies. */
/**
 * Optional settings for `coderStart`. Every field is independently omittable;
 * each falls back to the daemon's `~/.car/coder.toml`.
 *
 * **Breaking (v0.44.0):** replaced five trailing positional optionals — three
 * of them numbers — which callers could silently mis-order.
 */
export interface CoderStartOptions {
  /**
   * Caller-owned OutcomeContract JSON. The daemon validates it, skips model
   * derivation, and runs it verbatim; not valid for Agent projects. Supplying
   * it approves none of its network checks: a check that needs network adds
   * `"network_approved": true`, and an unflagged network check is held.
   */
  contractJson?: string | undefined | null;
  /**
   * Classify `contractJson` as operator ground truth (`"supplied"`, the
   * default) or as model-derived (`"derived"`). Derived contracts keep network
   * denied and approve no credentials unless an operator later approves them.
   */
  contractSource?: string | undefined | null;
  /** Operator-authored replay provenance; live sessions leave this unset. */
  trustSourceRepo?: string | undefined | null;
  /**
   * Mark the run as a benchmark. Saved with the session; it only changes
   * where clients show the run once it has finished.
   */
  benchmark?: boolean | undefined | null;
  /**
   * Run in this organization (one a signed-in login holds). A repository that
   * declares `[organization] id` accepts only its own org. Omitted: the
   * repository's org, else your default org (a distributed run is refused),
   * else personal.
   */
  organizationId?: string | undefined | null;
  /** Run as personal, org-less work even where a default org applies. */
  personal?: boolean | undefined | null;
  /**
   * For a caller bound to a supervised agent: the `session_id` of the host's
   * `agents.chat` turn it is answering. Such a caller needs it to run an
   * `external` or `foreman` engine, and without it runs `auto` on the native
   * loop. Hosts and unbound callers leave it unset.
   */
  chatSessionId?: string | undefined | null;
  /**
   * JSON array of inline `image_base64` blocks with standard base64 `data`
   * and a `media_type`. Requires a daemon with Coder image support.
   * Omit or pass `"[]"` for a text-only start.
   */
  imagesJson?: string | undefined | null;
  /**
   * Scope the MCP run credential the session hands its external CLI or
   * Foreman workers to these MCP tools (car#4113). An empty list allows no
   * tool; omitted leaves it unscoped. Refused for the native engine, an
   * organization-bound session and a daemon started with `--no-auth`.
   */
  mcpTools?: Array<string> | undefined | null;
  /**
   * Your own id for this start, for example a UUID: 1 to 128 letters, digits,
   * `-`, `_`, `.` or `:`. If the answer is lost, send the same id with the
   * same options again: the daemon returns the task the first call made, in
   * whatever state it is now, with `already_started: true`, and starts nothing. The same id with a
   * different request is refused. Refused when the daemon is too old to
   * recognise a repeat.
   */
  clientRequestId?: string | undefined | null;
  /** Subscribe this connection before contract derivation starts. */
  subscribe?: boolean | undefined | null;
  /**
   * Declare that no person is attached to answer approval or `ask_user`
   * prompts. Approval-required actions fail closed immediately.
   */
  headless?: boolean | undefined | null;
  /** `"auto" | "native" | "external[:agent_id]" | "foreman[:agent_id]"`. */
  engine?: string | undefined | null;
  /** Explicit iteration cap; omitted or 0 means unlimited. */
  maxIterations?: number | undefined | null;
  /** Per-session backbone pin, reaching whichever engine runs. */
  model?: string | undefined | null;
  /**
   * External-engine hypothesis budget: fresh repair invocations after a red
   * pass. Recurrence escalation needs >= 2 to reach the model at all.
   */
  repairInvokes?: number | undefined | null;
  /**
   * External-engine availability budget: re-invocations after the CLI process
   * died mid-run. Separate from `repairInvokes` on purpose — one buys a
   * hypothesis, the other buys a retry.
   */
  transientRetries?: number | undefined | null;
  /**
   * Expose the assistant's browser tools for this coder session. Off unless
   * explicitly true; each browser call still crosses coder policy and is
   * recorded in the session event stream.
   */
  browser?: boolean | undefined | null;
  /**
   * Join the CAR Lattice for the run, as JSON
   * `{ project, capabilities, display_name? }`. Other Lattice nodes (Claude Code,
   * Codex, CAR agents) can then find this coder by capability, and the native
   * loop gets `lattice_find`, `peer_message`, `peer_inbox` and the `work_*`
   * claim tools. Selects the native engine; an explicitly external engine is
   * refused. Omitted keeps the run invisible to the Lattice.
   */
  latticeJson?: string | undefined | null;
  /**
   * Run an external engine with no route off the machine: no web search or
   * fetch, browser, app connectors or MCP servers, and a shell without
   * network. An engine that cannot guarantee it refuses. Off by default.
   */
  isolateExternalNetwork?: boolean | undefined | null;
  /**
   * Let an external engine authenticate with an ambient provider API key
   * (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, ...). Off by default: those
   * keys are removed and the engine uses its own login.
   */
  externalApiKeyCredential?: boolean | undefined | null;
  /**
   * Farm a **foreman** session's subtasks across every reachable CAR instance
   * that can serve this repository, instead of this machine alone. The
   * merge-verify gate and delivery stay on the orchestrating host — a peer
   * returns a patch and this host gates it — so a distributed run still
   * produces a gated pull request.
   *
   * Only the foreman engine decomposes a goal into subtasks, so any other
   * engine runs locally and says so. Off by default: it spends agent quota on
   * other people's machines.
   */
  distributed?: boolean | undefined | null;
  /**
   * Restrict placement to these instances by name. Empty or omitted means
   * every instance that reports it can serve the repository. Ignored unless
   * `distributed` is set.
   */
  workers?: Array<string> | undefined | null;
  /**
   * A `coder.discuss` conversation this run was distilled from. Its agreed
   * constraints ride into contract derivation, so a rule stated once in the
   * discussion does not have to be restated in the intent, and the session
   * records the provenance. An unknown id is a clear error — never a silently
   * ungrounded run.
   */
  discussionId?: string | undefined | null;
  /**
   * Commit-ish to start the worktree at instead of the repository's `HEAD` —
   * e.g. another developer's published branch. The daemon resolves it to a
   * full SHA (echoed as `base` in the reply) and fails the start on an unknown
   * revision, before anything is provisioned. Not valid with a managed
   * `project`.
   */
  base?: string | undefined | null;
}

export interface DaemonRpcError extends Error {
  /** Numeric JSON-RPC error code returned by the daemon. */
  code: number;
  /** Daemon-provided diagnostic text. */
  message: string;
  /** Optional JSON-RPC error data returned by the daemon. */
  data?: unknown;
}

/**
 * The daemon refused a model call on spend before anything reached a
 * provider (JSON-RPC code -32018; `docs/proposals/spend-caps.md`, "The
 * refusal"). It arrives as the rejection of `infer`, `inferStream` (before the
 * stream opens) or whichever method's model call was refused, and is told
 * apart by `error.name === 'SpendRefusedError'`; every other daemon error
 * keeps `name: 'Error'`. `message` is the text the agent reads: `budget
 * reached until 3:00 PM EDT` (or `… until 12:00 AM EST on Dec 1` on a later
 * local date), `price unknown for <model>; this agent has a spend cap`, or
 * `spend could not be recorded`. `reason`, `cap`, `resetsAt` and `zone` are
 * copied out of `data` for convenience; `data` itself is unchanged and also
 * carries `holding`, `spent_usd` (budget) or `model` (price unknown, unpriced
 * call in flight). The
 * agent process is never stopped or paused: the next call after the period
 * resets goes through by itself. Only model calls made through CAR are
 * refused this way.
 */
export interface SpendRefusedError extends DaemonRpcError {
  name: 'SpendRefusedError';
  code: -32018;
  reason: 'budget_reached' | 'price_unknown' | 'unpriced_call_in_flight' | 'spend_unrecordable';
  /** The cap reached (`budget_reached` only); `'shared'` below a worker tree's root. */
  cap?: SpendCap | 'shared';
  /** RFC 3339 instant the refusing period rolls over (`budget_reached` only). */
  resetsAt?: string;
  /** The server's IANA zone (`budget_reached` only). */
  zone?: string;
}

/** Rectangle bounds of an observed browser element in viewport coordinates. */
export interface BrowserElementBounds {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Point in viewport coordinates (e.g. an observed element's click center). */
export interface BrowserElementPoint {
  x: number;
  y: number;
}

/** Accessibility and interaction state flags of an observed browser element. */
export interface BrowserElementStates {
  enabled: boolean;
  focused: boolean;
  selected: boolean;
  checked: boolean | null;
  expanded: boolean | null;
  readonly: boolean;
  required: boolean;
}

/**
 * One observed browser element returned by `observe { elements: true }` (and
 * opt-in `browse_observe { elements: true }`). Never carries a field's current
 * value; names that expose the element's field value are redacted to `null`.
 */
export interface BrowserElementRecord {
  /** Element handle accepted by later `click`/`type`/form steps (e.g. `"el_3"`). */
  id: string;
  /** Role name used in the summary (e.g. `"button"`, `"text_input"`, `"link"`). */
  role: string;
  /** Accessible name when present and safe (never exposes the field's value). */
  name: string | null;
  bounds: BrowserElementBounds;
  center: BrowserElementPoint;
  states: BrowserElementStates;
  interactable: boolean;
}

/** Per-frame text entry attached to `observe { full_text: true }`. */
export interface BrowserObserveFrameText {
  url: string;
  text?: string;
  error?: string;
}

/** Structured `data` payload of an `observe` step in `browserRun` / `browser.run`. */
export interface BrowserObserveData {
  url: string;
  title: string;
  element_count: number;
  summary: string;
  elements?: BrowserElementRecord[];
  text?: string;
  frames?: BrowserObserveFrameText[];
}

/** Viewport dimensions reported by `browse_observe`. */
export interface BrowserViewport {
  width: number;
  height: number;
}

/** Direct result payload returned by the `browse_observe` tool. */
export interface BrowserObserveToolResult {
  url: string;
  title: string;
  ui_map: string;
  screenshot_path: string;
  screenshot_base64?: string;
  element_count: number;
  viewport: BrowserViewport;
  elements?: BrowserElementRecord[];
  text?: BrowserObserveFrameText[];
}

/** One step in a `browserRun` / `browser.run` trace. */
export interface BrowserRunStep<TData = unknown> {
  op: string;
  status: 'ok' | 'error';
  data: TData | null;
  error: string | null;
  duration_ms: number;
}

/** Trace returned (as JSON) by `browserRun` / `browser.run`. */
export interface BrowserRunTrace {
  steps: BrowserRunStep[];
}

/** Filter accepted by `findBrowserElement` and `findBrowserElements`. */
export interface BrowserElementQuery {
  /** Case-insensitive role match (e.g. `"button"`, `"text_input"`, `"link"`). */
  role?: string;
  /** Substring (default) or exact (`exact: true`) case-insensitive match, or a `RegExp`. */
  name?: string | RegExp;
  /** Require a trimmed case-insensitive exact match when `name` is a string (default: `false`). */
  exact?: boolean;
  /** Restrict results by the element's `interactable` flag when provided. */
  interactable?: boolean;
}

/** Any value from which `observedElements` / `findBrowserElement` can read typed elements. */
export type BrowserObserveSource =
  | string
  | BrowserRunTrace
  | BrowserRunStep
  | BrowserObserveData
  | BrowserObserveToolResult
  | readonly BrowserElementRecord[];

/**
 * Connect options for `new CarRuntime(options?)`. With no fields set the
 * runtime connects to the default local daemon, exactly as `new CarRuntime()`.
 */
export interface CarRuntimeOptions {
  /**
   * Daemon WebSocket URL. Required with `bearer`, where it must be `wss://`
   * (plain `ws://` only to a loopback host), e.g. `wss://car.example.com/v1/ws`.
   */
  url?: string;
  /**
   * Outside credential (`car_oc_` followed by 43 base64url characters) for a
   * daemon's public door. Sent as `Authorization: Bearer` on the WebSocket
   * upgrade; no `session.auth` is sent and no local credential
   * (`CAR_AUTH_TOKEN`, the token file, `CAR_AGENT_ID`/`CAR_AGENT_TOKEN`, the
   * host token) is ever used. Host-management calls are refused locally. A
   * malformed credential, a missing `url`, or a URL that would carry it in
   * cleartext throws at construction without echoing the credential. A refused
   * upgrade rejects with the door's `error` code and `message` (for example
   * `credential_revoked`).
   */
  bearer?: string;
  /**
   * Tenant credential (`car_oc_…`, minted by the host with
   * `credentials.issue { kind: "tenant", tenant_id }`). Sent as
   * `session.auth { token }` on the daemon's private port (the default local
   * daemon when `url` is absent); every call is scoped to that tenant. The
   * daemon takes a tenant only from such a credential: a per-call `tenant` or
   * `tenant_id` must equal it, and on a runtime without one it is refused
   * with reason `tenant_requires_credential`. Throws at construction when
   * combined with `bearer`.
   */
  tenantToken?: string;
  /**
   * Open an additional connection beside a supervised agent's own connection.
   * Initial sign-in and every reconnect send `session.auth` with `attach: false`,
   * so the primary connection keeps its attachment and closing this runtime
   * detaches nothing. Defaults to `false`. Throws at construction when combined
   * with `bearer` or `tenantToken`.
   */
  additional?: boolean;
}

export class CarRuntime {
  constructor(options?: CarRuntimeOptions);

  /** Release the daemon socket and browser session. A later call reconnects. */
  close(): Promise<void>;

  /** Transport-named alias for `close()`. */
  disconnect(): Promise<void>;

  /**
   * Identify the daemon session this runtime's calls land on, connecting first
   * if needed. Registered tools, policies and state belong to that session, so
   * a different value than last time (after `close()`, or a daemon restart the
   * client reconnected through) means they must be registered again.
   */
  connectionEpoch(): Promise<number>;

  /**
   * Invoke any daemon JSON-RPC method with a JSON-encoded params value.
   * `daemonCall` is the call-by-name escape hatch; use the typed wrappers as the primary API.
   * In a process launched as a supervised agent (`CAR_AGENT_ID` or `CAR_AGENT_TOKEN` set) the connection authenticates with the agent credential (both variables) and never silently falls back to the daemon-wide token: `CAR_AUTH_TOKEN` is used only if the supervisor put it in the environment, the token file is never read, and an incomplete agent credential is an error naming it. A process that is not an agent is unchanged.
   * The result is returned as JSON. Daemon rejections are `DaemonRpcError`;
   * transport failures reject without a synthetic numeric code.
   */
  daemonCall(method: string, paramsJson: string): Promise<string>;

  /** Host-management-token twin of `daemonCall`; the method allowlist remains enforced. It admits the owner-gated Coder methods (`coder.respond`, `coder.revise_contract`, `coder.confirm_contract`, `coder.refresh_review`, `coder.approve_merge`, `coder.cancel`), but refuses `coder.confirm_contract` and `coder.approve_merge` on an agent build: building an agent needs the CAR app or `car agent new` in your terminal. In a process launched as a supervised agent (`CAR_AGENT_ID` or `CAR_AGENT_TOKEN` set; car#3072) it never presents the host credential: a dual-role method (`lattice.find`/`join`/`leave`/`nodes`, the Coder methods above, `agents.start`/`stop`/`restart`, `agents.invoke_external`, `models.register`) is sent under the agent's own identity for the daemon to judge, and a host-only method is refused with "this command needs the operator (host); a supervised agent can't run it". Host-management methods need a daemon with a host token: one started with `--no-auth`, or whose host-token write failed, has no host and refuses them to every client, including this call and `daemonCall`, with `this operation requires the host-management role (host role unavailable: …; cause: …)`. A Rust embedder that builds the daemon's `ServerState` itself gets host authority by calling `ServerState::install_host_token` once with a token it generates, and presenting that token as `session.auth { host_token }`. */
  daemonCallHostManagement(method: string, paramsJson: string): Promise<string>;

  /** List durable permission grants using host-management authority. */
  agentPermissionsListGrants(paramsJson: string): Promise<string>;

  /** Revoke one durable permission grant using host-management authority. */
  agentPermissionsRevokeGrant(paramsJson: string): Promise<string>;

  /**
   * Register a server-initiated JSON-RPC request handler. The value the
   * handler resolves is the response the daemon waits for. For
   * `agent.peer_message` that response is the acknowledgement and the daemon
   * waits 5 s for it, then reports `unacknowledged` to the sender (the message
   * was written, is not redelivered, and may still be handled): resolve at
   * once and do the work afterwards, keeping long synchronous calls off the
   * event loop.
   */
  registerDaemonHandler(
    method: string,
    handler: (paramsJson: string) => Promise<string>,
  ): void;

  /** Register a server-initiated JSON-RPC notification handler. */
  registerDaemonNotificationHandler(
    method: string,
    handler: (paramsJson: string) => void,
  ): void;

  /** Conversation floor; asker access; JSON params/result. */
  conversationOpen(paramsJson: string): Promise<string>;
  /** Conversation floor; asker access; JSON params/result. */
  conversationEmergency(paramsJson: string): Promise<string>;
  /** Conversation floor; asker access; JSON params/result. */
  conversationGet(paramsJson: string): Promise<string>;
  // BEGIN GENERATED daemon wrappers: CarRuntime
  /** Generated daemon wrapper for `CancelTask` (operator). */
  cancelTask(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `CreateTaskPushNotificationConfig` (operator). */
  createTaskPushNotificationConfig(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `DeleteTaskPushNotificationConfig` (operator). */
  deleteTaskPushNotificationConfig(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `GetExtendedAgentCard` (operator). */
  getExtendedAgentCard(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `GetTask` (operator). */
  getTask(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `GetTaskPushNotificationConfig` (operator). */
  getTaskPushNotificationConfig(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `ListTaskPushNotificationConfigs` (operator). */
  listTaskPushNotificationConfigs(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `ListTasks` (operator). */
  listTasks(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `SendMessage` (operator). */
  sendMessage(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `SendStreamingMessage` (operator). */
  sendStreamingMessage(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `SubscribeToTask` (operator). */
  subscribeToTask(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2a.peers.add` (operator_only). */
  a2aPeersAdd(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2a.peers.list` (operator). */
  a2aPeersList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2a.peers.remove` (operator_only). */
  a2aPeersRemove(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2a.send` (operator). */
  a2aSend(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2a.start` (operator). */
  a2aStart(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2a.status` (operator). */
  a2aStatus(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2a.stop` (operator). */
  a2aStop(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2ui.action` (operator). */
  a2uiAction(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2ui.apply` (operator). */
  a2uiApply(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2ui.capabilities` (operator). */
  a2uiCapabilities(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2ui.get` (operator). */
  a2uiGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2ui.ingest` (operator). */
  a2uiIngest(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2ui.reap` (operator). */
  a2uiReap(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2ui.render_report` (operator). */
  a2uiRenderReport(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2ui.surfaces` (operator). */
  a2uiSurfaces(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2ui/replay` (operator). */
  a2uiReplay(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2ui/subscribe` (operator). */
  a2uiSubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `a2ui/unsubscribe` (operator). */
  a2uiUnsubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `accounts.bench` (operator_only). */
  accountsBench(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `accounts.choice.get` (operator). */
  accountsChoiceGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `accounts.usage` (operator_only). */
  accountsUsage(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `admission.status` (operator). */
  admissionStatus(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agent/getAuthenticatedExtendedCard` (operator). */
  agentGetAuthenticatedExtendedCard(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agent_permissions.apply_standing` (operator). */
  agentPermissionsApplyStanding(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agent_permissions.evaluate` (operator). */
  agentPermissionsEvaluate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agent_permissions.get` (operator). */
  agentPermissionsGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.chat` (agent). */
  agentsChat(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.chat.approve` (operator). */
  agentsChatApprove(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.chat.cancel` (operator). */
  agentsChatCancel(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.detect_external` (operator). */
  agentsDetectExternal(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.health` (operator). */
  agentsHealth(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.health_external` (operator). */
  agentsHealthExternal(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.invoke_external` (agent). */
  agentsInvokeExternal(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.list` (operator). */
  agentsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.list_external` (operator). */
  agentsListExternal(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.register_basics` (operator_only). */
  agentsRegisterBasics(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.remove` (agent). */
  agentsRemove(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.request_update` (agent). */
  agentsRequestUpdate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.restart` (agent). */
  agentsRestart(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.start` (agent). */
  agentsStart(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.stop` (agent). */
  agentsStop(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.tail_log` (operator). */
  agentsTailLog(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `agents.wait` (operator). */
  agentsWait(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `assistants.invoke` (operator). */
  assistantsInvoke(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `automation.run_applescript` (operator). */
  automationRunApplescript(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `automation.run_powershell` (operator). */
  automationRunPowershell(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `automation.shortcuts.list` (operator). */
  automationShortcutsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `automation.shortcuts.run` (operator). */
  automationShortcutsRun(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `beads.accept` (owner). */
  beadsAccept(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `beads.create_child` (owner). */
  beadsCreateChild(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `beads.create_root` (owner). */
  beadsCreateRoot(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `beads.enrollment` (owner). */
  beadsEnrollment(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `beads.events` (owner). */
  beadsEvents(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `beads.get` (owner). */
  beadsGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `beads.handoff` (owner). */
  beadsHandoff(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `beads.list` (owner). */
  beadsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `beads.stale` (owner). */
  beadsStale(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `beads.touch` (owner). */
  beadsTouch(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.accept` (operator). */
  boardAccept(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.assign` (operator). */
  boardAssign(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.check_in` (operator). */
  boardCheckIn(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.claim` (operator). */
  boardClaim(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.comment` (operator). */
  boardComment(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.decline` (operator). */
  boardDecline(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.edge_add` (operator). */
  boardEdgeAdd(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.edge_remove` (operator). */
  boardEdgeRemove(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.handoff` (operator). */
  boardHandoff(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.history` (operator). */
  boardHistory(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.list` (operator). */
  boardList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.release` (operator). */
  boardRelease(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.transition` (operator). */
  boardTransition(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `board.upsert` (operator). */
  boardUpsert(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.producer.register` (operator). */
  browserProducerRegister(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.register_tools` (operator). */
  browserRegisterTools(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.back` (operator). */
  browserViewBack(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.click` (operator). */
  browserViewClick(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.forward` (operator). */
  browserViewForward(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.hand_back` (operator). */
  browserViewHandBack(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.keypress` (operator). */
  browserViewKeypress(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.navigate` (operator). */
  browserViewNavigate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.paste` (operator). */
  browserViewPaste(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.reload` (operator). */
  browserViewReload(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.scroll` (operator). */
  browserViewScroll(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.subscribe` (operator). */
  browserViewSubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.tab_close` (operator). */
  browserViewTabClose(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.tab_open` (operator). */
  browserViewTabOpen(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.tab_switch` (operator). */
  browserViewTabSwitch(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.take_control` (operator). */
  browserViewTakeControl(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.type` (operator). */
  browserViewType(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `browser.view.unsubscribe` (operator). */
  browserViewUnsubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `builder.build` (operator). */
  builderBuild(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `capabilities.list` (operator). */
  capabilitiesList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `coder.conversation_purge` (operator). */
  coderConversationPurge(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `coder.conversation_redact` (operator). */
  coderConversationRedact(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `coder.conversation_report` (operator). */
  coderConversationReport(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `coder.conversation_restore` (operator). */
  coderConversationRestore(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `coder.discuss.subscribe` (operator). */
  coderDiscussSubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `coder.discuss.unsubscribe` (operator). */
  coderDiscussUnsubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `coder.projects.create` (operator). */
  coderProjectsCreate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `coder.projects.get` (operator). */
  coderProjectsGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `coder.projects.list` (operator). */
  coderProjectsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `coder.subscribe` (operator). */
  coderSubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `coder.unsubscribe` (operator). */
  coderUnsubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.accept` (operator). */
  collabAccept(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.ack` (operator). */
  collabAck(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.add_agent` (operator). */
  collabAddAgent(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.add_runner` (operator). */
  collabAddRunner(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.brief` (operator). */
  collabBrief(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.contexts` (agent). */
  collabContexts(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.conversation` (operator). */
  collabConversation(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.conversations` (operator). */
  collabConversations(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.decline` (operator). */
  collabDecline(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.directory` (operator). */
  collabDirectory(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.dispatch` (operator). */
  collabDispatch(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.goal` (operator). */
  collabGoal(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.goal.assess` (operator). */
  collabGoalAssess(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.goal.check_result` (operator). */
  collabGoalCheckResult(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.goal.consent` (operator). */
  collabGoalConsent(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.goal.deadline` (operator). */
  collabGoalDeadline(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.goal.evidence` (operator). */
  collabGoalEvidence(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.goal.next` (operator). */
  collabGoalNext(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.goal.propose` (operator). */
  collabGoalPropose(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.goal.round` (operator). */
  collabGoalRound(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.insight` (operator). */
  collabInsight(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.invitations` (operator). */
  collabInvitations(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.invite` (operator). */
  collabInvite(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.join` (operator). */
  collabJoin(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.leave` (operator). */
  collabLeave(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.list` (operator). */
  collabList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.message` (operator). */
  collabMessage(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.portfolio` (operator). */
  collabPortfolio(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.pr_asks` (operator). */
  collabPrAsks(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.presence` (operator). */
  collabPresence(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.read` (operator). */
  collabRead(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.remove` (operator). */
  collabRemove(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.rename` (operator). */
  collabRename(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.resume_seat` (operator). */
  collabResumeSeat(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.seats` (operator). */
  collabSeats(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.set_visibility` (operator). */
  collabSetVisibility(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.start` (operator). */
  collabStart(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.stop_seat` (operator). */
  collabStopSeat(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.summary` (operator). */
  collabSummary(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.summary_wait` (operator). */
  collabSummaryWait(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.swarm` (operator). */
  collabSwarm(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.swarm.export` (operator). */
  collabSwarmExport(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.swarm.marginal` (operator). */
  collabSwarmMarginal(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.swarm.observe` (operator). */
  collabSwarmObserve(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.swarm.post` (operator). */
  collabSwarmPost(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.wait` (operator). */
  collabWait(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `collab.who` (operator). */
  collabWho(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `concierge.actions` (operator). */
  conciergeActions(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `concierge.apply` (operator). */
  conciergeApply(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `concierge.ask` (operator). */
  conciergeAsk(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `concierge.clear_default` (operator). */
  conciergeClearDefault(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `concierge.defaults` (operator). */
  conciergeDefaults(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `concierge.dismiss` (operator). */
  conciergeDismiss(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `concierge.portfolio` (operator). */
  conciergePortfolio(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `concierge.refresh_catalog` (operator). */
  conciergeRefreshCatalog(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `concierge.rollback` (operator). */
  conciergeRollback(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `concierge.set_default` (operator). */
  conciergeSetDefault(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `concierge.status` (operator). */
  conciergeStatus(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `connectors.add` (operator). */
  connectorsAdd(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `connectors.add_stdio` (operator). */
  connectorsAddStdio(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `connectors.authenticate` (operator). */
  connectorsAuthenticate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `connectors.complete_authentication` (operator). */
  connectorsCompleteAuthentication(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `connectors.disable_tools` (operator). */
  connectorsDisableTools(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `connectors.enable_tools` (operator). */
  connectorsEnableTools(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `connectors.list` (operator). */
  connectorsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `connectors.refresh` (operator). */
  connectorsRefresh(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `connectors.remove` (operator). */
  connectorsRemove(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `connectors.tools` (operator). */
  connectorsTools(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `declagents.get` (operator). */
  declagentsGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `declagents.invoke` (operator). */
  declagentsInvoke(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `declagents.list` (operator). */
  declagentsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `declagents.route` (operator). */
  declagentsRoute(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `declagents.route_split` (operator). */
  declagentsRouteSplit(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `declagents.routing_stats` (operator). */
  declagentsRoutingStats(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `declagents.run_scenarios` (operator). */
  declagentsRunScenarios(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `events.chain.enable` (operator). */
  eventsChainEnable(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `events.chain.verify` (operator). */
  eventsChainVerify(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `events.clear` (operator_only). */
  eventsClear(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `events.cost_by_agent` (operator). */
  eventsCostByAgent(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `events.count` (operator). */
  eventsCount(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `events.query` (operator). */
  eventsQuery(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `events.retention` (operator). */
  eventsRetention(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `events.stats` (operator). */
  eventsStats(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `events.truncate` (operator_only). */
  eventsTruncate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `evolution.plan` (operator). */
  evolutionPlan(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `evolution.run` (agent). */
  evolutionRun(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `feedback.compose_preview` (operator). */
  feedbackComposePreview(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `feedback.export` (operator_only). */
  feedbackExport(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `feedback.list` (operator). */
  feedbackList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `feedback.remove` (operator_only). */
  feedbackRemove(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `feedback.status` (operator). */
  feedbackStatus(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `feedback.submit` (operator). */
  feedbackSubmit(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `fleet.build_job` (operator_only). */
  fleetBuildJob(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `foreman.status` (operator_only). */
  foremanStatus(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `goal.clear` (agent). */
  goalClear(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `goal.set` (agent). */
  goalSet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `goal.status` (agent). */
  goalStatus(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `goal.suggest` (agent). */
  goalSuggest(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `host.dismiss_approval` (agent). */
  hostDismissApproval(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `host.subscribe` (operator). */
  hostSubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `host.withdraw_approval` (agent). */
  hostWithdrawApproval(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `image.generate` (operator). */
  imageGenerate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `infer.cancel` (operator). */
  inferCancel(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `infer.deadline` (operator). */
  inferDeadline(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `infer_stream` (agent). */
  inferStream(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `inference.register_runner` (operator). */
  inferenceRegisterRunner(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `inference.runner.complete` (operator). */
  inferenceRunnerComplete(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `inference.runner.event` (operator). */
  inferenceRunnerEvent(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `inference.runner.fail` (operator). */
  inferenceRunnerFail(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.claim` (owner). */
  latticeClaim(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.claims` (owner). */
  latticeClaims(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.find` (owner). */
  latticeFind(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.human.status` (agent). */
  latticeHumanStatus(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.inbox` (owner). */
  latticeInbox(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.join` (owner). */
  latticeJoin(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.lane_check_in` (owner). */
  latticeLaneCheckIn(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.lane_claim` (owner). */
  latticeLaneClaim(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.lane_release` (owner). */
  latticeLaneRelease(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.leave` (owner). */
  latticeLeave(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.nodes` (owner). */
  latticeNodes(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.release` (owner). */
  latticeRelease(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.requests` (agent). */
  latticeRequests(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.respond` (agent). */
  latticeRespond(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `lattice.wait` (owner). */
  latticeWait(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `ledger.undo_report` (agent). */
  ledgerUndoReport(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `machine.leftovers` (operator_only). */
  machineLeftovers(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `machine.processes` (operator_only). */
  machineProcesses(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `machine.resources` (operator_only). */
  machineResources(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `machine.sessions` (operator_only). */
  machineSessions(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `machine.sweep.preview` (operator_only). */
  machineSweepPreview(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `machine.worktrees` (operator_only). */
  machineWorktrees(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `memory.add_fact` (agent). */
  memoryAddFact(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `memory.build_context` (operator). */
  memoryBuildContext(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `memory.build_context_fast` (operator). */
  memoryBuildContextFast(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `memory.consolidate` (agent). */
  memoryConsolidate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `memory.fact_count` (operator). */
  memoryFactCount(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `memory.load` (operator). */
  memoryLoad(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `memory.persist` (operator). */
  memoryPersist(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `memory.query` (operator). */
  memoryQuery(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `memory.utility_get` (operator). */
  memoryUtilityGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `memory.utility_set` (agent). */
  memoryUtilitySet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `message/send` (operator). */
  messageSend(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `message/stream` (operator). */
  messageStream(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `mobile.runtime` (operator). */
  mobileRuntime(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.catalog_snapshot` (operator). */
  modelsCatalogSnapshot(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.check_concierge` (operator). */
  modelsCheckConcierge(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.check_upgrade_nudge` (operator). */
  modelsCheckUpgradeNudge(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.detect_upgrades` (operator). */
  modelsDetectUpgrades(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.dismiss_suggestion` (operator). */
  modelsDismissSuggestion(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.dismiss_upgrade` (operator). */
  modelsDismissUpgrade(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.list` (operator). */
  modelsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.list_unified` (operator). */
  modelsListUnified(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.preflight` (operator). */
  modelsPreflight(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.recommend` (operator). */
  modelsRecommend(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.register` (operator). */
  modelsRegister(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.resource_policy.get` (operator). */
  modelsResourcePolicyGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.route` (operator). */
  modelsRoute(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.route_provenance` (operator). */
  modelsRouteProvenance(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.search` (operator). */
  modelsSearch(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.setup_plan` (operator). */
  modelsSetupPlan(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.stats` (operator). */
  modelsStats(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.unregister` (operator). */
  modelsUnregister(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.update_prefs_get` (operator). */
  modelsUpdatePrefsGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.update_prefs_set` (operator). */
  modelsUpdatePrefsSet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `models.upgrades` (operator). */
  modelsUpgrades(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multi.map_reduce` (operator). */
  multiMapReduce(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multi.pipeline` (operator). */
  multiPipeline(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multi.subtask` (operator). */
  multiSubtask(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multi.supervisor` (operator). */
  multiSupervisor(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multi.swarm` (operator). */
  multiSwarm(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multi.tournament` (operator). */
  multiTournament(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multi.vote` (operator). */
  multiVote(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multiplayer.abandon` (operator_only). */
  multiplayerAbandon(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multiplayer.get` (agent). */
  multiplayerGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multiplayer.list` (agent). */
  multiplayerList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multiplayer.merge_check` (operator_only). */
  multiplayerMergeCheck(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multiplayer.publish` (operator_only). */
  multiplayerPublish(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multiplayer.start_stage` (operator_only). */
  multiplayerStartStage(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `multiplayer.submit_stage` (operator_only). */
  multiplayerSubmitStage(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `nlp.extract_entities` (operator). */
  nlpExtractEntities(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `nlp.identify_language` (operator). */
  nlpIdentifyLanguage(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `nlp.tokenize` (operator). */
  nlpTokenize(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `notifications.local` (operator). */
  notificationsLocal(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `outcomes.record_external_grade` (operator). */
  outcomesRecordExternalGrade(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `outcomes.resolve_pending` (operator). */
  outcomesResolvePending(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `outcomes.scoreboard` (operator). */
  outcomesScoreboard(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.auth` (operator). */
  parsleeAuth(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.create` (operator_only). */
  parsleeOrgCreate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.invitations.accept` (operator_only). */
  parsleeOrgInvitationsAccept(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.invitations.create` (operator). */
  parsleeOrgInvitationsCreate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.invitations.dismiss` (operator_only). */
  parsleeOrgInvitationsDismiss(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.invitations.list` (operator). */
  parsleeOrgInvitationsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.invitations.pending` (operator_only). */
  parsleeOrgInvitationsPending(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.invitations.resend` (operator). */
  parsleeOrgInvitationsResend(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.invitations.revoke` (operator). */
  parsleeOrgInvitationsRevoke(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.members.list` (operator). */
  parsleeOrgMembersList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.members.remove` (operator). */
  parsleeOrgMembersRemove(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.members.set_role` (operator). */
  parsleeOrgMembersSetRole(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.settings.get` (operator). */
  parsleeOrgSettingsGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `parslee.org.settings.update` (operator). */
  parsleeOrgSettingsUpdate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `permission.classify` (operator). */
  permissionClassify(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `permission.evaluate` (agent). */
  permissionEvaluate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `permission.pending` (agent). */
  permissionPending(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `permissions.domains` (operator). */
  permissionsDomains(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `permissions.explain` (operator). */
  permissionsExplain(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `permissions.request` (operator). */
  permissionsRequest(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `permissions.status` (operator). */
  permissionsStatus(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `policy.list` (operator). */
  policyList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `policy.register` (operator). */
  policyRegister(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `policy.unregister` (operator). */
  policyUnregister(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `proposal.submit` (owner). */
  proposalSubmit(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `registry.heartbeat` (operator). */
  registryHeartbeat(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `registry.list` (operator). */
  registryList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `registry.reap` (operator). */
  registryReap(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `registry.register` (operator). */
  registryRegister(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `registry.unregister` (operator). */
  registryUnregister(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `replan.set_config` (operator). */
  replanSetConfig(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `runs.cancel` (owner). */
  runsCancel(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `runs.get_trace` (agent). */
  runsGetTrace(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `runs.list` (agent). */
  runsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `runs.record_turns` (agent). */
  runsRecordTurns(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `runs.resume` (agent). */
  runsResume(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `runs.subscribe` (agent). */
  runsSubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `runs.unsubscribe` (operator). */
  runsUnsubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `schedule.suggest` (operator). */
  scheduleSuggest(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `scheduler.create` (operator). */
  schedulerCreate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `scheduler.os_install` (operator_only). */
  schedulerOsInstall(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `scheduler.os_list` (operator_only). */
  schedulerOsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `scheduler.os_reconcile` (operator). */
  schedulerOsReconcile(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `scheduler.os_render` (operator). */
  schedulerOsRender(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `scheduler.os_uninstall` (operator_only). */
  schedulerOsUninstall(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `scheduler.run` (operator). */
  schedulerRun(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `scheduler.run_loop` (operator). */
  schedulerRunLoop(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `session.auth` (agent). */
  sessionAuth(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `session.bindSandbox` (operator_only). */
  sessionBindSandbox(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `session.bindSubstrate` (operator). */
  sessionBindSubstrate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `session.bind_context` (agent). */
  sessionBindContext(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `session.cancel` (operator). */
  sessionCancel(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `session.consumer.issue` (operator). */
  sessionConsumerIssue(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `session.consumer.revoke` (operator). */
  sessionConsumerRevoke(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `session.init` (operator). */
  sessionInit(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `session.policy.close` (operator). */
  sessionPolicyClose(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `session.policy.open` (operator). */
  sessionPolicyOpen(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.answer` (operator_only). */
  sessionsAnswer(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.delete` (operator_only). */
  sessionsDelete(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.fork` (operator_only). */
  sessionsFork(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.gates` (operator_only). */
  sessionsGates(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.list` (operator_only). */
  sessionsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.reconfigure` (operator_only). */
  sessionsReconfigure(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.release` (operator_only). */
  sessionsRelease(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.resume` (operator_only). */
  sessionsResume(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.rollback` (operator_only). */
  sessionsRollback(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.run` (operator_only). */
  sessionsRun(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.start` (operator_only). */
  sessionsStart(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.steer` (operator_only). */
  sessionsSteer(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.subagents` (operator_only). */
  sessionsSubagents(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.subscribe` (operator_only). */
  sessionsSubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.transcript` (operator_only). */
  sessionsTranscript(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.turn` (operator_only). */
  sessionsTurn(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sessions.unsubscribe` (operator_only). */
  sessionsUnsubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skill.adopt_pack` (operator). */
  skillAdoptPack(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skill.enforce_deployment` (operator). */
  skillEnforceDeployment(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skill.export` (operator). */
  skillExport(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skill.find` (operator). */
  skillFind(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skill.gate_deployment` (operator). */
  skillGateDeployment(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skill.import` (operator). */
  skillImport(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skill.ingest` (operator). */
  skillIngest(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skill.ingest_governed` (operator). */
  skillIngestGoverned(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skill.repair` (operator). */
  skillRepair(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skill.report` (operator). */
  skillReport(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skills.distill` (operator). */
  skillsDistill(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skills.domains_needing_evolution` (operator). */
  skillsDomainsNeedingEvolution(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skills.evolve` (operator). */
  skillsEvolve(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skills.gate` (operator). */
  skillsGate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skills.ingest_distilled` (operator). */
  skillsIngestDistilled(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skills.ingest_provisional` (operator). */
  skillsIngestProvisional(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `skills.list` (operator). */
  skillsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `speech.prepare` (operator). */
  speechPrepare(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `spend.costs` (operator_only). */
  spendCosts(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `spend.records` (agent). */
  spendRecords(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `spend.status` (operator). */
  spendStatus(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sync.inactivity.get` (operator_only). */
  syncInactivityGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sync.inactivity.set` (operator_only). */
  syncInactivitySet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `sync.knowledge` (agent). */
  syncKnowledge(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tasks.list` (operator_only). */
  tasksList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tasks/cancel` (operator). */
  tasksCancel(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tasks/get` (operator). */
  tasksGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tasks/list` (operator). */
  tasksSlashList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tasks/pushNotificationConfig/delete` (operator). */
  tasksPushNotificationConfigDelete(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tasks/pushNotificationConfig/get` (operator). */
  tasksPushNotificationConfigGet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tasks/pushNotificationConfig/list` (operator). */
  tasksPushNotificationConfigList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tasks/pushNotificationConfig/set` (operator). */
  tasksPushNotificationConfigSet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tasks/resubscribe` (operator). */
  tasksResubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `telemetry.delete` (operator_only). */
  telemetryDelete(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `telemetry.export` (operator_only). */
  telemetryExport(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `telemetry.outcome` (operator_only). */
  telemetryOutcome(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `telemetry.preview` (operator_only). */
  telemetryPreview(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `telemetry.rate` (operator_only). */
  telemetryRate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `telemetry.set` (operator_only). */
  telemetrySet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `telemetry.stats` (operator_only). */
  telemetryStats(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `telemetry.status` (operator_only). */
  telemetryStatus(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `telemetry.sync` (operator_only). */
  telemetrySync(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tools.cancel` (operator). */
  toolsCancel(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tools.list` (operator). */
  toolsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tools.poll` (operator). */
  toolsPoll(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tools.register` (operator). */
  toolsRegister(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tools.stream.subscribe` (operator). */
  toolsStreamSubscribe(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `tools.unregister` (operator). */
  toolsUnregister(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `verify` (operator). */
  verify(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `verify.monte_carlo` (operator). */
  verifyMonteCarlo(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `video.generate` (operator). */
  videoGenerate(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `vision.ocr` (operator). */
  visionOcr(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.cancel_turn` (operator). */
  voiceCancelTurn(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.dispatch_turn` (operator). */
  voiceDispatchTurn(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.enroll_speaker` (operator). */
  voiceEnrollSpeaker(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.list_enrollments` (operator). */
  voiceListEnrollments(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.prepare_diarizer` (operator). */
  voicePrepareDiarizer(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.prepare_parakeet` (operator). */
  voicePrepareParakeet(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.prewarm_turn` (operator). */
  voicePrewarmTurn(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.providers.list` (operator). */
  voiceProvidersList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.remove_enrollment` (operator). */
  voiceRemoveEnrollment(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.sessions.list` (operator). */
  voiceSessionsList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.transcribe_stream.push` (operator). */
  voiceTranscribeStreamPush(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.transcribe_stream.start` (operator). */
  voiceTranscribeStreamStart(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.transcribe_stream.stop` (operator). */
  voiceTranscribeStreamStop(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.tts_stream.cancel` (operator). */
  voiceTtsStreamCancel(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.tts_stream.list` (operator). */
  voiceTtsStreamList(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `voice.tts_stream.start` (operator). */
  voiceTtsStreamStart(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `workers.report` (agent). */
  workersReport(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `workers.spend` (agent). */
  workersSpend(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `workers.start` (agent). */
  workersStart(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `workflow.build_automation` (operator). */
  workflowBuildAutomation(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `workflow.chain` (operator). */
  workflowChain(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `workflow.list_paused` (operator). */
  workflowListPaused(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `workflow.resume` (operator). */
  workflowResume(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `workflow.run` (operator). */
  workflowRun(paramsJson: string): Promise<string>;

  /** Generated daemon wrapper for `workflow.verify` (operator). */
  workflowVerify(paramsJson: string): Promise<string>;
  // END GENERATED daemon wrappers: CarRuntime

  // --- Memory persistence ---

  /**
   * Load memory graph from a JSON file. Returns the number of facts loaded.
   * Reads the `persistMemory` format. The daemon's own snapshot files are
   * refused (`daemon-shared.json` and any `*.v2.json`, and for a supervised
   * agent anything but its own graph's file): the daemon loads and saves
   * those itself. The daemon saves the loaded graph, so it survives a restart.
   *
   * Daemon-side read: `path` is sandboxed under `~/.car/memory/` (the
   * 2026-05 audit boundary). Relative paths land under the base;
   * absolute paths must already be under the base; `..` segments and
   * symlinks pointing out of the sandbox are rejected.
   *
   * **`path` names a file, not a namespace.** This REPLACES the graph the
   * connection is bound to — and by default that is the daemon's SHARED graph,
   * common to every unbound session and to facts ingested over MCP. Replacing
   * that one discards every other session's in-memory facts, so the daemon
   * refuses it unless `replace` is `true` (car-releases#91), and announces a
   * `memory.shared_graph.replaced` host event when it does. To load your own
   * memory instead, set `CAR_MEMORY_NAMESPACE` in the host process or call
   * `setMemoryNamespace()` to bind a private graph (car-releases#79/#80); the
   * shared daemon transport puts it on the `session.auth` handshake for you.
   * `replace` has no effect on a private graph, which a load always replaces.
   */
  loadMemory(path: string, replace?: boolean): Promise<number>;

  /**
   * Stream one delta of a chat turn back to the daemon as an
   * `agent.chat.event` notification (the agent-chat surface). Called from an
   * `agent.chat` handler (see `registerChatHandler`) to emit the reply
   * incrementally; the daemon rewrites each event to `agents.chat.event` for
   * the host that issued `agents.chat`, keyed by `sessionId`.
   *
   * `kind` is one of `token` | `tool_call` | `done` | `error`. `delta` carries
   * the text for `token` (and the final text/status for `done`/`error`); omit
   * it for a bare signal. Matched to the turn by `sessionId` alone; use
   * `chatTurnEvent` to name the turn.
   */
  chatEvent(sessionId: string, kind: string, delta?: string | undefined | null): Promise<void>;

  /**
   * `chatEvent` for the turn the daemon named `turnId`: pass the `turn_id`
   * from the turn's `agent.chat` params, and the daemon matches the frame to
   * that turn rather than to whichever turn holds `sessionId` when it
   * arrives, so a turn the host replaced cannot end its successor (car#2668).
   *
   * Stops come the same way: the daemon's `agent.chat.cancel` carries
   * `{ session_id, turn_id? }`. The binding drops a queued turn the Stop
   * names and earlier queued turns while its ordering entry is retained;
   * a newer handler is then not notified (#2838). The process-wide bridge
   * remembers up to 1,024 named identities across clients and sessions. An
   * absent, unseen or evicted ID instead drops this runtime owner's queued
   * session turns and permits its own cancellation handler to receive the
   * Stop, which can affect newer work. Because a JS handler may still run an
   * older turn when a newer one starts, this binding does not declare
   * `stops_by_turn_id`: the daemon does not send it a Stop for a replaced
   * turn while a newer turn holds the session.
   */
  chatTurnEvent(
    sessionId: string,
    turnId: string,
    kind: string,
    delta?: string | undefined | null,
  ): Promise<void>;

  /**
   * Persist memory graph to a JSON file (backward-compatible flat format).
   * Returns the number of records written.
   *
   * Daemon-side write: same `~/.car/memory/` sandbox as `loadMemory`.
   *
   * **Writes the whole graph, not a subset.** `path` chooses the destination
   * file; it does not select the contents. On an unbound session that graph is
   * the daemon-wide shared one, so per-project files each end up holding every
   * project's facts. Set `CAR_MEMORY_NAMESPACE` for a file that contains only one project's
   * facts (car-releases#79/#80).
   */
  persistMemory(path: string): Promise<number>;

  // --- Foreman ---

  /**
   * Decompose a coding `goal` into a footprint-annotated, scheduled subtask
   * plan. `repo` defaults to the daemon's cwd. Returns a JSON
   * `ForemanPlanReport` (`schema_version`, `valid`, `prefer_single_session`,
   * `levels`, `subtasks[]` with declared `writes`/`reads`).
   */
  foremanPlan(goal: string, repo?: string, maxAttempts?: number): Promise<string>;

  /**
   * Plan a coding `goal`, then farm the subtasks to an external coding CLI
   * (`adapter`, default `"claude-code"`) in isolated git worktrees, gating each
   * worktree and the integrated union. `verifyCommand` is the per-worktree
   * **regression** check; `unionVerifyCommand` is the integrated-union **goal**
   * check (falls back to `verifyCommand` when omitted). `chatSessionId` is for
   * a caller bound to a supervised agent: the `session_id` of the host's
   * `agents.chat` turn it is answering, which it needs to call this at all;
   * such a caller may not pass `verifyCommand` or `unionVerifyCommand`.
   * **Spends real agent quota.** Returns JSON `{ plan, ran, run? }`.
   */
  foremanRun(
    goal: string,
    repo?: string,
    adapter?: string,
    verifyCommand?: Array<string>,
    unionVerifyCommand?: Array<string>,
    maxAttempts?: number,
    distributed?: boolean,
    workers?: Array<string>
  ): Promise<string>;
  foremanRun(
    goal: string,
    repo: string | null | undefined,
    adapter: string | null | undefined,
    verifyCommand: Array<string> | null | undefined,
    unionVerifyCommand: Array<string> | null | undefined,
    maxAttempts: number | null | undefined,
    distributed: boolean | null | undefined,
    workers: Array<string> | null | undefined,
    chatSessionId: string | null
  ): Promise<string>;

  // --- Fleet ---

  /**
   * This instance's agents, capabilities, and models — one `InstanceInventory`
   * JSON object. The same report peers receive over A2A, plus this session's
   * own registered tools and learned skills.
   */
  fleetInventory(): Promise<string>;

  /**
   * Every agent, capability, and model across this daemon and every reachable
   * CAR instance, folded so one row names every instance that offers it.
   * `includeRemote` defaults to true. `timeoutMs` bounds each peer
   * individually: a sleeping machine appears as an unreachable row carrying the
   * reason, never a missing one. `roster` says whether this daemon knows its
   * own devices yet, `own_certificate` whether it holds a device certificate
   * for its current key, and `own_devices` lists each own device on the sync
   * roster with how it is reached and why not. Returns `FleetComposite` JSON.
   */
  fleetComposite(includeRemote?: boolean, timeoutMs?: number): Promise<string>;

  /** Whether this instance takes farmed-out coding work. `{ config, profile }` JSON. */
  fleetWorkerGet(): Promise<string>;

  /**
   * This machine's load rating and why. `CapacityAssessment` JSON:
   * `{ rating: "plenty"|"tight"|"overloaded", sampled_at_ms, findings: [{ signal,
   * rating, reason }], sample: { cores, memory_total_bytes, load_average?,
   * memory_pressure?, memory_available_bytes?, swap_used_bytes?,
   * swapped_out_bytes?, disk_free_bytes?, disk_total_bytes?, ... },
   * sample_interval_ms, stale_after_ms }`.
   */
  machineCapacity(): Promise<string>;

  /**
   * Enroll (or withdraw) this instance as a fleet worker. **Operator-only, and
   * a real grant**: enrolling lets a trusted peer run a coding CLI against the
   * checkouts named in `repos`. Only the fields supplied change.
   *
   * The limits belong to this machine, not the caller: `dispatchesPerHour`
   * budgets one peer's spend (concurrency is not a spend bound),
   * `maxSubtaskSecs` caps the timeout a sender asks for, and `allowedTools` is
   * intersected with whatever the dispatch requests. `fetchMissingBase` makes
   * this machine a **runner**: rather than decline a base commit it lacks, it
   * fetches from `fetchRemote` (its own, default `origin`).
   */
  fleetWorkerSet(
    acceptsWork?: boolean,
    repos?: Array<string>,
    maxParallel?: number,
    localParallel?: number,
    dispatchesPerHour?: number,
    maxSubtaskSecs?: number,
    allowedTools?: Array<string>,
    fetchMissingBase?: boolean,
    fetchRemote?: string,
    buildJobs?: boolean
  ): Promise<string>;

  // --- Tools & policies ---

  /** Register a tool by name. */
  registerTool(name: string): Promise<void>;

  /**
   * The tools currently registered on this runtime, as a JSON array of full
   * `ToolSchema` objects sorted by name. Every schema includes its runtime-
   * assigned `source` (`builtin|user_defined|subprocess|mcp`).
   *
   * Counterpart to `registerTool` / `registerToolSchema`, which had none: a
   * caller could add tools but never ask what was actually in effect, so a
   * governed or read-only deployment could not prove "only these tools are
   * callable". Sorted, so two calls with no registration in between are
   * byte-identical and can be diffed.
   */
  listTools(): Promise<string>;

  /**
   * Return the exact machine-readable wire schema embedded in the daemon
   * release, its SHA-256 digest, and the release version, as JSON:
   * `{ schema, digest, digest_algorithm, car_version }`. The version is read
   * at serve time and is not part of the digested document. Within `schema`,
   * `coverage.rpc_results` and `coverage.journal_event_payloads` partition the
   * source-derived inventories into exact `covered` and `uncovered` lists.
   */
  serverSchema(): Promise<string>;

  /**
   * Remove a tool by name. Resolves to how many were removed — `0` means
   * nothing matched, which is not an error, so cleanup can call this
   * unconditionally.
   *
   * Drops the tool from both the runtime's registry and its schema map, so
   * the model stops seeing it and the validator stops accepting it.
   */
  unregisterTool(name: string): Promise<number>;

  /**
   * Register CAR's built-in agent utility tools (read_file, write_file,
   * edit_file, list_dir, find_files, grep_files, calculate). Against a daemon
   * (`agents.register_basics`) they run in the daemon, on its host, and refuse
   * CAR's own credential and authority files (the `auth-token`/`host-token`
   * copies, `env`, `secrets/`, the signing keys in `agent-keys/`, `login-keys/`
   * and `agent-devices/`, the approval journal, `agent-permissions.json`,
   * `standing-approval-changes.json`, `policies/`, `paid-inference.json`,
   * `coder-trust.toml`, `lattice/`, and the other permission and trust files
   * listed under `agents.register_basics`) plus `peer-identity.key` and host configuration (`agents.json`, agent
   * manifests, worker specs, `declagents.json`, `tasks/`, `messaging.json`)
   * by any spelling that resolves to one, and do
   * not create a new non-ASCII name in CAR's state, run, token or secrets
   * folder. The user's own files stay reachable. The tools run as the
   * daemon user, follow symlinks, and are admitted at the session's default
   * tier with no prompt. `root`, an absolute folder, keeps `write_file` and
   * `edit_file` inside it: a target that resolves outside it, through a
   * symlink or `..` included, is refused naming the root. With no root,
   * writes reach any path the daemon user can. `bindSandbox` /
   * `bindSubstrate` confine the tools further.
   */
  registerAgentBasics(root?: string | undefined | null): Promise<void>;
  /**
   * Register CAR's built-in agent tools and its capability tools on this
   * daemon session (`agents.register_basics` with `capabilities: true`), and
   * return the capability tool names: web, media, Parslee Studio, Microsoft
   * 365, vision, desktop automation, Calendar, Mail, Notes, the model catalog
   * and release status. They run in the daemon; a proposal naming one is
   * admitted through the session's validator, policies and permission gate,
   * and a `full_access` tool (every Studio generation among them) is refused
   * with the fingerprint to hand to `permission.approve` until a person
   * approves it. Path outputs land under `root` (absolute), else the
   * daemon's `media/` folder under its state root, and come back as paths.
   */
  registerCapabilityTools(root?: string | undefined | null): Promise<Array<string>>;

  /**
   * Start an agent run on the daemon (agent run tracing). Brackets the
   * beginning of a run: the daemon mints a durable `run_id`, resolves
   * the owning `agent_id`, tags it as the session's current run before
   * replying, and records that the run started. Await this before
   * submitting any proposal so the per-turn recorder reads the right
   * `run_id`.
   *
   * `paramsJson` is a serialized request object:
   * `{ intent, agent_id?, agent_name?, outcome_description?, idempotency_key? }`.
   * When `agent_id` is omitted the daemon resolves it from the session's
   * `agent_id` binding, then `CAR_AGENT_ID`, then a deterministic id
   * synthesized from `agent_name`. An `idempotency_key`, when supplied,
   * becomes the `run_id` and makes the start dedup: if a run with that id
   * already exists the existing run is returned instead of a duplicate.
   * Returns `{ run_id, agent_id }` as a JSON string.
   */
  runsStart(paramsJson: string): Promise<string>;

  /**
   * Complete an agent run on the daemon (agent run tracing). Records
   * the terminal `AgentOutcome` for `run_id` and acks. Await this ack
   * before letting the connection close so a healthy run is never
   * mislabeled `Incomplete`.
   *
   * `paramsJson` is a serialized request object: `{ run_id, outcome }`.
   * Returns `{ run_id, ok }` as a JSON string.
   */
  runsComplete(paramsJson: string): Promise<string>;

  /**
   * Record one completed inference before its requested actions execute.
   * `paramsJson` contains `run_id`, one-based `turn_index`, assistant text,
   * requested tool calls/ids, `model_id`, optional token usage, and
   * `duration_ms`. Returns the durable append acknowledgement as JSON.
   */
  runsRecordModelTurn(paramsJson: string): Promise<string>;

  /**
   * Open a policy-scoping session and return its opaque id. Hosts
   * that drive multiple concurrent agent contexts through one
   * CarRuntime (IDE per-project rules, multi-tenant servers) call
   * this once per context, then pass the id to subsequent
   * `registerPolicy` and `executeProposal` calls so per-context rules
   * stack on top of any global ones. Embedded only.
   * See `docs/proposals/per-session-policy-scoping.md`.
   */
  openSession(): Promise<string>;

  /**
   * Close a session and drop every policy scoped to it. Returns true
   * if a session by that id existed, false if it didn't (already
   * closed, never opened).
   */
  closeSession(sessionId: string): Promise<boolean>;

  /**
   * Register a policy, checked in Rust before each action this runtime runs.
   * `rule` is one of: "deny_tool", "deny_tool_param", "require_state",
   * "deny_connector". Any other rule is rejected.
   * `sessionId` is refused with an error: these bindings run against the
   * daemon, which scopes a policy only through `policy.register { session_id }`
   * on a session opened with the `session.policy.open` JSON-RPC method.
   * Without it, the policy is global.
   */
  registerPolicy(
    name: string,
    rule: string,
    target?: string | null,
    key?: string | null,
    pattern?: string | null,
    valueJson?: string | null,
    sessionId?: string | null,
  ): Promise<void>;

  /**
   * Remove a global policy by name. Resolves to how many were removed —
   * `0` means nothing matched, which is not an error, so cleanup can call
   * this unconditionally.
   *
   * Counterpart to `registerPolicy`, which had none: a policy registered
   * over the wire could only be cleared by restarting the daemon
   * (Parslee-ai/car#623). Session-scoped policies stay WS-only, mirroring
   * `registerPolicy`'s own `sessionId` restriction — close the session to
   * drop them.
   */
  unregisterPolicy(name: string): Promise<number>;

  /**
   * Global policies in force, as a JSON array of `{ name, description }`.
   * Without this a caller could register a policy but never ask what was
   * enforced, so an action rejection could not be explained beyond its own
   * message.
   */
  listPolicies(): Promise<string>;

  /**
   * Set replan configuration on this runtime.
   * `maxReplans` = 0 disables replanning (default).
   * `replanOnRejected` (default false): when true, validator/policy/capability
   * rejections (not just runtime failures) also trigger rollback + replan.
   */
  setReplanConfig(
    maxReplans: number,
    delayMs?: number | null,
    replanOnRejected?: boolean | null,
  ): Promise<void>;

  // --- State ---

  /** Set a state key (value must be a JSON string). `tenant` (optional)
   * scopes the write to one tenant's keyspace; it must be the tenant of
   * the runtime's `tenantToken` credential, which sets the scope (E3). */
  stateSet(key: string, valueJson: string, tenant?: string): void;

  /** Get a state key. Returns the value as a JSON string, or `"null"`.
   * `tenant` (optional) scopes the read to one tenant's keyspace; it must be the tenant of
   * the runtime's `tenantToken` credential, which sets the scope (E3). */
  stateGet(key: string, tenant?: string): string;

  /** `tenant` (optional) scopes the check to one tenant's keyspace; it must be the tenant of
   * the runtime's `tenantToken` credential, which sets the scope (E3). */
  stateExists(key: string, tenant?: string): boolean;

  /** Snapshot of all state as a JSON string. `tenant` (optional) scopes
   * the snapshot to one tenant's keyspace; it must be the tenant of
   * the runtime's `tenantToken` credential, which sets the scope (E3). */
  stateSnapshot(tenant?: string): string;

  /** `tenant` (optional) scopes the key list to one tenant's keyspace; it must be the tenant of
   * the runtime's `tenantToken` credential, which sets the scope (E3). */
  stateKeys(tenant?: string): string[];

  // --- Memory / Facts (graph-backed) ---

  /**
   * Add a fact. `kind` is typically "pattern" or "constraint". Optional
   * `factId`, ordered `tags`, and `source` are preserved by the daemon.
   *
   * In Daemon mode, rejects with the daemon-unreachable error
   * instead of silently returning 0 (#146).
   */
  addFact(
    subject: string,
    body: string,
    kind: string,
    confidence?: number | null,
    factId?: string | null,
    tags?: string[] | null,
    source?: string | null,
  ): Promise<number>;

  /**
   * Query facts via Personalized PageRank over the memory graph. Returns a
   * JSON array whose rows include `fact_id` (null for graph nodes without
   * one), `subject`, `body`, `kind`, `confidence`, `score`, `tags`, and
   * `source`. Matches are weighted by how well they match `query`, so a full
   * match ranks above a one-word overlap; `confidence` is the hit's share of
   * PageRank mass in this result, comparable within one call only. `score`
   * is the hit's own match strength (0..1; 0 for a hit that matches no
   * query term) and is the field to threshold on. `path` is `"semantic"`
   * when the memory's embedder served the query (meaning matches count, and
   * `score` is the higher of the word and meaning match) and `"words"`
   * otherwise.
   */
  queryFacts(query: string, k?: number | null): string;

  /**
   * Total valid fact count.
   *
   * In Daemon mode, hits the daemon's per-session memgine — the
   * embedded fallback memgine stays empty by design and would
   * silently return 0 (#146). Rejects with the daemon-unreachable
   * error instead.
   */
  factCount(): Promise<number>;

  /**
   * Build the full 4-layer context for a query.
   * When `modelContextWindow` is provided, dynamically sizes the budget.
   *
   * In Daemon mode, rejects with the daemon-unreachable error
   * instead of silently returning "" (#146).
   */
  buildContext(query: string, modelContextWindow?: number | null): Promise<string>;

  /**
   * Build context in Fast mode for latency-sensitive paths.
   * Skips embedding flush, skill lookup, PPR-based scoring, known unknowns.
   */
  buildContextFast(query: string, modelContextWindow?: number | null): string;

  // --- Proactive memory ---

  /**
   * Update proactive memory's private progress/risk status.
   * `paramsJson` is `{ body, tenant_id? }`; returns `ProactiveStatus` JSON.
   */
  memoryUpdateStatus(paramsJson: string): Promise<string>;

  /**
   * Run proactive memory Phase 1 maintenance over recent daemon telemetry.
   * `paramsJson` is `{ max_recent?, tenant_id?, session_id? }`; returns report JSON.
   */
  memoryMaintain(paramsJson: string): Promise<string>;

  /**
   * Save durable proactive knowledge.
   * `paramsJson` is `ProactiveMemorySave`; returns saved-entry JSON.
   */
  memorySaveKnowledge(paramsJson: string): Promise<string>;

  /**
   * Save durable proactive procedural evidence.
   * `paramsJson` is `ProactiveMemorySave`; returns saved-entry JSON.
   */
  memorySaveProcedural(paramsJson: string): Promise<string>;

  /**
   * Delete a proactive memory entry by id.
   * `paramsJson` is `{ id }`; returns delete report JSON.
   */
  memoryDelete(paramsJson: string): Promise<string>;

  /**
   * Select a targeted proactive memory reminder.
   * `paramsJson` is `ProactiveMemoryRequest`; returns inject/silent JSON.
   */
  memoryIntervene(paramsJson: string): Promise<string>;

  /**
   * Evaluate proactive memory against labeled cases and ablation baselines.
   * `paramsJson` is `ProactiveEvaluationRequest`; returns report JSON.
   */
  memoryEvaluate(paramsJson: string): Promise<string>;

  /** Run memory consolidation ("dream") pass. Returns a JSON report. */
  consolidate(): string;

  /**
   * Get the live engine's utility-aware retrieval blend (U-Mem).
   * Returns JSON `{ utility_weight, utility_exploration }`.
   */
  utilityRetrieval(): string;

  /**
   * Set the live engine's utility-aware retrieval blend (U-Mem).
   * `utilityWeight` 0 = pure relevance (ordering unchanged);
   * `utilityExploration` scales the UCB uncertainty term (only consulted
   * when weight > 0). Omitting `utilityExploration` keeps the engine's
   * current value (read-modify-write), it does NOT reset it to 0. Takes
   * effect on the next context build. Returns the applied JSON
   * `{ utility_weight, utility_exploration }`.
   */
  setUtilityRetrieval(utilityWeight: number, utilityExploration?: number | null): Promise<string>;

  /**
   * Run the U-Mem cost-aware knowledge cascade (Slice 5 live evolve loop) on
   * the daemon. `requestJson` is `{ current_confidence, policy, observed,
   * claim? }`; the daemon runs each tier's mechanic (self_reflect → reflect(),
   * human_expert → ApprovalLedger HITL) + the budget/target walk, escalating
   * cheapest-first on the caller-supplied observed confidence. Returns JSON
   * `{ run, pending_approval? }`.
   */
  cascadeRun(requestJson: string): Promise<string>;

  /**
   * Plan an evolution cycle over the daemon's **live** engine signals — the
   * self-evolution governor's host surface (arXiv 2507.21046). `requestJson` is
   * `{ policy?: { pressure_threshold?, budget? } }`; the daemon folds the session
   * memgine's real per-component pressure/evidence and runs the governor. Returns
   * the `EvolutionPlan` JSON `{ decisions, spent, evolve_now }` — the live
   * counterpart to the stateless `planEvolution` helper. Plans only; the caller
   * dispatches the chosen components.
   */
  planEvolutionLive(requestJson: string): Promise<string>;
  /**
   * `memory.set_admission_table` — install or clear the durable-state
   * admission rules: `{ table?: OwnershipTable | null }` →
   * `{ enabled, ungated_surfaces }`.
   *
   * A null or absent `table` turns the gate OFF, which is the default. Off is
   * not the same as an empty table: an empty table is fail-closed and refuses
   * every externally-authored fact.
   */
  memorySetAdmissionTable(requestJson: string): Promise<string>;
  /**
   * `memory.admission_table` — read back the installed admission rules: `{}` →
   * `{ enabled, table, ungated_surfaces }`.
   *
   * `ungated_surfaces` names surfaces whose rule imposes no real constraint —
   * worth checking after installing a table that only looks governed.
   */
  memoryAdmissionTable(requestJson: string): Promise<string>;
  /**
   * `memory.record_review` — record an authenticated single-use review verdict
   * bound to a fact's subject and body:
   * `{ subject, body, outcome, detail?, verifies?, cannot_verify?, artifacts?, class? }` →
   * `{ review_id, author, outcome, expires_in_secs }`.
   */
  memoryRecordReview(requestJson: string): Promise<string>;
  /**
   * `supervision.subscribe` — register this connection as a supervisor of the
   * admission gate: `{ filter?: { tools?, sessions?, min_reversibility? } }`.
   *
   * Intents arrive as `supervision.intent` NOTIFICATIONS on the same socket.
   * A caller that cannot read notifications should poll `supervisionPending`
   * instead — subscribing without consuming them blocks every supervised
   * proposal until it fails closed.
   */
  supervisionSubscribe(requestJson: string): Promise<string>;
  /**
   * `supervision.unsubscribe` — stop supervising: `{}`. Intents already parked
   * run out their timeout and fail closed rather than being released, so a
   * supervisor cannot turn a pending deny into an allow by disconnecting.
   */
  supervisionUnsubscribe(requestJson: string): Promise<string>;
  /** `supervision.pending` — every intent currently parked on a verdict: `{}`. */
  supervisionPending(requestJson: string): Promise<string>;
  /** `supervision.decide` — `{ intent_id, decision: { kind: "allow" | "deny" | "escalate", reason? } }`. */
  supervisionDecide(requestJson: string): Promise<string>;
  /** `sync.status` — roster, journal frontier, stable frontier (B6). `state_hash` is there only with `{ include_state_hash: true }`, which opens the whole history. `relay_check` says whether the roster and stable frontier are current. `local_check` says whether the rest is, or what keeps this device's sync data in use. */
  syncStatus(requestJson: string): Promise<string>;
  /** `sync.append` — record an op: `{ surface, payload, scope? }` (B6). Refuses the `intent` surface (use `sync.record_intent`) and registry kinds that CAR keeps for itself. */
  syncAppend(requestJson: string): Promise<string>;
  /** `host.agents` — current host agent registry snapshot. */
  hostAgents(): Promise<string>;
  /** `host.events` — recent host events, newest first. Resolves to a JSON string of a bare `HostEvent[]` array (no `events` envelope); omit `limit` for the daemon default. */
  hostEvents(limit?: number): Promise<string>;
  /**
   * `host.approvals` — the host approvals ledger. With `pending`, every ask
   * waiting on the person (approvals, collaboration and direct questions,
   * board handoffs and assignments), oldest first, as
   * `{count, asks, unavailable?}`; `collaboration` keeps one collaboration's
   * asks. Answer any of them with `hostResolveApproval`. Without `pending`,
   * the host client and the signed-in dashboard also get every other ask,
   * waiting or settled in the last 24 hours, in the ledger row's shape.
   */
  hostApprovals(pending?: boolean, collaboration?: string): Promise<string>;
  /** `host.register_agent` — register an agent on this connection. */
  hostRegisterAgent(requestJson: string): Promise<string>;
  /** `host.unregister_agent` — unregister an agent owned by this connection. */
  hostUnregisterAgent(requestJson: string): Promise<string>;
  /** `host.set_status` — publish status for an agent owned by this connection. */
  hostSetStatus(requestJson: string): Promise<string>;
  /** `host.register_device` — register a device on this connection. */
  hostRegisterDevice(requestJson: string): Promise<string>;
  /** `host.update_device` — update a device owned by this connection. */
  hostUpdateDevice(requestJson: string): Promise<string>;
  /** `host.devices` — current host device registry snapshot. */
  hostDevices(): Promise<string>;
  /** `host.notify` — emit a user-facing host notification. */
  hostNotify(requestJson: string): Promise<string>;
  /** `host.request_approval` — request approval; JSON accepts present and only_if_floor_clear. */
  hostRequestApproval(requestJson: string): Promise<string>;
  /**
   * `host.resolve_approval` — answer one pending ask by its `approval_id`:
   * `{approval_id, resolution?, text?, expected_account?, confirm_owner_answer?,
   * acknowledge_processing?, also_release?}`.
   * For an `ask:` or `direct:` id, echo the row’s `account` in
   * `expected_account` when present. Other ids reject this field.
   * Only a host session can request device owner confirmation
   * with `confirm_owner_answer: true`.
   * A ledger row takes `resolution`
   * as before; an `ask:` id takes `resolution` (one of its options, a
   * private answer; posted in the thread when the question asks everyone)
   * or `text` (a public reply); a `direct:` id takes either;
   * a `board:` id takes `accept` or `decline`; a `lattice:` id (a Lattice
   * request to a person) takes `text`, or a review's `approve`/`deny`, and
   * from the host client `acknowledge_processing: true` agrees to another
   * owner's processing notice and sends, with only the held messages
   * `also_release` names when it is given.
   */
  hostResolveApproval(requestJson: string): Promise<string>;
  // `host.subscribe` event delivery is deferred to the callback-aware
  // daemon-session API; subscribing without a consumer would drop the stream.
  /**
   * `agents.peers` — visible peers as JSON. Each row distinguishes the
   * kind-level `can_receive` capability from the current `reachable` delivery
   * preflight; the send remains authoritative. `{"organization_directory": true}`
   * adds the colleague directory of the organization this connection is bound
   * to, from what the CAR already holds. A row that is the identity of a
   * coding-assistant session's subagent carries `subagent: { parent, role }`:
   * the session that spawned it and what kind of subagent it is, and its
   * address ends in that role (`claude-session-0123456789ab.reviewer`), so a
   * message's `from` says which kind of subagent sent it. `lattice.nodes` and
   * `lattice.find` rows carry the same `subagent`, and a `collab.who` session
   * row carries `role`. A session and each of its subagents are separate peers
   * with separate inboxes.
   */
  agentsPeers(requestJson: string): Promise<string>;
  /** `agents.message` — send text to one peer: `{ to, body, summary? }`. The sender is derived server-side. */
  agentsMessage(requestJson: string): Promise<string>;
  /** `agents.message.pending` — peer messages awaiting an operator decision. Host-only. */
  agentsMessagePending(requestJson: string): Promise<string>;
  /** `agents.message.approve` — release or drop one held message: `{ id, decision, acknowledge_processing?, also_release? }`. Host-only. */
  agentsMessageApprove(requestJson: string): Promise<string>;
  /** Store/load exact supervised-assistant checkpoints in the durable oplog. */
  syncAssistantCheckpointPut(requestJson: string): Promise<string>;
  syncAssistantCheckpointGet(requestJson: string): Promise<string>;
  /** Append/load monotone supervised-action lifecycle records. */
  syncAssistantActionPut(requestJson: string): Promise<string>;
  syncAssistantActionGet(requestJson: string): Promise<string>;
  /**
   * `sync.record_turn` — route a conversation turn through the oplog so `syncResume` is real (B6).
   * A tool turn may carry `provenance: "external"` and `ok` (the call's recorded outcome); both
   * come back from `syncTranscript` / `syncResume`.
   */
  syncRecordTurn(requestJson: string): Promise<string>;
  /** `sync.record_intent` — write the leased-execution intent ledger; feeds the fence oracle (B6). */
  syncRecordIntent(requestJson: string): Promise<string>;
  /**
   * `sync.pump` — one push/pull/ack reconciliation round against the relay (B6).
   * Returns `{ pushed, push_deduped, folded, acked }`, plus `state_hash` with
   * `{ include_state_hash: true }`, which opens the whole history; with org-scope
   * sync on, `{ user, orgs: { <org>: { result } | { error } } }` plus
   * `org`/`org_error` when exactly one org is configured. Both relay backends
   * require the existing sync key. Unreadable ciphertext stays journaled without
   * folding or acknowledgment.
   */
  syncPump(requestJson: string): Promise<string>;
  /** `sync.checkpoint` — returns published:false until encrypted per-audience checkpoints are supported (B6). */
  syncCheckpoint(requestJson: string): Promise<string>;
  /** `sync.rebase` — requires a sync key; returns rebased:false without a checkpoint, refuses legacy plaintext snapshots (B6). */
  syncRebase(requestJson: string): Promise<string>;
  /** `sync.transcript` — the ordered role-threaded `Turn[]` projection (B6). */
  syncTranscript(requestJson: string): Promise<string>;
  /** `sync.resume` — the repaired, provider-valid `Message[]` for replay (B6). */
  syncResume(requestJson: string): Promise<string>;
  /** `sync.fence_check` — the dispatch fence at the point of effect; only `may_dispatch` authorizes (B6). */
  syncFenceCheck(requestJson: string): Promise<string>;
  /** `lease.acquire` — CAS-acquire the per-agent execution lease; epoch bumps on grant (B6). */
  leaseAcquire(requestJson: string): Promise<string>;
  /** `lease.renew` — heartbeat the lease (no epoch bump), iff still the holder (B6). */
  leaseRenew(requestJson: string): Promise<string>;
  /** `lease.release` — clean handoff (next acquire skips the TTL wait) (B6). */
  leaseRelease(requestJson: string): Promise<string>;
  /** `lease.status` — the linearizable read of the current lease, or `null` (B6). */
  leaseStatus(requestJson: string): Promise<string>;

  /**
   * Run one evolution cycle over the daemon's **live** signals — the
   * self-evolution governor's real executor (arXiv 2507.21046). `requestJson`
   * is `{ policy?, dry_run?, harness_baseline_metrics?,
   * harness_candidate_metrics?, harness_measure?, context_measure? }`; the daemon plans over all five live
   * components (Memory/Skills/Context from the engine, Harness from the event
   * log, Tools from connector health) and dispatches each `EvolveNow`
   * component: Memory → consolidate (sized by decide_maintenance), Skills →
   * evolve_skills over event-log failure traces, Harness → the HITL-gated
   * harness_evolution loop (pending approvals resolve via
   * `permission.approve`/`reject` by fingerprint), Context → the
   * `context_evolution` loop, which resolves each mutation either through the
   * opt-in pre-activation grader (`context_measure`) or, for whatever that did
   * not decide, the diagnose→approve→apply→measure→revert human path. Returns
   * the cycle record JSON
   * `{ plan, steps, evolved, out_of_scope, pending_approvals?, measurement? }`,
   * where each step is `{ component, ran, applied, out_of_scope, outcome }`.
   *
   * **Context.** Diagnoses off the engine's own live conversation-layer
   * saturation and lowers `MemgineConfig.conversation_keep_recent` (halved,
   * floored at 2) so compaction summarizes more of the older turns. Every
   * mutation is HITL-gated on the same shared durable `ApprovalLedger` as
   * harness ones, under its own fingerprint namespace
   * `context:<component>:<patch-digest>`, resolved by the same
   * `permission.approve`/`reject`. There **is** a pre-activation regression
   * gate, opt-in via `context_measure` (see below) — this doc comment used to
   * say there was none, because the bench replayed a runtime with no memgine
   * attached and never offered a `recall` tool; bench tasks may now declare a
   * `memory:` fixture and are then replayed with a real memgine and the shipped
   * `recall` tool, so the assembled context moves with the knob. A graded
   * mutation promotes (`applied` with `governance: "promoted"`) or is rejected
   * (`rejected_by_gate`) with no operator in the loop. On the human-approved
   * path — and whenever no grade ran — the daemon measures the MARGIN after the
   * apply: compact under the unchanged value for a baseline
   * (`conversation_tokens_baseline`), apply, compact again, and revert unless
   * the tokens fell below that baseline (`rolled_back`, not counted as
   * applied; `rollback_failed` with `rollback_error` if even the revert did
   * not take). Comparing against the baseline rather than the uncompacted
   * layer is what stops the change being credited with savings compaction
   * would have produced anyway. So context is **not** unattended out of the
   * box; it becomes unattended for a given change only once that fingerprint
   * has been approved — and since the ledger is daemon-wide and the
   * fingerprint names the change, that approval covers the same change on
   * every engine this daemon evolves. On the unattended cadence a falsified
   * mutation then backs off exponentially per fingerprint (`in_backoff`)
   * instead of being re-applied and re-reverted every tick. The step's
   * `outcome` is a JSON string `{ mechanism: "context_evolution", mutations,
   * applied, pending, details }`, each detail carrying `mutation`,
   * `component`, `fingerprint`, `rationale` and one of `pending_approval` |
   * `applied` | `rolled_back` | `rollback_failed` | `apply_failed` |
   * `would_apply` | `in_backoff` | `rejected_by_operator` |
   * `approved_no_patch` | `rejected_by_gate` | `measurement_failed` |
   * `not_confirmed` (the first grade promoted, but a fresh replay of both
   * configs did not -- nothing applied, not offered for approval,
   * `confirmation` carries the second verdict and metrics) |
   * `config_moved_during_measurement` (a graded promotion whose measured base
   * was moved by something else while the replays ran — nothing applied, both
   * values reported, no backoff) | `config_moved_since_diagnosis` (a
   * human-approved patch whose `conversation_keep_recent` moved after
   * diagnosis — nothing applied, `diagnosed_under_conversation_keep_recent` and
   * `current_conversation_keep_recent` reported, no backoff). When
   * `context_measure` was requested the
   * summary also carries `context_measured: { status: "measured" |
   * "skipped_dry_run", grade_attempts, model, split, split_seed }`.
   *
   * **Tools** is recorded as `out_of_scope` — a decision, not a failure.
   * Connector remediation means re-running a connector's OAuth or credential
   * exchange, an access change this loop holds no authority to perform;
   * reconnect/re-auth stay operator actions via `connectors.*`. Such a step is
   * `ran: true, applied: false, out_of_scope: true` with the reason in
   * `outcome`, and the component appears in the top-level `out_of_scope`
   * array (always present, empty when none). `ran: false` therefore means one
   * thing only: the mechanism was invoked and errored.
   *
   * `harness_measure` `{ model, split?, held_in_fraction?, split_seed?,
   * max_turns?, tasks_dir? }` opts into **in-daemon measurement**: the daemon
   * replays the held-out split itself (once for the baseline under the live
   * `HarnessConfig`, once per measurable mutation under that config plus the
   * mutation's patch) and feeds the regression gate, so a cycle can promote or
   * reject unattended. It is mutually exclusive with the two supplied-metrics
   * params (sending both errors, naming both); `dry_run` measures nothing and
   * reports `measurement.status = "skipped_dry_run"`; a build with no
   * in-process evaluator installed errors rather than degrading to HITL;
   * safety-affecting and patchless mutations are never measured; a failed
   * replay reports `measurement_failed` and fabricates no metrics.
   *
   * `context_measure` takes the SAME request shape and opts into the **Context
   * pillar's** pre-activation grader: two replays over the same split, one
   * under the engine's live `MemgineConfig` and one under it plus the
   * mutation's patch, graded on TASK outcomes by the same gate. The two params
   * are not mutually exclusive with each other (different pillars, two
   * independent measurements). `dry_run` performs no replay; a build with no
   * evaluator installed errors; a patchless mutation is never measured; the
   * unattended cadence never requests a grade at all, so an idle timer cannot
   * start spending benchmark replays.
   *
   * A promotion on either param is applied only after the daemon replays BOTH
   * the live config and the candidate a second time and the gate promotes
   * again, so a promotion costs two further replays. An applied change
   * carries `confirmation: { decision, baseline_metrics, candidate_metrics
   * }`; one that did not hold up reports `not_confirmed` and applies nothing;
   * a second replay that errors reports `measurement_failed`. Supplied
   * metrics are not re-measured.
   *
   * `measurement` is TOP-LEVEL on the response (not only inside the harness
   * step) and present whenever `harness_measure` was requested, in every
   * shape it can end in — `measured` / `skipped_dry_run` /
   * `measurement_failed` with the error. A replay is a paid side effect and
   * the plan may legitimately never dispatch Harness, so a side effect
   * reported only from that step is one a caller can be billed for and never
   * see.
   */
  runEvolutionCycleLive(requestJson: string): Promise<string>;

  // --- Skills ---

  /**
   * Gate a skill's deployment capability against its provenance on the daemon,
   * folding the named skill's **live** track record into the decision
   * (arXiv 2602.12430 "Agent Skills"). `requestJson` is `{ skill_name,
   * provenance, requested_tier }` where `requested_tier` is
   * `"read_only" | "sandbox_edit" | "full_access"`. The daemon overrides the
   * provenance's lifecycle counts with the skill's real success/fail record, so
   * a skill failing in the field is denied despite an official signature.
   * Returns the `SkillDeploymentDecision` JSON. Live counterpart to the
   * stateless `gateSkillDeployment` helper.
   */
  gateSkillDeploymentLive(requestJson: string): Promise<string>;

  /**
   * Enforce a skill's deployment at load time against the session's durable
   * approval ledger (arXiv 2602.12430 "Agent Skills" Slice 4 — the HITL bridge).
   * `requestJson` is `{ skill_name, provenance, requested_tier }`; the daemon
   * gates the skill (folding its live track record), then resolves the verdict
   * against standing operator decisions: `Allow`/`Downgrade` deploy
   * autonomously, a `Deny` is overridden/blocked/pending. Returns
   * `{ decision, enforcement, pending_approval? }`; a pending approval is
   * resolved via `permission.approve`/`permission.reject` by the returned
   * `fingerprint`.
   */
  enforceSkillDeploymentLive(requestJson: string): Promise<string>;

  /**
   * Read the standing permission tier granted to this connection's daemon
   * session (`read_only` | `sandbox_edit` | `full_access`) — the tier every
   * {@link submitProposal} on this connection is judged against
   * (Parslee-ai/car#890).
   */
  permissionGetTier(): Promise<string>;

  /**
   * Set this connection's standing permission tier and return the tier as the
   * daemon now holds it. `tier` is `read_only` | `sandbox_edit` |
   * `full_access`.
   *
   * Lets a binding client govern its own session — most usefully by tightening
   * it: dropping to `read_only` makes the runtime escalate any write this
   * client proposes to a human instead of running it. Whenever the daemon
   * runs under a host token, every tier change, lowering included, needs the
   * host role; a connection without it is refused, so an agent connection
   * can neither self-elevate nor change its own tier at all.
   */
  permissionSetTier(tier: string): Promise<string>;

  /**
   * Ingest a skill through the deployment gate on the daemon (arXiv 2602.12430
   * "Agent Skills" — the loader integration). `requestJson` carries the skill
   * fields (`name`, `code`, `platform`, `persona?`, `url_pattern?`,
   * `description?`, `supersedes?`, `task_keywords?`) plus `provenance?` and
   * `requested_tier`. The daemon gates + enforces against the session ledger and
   * **only ingests when deployment is permitted**, stamping the granted ceiling
   * onto the skill. Returns `{ ingested, node?, decision, enforcement,
   * pending_approval? }`; a pending deny is resolved via
   * `permission.approve`/`permission.reject` by the returned `fingerprint`.
   */
  ingestSkillGoverned(requestJson: string): Promise<string>;

  /**
   * Adopt a skill pack through the daemon deployment gate.
   * `requestJson` carries `pack` and optional `requested_tier` (default
   * `read_only`). Original-recipient-bound engines treat supplied publisher
   * signature, scan and provenance claims as untrusted candidate metadata.
   * Legacy unbound local operator engines retain their manifest/provenance
   * contract. The JSON receipt reports `loaded`, `pending`, `refused`,
   * `requested_tier`, `provenance` and `trusted_signers`. Receiver-bound pending
   * reviews include the original `recipient`, `candidate_digest`, requested tier
   * and exact `fingerprint`. Resolve that fingerprint through the receiver's
   * approval authority, then re-adopt. Unchanged admitted skills retain their
   * receiver-owned outcomes and health during partial-pack replay.
   */
  adoptSkillPack(requestJson: string): Promise<string>;

  /**
   * Save a learned skill with trigger context. Returns the node
   * index.
   *
   * In Daemon mode, rejects with the daemon-unreachable error
   * (or a parse error if the response is malformed) instead of
   * silently returning 0 (#146).
   */
  ingestSkill(
    name: string,
    code: string,
    platform: string,
    persona: string,
    urlPattern: string,
    taskKeywords: string[],
    description: string,
    supersedesSkill?: string | null,
  ): Promise<number>;

  /** Find best matching skill for context. Returns JSON or `"null"`. */
  findSkill(
    persona: string,
    url: string,
    task: string,
    maxResults?: number | null,
  ): string;

  /** Report skill execution outcome ("success" or "fail"). Returns updated stats JSON. */
  reportOutcome(skillName: string, outcome: string): string;

  /** Distill skills from execution trace events. Returns JSON array of DistilledSkill. */
  distillSkills(eventsJson: string): Promise<string>;

  /** Ingest distilled skills into the memory graph. Returns the count ingested. */
  ingestDistilledSkills(skillsJson: string): number;

  /** List skills (optionally filtered by domain). Returns JSON array. */
  listSkills(domain?: string | null): string;

  /** Domains with success rate below the given threshold (default 0.6). */
  domainsNeedingEvolution(threshold?: number | null): string[];

  /** Repair a degraded skill using local inference. Returns repaired code or null. */
  repairSkill(skillName: string): Promise<string | null>;

  /** Evolve skills for a domain based on failed events. Returns JSON array. */
  evolveSkills(eventsJson: string, domain: string): Promise<string>;

  /**
   * Ingest distilled/evolved skills as validation-gated PROVISIONAL candidates
   * on trial (vs `ingestDistilledSkills`, which trusts them active). Returns the
   * count ingested. See docs/solutions/gated-skill-optimization.md.
   */
  ingestProvisionalSkills(skillsJson: string, tenant?: string | null): number;

  /**
   * Run the skill promotion gate: provisional candidates with enough trial
   * outcomes are promoted (strictly-better Wilson lower bound) or rejected.
   * Returns JSON `{ promoted: string[], rejected: string[] }`.
   */
  gateSkillCandidates(): Promise<string>;

  /**
   * Fetch a skill's full SkillMeta by key (lifecycle `status`, `incumbent`,
   * `version`, `stats`). Returns JSON SkillMeta, or the string "null" if absent.
   */
  skillMeta(key: string): Promise<string>;

  /**
   * Export a VALIDATED skill as a portable markdown document (the SkillOpt
   * best_skill.md analog). Only Active, healthy skills export. Returns the
   * markdown, or null if the key is absent / not exportable.
   */
  exportSkill(key: string): Promise<string | null>;

  /**
   * Import a skill from a portable markdown document (digest-verified). Returns
   * true on success; rejects malformed or tampered documents.
   */
  importSkill(markdown: string): Promise<boolean>;

  // --- Inference ---

  /**
   * Generate text. Returns JSON: `{"text":"..."}`.
   * Direct TypeSafe: prompt is JSON with state/questions/optional assets,
   * omitting model; text contains the System One response JSON (non-streaming).
   *
   * `intentJson` is an optional serialized {@link IntentHint} —
   * caller-facing routing hints (task, prefer_local, require). Omit to
   * preserve the existing adaptive vs. pinned-model behavior.
   *
   * `attemptId` is an optional opaque id you mint for this attempt (1-128
   * characters of `A-Z a-z 0-9 . _ : -`). The daemon writes it on the
   * call's spend-ledger rows, and the result then also carries
   * `attempt_id`, `call_ids` (the ledger calls this request was billed for,
   * in settle order), `pending_call_ids` (calls it admitted whose bill is
   * not written yet) and `settled` (false while a bill could still be
   * added). Read a call's own bill back with `events.query`
   * `{ agent, data_matches: { attempt_id } }`, never by order or token
   * counts (car#4797).
   */
  infer(
    prompt: string,
    model?: string | null,
    maxTokens?: number | null,
    intentJson?: string | null,
    attemptId?: string | null,
  ): Promise<string>;

  /**
   * Generate with full tracking. Returns JSON with `text`, `tool_calls`,
   * `usage`, `model_used`, `latency_ms`, `time_to_first_token_ms`,
   * `trace_id`, `stop_reason`. `time_to_first_token_ms` is wall-clock to
   * the first sampled token (populated by local Candle/MLX paths; `null`
   * for non-streaming remote calls). `stop_reason` is the raw provider
   * termination reason (OpenAI `finish_reason`, Anthropic `stop_reason`,
   * Google `finishReason`); `null` for local backends or providers that
   * don't report one. A value of `"length"`/`"max_tokens"`/`"MAX_TOKENS"`
   * means the output was truncated at the token cap. On local Qwen3
   * hybrid-thinking models it is also set to `"thinking_recovered"` when
   * reasoning consumed the whole token budget and the runtime retried
   * with reasoning suppressed to produce a direct answer (its usage and
   * latency then count both passes), or `"thinking_truncated"` when even that retry was empty (car-releases#60).
   *
   * `local_last_resort` is present and true ONLY when CAR appended a
   * model installed through CAR (under CAR's models dir or with an install
   * receipt; a model only in the shared Hugging Face cache is skipped and
   * named with `car models adopt`) behind a remote-only chain and that
   * model actually served the turn. An explicitly selected local model is not marked.
   *
   * `auth_fallback_from` is present ONLY when a candidate earlier in the
   * fallback chain was skipped because its credential was **rejected**
   * (not merely absent) and a later model then answered. It names that
   * dead lane, so a caller can tell the user their sign-in lapsed instead
   * of silently serving a different model (Parslee-ai/car#888). Absent on
   * the common path.
   *
   * `fallback_from` is an ARRAY of every candidate the chain moved past,
   * in the order it tried them: `[{ candidate, reason }, ...]`, where
   * `reason` is one of `"credential_rejected"`, `"credential_absent"`,
   * `"rate_limited"`, `"quota_exhausted"`, `"timed_out"` or `"failed"`.
   * Absent when the first candidate served. Before this, a run whose
   * backbone changed because of a rate limit or a timeout recorded no
   * cause anywhere, so a surprising result got attributed to the code
   * rather than to the model swap (Parslee-ai/car#1351).
   *
   * `reason` is classified from the runtime's typed error, not from error
   * prose. `"credential_rejected"` is deliberately BROADER than
   * `auth_fallback_from`: it covers a provider refusing an API key, whose
   * remedy is to fix the key, not to sign in. Do not derive one field
   * from the other.
   *
   * **Note:** this positional form is intentionally basic and will not
   * grow sampling or reasoning knobs (`temperature`, `stop`,
   * `reasoning_effort`, `thinking`, `budget_tokens`) — it already takes 9
   * positional parameters. Use {@link inferTrackedWithRequest}, which
   * takes a JSON-stringified `GenerateRequest` and exposes every field;
   * it is the full path, not a newer alternative (car-releases#107).
   *
   * `imagesJson` is a JSON-encoded array of `ContentBlock` image
   * variants — either
   * `{ "type": "image_base64", "data": "<b64>", "media_type": "image/png" }`
   * or `{ "type": "image_url", "url": "https://…", "detail": "auto" }`.
   * Vision-capable hosted models (Claude 3.5+/4.x, GPT-4o, Gemini)
   * accept these directly; non-vision providers reject the request
   * via a structured error from the daemon. See #230.
   *
   * `attemptId` names this attempt as on {@link infer}; the result then
   * carries `attempt_id`, `call_ids` and `pending_call_ids` (car#4797). The
   * daemon's error for such a request carries the same fields in its
   * `data`, with `billed` and `dispatched` (`true` billed; `false` nothing
   * reached a provider and nothing was billed; `null` not known yet); only
   * {@link inferTrackedWithRequest} rejects with that `data` attached.
   */
  inferTracked(
    prompt: string,
    model?: string | null,
    maxTokens?: number | null,
    context?: string | null,
    toolsJson?: string | null,
    messagesJson?: string | null,
    toolChoice?: string | null,
    parallelToolCalls?: boolean | null,
    imagesJson?: string | null,
    attemptId?: string | null,
  ): Promise<string>;

  /**
   * Generate with full tracking, options-object form.
   * `requestJson` is a `JSON.stringify`d `GenerateRequest` (every
   * field optional except `prompt`). Exposes every field on the
   * Rust struct including `intent`. Same pattern as
   * {@link verifyProposal}. Closes #107.
   *
   * Generation controls live under `params`:
   * - `stop: string[]` — the output ends before the earliest stop
   *   sequence (sent natively where the provider takes it, and cut by CAR
   *   on every backend; `stop_reason` is `"stop_sequence"` when CAR cut it).
   * - `reasoning_effort: "low" | "medium" | "high" | "xhigh"` — explicit
   *   effort on remote reasoning models (OpenAI `reasoning_effort` /
   *   `reasoning.effort`, OpenRouter `reasoning.effort`, Codex
   *   `reasoning.effort` / `model_reasoning_effort`, Anthropic
   *   `output_config.effort` or a legacy thinking budget); dropped
   *   silently on Google, Vertex, Bedrock, Parslee-managed lanes
   *   (`parslee/*`), local and non-reasoning models, except gpt-oss on
   *   vllm-mlx, which takes an explicit level as its chat template's
   *   `reasoning_effort`. Overrides the level derived from `budget_tokens`
   *   (below 4096 low, below 16384 medium, otherwise high).
   * - `thinking: "auto" | "on" | "off"` — Qwen3 only; does nothing on
   *   remote models.
   *
   * When both recovery passes report usage, `usage.retained_input_tokens`
   * gives the input size of the retained pass, including cached tokens.
   * `usage.reasoning_tokens` is present when the provider reports it
   * (OpenAI chat and Responses, non-streaming) and is a subset of
   * `completion_tokens`. `usage.recovered_cost` (`{ provider_usd,
   * estimated_usd }`) is present only on a turn recovered from a discarded
   * thinking pass, beside `usage.reported_cost_usd`, which keeps provider
   * charges only: `estimated_usd` is the catalog price of each pass
   * without an accepted provider charge (no usage, or usage with a missing
   * or refused charge), each at its own model on its actual or estimated
   * usage, and `0.0` when the catalog has no price.
   *
   * `client_ref` is an opaque correlation token echoed verbatim in the
   * `inference.runner.invoke` payload and otherwise ignored by CAR. A
   * delegated-inference host with several calls in flight uses it to map an
   * invoke back to its own request state — `call_id` is minted by the daemon
   * only after this call, so it cannot serve that purpose. Hosts previously
   * had to smuggle an id through `prompt`, which worked only because
   * delegated models ignore it (car-releases#78).
   */
  inferTrackedWithRequest(requestJson: string): Promise<string>;

  /**
   * Generate an image from a text prompt, or from pictures plus a prompt that
   * says what to change, via the daemon's local image models. `requestJson` is
   * a JSON-stringified `GenerateImageRequest`
   * (`{ prompt, model?, width?, height?, steps?, guidance?, seed?,
   * output_path?, input_image_path?, reference_image_paths?, ... }`). Returns
   * `GenerateImageResult` JSON (`{ image_path, media_type, model_used,
   * model_reason, license, width, height }`). The FFI analogue of the
   * `image.generate` WS method (car-releases#70).
   */
  generateImage(requestJson: string): Promise<string>;

  /**
   * Generate a video from a text/image prompt via the daemon's installed
   * LTX/MLX models. `requestJson` is a JSON-stringified `GenerateVideoRequest`;
   * returns `GenerateVideoResult` JSON. FFI analogue of the `video.generate` WS
   * method (car-releases#70).
   */
  generateVideo(requestJson: string): Promise<string>;

  /**
   * Build a runnable workflow from a natural-language goal via the daemon's
   * builder. `requestJson` is `{ goal, existing?, max_attempts? }`; on the
   * daemon the catalog (registered tools + models) is authoritative, so the
   * tool cross-check fires. Returns
   * `{ valid, workflow, issues, warnings, attempts }` as JSON.
   */
  buildWorkflow(requestJson: string): Promise<string>;

  /**
   * Generate text grounded with memory context from this runtime's
   * memgine. `intentJson` works the same as on {@link infer}.
   */
  inferWithContext(
    prompt: string,
    model?: string | null,
    maxTokens?: number | null,
    intentJson?: string | null,
  ): Promise<string>;

  /** Embed texts. Returns JSON array of float arrays. */
  embed(texts: string[], model?: string | null): Promise<string>;

  /**
   * Rerank documents against a query using a cross-encoder reranker.
   * Returns JSON: `{ranked: [{index, score, document}, ...], model_used}`.
   */
  rerank(
    query: string,
    documents: string[],
    model?: string | null,
    topN?: number | null,
    instruction?: string | null,
  ): Promise<string>;

  /**
   * Classify text against labels. Returns a JSON array of `{label, score}`,
   * best first. A registered TypeSafe direct row takes precedence over the
   * managed default and reads its named key from CAR's store, never Parslee.
   * With `model: "parslee/jev"` (TypeSafe's Jev through Parslee;
   * also the default when `model` is omitted, no classifier preference or direct
   * row is configured, and you are signed in to Parslee) `score` is the model's probability for the label. On a generative model
   * `score` is a normalized match strength
   * between the model's reply and the label, not a probability; labels match
   * case-insensitively with `_`/`-`/punctuation read as spaces. Rejects when
   * the reply names none of the labels.
   *
   * With `attemptId` (named as on {@link infer}) the daemon's result also
   * carries `attempt_id`, `call_ids` and `pending_call_ids` beside
   * `classifications` (car#4797).
   */
  classify(
    text: string,
    labels: string[],
    model?: string | null,
    attemptId?: string | null,
  ): Promise<string>;

  /**
   * Encode `text` via the named local model's tokenizer. Returns a JSON
   * array of u32 token IDs, raw (no chat-template wrapping, no BOS).
   * Pair with `detokenize` for byte-identical round-trip. Remote models
   * are not supported — call rejects with an error there.
   */
  tokenize(model: string, text: string): Promise<string>;

  /**
   * Decode token IDs back to text via the named local model's tokenizer.
   * Inverse of `tokenize` for the round-trip property.
   */
  detokenize(model: string, tokens: number[]): Promise<string>;

  // --- Web search ---

  /**
   * Web search. The daemon resolves the backend: the signed-in Parslee
   * account's hosted search when available, else a bring-your-own
   * `TAVILY_API_KEY`, else a keyless DuckDuckGo search. Returns JSON
   * `{ query, source, results: [{title, url, snippet, score, published_date}] }`.
   * A DuckDuckGo search the provider throttles (HTTP 202, 403 or 429, or its
   * challenge page), or one made while CAR is backing off from it, rejects
   * with an error rather than resolving with empty results.
   */
  search(query: string, maxResults?: number | null): Promise<string>;

  /**
   * Fetch a URL and extract readable text (keyless; companion to `search`).
   * Returns JSON `{ url, status, content_type, title?, text }`. Only the
   * first 8 MiB of the body are read; a longer page's `text` ends in
   * `…[truncated]…`.
   */
  webFetch(url: string): Promise<string>;

  // --- Speech ---

  /**
   * Provision the managed speech runtime and return its root path — the same
   * root `speechHealth()` / `car speech doctor` report. The first call on a
   * fresh machine builds a Python venv and can take minutes; afterwards it is
   * a no-op. The returned path is not a success signal: on Apple Silicon the
   * runtime is a fallback behind the native MLX backends, so a bootstrap that
   * cannot run degrades instead of failing. Read
   * `speechHealth().runtime.installed` for the real state.
   */
  prepareSpeechRuntime(): Promise<string>;

  /** Transcribe a local audio file. Returns JSON `{text, model_used, language, ...}`. */
  transcribe(
    audioPath: string,
    model?: string | null,
    language?: string | null,
    prompt?: string | null,
    timestamps?: boolean | null,
  ): Promise<string>;

  /**
   * Synthesize speech to an output file. Returns JSON `{audio_path, media_type, ...}`.
   * `referenceAudioPath`, `referenceText`, `voiceInstruction` are Qwen3-TTS-specific
   * controls (voice cloning / voice design); other backends ignore them.
   */
  synthesize(
    text: string,
    model?: string | null,
    voice?: string | null,
    language?: string | null,
    speed?: number | null,
    outputPath?: string | null,
    format?: string | null,
    referenceAudioPath?: string | null,
    referenceText?: string | null,
    voiceInstruction?: string | null,
  ): Promise<string>;

  // --- Models ---

  /** Local + built-in models. Returns JSON array. */
  listModels(): string;

  /** Download a model. Returns its local path. */
  pullModel(name: string): Promise<string>;

  /** Remove only a receipt-backed CAR-managed artifact. Returns result JSON. */
  removeModel(modelId: string): Promise<string>;
  /**
   * Remove a receipt-backed CAR-managed artifact. Returns result JSON.
   * `force: true` also removes an artifact CAR holds no install receipt for —
   * a link, or an interrupted install (links into the Hugging Face cache, no
   * weights) — at the model's managed path. Shared cache blobs are never deleted.
   */
  removeModel(modelId: string, force?: boolean): Promise<string>;

  /** Adopt an already-usable local artifact into CAR ownership. */
  adoptModel(modelId: string): Promise<string>;

  /** Read the saved local-model resource policy and evaluated budget. */
  modelResourcePolicyGet(): Promise<string>;

  /** Persist an exact resource-policy JSON object. */
  modelResourcePolicySet(policyJson: string): Promise<string>;

  /** Evaluate one local model without downloading or loading it. */
  modelPreflight(modelId: string, contextTokens?: number): Promise<string>;

  /**
   * Unified registry (local + remote). Returns JSON array of
   * `{ id, name, provider, capabilities, param_count, size_mb,
   *   context_length, available, is_local, operator_managed_external_runtime,
   *   weights_ready, downloads_weights,
   *   max_output_tokens, public_benchmarks, cost, car_enabled, can_remove,
   *   in_use, management_evidence, removal_incomplete?, fit, estimated_peak_mb,
   *   platform_compatible, deprecated, media, credential_required,
   *   credential_presence, unavailable_reason, family, version, source_kind, vendor,
   *   auditor_vendor }`. `source_kind` is the
   * row's source `type` tag (`codex_cli`, `remote_api`, `proprietary`, ...),
   * which keeps two routes to one model apart. `vendor` and `auditor_vendor`
   * carry the daemon's canonical model/auditor vendor classification (or `null`
   * when unknown or ineligible as an independent auditor). `available` means CAR
   * can use the model
   * here — for a local MLX entry with a declared `hf_repo` it is `true`
   * before a byte is fetched, because it lazy-downloads on first use —
   * whereas `weights_ready` means the weights are already on disk (remote
   * models, having none to install, report `true`). Older daemons omit
   * `weights_ready`; it defaults to `false` rather than failing.
   * `downloads_weights` is `true` only for entries whose weights CAR fetches
   * before use (GGUF, MLX, whisper.cpp, and CAR-owned managed vLLM-MLX).
   * When it is `false` — OS-provided models such as
   * `windows/speech-synthesis:os` and `apple/foundation:default`,
   * operator-managed servers such as raw vLLM-MLX and Ollama, and every
   * remote entry — there is nothing to
   * install, so `weights_ready` is meaningless and the CLI renders
   * `INSTALLED` as `-`. Do not substitute `is_local`: OS-provided models are
   * local but download nothing. A raw external vLLM-MLX row instead
   * sets `operator_managed_external_runtime=true` and is not local, even for
   * a loopback endpoint; only CAR-owned managed vLLM-MLX is charged and
   * supervised as local. Older daemons omit
   * `downloads_weights`; it defaults to `false` rather than failing.
   * `max_output_tokens` is the registry-declared
   *   per-model output ceiling (`null` when the entry omits it; callers
   *   then fall back to a fraction of `context_length`).
   * `public_benchmarks` is `[{ name, score, harness?, source_url?,
   * measured_at? }]` with score on a 0.0–1.0 scale; ships empty in
   * the built-in catalog and is populated via curated registry data.
   * `cost` is the model's declared prices — `{ input_per_mtok,
   * output_per_mtok, cache_read_input_per_mtok, cache_write_input_per_mtok,
   * pricing_tiers, audio_per_minute?, per_1k_characters?, size_mb, ram_mb }`
   * — in USD per 1M tokens, with `pricing_tiers` as
   * `[{ min_prompt_tokens, ...prices }]` prompt-size overrides (highest
   * threshold not above the whole prompt, cached tokens included, wins).
   * `audio_per_minute` and `per_1k_characters` are speech prices (USD per
   * minute of audio, per 1,000 characters) that will price speech calls once
   * those calls are metered; they are omitted when unset. Every price is
   * nullable and `null` means **unpriced, not free**: a local model declares
   * no prices, and a caller that reads that as `0` publishes a fabricated
   * cost. The managed `parslee/…` alias rows carry the same prices as the
   * upstream row they front, and this response carries no upstream
   * identifier for them. That holds for this catalog view; `models.search`
   * entries carry these same fields, fit annotation included, and
   * additionally name `family` / `version` for every row (the upstream
   * model family for a managed alias). Older daemons omit
   * `cost` entirely; it deserializes to all-`null` rather than failing.
   * `fit` (`"fits" | "too_big" | "unknown"`), `estimated_peak_mb` and
   * `platform_compatible` say whether the row fits the machine the daemon
   * runs on, by the same rule `models.recommend` uses against the active
   * resource policy; remote rows always read `fits` / `null` / `true`
   * because their memory is the server's. `unknown` never means too big
   * and is what an older daemon's rows read as. `deprecated` mirrors the
   * catalog flag; `family` and `version` are published for local rows only
   * (`null` for remote rows, which is how this view keeps carrying no
   * upstream identifier for managed aliases). The list is never filtered
   * by the daemon — hide on `fit` in the client, as `car models list` does.
   */
  listModelsUnified(): string;

  /**
   * Register a `ModelSchema` via the daemon's `models.register`
   * JSON-RPC method (Parslee-ai/car-releases#39). The schema is
   * persisted to `~/.car/models.json` (replacing any existing
   * entry with the same `id`) and registered in the running
   * daemon at once, so `infer` / `models.list` /
   * `models.list_unified` see it with no restart.
   *
   * A reserved credential (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, the AWS
   * keys, the other names `car keys` stores, and the credentials CAR stores
   * for itself, in any case) may be sent only to its provider's own host
   * unless the operator registers the row. An unsupervised runtime on the
   * daemon's machine presents the local host credential and is the operator;
   * a runtime in a process launched as a supervised agent (`CAR_AGENT_ID` or
   * `CAR_AGENT_TOKEN` set) never does, and is refused such a row, with an error naming the remedy: a gateway-specific
   * credential name in `api_key_env`, or `car models register`. Only this
   * method presents the host credential: the generated `modelsRegister`
   * wrapper and `daemonCall("models.register", …)` make the ordinary call.
   *
   * Returns JSON `{id, registered, live, path}`.
   */
  registerModel(schemaJson: string): Promise<string>;

  /**
   * `assistant.identity.get` — the name the flagship assistant answers to.
   *
   * Returns `{ name, spellings, aliases, user_name, role, focus_areas, apps,
   * brand, updated_at_unix }`.
   * `aliases` is the derived match set (name and spellings crossed with
   * "hey"/"ok"/…), longest first — hosts match wake phrases against it locally
   * so their matcher works before the daemon answers.
   *
   * `brand` is the fixed product name and never changes; `name` is what this
   * user calls the assistant. Both travel together: store copy uses the brand,
   * addressing copy uses the name.
   *
   * Ungated — a name is not a credential. A malformed `identity.json` rejects
   * rather than silently answering with the default name.
   */
  assistantIdentityGet(): Promise<string>;

  /**
   * `assistant.identity.set` — name the assistant. Host/local-auth gated on the
   * daemon, because a rename repoints the voice wake word.
   *
   * `requestJson` is `{ name?, spellings?, user_name?, role?, focus_areas?,
   * apps? }`. Every field is optional and unset fields are preserved. The focus
   * vocabulary is calendar/email/files/browser/research/writing/other. Pass
   * `null` to clear any profile field.
   *
   * Returns the updated identity JSON, in the same shape as
   * `assistantIdentityGet`.
   */
  assistantIdentitySet(requestJson: string): Promise<string>;

  /**
   * `messaging.config.get` — read the multi-channel approval-transport config
   * for one channel (enabled flag, allowlisted handles, whether a pairing is
   * in flight). Host/local-auth gated on the daemon.
   *
   * `requestJson` is an optional `{ channel? }` selector — `channel` is
   * `"imessage"` | `"slack"`, default `"imessage"`. Pass `"{}"` or omit it for
   * the iMessage (back-compat) channel.
   *
   * Returns `MessagingConfigView` JSON. The view always carries a `channel`
   * key naming which channel it describes (`"imessage"` | `"slack"`).
   */
  messagingConfigGet(requestJson?: string): Promise<string>;

  /**
   * `messaging.config.set` — mutate one channel's approval-transport config.
   * The ONLY allowlist/config-mutation path; host/local-auth gated.
   * `requestJson` is a `MessagingConfigSetRequest`
   * (`{ channel?, enabled?, allowlisted_handles?, add_handles?, remove_handles?,
   * bot_token?, app_token?, slack_channel?, quiet_hours?, clear_quiet_hours?,
   * calendar_busy_holds? }`).
   * `quiet_hours` (`{ start, end, zone }`, iMessage only) sets the owner's
   * quiet window; `clear_quiet_hours: true` removes it.
   * `calendar_busy_holds` (iMessage only) turns on or off holding owner
   * notices while a calendar account the owner chose shows them busy.
   * `channel` is `"imessage"` | `"slack"`, default `"imessage"` when absent
   * (back-compat). For `channel: "slack"`, supplying BOTH `bot_token` (`xoxb-`)
   * and `app_token` (`xapp-`) provisions them into the OS keychain (MC-9) and
   * persists only a keychain reference into the config — the bearer values are
   * never stored on disk nor echoed back.
   * Returns the updated `MessagingConfigView` JSON (with its `channel` key).
   */
  messagingConfigSet(requestJson: string): Promise<string>;

  /**
   * `messaging.pairing.start` — mint a fresh high-entropy pairing code for one
   * channel to display ONLY in the local UI; the paired device sends it back
   * to bind its handle. Host/local-auth gated.
   *
   * `requestJson` is an optional `{ channel? }` selector (`"imessage"` |
   * `"slack"`, default `"imessage"`). Returns `MessagingPairingStartResponse`
   * JSON (`{ pairing_code, config }`).
   */
  messagingPairingStart(requestJson?: string): Promise<string>;

  /**
   * `messaging.pairing.status` — whether a pairing is in flight on one channel
   * and (host gated) the active code. `requestJson` is an optional
   * `{ channel? }` selector (`"imessage"` | `"slack"`, default `"imessage"`).
   * Returns `MessagingPairingStatusResponse` JSON.
   */
  messagingPairingStatus(requestJson?: string): Promise<string>;

  /**
   * `messaging.status` — the real runtime liveness of one channel's approval
   * transport, computed daemon-side so a host UI can render a SINGLE readiness
   * state (enabled · watcher running · FDA · paired) plus last-delivered +
   * last-error. Host/local-auth gated. `requestJson` is an optional
   * `{ channel? }` selector (`"imessage"` | `"slack"`, default `"imessage"`).
   * Returns `MessagingStatusView` JSON.
   */
  messagingStatus(requestJson?: string): Promise<string>;

  /**
   * `messaging.test_send` — send a fixed, clearly-labeled self-test message to
   * one channel's paired handle and return `{ ok, error }` synchronously. A
   * pure send probe: it mints NO approval/pairing mapping and resolves nothing.
   * Host/local-auth gated. `requestJson` is an optional `{ channel? }` selector
   * (`"imessage"` | `"slack"`, default `"imessage"`). Returns
   * `MessagingTestSendResponse` JSON.
   */
  messagingTestSend(requestJson?: string): Promise<string>;

  /**
   * Recommend models for this machine + intent. `useCase`/`tier` are
   * snake_case enum values (e.g. "coding", "most_capable"); `cloudOk` lets
   * cloud models compete. Returns the `RecommendationSet` JSON
   * (`{ picks, not_enough_memory, note, memory_ceiling_mb? }`): the policy's
   * local-model ceiling the fit verdicts were judged against, when one is in
   * force. Each recommendation carries `estimated_peak_mb`, its estimated
   * peak resident memory at the recommender's context (`0` when its memory
   * is not this machine's).
   */
  recommend(useCase: string, tier: string, cloudOk: boolean): Promise<string>;

  /**
   * Coder — built-in coding agent (`coder.*` daemon namespace). Sessions
   * live in the daemon and are visible in CarHost. Live `coder.event`
   * streaming is WebSocket-only: call `coder.subscribe` on the daemon's
   * WS directly (same contract as `infer_stream`).
   * `tool_result.worktree_changed` is omitted when false;
   * `check_started` carries one-based `index` and `total`; and
   * `check_completed.result` adds `command`, `started_at`, `network_isolation`
   * (`"sandboxed" | "unwrapped_approved" | "unavailable"`), `secret_isolation`
   * (`"sandboxed" | "unavailable"`, default unavailable for old records), `evidence_dir`,
   * `evidence_files`, runtime-injected `env`, `cwd`, and `protected_edits`, while
   * `output_tail` keeps its type and size bound but is redacted with the evidence
   * scrub; `contract_protected_edits` carries `edits`, `allowed`, and `note`;
   * `contract_protected_surface` carries `paths` (`path`, `origin`, `kind`),
   * `unprotected_checks`, `partially_protected` (`check`, `script`, `line`,
   * `reason`), `invoked_product_files` (`path`, `invoked_by`), and
   * `protection_conflicts` (`check`, `path`, `reason`);
   * `contract_unprotected_check` carries `check` and the
   * operator-facing `warning`; `contract_partial_protection` carries `partial`
   * and its operator-facing `warning`; and
   * `iteration_started.max === 0` means unlimited.
   *
   * Start a session: provisions an isolated git worktree of `repo` and
   * derives a verifiable outcome contract from `intent`. `engine` is
   * `"auto" | "native" | "external[:agent_id]"` (default auto). Returns, in
   * this order, `{session_id, state, engine, requested_engine, engine_ran,
   * worktree, base, contract, outcomes_path, outcome_groups, outcome_count,
   * dropped_outcomes, baseline, baseline_gates_nothing, model, browser,
   * journal_path}` JSON. `base` is the commit the worktree started
   * at when `options.base` named one, else `null` (the repository's `HEAD`).
   *
   * `engine` is the RESOLVED choice; `requested_engine` is what the caller
   * ASKED for, which resolution can differ from (`"auto"` that picks
   * claude-code and an explicit `"external:claude-code"` both leave `engine`
   * reading `"external:claude-code"`). `requested_engine` is ALWAYS recorded
   * when a session starts on this version — JSON `null` only on a session
   * persisted by a daemon older than the field. `engine_ran` is the engine
   * that produced the outcome (`"native"` after an external engine fell
   * back); it is JSON `null` until one has, so always `null` in THIS reply,
   * and `null` on an older session too.
   *
   * `baseline` is the contract's per-check red-green baseline against the
   * untouched worktree and `baseline_gates_nothing` says every check already
   * passed; `model` is the effective native-loop pin (per-session `model`,
   * else `~/.car/coder.toml`, else `null` = adaptive routing); `browser`
   * echoes the effective opt-in; `journal_path` is the `car_eventlog` JSONL
   * this session journals to. Set
   * `options.browser` to opt into the assistant's browser tool surface for this
   * session; it remains absent by default and policy-gated when enabled.
   * Contract checks carry optional `timeout_secs` and `credentials: string[]`.
   * Credential declarations grant nothing. Supplied contracts approve their
   * own declarations; model-derived outcomes leave `approved_credentials`
   * empty. Check results expose only `credential_sources` labels and
   * `credentials_withheld`, never values.
   * `outcomes_path` names the `<state_dir>/<session_id>.outcomes.md` review
   * artifact; `outcome_groups` is `[{group,
   * outcomes:[{id,text,check,network_approved,approved_credentials?}]}]`;
   * each `id` is stable after confirmation and is never renumbered,
   * `outcome_count` is its total,
   * and `dropped_outcomes` is `[{kept,dropped,group,reason}]`. The WS-only
   * event stream adds `outcomes_step {step,group?,phase,outcomes?,detail?}`,
   * `outcome_dropped {kept,dropped,group,reason}`, and
   * `outcomes_written {path,groups:[{group,outcomes}]}`,
   * `contract_protected_surface {paths,unprotected_checks,partially_protected,invoked_product_files,protection_conflicts}`,
   * `contract_unprotected_check {check,warning}`,
   * `contract_partial_protection {partial,warning}`,
   * `verification_started {round}`,
   * `outcome_verdict {outcome_id,verdict,probes}`, and
   * `audit_completed {provider,model_served,family,findings,unresolved}`.
   */
  coderStart(
    repo: string,
    intent: string,
    options?: CoderStartOptions | undefined | null,
  ): Promise<string>;

  /**
   * Confirm the proposed outcome contract (optionally replacing it with
   * the edited `contractJson`) and start the work loop. A check in the edited
   * JSON may carry `network_approved: true` and
   * `approved_credentials: string[]`. Credential approval is limited to names
   * declared by that exact check; changing its name, command, or declarations
   * drops carried approval. Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call.
   */
  coderConfirmContract(
    sessionId: string,
    contractJson?: string | undefined | null,
  ): Promise<string>;

  /**
   * List coder sessions (live and persisted), newest first. Each row is the
   * same summary `coderWatch` returns, so it carries `requested_engine` (what
   * the caller asked for — always recorded on this version, JSON `null` only
   * for a session persisted by an older daemon) and `engine_ran` (the engine
   * that produced the outcome, `"native"` after an external engine fell back
   * — JSON `null` while the session is still running, or if it never reached
   * an engine, and on older sessions). Rows also carry `excluded_artifacts`
   * as `{path, reason, size_bytes}[]` when review staging withheld generated
   * files; the array is empty when none were withheld.
   * Summary rows may report `state: "verifying"` and
   * `failure_kind: "verification"`.
   */
  coderList(): Promise<string>;

  /**
   * Full session detail, including contract and check results. Carries the
   * same summary row as `coderWatch`, so once a session ends `engine_ran`
   * names the engine that actually produced the outcome — `"native"` when an
   * external engine fell back — beside the `requested_engine` that was asked
   * for. This is where `car code` reads its end-of-run engine line.
   *
   * Both are nullable (JSON `null`): `requested_engine` is always recorded
   * when a session starts on this version, so `null` there means a session
   * persisted by an older daemon; `engine_ran` is `null` until an engine has
   * produced the outcome — a run still in progress, or one that never reached
   * an engine — and on older sessions. After a daemon restart interrupted an
   * active check, `interrupted_checks` contains
   * `{name, completed: false, rerun_required: true}` entries with no verdict.
   * `evidence_dir` names the durable session evidence root and
   * `evidence_bytes` reports its recursive size.
   * Every entry in `last_check_results` carries `network_isolation` and
   * `secret_isolation` with the
   * same three values.
   * `excluded_artifacts` lists `{path, reason, size_bytes}` records withheld
   * from the current review and delivery staging pass.
   * It also carries `outcomes_path`, the full
   * `outcomes:{source,groups,not_verified,not_in_this_version,dropped,
   * missing_groups,critic_ran,main_behaviour?}` record; `not_verified[].check`, when present,
   * is the full held `ContractCheck` object rather than only its name.
   * `main_behaviour:{request,tested_by,other_checks}` names the checks CAR's
   * critic said test the main change; absent means it gave no usable answer,
   * or the task was continued with a new request; never that the change is
   * tested. `main_behaviour_warning?: string` is the daemon's finished sentence
   * to show beside the approve action while the contract is proposed; omitted
   * when there is nothing to say or by an older daemon. It also carries
   * `contract_derivation:{calls,prompt_tokens,completion_tokens,cost_usd,
   * billing,models}` where billing is `"metered" | "subscription" |
   * "unknown" | null`; derivation usage is separate from execution-loop usage.
   * After independent verification starts, `verification` carries
   * `{round,grades,probes,isolation,audit?,not_checked?,kept_on_this_mac?,
   * person_confirmed?}`. `person_confirmed:[{outcome_id,prerequisite,tree_id,
   * answered_by}]` lists `UNPROVEN` outcomes the person confirmed themselves
   * for that exact tree. Delivery requires every grade to be `PASS` or so
   * confirmed, and a clean audit whose served family differs from the builder. A Build an Agent session may instead carry
   * no audit and `not_checked` (why it was saved without an independent check);
   * with `kept_on_this_mac: true` (an agent that keeps everything on this Mac)
   * it also has no grades, and delivery needs neither.
   */
  coderGet(sessionId: string): Promise<string>;

  /**
   * Answer a `user_input_requested` event, or queue native steering with steer=true.
   * Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call.
   */
  coderRespond(sessionId: string, text: string): Promise<string>;
  coderRespond(sessionId: string, text: string, steer: boolean | null): Promise<string>;

  /**
   * Approve (publish the `car/coder/<id>` branch in the repo) or deny
   * (abandon) a session awaiting merge approval. Agent-project approvals
   * return additive `agent_id` and daemon-derived `registry_path` fields.
   *
   * A session waiting on a no-change finding (`needs_you: "finding"`) is
   * accepted only with `acceptFinding: true`: nothing is published and the
   * reply is `{state: "reported", branch: null}`. A plain `approve: true` on
   * a finding, or `acceptFinding` on a diff, is refused. Successful delivery
   * replies include `excluded_artifacts` with the exact records used by the
   * committed staging pass. Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call.
   */
  coderApproveMerge(
    sessionId: string,
    approve: boolean,
    acceptFinding?: boolean | undefined | null,
  ): Promise<string>;
  /** Apply to the checkout without a branch, or explicitly publish a branch. */
  coderApproveMerge(
    sessionId: string,
    approve: boolean,
    acceptFinding: boolean | undefined | null,
    delivery: 'checkout' | 'branch',
  ): Promise<string>;

  /**
   * Cancel a session: stop the loop and abandon. During standalone contract
   * drafting it removes the unpublished worktree; after a contract is proposed
   * it preserves unfinished work for recovery. Returns
   * `{state, already_terminal, message, worktree, recoverable}`.
   *
   * An already-finished session **succeeds** rather than rejecting: `state`
   * keeps its pre-existing name and type, `already_terminal` is `true`, and
   * `message` names what already happened. Callers that cancel unconditionally
   * on shutdown depend on that — rejecting would turn a quiet exit into a
   * protocol error whenever the session raced to terminal first.
   * Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call.
   */
  /** `reason` names a non-operator cause and is recorded as `cancelled: <reason>`; omit it only when a person cancelled. */
  coderCancel(sessionId: string, reason?: string | undefined | null): Promise<string>;

  /**
   * The current session list AND registration for `coder.session_changed` on
   * this connection, atomically (registered under the same lock the list is
   * snapshotted under, so nothing slips through the gap). Notifications are
   * WebSocket-only, same contract as `coder.subscribe`.
   *
   * Each row carries the full summary: the pre-existing
   * `{session_id, state, intent, repo, engine, iterations, updated_at, live,
   * error}` plus `requested_engine` (the engine the caller asked for; `engine`
   * is the RESOLVED choice — always recorded when a session starts on this
   * version, so JSON `null` there means a session persisted by an older
   * daemon) and `engine_ran` (the engine that produced the outcome, `"native"`
   * after an external engine fell back — JSON `null` until one has, i.e. a run
   * still in progress or one that never reached an engine, and on older
   * sessions) — plus `needs_you` (`"contract" | "question" | "approval" | "auth" |
   * null`), `needs_you_label` (the daemon-owned wording, so every client says
   * the same thing), `question_prompt`, `auth_message`, `auth_wait_secs`,
   * `state` may be `"verifying"`. `failure_kind` (`"checks_red" | "already_satisfied" | "stalled" | "no_progress" | "cancelled" | "inference_unavailable" |
   * "model_not_found" | "engine_fallback_then_failed" | "delivery_failed" | "interrupted" |
   * "budget_exhausted" | "auth_required" | "configuration" | "infrastructure" | "verification" | "error"`
   * when failed), `worktree` (only when it still exists on disk),
   * `project`, `result_branch`, `model`, `discussion_id`, and `next_seq` (live
   * only — the `coder.subscribe` cursor).
   *
   * Pass `renew: true` for the lease-renewal form: it re-registers and answers
   * `{ was_registered }` — `false` means this connection had been shed and
   * should take a full snapshot — and builds NO summaries, so it is cheap
   * enough to call on a timer. The default form is unchanged.
   */
  coderWatch(renew?: boolean | undefined | null): Promise<string>;

  /** Stop receiving `coder.session_changed` on this connection. */
  coderUnwatch(): Promise<string>;

  /**
   * Rerun a pending native review's accepted checks against the task's current
   * files and restage the diff — no inference, no replanning. Available when
   * `coderGet` reports `review_refresh_available`.
   *
   * Returns `{state: "running", review_refresh: true}`; the outcome arrives on
   * the event stream. Passing checks return the session to `needs_approval`
   * with a new diff; failing checks fail it and keep the worktree. Delivery
   * still needs a separate `coderApproveMerge`. Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call.
   */
  coderRefreshReview(sessionId: string): Promise<string>;

  /**
   * Redraft a PROPOSED outcome contract from a plain-English request (e.g.
   * "also verify the Windows path"). Legal only in `contract_proposed`;
   * nothing executes and the session stays at the gate either way. Unlimited
   * rounds.
   *
   * Returns `{state, revised, contract, baseline, baseline_gates_nothing,
   * message}`. **Check `revised` before trusting `contract`**: on a redraft
   * that does not validate, the previous contract comes back byte-identical
   * with `revised: false` and a `message` explaining why, and the daemon emits
   * a `contract_revision_rejected` event. Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call.
   */
  coderReviseContract(sessionId: string, request: string): Promise<string>;

  /**
   * Open a repo-grounded, strictly **read-only** discussion — a thinking
   * surface for working out what a change should be, before a run exists.
   * Bound at `PermissionTier::ReadOnly` with every write/shell escalation
   * auto-denied, so it can never touch the repo. Returns
   * `{discussion_id, repo, repo_summary}`; a non-git path is a clear error.
   *
   * A new conversation records its organization by the `coderStart` rule:
   * `organizationId` (one a signed-in login holds), else the repository's
   * declared org, else your default org, else personal; `personal: true` opens
   * it personal even where a default applies. A reopened conversation
   * (`resumeId`) keeps the organization it recorded, so both are refused there.
   *
   * `engine` names the engine the conversation's tasks will run on
   * (`native`, `external:claude-code`, ...). The reply's `engine_refusal` is
   * `{engine, message, alternatives}` when `coderStart` would refuse that engine
   * in the conversation's work context, with `alternatives` the engines it
   * offers instead, and `null` otherwise. `null` does not promise a start: it
   * is also the answer for Codex, and for `external` or `foreman` with no CLI
   * named, where the answer depends on a login that opening a conversation does
   * not read.
   */
  coderDiscussStart(repo: string): Promise<string>;
  coderDiscussStart(repo: string, resumeId: string): Promise<string>;
  coderDiscussStart(repo: string, resumeId: string | null | undefined, model: string | null): Promise<string>;
  coderDiscussStart(
    repo: string,
    resumeId: string | null | undefined,
    model: string | null | undefined,
    organizationId: string | null | undefined,
    personal?: boolean | null,
    decisionClass?: string | null,
    engine?: string | null,
  ): Promise<string>;

  /**
   * Send one operator message. Returns `{ok, seq}` where `seq` is the first
   * event this turn emits; the reply streams as `coder.discuss.event`
   * (WebSocket-only, same contract as `coder.event`).
   */
  coderDiscussSend(discussionId: string, text: string): Promise<string>;

  /**
   * Distill the discussion into `{discussion_id, proposed_intent,
   * constraints}`. **Starts nothing** — no worktree, no branch, no session.
   * The caller shows `proposed_intent` (never the transcript) for the operator
   * to edit, then passes it to `coderStart` with `discussion_id` so the agreed
   * constraints reach contract derivation. Callable repeatedly.
   */
  coderDiscussPromote(discussionId: string): Promise<string>;

  /**
   * Close a live discussion now, cancelling any turn in flight. A discussion
   * otherwise outlives the connection that opened it; it stays saved and
   * reopens with `coderDiscussStart(repo, resumeId)`.
   */
  coderDiscussClose(discussionId: string): Promise<string>;

  /**
   * Hide one of the caller's saved conversations from the default list, or
   * bring it back with `archived = false` (default `true`). Nothing is
   * removed: the row stays in `coderDiscussList().saved` with
   * `archived: true`, and the conversation still reopens. Another
   * principal's id, or an unknown one, is refused as unavailable. Returns
   * `{ ok: true, archived }`.
   */
  coderDiscussArchive(discussionId: string, archived?: boolean): Promise<string>;
  /**
   * Put back what the conversation's newest reply not yet undone changed,
   * as it was when that reply started. Files stay, and are named in
   * `undone.kept` with a `reason`, when they were edited since
   * (`changed_since_the_turn`), git also changed them during the reply
   * (`also_changed_by_git`), someone else changed them while it ran
   * (`changed_by_someone_else`), they may have been there before it and CAR has
   * no copy from then (`no_copy_from_before`), or CAR cannot tell whether the
   * conversation or someone else did (`may_be_someone_elses`). Calling it again
   * walks back one more reply. An empty array is refused.
   * With nonempty `paths`, it instead puts back those files,
   * which the newest undo kept as `may_be_someone_elses`; pass no other path.
   * Pass that undo's `started_ms` as `startedMs` too: the call is then refused,
   * and no file changes, when another reply was undone since.
   * Refused while a reply is running, while another Git command holds the
   * index, and for a read-only conversation.
   * Returns `{"ok": true, "undone": {"started_ms", "restored", "kept", "putting_back_deletes"?, "commits_kept"}}`;
   * `putting_back_deletes` names the `may_be_someone_elses` files that were not
   * there before the reply, which naming them in `paths` deletes.
   */
  coderDiscussUndo(discussionId: string, paths?: string[] | null, startedMs?: number | null): Promise<string>;

  /**
   * The caller's principal's discussions: `{discussions: [{discussion_id,
   * repo, created_at, turns, answering, work_context}], saved: [{discussion_id,
   * repo, created_at, work_context, open, archived}]}`. `saved` lists every saved
   * conversation, the open ones too (`open: true`) and archived ones
   * (`archived: true`; the binding asks the daemon for them). For the
   * default view with archived conversations hidden, call
   * `daemonCall("coder.discuss.list", "{}")`, or filter on `archived`. Also
   * the capability probe — a daemon predating
   * this surface answers JSON-RPC `-32601`.
   */
  coderDiscussList(): Promise<string>;

  /**
   * Managed projects + in-daemon declarative agents (the non-developer path).
   *
   * Create (or load) a CAR-managed git-backed project under
   * `~/.car/projects/`. `kind` is `"app"` (code) or `"agent"` (an in-daemon
   * declarative agent). For an edit, `existingAgentId` identifies the agent to
   * replace and `builderDraftJson` contains the seven answers plus
   * `template_id`, and optionally `mail_access`, `local_only` (keep
   * everything the agent reads on this Mac: it runs only on models on this
   * Mac, its build calls no verifier or auditor model, and Parslee never
   * stands in for its saved model) and
   * `working_folder`. Returns the `CoderProject` JSON.
   */
  projectCreate(name: string, kind?: string | undefined | null): Promise<string>;
  projectCreate(name: string, kind?: string | undefined | null, existingAgentId?: string | undefined | null, builderDraftJson?: string | undefined | null): Promise<string>;
  /** List managed projects, newest first. */
  projectList(): Promise<string>;
  /** One project's metadata by slug. */
  projectGet(slug: string): Promise<string>;

  /**
   * Discover what the signed-in Parslee account can do — identity, m365
   * product entitlements, and Studio reachability. Read-only. Returns JSON.
   * Resolves `{authenticated: false, hint, error?}` when signed out; rejects
   * with the underlying failure when Parslee could not answer the session
   * check (a rate limit, an outage, or no session answer), refused the stored
   * token while renewing it was temporarily unavailable, or denied this
   * signed-in account access (HTTP 403).
   */
  parsleeCapabilities(): Promise<string>;
  /**
   * Generate a Word document from a natural-language brief, saved to the
   * user's connected drive. Gated on the `aie` entitlement. `documentType`
   * defaults to `Report`. Returns JSON `{ file_id, web_url, ... }`.
   */
  parsleeM365GenerateDocument(contentBrief: string, outputFilePath: string, documentType?: string | undefined | null, title?: string | undefined | null, author?: string | undefined | null): Promise<string>;

  /**
   * List registered in-daemon declarative agents. Each row carries
   * `registration_id` once the registry has assigned one: new when the id
   * is registered anew, kept across a rebuild, rename or revert.
   */
  declagentList(): Promise<string>;
  /** One declarative agent's spec by id (with its `registration_id`), plus daemon-derived `registry_path`. */
  declagentGet(id: string): Promise<string>;
  /** Unregister a declarative agent. */
  declagentRemove(id: string): Promise<string>;
  /** Enable or disable a declarative agent. */
  declagentSetEnabled(id: string, enabled: boolean): Promise<string>;
  /** Restore the immediately preceding registered spec under the same id. */
  declagentRevert(id: string): Promise<string>;
  /** Re-run all stored acceptance scenarios through the build evaluator. */
  declagentRunScenarios(id: string): Promise<string>;
  /**
   * Run a declarative agent on an input with its saved inference selection.
   * Returns `{ output, agent_said?, turns, tool_calls, model_served?, model?, stood_in?, model_fallbacks, error?, goal? }`
   * JSON; `stood_in` (`{ for_model, on_model, notice }`) is set when Parslee
   * served a turn in place of the agent's unavailable saved model.
   * `model_fallbacks` (`[{ from, to, reason }]`) lists each move to the next of
   * the agent's fallback models (car#3401). `agent_said`
   * holds the final answer, with `output` empty, when the run failed in a way
   * that answer can't speak for.
   */
  declagentInvoke(id: string, input: string): Promise<string>;
  /**
   * Route a need to the best-matching declarative agent by capability
   * similarity. Returns `{ chosen, candidates, next_visited, invoked, result? }`
   * JSON. With `invoke: true`, the top agent is run on `need` and its result is
   * included. Network-entry case only; multi-hop Forward chaining (`from` /
   * `visited`) is WS-only.
   */
  declagentRoute(need: string, invoke: boolean): Promise<string>;
  /**
   * Split a composite need into subtasks and route each to its best-matching
   * agent. Returns `{ subtasks: [{ subtask, chosen, score, result? }], count,
   * invoked }` JSON. `maxSubtasks` caps the split (clamped to [1, 10]; null =
   * default 5). With `invoke: true`, each subtask's chosen agent runs.
   */
  declagentRouteSplit(
    need: string,
    invoke: boolean,
    maxSubtasks?: number | undefined | null,
    decompositionMode?: "vanilla" | "sad" | string | undefined | null,
    sadHints?: number | undefined | null,
    sadIterations?: number | undefined | null,
    sadConvergenceJaccard?: number | undefined | null
  ): Promise<string>;
  /**
   * Read-only view of the learned routing topology: per-agent success stats
   * and directed agent→agent edge weights. Returns `{ agents, edges }` JSON.
   */
  declagentRoutingStats(): Promise<string>;
  /**
   * AgentDNS-style discovery: resolve a natural-language need into ranked
   * CAR-local services, each named under `agentdns://org/category/name`.
   * Providers: declarative agents, observe-only registry services
   * (`~/.car/registry/`, kind `registry`), MCP connector tools, external
   * CLIs, A2A peers, and an opt-in remote root. Returns `{ services: [{
   * identifier, name, kind, protocol, score, similarity }], count }` JSON.
   * `limit` caps results (clamped to [1, 50]; null = default 5).
   */
  discoveryResolve(need: string, limit?: number | undefined | null): Promise<string>;
  /**
   * Record a discovery-routed run's outcome (`"success"` | `"failure"`) into
   * the routing learning store, keyed by the service's `agentdns://`
   * identifier — for EVERY provider kind (connector, registry, external, a2a,
   * declarative). This is the feedback loop `discoveryResolve`'s success
   * prior learns from. Returns `{ identifier, outcome, successes, failures }`
   * JSON.
   */
  discoveryReport(identifier: string, outcome: "success" | "failure" | string): Promise<string>;
  /**
   * Compose a decompose/retrieve/plan route over all discoverable services.
   * Returns `{ plan, decomposition, candidates, metadata }` JSON. Planning only;
   * callers invoke returned targets through existing governed surfaces.
   */
  discoveryRouteCompose(
    need: string,
    maxSubtasks?: number | undefined | null,
    decompositionMode?: "vanilla" | "sad" | string | undefined | null,
    sadHints?: number | undefined | null,
    sadIterations?: number | undefined | null,
    sadConvergenceJaccard?: number | undefined | null,
    candidatesPerStep?: number | undefined | null,
    rerank?: boolean
  ): Promise<string>;

  /**
   * Build a concrete onboarding plan (machine summary, top pick, alternatives,
   * needs-more-memory, note) as JSON.
   */
  setupPlan(useCase: string, tier: string, cloudOk: boolean): Promise<string>;

  /** Detect upgrades (curated + upstream, channel-gated). Returns JSON. */
  detectUpgrades(): Promise<string>;

  /** Current proactive-upgrade decision (poll form). Returns JSON. */
  checkUpgradeNudge(inferenceActive: boolean): Promise<string>;

  /** Dismiss an upgrade nudge by its `dismissKey` so it never re-fires. */
  dismissUpgrade(dismissKey: string): Promise<string>;

  /** Get update preferences as JSON. */
  updatePrefsGet(): Promise<string>;

  /** Set update preferences (JSON `UpdatePreferences` shape). Returns stored prefs JSON. */
  updatePrefsSet(prefsJson: string): Promise<string>;

  /**
   * Route a prompt. Returns the routing decision as JSON, including
   * `candidates`: the advisory ranking of every scored model
   * (`{ model_id, reliability, score, selected, in_band }`) so callers can see
   * why a model won and what the alternatives cost in reliability terms. Empty
   * on explicit-model and cold-start paths where no ranking occurred.
   * `intentJson.strict_exclusions` makes an exhausted `exclude_models` list
   * return no route instead of selecting an excluded last resort.
   * `intentJson.on_device_only` routes only to models CAR runs on this machine
   * (MLX, Candle GGUF, a CAR-managed vLLM-MLX, Apple's on-device model; not an
   * Ollama or external vLLM-MLX endpoint) and returns no route when none is
   * left; generation with it refuses a requested model elsewhere.
   * `intentJson.never_download` routes only to models usable without a
   * download (a local model must already be installed) and returns no route
   * when none is left; generation with it refuses a requested model that is
   * not installed, naming the `car models pull` command that installs it.
   *
   * `reliability` is a catalog prior (published benchmark, else the curated
   * `frontier`/`balanced` tier tag, else conservative-unknown) shrunk toward
   * the model's graded-outcome quality as evidence accumulates; a model with
   * no history sits exactly at its prior. To feed a graded result back, keep
   * the `trace_id` from `inferTracked` and send `outcomes.resolve_pending`
   * within 900 seconds of the call ending; for a model CAR did not serve, use
   * `recordExternalGrade`. Each candidate lists the outside grades it pooled
   * under `external_grades`. The prior ladder and the outcome channels are in
   * the `models.route` section of the WebSocket protocol reference.
   */
  routeModel(prompt: string, intentJson?: string | null): Promise<string>;

  /** Per-model performance profiles. Returns JSON. */
  modelStats(): Promise<string>;

  /**
   * Persistent outcome scoreboard, folded from the durable outcome ledger.
   * Returns JSON `{ rows: [{ model_id, success_count, fail_count,
   * inconclusive_count, total_input_tokens, total_output_tokens, avg_quality,
   * avg_latency_ms, success_rate, tokens_per_success, usd_per_success }],
   * total_successes, total_failures, total_inconclusive, total_usd,
   * overall_usd_per_success, model_count, receipts }`. Rows are sorted
   * cheapest-correct-outcome first. The cross-session, outcome-denominated view
   * (unlike `modelStats`, the live in-memory profiles).
   */
  outcomeScoreboard(): Promise<string>;

  /**
   * Record a graded result for a model the daemon did not serve, such as an
   * outside head-to-head (`outcomes.record_external_grade`). `gradeJson` is
   * `{ model_id, task, quality, n?, source, allow_unknown_model? }`: `quality`
   * in `[0, 1]` is the mean over `n` cases (default 1, at most 100), `task` is
   * `generate | embed | classify | code | reasoning`, `source` names the
   * grader. Returns JSON `{ model_id, known_model, task, source, source_key,
   * n, source_quality, source_observations, source_evidence }`; a supervised
   * agent's source is stored as `agent:<id>/<source>` (`source_key`). Routing
   * pools grades into `reliability` capped at 8 cases per source, 8 per
   * reporter and 16 in all; a source not updated for 90 days stops counting.
   * A refusal (unknown model, bad bounds, a ninth current source, over 30
   * reports a minute, a failed write to disk) is JSON-RPC `-32019` with
   * `data.reason`.
   */
  recordExternalGrade(gradeJson: string): Promise<string>;

  // --- Execution ---

  /** Count of events in this runtime's execution log. */
  eventCount(): Promise<number>;

  /** Drain buffered chunks + current status for a detached
   * (streaming/long-running) tool invocation (C2). `handle` is the
   * `tool_handle` a detached ToolCall action (`invocation_mode: "streaming"
   * | "long_running"`) returned as its output. Returns the ToolPollResult
   * JSON string `{handle, tool, action_id, status, chunks, result?,
   * error?}`, or `null` for an unknown / already fully-consumed handle. */
  toolPoll(handle: string): Promise<string | null>;

  /** Request cooperative cancellation of a detached (streaming/long-running)
   * tool invocation (C2). Resolves `true` when the handle was known (the
   * invocation is sealed `cancelled` unless already terminal), `false` for
   * an unknown handle. */
  toolCancel(handle: string): Promise<boolean>;

  /** Structured audit query over the event log (G2). `queryJson` is an
   * EventQuery object
   * (`kinds`/`action_id`/`proposal_id`/`since`/`until`/`data_matches`/`limit`;
   * `actionId`, `proposalId` and `dataMatches` are accepted too; sending both
   * spellings of one field is a "duplicate field" error); returns
   * `{count, events}` as a JSON string, most-recent-first. Reads only this
   * connection's session log, not other connections'. The exception: for a
   * host or orchestrator session the daemon first copies `worker_started` /
   * `worker_starts_omitted` events into that log
   * (docs/websocket-protocol/workers.md).
   * `ActionFailed.data` includes `params_digest`, `expected_effects`, and
   * `error_class` (`timeout|rejected_by_policy|tool_error|validation|unknown`),
   * never raw parameters. `ActionSucceeded.data` includes the first two. */
  eventQuery(queryJson: string): Promise<string>;

  /** Get/set this connection's event-log retention policy (G2). Pass a
   * `{max_events, max_age_secs}` JSON string to install it (`maxEvents` and
   * `maxAgeSecs` are accepted too; sending both spellings of one field is a
   * "duplicate field" error), or omit to read the current policy.
   * Returns a JSON string. Separately, the daemon deletes finished per-client
   * journals at startup once they are older than 30 days or beyond the 1,024
   * newest; that limit is fixed, not set by this policy. */
  eventRetention(policyJson?: string): Promise<string>;

  /** Per-agent token/cost report (G3), folded from this connection's metered
   * inference events. Returns a JSON array of
   * `{agent, calls, tokens_in, tokens_out, cost_usd, priced_calls,
   * subscription_calls, unpriced_calls, ambiguous_reports,
   * ambiguous_reported_cost_usd}`. `cost_usd` sums the priced calls only; an
   * unpriced call's cost is unknown, not $0. Calls naming no agent are the
   * `"unattributed"` row. `ambiguous_reports` are sub-agent self-reports CAR
   * could not tie to one run, with their reported dollars in
   * `ambiguous_reported_cost_usd`: listed apart, never in `calls` or
   * `cost_usd`. */
  eventCostByAgent(): Promise<string>;

  /** Turn on tamper-evident hash chaining for the session event log (A9).
   * Every event appended from now on links to its predecessor by a content
   * hash. Idempotent. */
  enableEventLogHashChaining(): Promise<void>;

  /** Verify this connection's session event log's tamper-evidence chain (A9). Returns
   * `{"verified": n}` (chained events verified) or `{"tampered_at": i}`
   * (index of the first interior edit/deletion/reorder) as a JSON string.
   * Head/tail truncation is not detectable (no anchored head hash). */
  verifyEventLogChain(): Promise<string>;

  /** Live operational metrics rollup (G1) — success/error rate, cost, latency,
   * approvals, gate rejections, per-agent cost. `cost_usd` is the fold over the
   * retained window; `cumulative_cost_usd` is the monotonic lifetime spend
   * (survives retention trims). `cognitive_congestion` covers only the
   * connection that asked; the person's own host connection also gets
   * `collaboration_reach`, counts for its account on this CAR. Returns JSON. */
  metricsSummary(): Promise<string>;

  /** Evaluate live metrics against thresholds (G1). `thresholdsJson` is an
   * AlertThresholds object (omit for defaults); returns `{summary, alerts}` as
   * JSON. The `max_cost_usd` budget is checked against the monotonic
   * `cumulative_cost_usd` counter, so a retention trim never un-fires the
   * `cost_overage` alert. */
  metricsAlerts(thresholdsJson?: string): Promise<string>;

  /** Heal status as JSON (`heal.status`): the one `state` (`off`,
   * `blocked`, `idle`, `working`, `awaiting_merge`, `verifying`, `escalated`)
   * and the one `reason` for it, `cadence_secs`, `daily_budget_usd`, the
   * `work` in flight (each with its `dedup_key`, `phase`, `round`,
   * `occurrence`, `branch` and pull request), the detectors and detection
   * counts, `config_warnings`, the hand-in `targets`/`orgs`/`rejected`/
   * `discovered`, the last idle-pull sweep as `pull` (its room, reviewer
   * budgets, held items with why, and admitted items it could not place;
   * absent before the first sweep), and the `spend_meter`. */
  healStatus(): Promise<string>;
  /** Run one heal tick now (`heal.run`): detect, repair, merge, verify,
   * hand-in issues. Returns the `heal.status` object as JSON. */
  healRun(): Promise<string>;
  /**
   * `chatSessionId` is for a caller bound to a supervised agent: the
   * `session_id` of the host's `agents.chat` turn it is answering, which it
   * needs to start a run. `item` (`owner/repo#number`) runs that one
   * handed-in issue with the attended configuration and returns the sweep
   * report `{outcomes, skipped_overlap}` instead; a handed-in issue gets a
   * pull request only.
   */
  healRun(chatSessionId: string | null, item?: string | null): Promise<string>;

  /** List active (not dismissed) heal detections as JSON (`heal.detections`):
   * `{detections, total, offset, limit, next_offset?}`. Each detection
   * includes `route` and an optional `local_issue_path`. Recurring tool
   * failures add `eligible`, a secret-safe `reconstructed_call` (`tool` plus
   * exact `params`) and optional owner-private `reconstructed_call_path`.
   * Every detection carries a 1-based `occurrence`: a
   * `scheduled_task_problem` that cleared and came back is a new occurrence.
   * `queryJson` carries optional `kind`, `severity`, `since`, `offset`, and
   * `limit` (max 500). */
  healDetections(queryJson?: string): Promise<string>;

  /** Dismiss one detection by its dedup key (`heal.dismiss`): appends a
   * dismissal marker without deleting history, and heal never repairs a
   * dismissed key. Returns `{dedup_key, dismissed, already_dismissed,
   * dismissed_at}` as JSON. An unknown key, or a resolved
   * `scheduled_task_problem` key, is refused. */
  healDismiss(dedupKey: string): Promise<string>;

  /** This connection's execution log counts and approximate retained native
   * bytes. Returns JSON. */
  eventLogStats(): Promise<string>;

  /** Keep only the newest events/spans in this runtime's execution log. Returns JSON. */
  truncateEventLog(maxEvents?: number | null, maxSpans?: number | null): Promise<string>;

  /** Clear this runtime's execution log. Returns JSON. */
  clearEventLog(): Promise<string>;

  /** Verify a proposal against this runtime's state + tools. Returns JSON. */
  verifyProposal(proposalJson: string): Promise<string>;

  /**
   * Submit a proposal for daemon-side execution using the
   * persistent `tools.execute` handler set by
   * `registerToolHandler` (Parslee-ai/car-releases#38).
   *
   * Symmetric to `executeProposal` but without the per-call
   * handler argument — the handler is process-wide. Fails up
   * front if no handler is registered.
   *
   * `sessionId`, when provided, scopes per-action policy
   * validation to a session opened via the daemon's
   * `session.policy.open` JSON-RPC method.
   *
   * Returns the JSON-encoded execution result.
   */
  submitProposal(
    proposalJson: string,
    sessionId?: string | null,
  ): Promise<string>;

  // --- Browser automation ---

  /**
   * Run a JSON script of browser operations against a persistent Chromium
   * session attached to this runtime instance. First call lazily launches
   * Chromium (requires a local Chrome/Chromium binary); subsequent calls
   * reuse the same session so element IDs from `observe` resolve across
   * invocations.
   *
   * Script shape: `{operations: [{op:"navigate",url:"..."}, {op:"observe"}, ...]}`
   * Supported ops: navigate, observe (`full_text: true` adds the page's
   * uncut text, cross-site frames included; `elements: true` adds
   * `elements: BrowserElementRecord[]` — one `{id, role, name, bounds, center,
   * states, interactable}` per observed element, never a field's value —
   * readable via `observedElements` / `findBrowserElement`), click, type, set_files
   * (absolute paths, read by the process running the browser;
   * `via_chooser: true` attaches through the file dialog the target opens),
   * select_option, set_checked, read_form (password values are always null),
   * scroll, keypress, wait. `car browse schema` prints every op.
   * Returns JSON: `{steps:[{op,status,data,error,duration_ms}]}`. Execution
   * short-circuits on first error.
   *
   * `headed`: when `true`, launches a visible Chromium window
   * instead of headless mode — for interactive flows like
   * first-time auth (LinkedIn / OAuth / SSO / 2FA / captcha).
   * Honoured only on the *first* call that launches the session;
   * subsequent calls reuse the existing browser regardless. To
   * switch modes, call `browserClose()` first.
   *
   * `extraArgs`: extra Chromium command-line flags appended
   * verbatim to argv at launch (#112). Use cases: the Google
   * Meet bot needing `--use-fake-ui-for-media-stream`,
   * `--autoplay-policy=no-user-gesture-required`, and the
   * container-friendly `--no-sandbox` /
   * `--disable-dev-shm-usage` / `--disable-setuid-sandbox`. Like
   * `headed`, honoured only on the launch call. On macOS inside a
   * Seatbelt sandbox that confines nothing CAR checks (writes to the
   * home folder, CAR's credential files), the launch is refused even
   * with `--no-sandbox`.
   *
   * `personWindow`: when `true`, launches a visible window without the
   * automation flag that `browserHandoff()` can later give to a person.
   * Asking for it while this runtime has a browser that is not a person
   * window is an error naming `browserClose()`.
   */
  browserRun(
    scriptJson: string,
    width?: number | null,
    height?: number | null,
    headed?: boolean | null,
    extraArgs?: string[] | null,
    personWindow?: boolean | null,
  ): Promise<string>;

  /**
   * Give this runtime's browser to a person. The page stays exactly as the
   * last script left it: CAR closes its DevTools connection, submits
   * nothing, and no longer ends the window, which outlives this process.
   * Refused for a browser not launched with `personWindow`, and while the
   * last script had a failed step. The next `browserRun` launches a fresh
   * browser. Once the person closes the last tab, CAR ends Chromium and
   * deletes its profile (macOS and Linux).
   * Returns JSON `{pid, url, profile_dir}`.
   */
  browserHandoff(): Promise<string>;

  /**
   * Close any persistent browser session attached to this runtime.
   *
   * Shuts Chromium down and resets the session: the next `browserRun`
   * launches a fresh browser with the options it passes (`headed`,
   * `extraArgs`), and navigate/observe work against it as in a new
   * process. Navigating to `about:blank` instead of closing is not needed.
   */
  browserClose(): Promise<void>;

  // `browserRun`/`browserClose` above are this runtime's OWN
  // per-connection scripted browser. Separate from that: the browser
  // DRAWER surface (`browser.view.*` / `browser.producer.*` /
  // `agent.browser.*`), which watches and drives the ASSISTANT's
  // browser (or the shared standing session) for a human at the
  // Command Deck. It is WS-only — no method here — the same decision
  // as `runs.subscribe` / `coder.subscribe`: `browser.view.*` requires
  // the host-management client (`session.auth { host_token }`, stricter
  // than `runs.subscribe`), so CarHost speaks it directly over the
  // daemon's WS. `browser.producer.*` / `agent.browser.*` is the agent
  // side of the same relay; today its only producer is the Rust
  // `car-cli` binary, so it likewise has no binding here. Full wire
  // contract: `docs/websocket-protocol.md` (`### browser`) and
  // `docs/host-protocol.md` (`Live browser view`).

  /**
   * Register a tool with a full JSON-serialized `ToolSchema`.
   * `verifyProposal` validates `Action.parameters` against the schema's
   * `parameters` field — catching type mismatches like `{path: 42}` for a
   * tool wanting `{path: string}` before dispatch. The schema also carries
   * idempotency, cache TTL, and rate-limit hints that the engine wires up
   * automatically.
   *
   * Tools registered via the schemaless `registerTool(name)` bypass type
   * validation; this is the opt-in upgrade path. The daemon assigns
   * `source = "user_defined"`; callers cannot claim another origin.
   *
   * `schemaJson` carries the caller-settable fields:
   * ```json
   * {
   *   "name": "read_file",
   *   "description": "...",
   *   "parameters": {"type":"object","properties":{"path":{"type":"string"}},"required":["path"]},
   *   "returns": null,
   *   "idempotent": true,
   *   "cache_ttl_secs": 60,
   *   "rate_limit": {"max_calls": 100, "interval_secs": 60}
   * }
   * ```
   */
  registerToolSchema(schemaJson: string): Promise<void>;

  // -------------------------------------------------------------------------
  // OS-native secret store (Keychain / Credential Manager / Secret Service)
  // -------------------------------------------------------------------------

  /** Returns JSON `{available: boolean, reason?: string}`. */
  secretAvailable(): string;

  /**
   * Store a secret. Returns JSON `{ok: true}` on success. Throws if the
   * backend is unavailable. `service` defaults to the runtime-wide bundle id.
   */
  secretPut(key: string, value: string, service?: string | null): string;

  /**
   * Retrieve a secret. Returns JSON `{value: string}`. Throws `not_found`
   * if the secret does not exist.
   */
  secretGet(key: string, service?: string | null): string;

  /**
   * Delete a secret (idempotent). Returns JSON `{service, key, deleted}`;
   * `deleted` is `false` when nothing was stored under that name.
   */
  secretDelete(key: string, service?: string | null): string;

  /** Returns JSON `{exists: boolean, key, service}` without exposing the value. */
  secretStatus(key: string, service?: string | null): string;

  /**
   * List the NAMES of secrets stored through this surface. Returns JSON
   * `{secrets: [{service, key, exists}]}` — never the values. Backed by the
   * `~/.car/secret_index.json` name index, joined with a live existence check
   * (`exists` is `null` if the backend couldn't be probed).
   */
  secretList(): string;

  // -------------------------------------------------------------------------
  // OS permission preflight
  // -------------------------------------------------------------------------

  /** Returns JSON `{domains: [...]}` listing every permission domain CAR knows. */
  permissionDomains(): string;

  /**
   * Returns JSON `{ domain, status, target_bundle_id }`. `domain` is one of
   * `browser` | `contacts` | `calendar` | `mail` | `accessibility` |
   * `screen_capture` | `automation` | `camera` | `microphone` | `health_read` |
   * `photos` | `reminders` | `full_disk_access`. `status` is one of
   * `granted` | `denied` | `not_determined` | `restricted` | `not_applicable` |
   * `restart_required` | `signature_changed` | `unsupported` |
   * `not_responding` | `unknown`. `unsupported` means the state could not be
   * read without prompting ("can't tell") and is distinct from
   * `not_determined` ("never asked"): on macOS `health_read`, `automation`
   * with no target, `automation`/`photos`/`reminders` while the target app
   * is not running, and `calendar`/`contacts` when CAR's helper for them
   * cannot answer. On macOS the check answers within 2 s;
   * `not_responding` means it did not (usually an Automation target running
   * but not answering Apple Events, whose access may already be granted —
   * quit and reopen that app). `calendar` and `contacts` are real,
   * non-prompting queries; `calendar` can also return `write_only` and
   * `contacts` `limited`. `photos` and `reminders` report the Automation grant
   * for Photos.app / Reminders.app, which those integrations drive.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `permissionStatusAsync`.
   * Each permission probe is bounded at 2 s on macOS.
   */
  permissionStatus(domain: string, targetBundleId?: string | null): string;

  /**
   * Returns JSON `{ domain, status, target_bundle_id }` with the same `status`
   * values as `permissionStatus`. Where the OS supports a prompt this asks;
   * on macOS it does not prompt and reads the current state like
   * `permissionStatus`, so it can also report `not_responding` after 2 s.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `permissionRequestAsync`.
   * Each permission probe is bounded at 2 s on macOS.
   */
  permissionRequest(domain: string, targetBundleId?: string | null): string;

  /**
   * Returns JSON `{ domain, status, message, fix, target_bundle_id }` with the
   * same `status` values as `permissionStatus`. On macOS a check that does not
   * answer within 2 s reports `not_responding`, with a `message` and `fix`
   * saying what to do.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `permissionExplainAsync`.
   * Each permission probe is bounded at 2 s on macOS.
   */
  permissionExplain(domain: string, targetBundleId?: string | null): string;

  // -------------------------------------------------------------------------
  // Native account discovery (system Settings → Internet Accounts on macOS)
  // -------------------------------------------------------------------------

  /**
   * Returns JSON array of accounts known to the OS.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `accountsListAsync`.
   */
  accountsList(): string;

  /**
   * Open the OS's native account-management UI for an account or the root pane.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `accountsOpenAsync`.
   */
  accountsOpen(accountId?: string | null): string;

  // -------------------------------------------------------------------------
  // Calendar / Contacts / Mail / Messages integrations (delegated to OS providers)
  // -------------------------------------------------------------------------

  /**
   * Returns JSON array of calendars discovered through the OS provider.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `calendarListAsync`.
   */
  calendarList(): string;

  /**
   * Returns JSON for events in the [start, end] window. Times are RFC3339;
   * `calendarIdsCsv` is an optional comma-separated filter.
   *
   * Each event carries `status` (`confirmed`|`tentative`|`canceled`|`none`,
   * from `EKEvent.status`) and `attendees` as objects (not bare names):
   * `{ name?, email?, status?, role?, is_current_user }` where `status` is
   * `accepted`|`declined`|`tentative`|`pending`|… (`EKParticipant.participantStatus`)
   * and `role` is `required`|`optional`|`chair`|`non_participant`|`unknown` — so a
   * consumer can tell a firm commitment from a tentative RSVP.
   *
   * `external_id?` is the calendar server's identity for the item
   * (`EKCalendarItem.calendarItemExternalIdentifier`; Graph's `iCalUId`), so
   * one meeting accepted on two accounts can be matched where the per-store
   * `id` differs. Key on `(external_id, start)`: occurrences of a recurring
   * EventKit event share it, and EventKit can omit it or change it until the
   * event has synced to its server.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `calendarEventsAsync`.
   */
  calendarEvents(
    startRfc3339: string,
    endRfc3339: string,
    calendarIdsCsv?: string | null,
  ): string;

  /**
   * Create a calendar event. `inputJson` is JSON-encoded
   * `{ calendar_id, title, start, end, all_day?, notes?, location?, url? }`
   * with RFC3339 timestamps. Returns JSON-encoded EventMutationResult; its
   * embedded `event` carries the same enriched shape as `calendarEvents`
   * (attendee objects with RSVP status + event `status` + `external_id?`).
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `calendarCreateEventAsync`.
   */
  calendarCreateEvent(inputJson: string): string;

  /**
   * Update an existing event. `inputJson` is JSON-encoded
   * `{ event_id, title?, start?, end?, all_day?, notes?, location?, url? }`.
   * Absent fields leave existing values; empty string for
   * notes/location/url clears that field. Returns JSON-encoded
   * EventMutationResult; its embedded `event` carries the same enriched
   * shape as `calendarEvents` (including `external_id?`).
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `calendarUpdateEventAsync`.
   */
  calendarUpdateEvent(inputJson: string): string;

  /**
   * Delete an event by host-assigned id. Returns JSON-encoded EventMutationResult.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `calendarDeleteEventAsync`.
   */
  calendarDeleteEvent(eventId: string): string;

  /**
   * Returns JSON array of contact containers (sources).
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `contactsContainersAsync`.
   */
  contactsContainers(): string;

  /**
   * Returns JSON array of contacts matching `query`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `contactsFindAsync`.
   */
  contactsFind(
    query: string,
    limit?: number | null,
    containerIdsCsv?: string | null,
  ): string;

  /**
   * Returns JSON array of mail accounts known to the OS provider.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailAccountsAsync`.
   * Mail reads drive Mail.app and can take seconds (`mailInbox` measured ~10 s), bounded by the 15 s default read timeout.
   */
  mailAccounts(): string;

  /**
   * Returns JSON inbox snapshot
   * `{ available, backend, reason?, summaries: InboxSummary[], unresolved?: { account_id, reason }[] }`
   * — per-account unread/total counts, not message rows. Use `mailMessages`
   * for rows. An account whose INBOX cannot be read is listed in
   * `unresolved` instead of `summaries`; `unresolved` is omitted when every
   * account read.
   * `accountIdsCsv` is an optional comma-separated filter; omit to query all
   * known accounts.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailInboxAsync`.
   * Mail reads drive Mail.app and can take seconds (`mailInbox` measured ~10 s), bounded by the 15 s default read timeout.
   */
  mailInbox(accountIdsCsv?: string | null): string;

  /**
   * Enumerate every mailbox (folder) of the given accounts, nested ones
   * included on BOTH backends. Returns
   * `{ available, backend, reason?, mailboxes: Mailbox[] }` where `Mailbox`
   * is `{ account_id, name, full_name, unread, total }`.
   *
   * `full_name` is the selector to pass back as `MessageQuery.mailbox` — the
   * slash-joined path on macOS, the folder id on Microsoft Graph. Graph's
   * `/me/mailFolders` is root-only, so nested folders come from a bounded
   * `childFolders` walk (depth 8, at most 64 requests); a tree deeper or
   * wider than that is truncated.
   *
   * An `accountIdsCsv` that matches no account returns `available: false`
   * with a reason, not an empty list.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailMailboxesAsync`.
   * Mail reads drive Mail.app and can take seconds (`mailInbox` measured ~10 s), bounded by the 15 s default read timeout.
   */
  mailMailboxes(accountIdsCsv?: string | null): string;

  /**
   * The folders of a Microsoft 365 shared mailbox the signed-in account has
   * delegated access to, by its address, in the `mailMailboxes` shape
   * (Windows and Linux, through Microsoft Graph). Pass a row's `full_name`
   * as `mailbox` with the same `shared_mailbox` in `mailMessages`. macOS
   * throws: Mail sees a delegated mailbox only as another account. Graph
   * refusing access comes back as `available: false` with a reason naming
   * the mailbox.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailSharedMailboxesAsync`.
   */
  mailSharedMailboxes(sharedMailbox: string): string;

  /**
   * Read message rows, newest first. `queryJson` is a `MessageQuery`:
   * `{account_ids?: string[], mailbox?: string | null, limit?: number,
   * since?: string, until?: string, cursor?: string, include_body?: boolean,
   * all_mailboxes?: boolean, timeout_ms?: number, shared_mailbox?: string}`.
   * `limit` may not exceed 500. `since` (inclusive) and `until` (exclusive)
   * form the half-open window `[since, until)`; `until < since` is rejected.
   * `cursor` accepts a prior page's `next_cursor` for the same query and
   * rejects malformed or mismatched tokens. `shared_mailbox` reads a
   * Microsoft 365 shared mailbox by address
   * (Windows and Linux; macOS throws), and its rows' ids reach that mailbox
   * again in `mailMessageBody`, `mailMove` and `mailCategorize`.
   * Every field defaults, and
   * `mailbox: null` means INBOX — so `"{}"` reproduces the pre-existing
   * INBOX-only read.
   *
   * "Newest first" is GLOBAL, not per account: rows from every matched
   * account are merged into one date-ordered list before `limit` applies, so
   * `limit: 1` across two accounts returns the newer message rather than
   * whichever account the backend listed first. Equal-timestamp rows break
   * ties stably (Mail.app numeric message id descending, then `account_id`,
   * `mailbox`, and `id` descending; dateless rows last).
   *
   * Returns `{ available, backend, reason?, messages: MessageSummary[],
   * unresolved?: UnresolvedMailbox[], has_more: boolean, next_cursor?: string }`;
   * `has_more` is `false` on the final page (including an exact-`limit` final
   * page) and `true` with `next_cursor` when more matching rows remain.
   * Each row carries a stable opaque `id` accepted by `mailMessageBody`, and
   * a `mailbox` holding the mailbox as the backend RESOLVED it (a query for
   * `"travel"` comes back stamped `"Travel/2026"`), so rows match
   * `mailMailboxes` output. Mail.app rows also carry `message_id`, the RFC
   * 5322 Message-ID header exactly as Mail exposes it; it is `null` if Mail
   * does not expose the header and on Microsoft Graph rows. A Mail.app row
   * whose body `include_body` asked for but did not get carries
   * `body_unavailable`, a sentence saying why (on an INBOX read from Mail's
   * Envelope Index, the one 10 s budget for the index body lookups was spent;
   * the message was not found or could not be read; Mail did not answer; or
   * its Message-ID did not match); it is absent otherwise. An unresolvable
   * mailbox or an unmatched
   * `account_ids` returns `available: false` with a reason, never an empty
   * list.
   *
   * Each row's `recipients` is the To line only; `cc: string[]` is the CC
   * line (empty when there is none). `all_mailboxes: true` (with `mailbox`
   * unset — both together is an invalid-params error) reads every mailbox of
   * the selected accounts, merged newest first in the backend and deduped by
   * `message_id` within each account (one row per account that holds the
   * message); mailboxes not read in time are listed in
   * `unresolved: [{account_id, mailbox, reason, timed_out}]`, omitted when
   * none were skipped. `timeout_ms` (1000–120000, default 15000) bounds each
   * Mail.app read and, for `all_mailboxes`, the budget after which no
   * further mailbox read starts. A Mail.app read that does not finish in time
   * throws with error code `timeout`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailMessagesAsync`.
   * Mail reads drive Mail.app and can take seconds (`mailInbox` measured ~10 s), bounded by the 15 s default read timeout.
   */
  mailMessages(queryJson: string): string;

  /**
   * Fetch one message body by the `id` from a `mailMessages` row. Returns
   * `{ available, backend, reason?, id, content_type, body, new_text?, truncated }`;
   * `new_text` is the part above the earlier mail it quotes, when recognised;
   * bodies are cut at 100,000 characters with `truncated: true`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailMessageBodyAsync`.
   * Mail reads drive Mail.app and can take seconds (`mailInbox` measured ~10 s), bounded by the 15 s default read timeout.
   */
  mailMessageBody(messageId: string): string;

  /**
   * Copy a message's attachments, by the `id` from a `mailMessages` row, into
   * CAR's `mail-attachments` folder, one folder per message. `attachmentIds`
   * are ids from the row's `attachments`; omit it to save them all. Returns
   * `{ available, backend, reason?, id, saved: [{ id, name, path, size }],
   * not_saved: [{ id, name, reason }] }`. The files came from whoever sent the
   * message: treat them as untrusted. macOS Mail needs Full Disk Access;
   * Microsoft Graph downloads the files.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailSaveAttachmentsAsync`.
   */
  mailSaveAttachments(messageId: string, attachmentIds?: string[]): string;

  /**
   * Move a message, by the `id` from a `mailMessages` row, to another folder
   * of its mailbox. `destination` is a well-known folder (`inbox`,
   * `archive`, `deleteditems`, `junkemail`, `drafts`, `sentitems`), a
   * folder's `full_name` from `mailMailboxes`, or its display name. Returns
   * `{ available, backend, reason?, moved, id }`: a moved message
   * has a new `id`, so use the returned one afterwards. `id` is null when the
   * message moved but was not found in its new folder yet. Asks the person
   * first, like `mailSend`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailMoveAsync`.
   */
  mailMove(messageId: string, destination: string): string;

  /**
   * Mark a message read or unread, and flagged or not, by the `id` from a
   * `mailMessages` row. A mark left out is not touched; at least one is
   * needed. Returns `{ available, backend, reason?, marked, read, flagged }`,
   * the marks as the mailbox reports them afterwards. Asks the person first,
   * like `mailSend`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailMarkAsync`.
   */
  mailMark(messageId: string, read?: boolean | null, flagged?: boolean | null): string;

  /**
   * Delete a draft CAR saved, by the `draft_id` `mailSend` returned for it.
   * Returns `{ available, backend, reason?, deleted }`. A draft CAR has no
   * record of (`draft_unknown`), or that a person has edited
   * (`draft_changed`), sent or deleted (`draft_gone`), is left alone. The
   * draft goes to Trash. Asks the person first, like `mailSend`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailDeleteDraftAsync`.
   */
  mailDeleteDraft(draftId: string): string;

  /**
   * Replace a message's Microsoft 365 categories; an empty list clears them.
   * Names need not be in the mailbox's category list. Returns `{ available,
   * backend, reason?, categorized, categories }`. Asks the person first, like
   * `mailSend`. Microsoft Graph only: on macOS the messages of an account added
   * with `car mail connect`; a Mail.app message throws, since Apple Mail has no
   * categories.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailCategorizeAsync`.
   */
  mailCategorize(messageId: string, categories: string[]): string;

  /**
   * Send or draft mail. `sendRequestJson` is `{account_id, to, cc?, bcc?,
   * subject, body, draft_only?, attachments?, replaces_draft?}`, or `{reply: {message_id,
   * mailbox, reply_all?, request}}` for a native Mail.app reply, which
   * `request.draft_only` saves to Drafts above the quoted original;
   * `draft_only: true` saves a draft in `account_id`'s Drafts instead of
   * sending. `attachments` are absolute paths of files staged in the
   * attachment outbox (`~/.car/outbox`), at most 10 and 20 MB in all (about 4 MB
   * with the text on Microsoft Graph); anything else is refused with `attachment_refused: …`,
   * and a message Mail lists short of a file is `attachment_failed: …`.
   * Returns JSON `{available,
   * backend, reason?, sent, message_id, delivery?, queued?}`: `sent: false` with a `reason`
   * (e.g. `sender_override_failed: …` or `drafts_unavailable: …`, saying
   * what to change in Mail's account settings) when Mail will not use
   * `account_id`'s address, or (for a draft) reports that account turned off
   * or lists Drafts mailboxes for other accounts but none for it — nothing
   * is sent or drafted from another account. On Mail.app a send Mail accepts
   * is confirmed only once it shows up in the Outbox or Sent (`sent: true`,
   * `delivery: "confirmed"`). A confirmed result with `queued: true` matched
   * only Outbox. With `queued: false` it matched Sent. Older daemons omit
   * this field, leaving the location unknown. If neither matched and Sent
   * was readable, `sent:
   * false`, `delivery: "unconfirmed"` and a `send_unconfirmed:` reason (it
   * may still go out: check Outbox and Sent before sending it again); if Sent
   * could not be read, or Mail did not say which account sent it, `sent:
   * false`, `delivery: "unverified"` and a `send_unverified:` reason (check
   * Sent before sending it again). `delivery` is absent for a draft, a
   * refused send and other backends. A saved draft carries `draft_id`: pass it
   * as `replaces_draft` with `draft_only` to put a new draft in its place
   * (`replaced_draft` says whether the old one is gone), or to
   * `mailDeleteDraft`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `mailSendAsync`.
   * A send drives Mail.app through scripts and waits for it to confirm: up to about 3 minutes.
   */
  mailSend(sendRequestJson: string): string;

  /**
   * Returns JSON array of Messages.app services/accounts.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `messagesServicesAsync`.
   */
  messagesServices(): string;

  /**
   * Returns JSON array of recent Messages.app chats.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `messagesChatsAsync`.
   */
  messagesChats(limit?: number | null): string;

  /**
   * Read Messages.app rows newest first. `queryJson` is
   * `{chat_ids?: string[], since?: string, limit?: number,
   * include_body?: boolean}`. `limit` may not exceed 500. Returns
   * `{available, backend, reason?, messages}`; each row carries `own_echo`.
   * an unreadable database is unavailable, not an empty conversation.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `messagesReadAsync`.
   */
  messagesRead(queryJson: string): string;

  /**
   * Send a message through Messages.app. `sendRequestJson` is
   * `{recipient, body, service_id?}`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `messagesSendAsync`.
   */
  messagesSend(sendRequestJson: string): string;

  /**
   * Returns JSON array of Notes.app accounts.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `notesAccountsAsync`.
   * Drives the app through a JXA script, which can take seconds and is bounded at 15 s.
   */
  notesAccounts(): string;

  /**
   * Search Notes.app notes.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `notesFindAsync`.
   * Drives the app through a JXA script, which can take seconds and is bounded at 15 s.
   */
  notesFind(query: string, limit?: number | null): string;

  /**
   * Read one Notes.app note by the id `notesFind` returns. Read-only.
   * Returns `{available, backend, reason?, id, name?, folder?, modified?,
   * body?, truncated}`: `body` is the note's stored HTML (cut at 100,000
   * UTF-16 code units, with `truncated: true`). A missing note is `available: false`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `notesReadAsync`.
   * Drives the app through a JXA script, which can take seconds and is bounded at 15 s.
   */
  notesRead(id: string): string;

  /**
   * Returns JSON array of Reminders.app lists.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `remindersListsAsync`.
   * Drives the app through a JXA script, which can take seconds and is bounded at 15 s.
   */
  remindersLists(): string;

  /**
   * Returns JSON `{ available, backend, reason?, reminders }` of incomplete reminders, each
   * `{ id, name, list?, list_id?, due?, completed, external_id? }`. `listIds` keeps only those
   * lists (ids from `remindersLists`); an id that names no list is `available: false`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `remindersItemsAsync`.
   * On macOS reads through EventKit (the Reminders permission), falling back to a JXA script bounded at 15 s.
   */
  remindersItems(limit?: number | null, listIds?: Array<string> | null): string;

  /**
   * Add a reminder. `inputJson` is `{ list_id, title, due?, all_day?, notes? }` (`due` RFC3339; with
   * `all_day` its written date is the day). Returns JSON `{ ok, reminder?, reason? }`; `ok: false` off macOS.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `remindersCreateItemAsync`.
   */
  remindersCreateItem(inputJson: string): string;

  /**
   * Mark a reminder completed by the id `remindersItems` returns; already completed is `ok: true`.
   * Returns JSON `{ ok, reminder?, reason? }`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `remindersCompleteItemAsync`.
   */
  remindersCompleteItem(id: string): string;

  /**
   * Delete a reminder by the id `remindersItems` returns. Returns JSON `{ ok, reason? }`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `remindersDeleteItemAsync`.
   */
  remindersDeleteItem(id: string): string;

  /**
   * Returns JSON array of Photos.app albums.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `photosAlbumsAsync`.
   * Drives the app through a JXA script, which can take seconds and is bounded at 15 s.
   */
  photosAlbums(): string;

  /**
   * Returns JSON `{ available, backend, reason?, bookmarks, skipped }`: Safari
   * bookmarks on macOS, Chromium (Chrome/Edge/Brave) elsewhere. `skipped`
   * counts entries left out because they could not be read, among the entries
   * visited before `limit` was reached; a refused read (no Full Disk Access)
   * and an unparseable file give different `reason`s.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `bookmarksListAsync`.
   */
  bookmarksList(limit?: number | null): string;

  /**
   * Returns JSON standard account-backed file locations.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `filesLocationsAsync`.
   */
  filesLocations(): string;

  /**
   * Returns JSON OS keychain availability.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `keychainStatusAsync`.
   */
  keychainStatus(): string;

  // -------------------------------------------------------------------------
  // Wearable / activity (HealthKit + Fitbit/Garmin/Oura/etc.)
  // -------------------------------------------------------------------------

  /**
   * Returns JSON `{available, reason?, providers?}`.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `healthStatusAsync`.
   */
  healthStatus(): string;

  /**
   * Times are RFC3339. Returns JSON array of sleep sessions.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `healthSleepAsync`.
   */
  healthSleep(startRfc3339: string, endRfc3339: string): string;

  /**
   * Times are RFC3339. Returns JSON array of workouts.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `healthWorkoutsAsync`.
   */
  healthWorkouts(startRfc3339: string, endRfc3339: string): string;

  /**
   * Dates are YYYY-MM-DD. Returns JSON array of daily activity summaries.
   *
   * Blocks the JS event loop for the whole call; on a server or any request path use `healthActivityAsync`.
   */
  healthActivity(startYmd: string, endYmd: string): string;

  // -------------------------------------------------------------------------
  // Non-blocking (`…Async`) OS integration methods (car-releases#97)
  // -------------------------------------------------------------------------
  // Each takes the same arguments and resolves to the same JSON as the
  // synchronous method of the same name above, which runs on the JS thread
  // and blocks the event loop for the whole call (`mailInbox` was measured
  // at ~10 s). These run the call on a background thread instead, so
  // timers, I/O and other requests keep being served, and several can run
  // concurrently. Argument errors (e.g. a bad RFC3339 timestamp) reject.

  /** Non-blocking `permissionStatus`: same arguments and result, off the JS thread. */
  permissionStatusAsync(domain: string, targetBundleId?: string | null): Promise<string>;

  /** Non-blocking `permissionRequest`: same arguments and result, off the JS thread. */
  permissionRequestAsync(domain: string, targetBundleId?: string | null): Promise<string>;

  /** Non-blocking `permissionExplain`: same arguments and result, off the JS thread. */
  permissionExplainAsync(domain: string, targetBundleId?: string | null): Promise<string>;

  /** Non-blocking `accountsList`: same arguments and result, off the JS thread. */
  accountsListAsync(): Promise<string>;

  /** Non-blocking `accountsOpen`: same arguments and result, off the JS thread. */
  accountsOpenAsync(accountId?: string | null): Promise<string>;

  /** Non-blocking `calendarList`: same arguments and result, off the JS thread. */
  calendarListAsync(): Promise<string>;

  /** Non-blocking `calendarEvents`: same arguments and result, off the JS thread. */
  calendarEventsAsync(
    startRfc3339: string,
    endRfc3339: string,
    calendarIdsCsv?: string | null,
  ): Promise<string>;

  /** Non-blocking `calendarCreateEvent`: same arguments and result, off the JS thread. */
  calendarCreateEventAsync(inputJson: string): Promise<string>;

  /** Non-blocking `calendarUpdateEvent`: same arguments and result, off the JS thread. */
  calendarUpdateEventAsync(inputJson: string): Promise<string>;

  /** Non-blocking `calendarDeleteEvent`: same arguments and result, off the JS thread. */
  calendarDeleteEventAsync(eventId: string): Promise<string>;

  /** Non-blocking `contactsContainers`: same arguments and result, off the JS thread. */
  contactsContainersAsync(): Promise<string>;

  /** Non-blocking `contactsFind`: same arguments and result, off the JS thread. */
  contactsFindAsync(
    query: string,
    limit?: number | null,
    containerIdsCsv?: string | null,
  ): Promise<string>;

  /** Non-blocking `mailAccounts`: same arguments and result, off the JS thread. */
  mailAccountsAsync(): Promise<string>;

  /** Non-blocking `mailInbox`: same arguments and result, off the JS thread. */
  mailInboxAsync(accountIdsCsv?: string | null): Promise<string>;

  /** Non-blocking `mailMailboxes`: same arguments and result, off the JS thread. */
  mailMailboxesAsync(accountIdsCsv?: string | null): Promise<string>;

  /** Non-blocking `mailSharedMailboxes`: same arguments and result, off the JS thread. */
  mailSharedMailboxesAsync(sharedMailbox: string): Promise<string>;

  /** Non-blocking `mailMessages`: same arguments and result, off the JS thread. */
  mailMessagesAsync(queryJson: string): Promise<string>;

  /** Non-blocking `mailMessageBody`: same arguments and result, off the JS thread. */
  mailMessageBodyAsync(messageId: string): Promise<string>;

  /** Non-blocking `mailSaveAttachments`: same arguments and result, off the JS thread. */
  mailSaveAttachmentsAsync(messageId: string, attachmentIds?: string[]): Promise<string>;

  /** Non-blocking `mailMove`: same arguments and result, off the JS thread. */
  mailMoveAsync(messageId: string, destination: string): Promise<string>;

  /** Non-blocking `mailMark`: same arguments and result, off the JS thread. */
  mailMarkAsync(messageId: string, read?: boolean | null, flagged?: boolean | null): Promise<string>;

  /** Non-blocking `mailDeleteDraft`: same arguments and result, off the JS thread. */
  mailDeleteDraftAsync(draftId: string): Promise<string>;

  /** Non-blocking `mailCategorize`: same arguments and result, off the JS thread. */
  mailCategorizeAsync(messageId: string, categories: string[]): Promise<string>;

  /** Non-blocking `mailSend`: same arguments and result, off the JS thread. */
  mailSendAsync(sendRequestJson: string): Promise<string>;

  /** Non-blocking `messagesServices`: same arguments and result, off the JS thread. */
  messagesServicesAsync(): Promise<string>;

  /** Non-blocking `messagesChats`: same arguments and result, off the JS thread. */
  messagesChatsAsync(limit?: number | null): Promise<string>;

  /** Non-blocking `messagesRead`: same arguments and result, off the JS thread. */
  messagesReadAsync(queryJson: string): Promise<string>;

  /** Non-blocking `messagesSend`: same arguments and result, off the JS thread. */
  messagesSendAsync(sendRequestJson: string): Promise<string>;

  /** Non-blocking `notesAccounts`: same arguments and result, off the JS thread. */
  notesAccountsAsync(): Promise<string>;

  /** Non-blocking `notesFind`: same arguments and result, off the JS thread. */
  notesFindAsync(query: string, limit?: number | null): Promise<string>;

  /** Non-blocking `notesRead`: same arguments and result, off the JS thread. */
  notesReadAsync(id: string): Promise<string>;

  /** Non-blocking `remindersLists`: same arguments and result, off the JS thread. */
  remindersListsAsync(): Promise<string>;

  /** Non-blocking `remindersItems`: same arguments and result, off the JS thread. */
  remindersItemsAsync(limit?: number | null, listIds?: Array<string> | null): Promise<string>;

  /** Non-blocking `remindersCreateItem`: same arguments and result, off the JS thread. */
  remindersCreateItemAsync(inputJson: string): Promise<string>;

  /** Non-blocking `remindersCompleteItem`: same arguments and result, off the JS thread. */
  remindersCompleteItemAsync(id: string): Promise<string>;

  /** Non-blocking `remindersDeleteItem`: same arguments and result, off the JS thread. */
  remindersDeleteItemAsync(id: string): Promise<string>;

  /** Non-blocking `photosAlbums`: same arguments and result, off the JS thread. */
  photosAlbumsAsync(): Promise<string>;

  /** Non-blocking `bookmarksList`: same arguments and result, off the JS thread. */
  bookmarksListAsync(limit?: number | null): Promise<string>;

  /** Non-blocking `filesLocations`: same arguments and result, off the JS thread. */
  filesLocationsAsync(): Promise<string>;

  /** Non-blocking `keychainStatus`: same arguments and result, off the JS thread. */
  keychainStatusAsync(): Promise<string>;

  /** Non-blocking `healthStatus`: same arguments and result, off the JS thread. */
  healthStatusAsync(): Promise<string>;

  /** Non-blocking `healthSleep`: same arguments and result, off the JS thread. */
  healthSleepAsync(startRfc3339: string, endRfc3339: string): Promise<string>;

  /** Non-blocking `healthWorkouts`: same arguments and result, off the JS thread. */
  healthWorkoutsAsync(startRfc3339: string, endRfc3339: string): Promise<string>;

  /** Non-blocking `healthActivity`: same arguments and result, off the JS thread. */
  healthActivityAsync(startYmd: string, endYmd: string): Promise<string>;
}

// BEGIN GENERATED daemon wrappers: HostClient
/** Host-authority daemon client; host-only methods never appear in CarRuntime's generated region. */
export class HostClient {
  constructor(runtime: CarRuntime);
  daemonCallHostManagement(method: string, paramsJson: string): Promise<string>;

  /** Generated host wrapper for `accounts.choice.set`. */
  accountsChoiceSet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agent_permissions.evaluate_tool`. */
  agentPermissionsEvaluateTool(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agent_permissions.list_grants`. */
  agentPermissionsListGrants(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agent_permissions.reset`. */
  agentPermissionsReset(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agent_permissions.reset_tool`. */
  agentPermissionsResetTool(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agent_permissions.revoke_grant`. */
  agentPermissionsRevokeGrant(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agent_permissions.set`. */
  agentPermissionsSet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agent_permissions.set_collaboration_answers`. */
  agentPermissionsSetCollaborationAnswers(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agent_permissions.set_default`. */
  agentPermissionsSetDefault(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agent_permissions.set_observer`. */
  agentPermissionsSetObserver(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agent_permissions.set_tool`. */
  agentPermissionsSetTool(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agents.external_chat_settings`. */
  agentsExternalChatSettings(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agents.install`. */
  agentsInstall(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agents.message.approve`. */
  agentsMessageApprove(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agents.message.pending`. */
  agentsMessagePending(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agents.session_brief`. */
  agentsSessionBrief(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `agents.upsert`. */
  agentsUpsert(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `assistant.identity.set`. */
  assistantIdentitySet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `audit.export`. */
  auditExport(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.complete`. */
  authComplete(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.completion_status`. */
  authCompletionStatus(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.default_context.clear`. */
  authDefaultContextClear(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.default_context.set`. */
  authDefaultContextSet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.local_only.set`. */
  authLocalOnlySet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.logout`. */
  authLogout(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.remove_account`. */
  authRemoveAccount(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.resolve_context`. */
  authResolveContext(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.snapshot`. */
  authSnapshot(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.start`. */
  authStart(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.store.retry`. */
  authStoreRetry(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.switch_account`. */
  authSwitchAccount(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `auth.switch_org`. */
  authSwitchOrg(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `beads.bind_factory`. */
  beadsBindFactory(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `beads.enroll`. */
  beadsEnroll(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `beads.index`. */
  beadsIndex(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `beads.rebuild`. */
  beadsRebuild(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `beads.unenroll`. */
  beadsUnenroll(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `board.delete`. */
  boardDelete(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `board.deleted`. */
  boardDeleted(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `board.restore`. */
  boardRestore(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `board.setup`. */
  boardSetup(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `brief.compile`. */
  briefCompile(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `brief.curate_fact`. */
  briefCurateFact(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `brief.read`. */
  briefRead(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `channels.event`. */
  channelsEvent(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `channels.expect`. */
  channelsExpect(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `channels.list`. */
  channelsList(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `channels.retire`. */
  channelsRetire(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `collab.agent_rule`. */
  collabAgentRule(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `collab.answer_for_me`. */
  collabAnswerForMe(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `collab.end`. */
  collabEnd(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `collab.end_session`. */
  collabEndSession(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `collab.guests`. */
  collabGuests(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `collab.reopen`. */
  collabReopen(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `collab.set_manifesto`. */
  collabSetManifesto(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `collab.set_purpose`. */
  collabSetPurpose(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `collab.withdraw_owned`. */
  collabWithdrawOwned(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `concierge.maintain`. */
  conciergeMaintain(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `connectors.share_setup`. */
  connectorsShareSetup(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `conversation.answer`. */
  conversationAnswer(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `conversation.assistant.bind`. */
  conversationAssistantBind(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `conversation.change_subject`. */
  conversationChangeSubject(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `conversation.list`. */
  conversationList(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `conversation.withdraw_notice`. */
  conversationWithdrawNotice(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `credentials.issue`. */
  credentialsIssue(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `credentials.list`. */
  credentialsList(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `credentials.refusals`. */
  credentialsRefusals(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `credentials.revoke`. */
  credentialsRevoke(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.add_standing_rule`. */
  declagentsAddStandingRule(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.edit_standing_rule`. */
  declagentsEditStandingRule(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.export`. */
  declagentsExport(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.grant_drive_item`. */
  declagentsGrantDriveItem(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.import`. */
  declagentsImport(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.pause`. */
  declagentsPause(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.propose_naming_rule`. */
  declagentsProposeNamingRule(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.propose_standing_rule`. */
  declagentsProposeStandingRule(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.remove`. */
  declagentsRemove(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.remove_standing_rule`. */
  declagentsRemoveStandingRule(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.revert`. */
  declagentsRevert(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.review_shared`. */
  declagentsReviewShared(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.revoke_drive_item`. */
  declagentsRevokeDriveItem(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.runs`. */
  declagentsRuns(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.set_enabled`. */
  declagentsSetEnabled(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.set_naming_rule`. */
  declagentsSetNamingRule(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `declagents.set_schedule`. */
  declagentsSetSchedule(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `diagnostics.secret_store_activity`. */
  diagnosticsSecretStoreActivity(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `fleet.inference.recover`. */
  fleetInferenceRecover(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `fleet.inference.run`. */
  fleetInferenceRun(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `fleet.maintenance.preview`. */
  fleetMaintenancePreview(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `fleet.models.pull`. */
  fleetModelsPull(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `fleet.session.control`. */
  fleetSessionControl(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `fleet.session.log`. */
  fleetSessionLog(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `fleet.sessions`. */
  fleetSessions(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `harness.prefs.get`. */
  harnessPrefsGet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `harness.prefs.set`. */
  harnessPrefsSet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `host.fixes`. */
  hostFixes(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `intake.await`. */
  intakeAwait(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `intake.read_entry`. */
  intakeReadEntry(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `intake.start`. */
  intakeStart(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `intake.status`. */
  intakeStatus(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.connect.accept`. */
  latticeConnectAccept(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.connect.confirm`. */
  latticeConnectConfirm(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.connect.inspect`. */
  latticeConnectInspect(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.connect.invite`. */
  latticeConnectInvite(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.connect.label`. */
  latticeConnectLabel(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.connect.share`. */
  latticeConnectShare(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.connections`. */
  latticeConnections(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.directory`. */
  latticeDirectory(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.disconnect`. */
  latticeDisconnect(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.hosted.approvals`. */
  latticeHostedApprovals(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.hosted.approve`. */
  latticeHostedApprove(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.knock`. */
  latticeKnock(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.knock.accept`. */
  latticeKnockAccept(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.knock.block`. */
  latticeKnockBlock(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.knock.decline`. */
  latticeKnockDecline(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.knock.settings`. */
  latticeKnockSettings(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.knock.withdraw`. */
  latticeKnockWithdraw(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.knocks`. */
  latticeKnocks(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.org.attest`. */
  latticeOrgAttest(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.org.grant`. */
  latticeOrgGrant(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.org.policy`. */
  latticeOrgPolicy(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.org.revoke`. */
  latticeOrgRevoke(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.org.rule.add`. */
  latticeOrgRuleAdd(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.org.rule.remove`. */
  latticeOrgRuleRemove(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.org.rules`. */
  latticeOrgRules(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.org.status`. */
  latticeOrgStatus(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lattice.relay.probe`. */
  latticeRelayProbe(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ledger.class.override`. */
  ledgerClassOverride(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ledger.class.put`. */
  ledgerClassPut(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ledger.classes.list`. */
  ledgerClassesList(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ledger.dispatch`. */
  ledgerDispatch(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ledger.get`. */
  ledgerGet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ledger.grade`. */
  ledgerGrade(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ledger.grade_note`. */
  ledgerGradeNote(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ledger.list`. */
  ledgerList(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ledger.put`. */
  ledgerPut(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ledger.rung_changes.list`. */
  ledgerRungChangesList(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.bulk_resume`. */
  lifecycleBulkResume(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.drain`. */
  lifecycleDrain(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.hosts.list`. */
  lifecycleHostsList(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.migrate.confirm`. */
  lifecycleMigrateConfirm(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.migrate.import`. */
  lifecycleMigrateImport(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.migrate.package`. */
  lifecycleMigratePackage(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.migrate.status`. */
  lifecycleMigrateStatus(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.pause_all`. */
  lifecyclePauseAll(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.reconcile`. */
  lifecycleReconcile(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.unit.archive`. */
  lifecycleUnitArchive(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.unit.command`. */
  lifecycleUnitCommand(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.unit.create`. */
  lifecycleUnitCreate(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.unit.force_stop`. */
  lifecycleUnitForceStop(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.unit.get`. */
  lifecycleUnitGet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.unit.list`. */
  lifecycleUnitList(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.unit.pause`. */
  lifecycleUnitPause(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.unit.resume`. */
  lifecycleUnitResume(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `lifecycle.unit.stop`. */
  lifecycleUnitStop(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `machine.leftovers.remove`. */
  machineLeftoversRemove(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `machine.process.stop`. */
  machineProcessStop(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `machine.session_disposition`. */
  machineSessionDisposition(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `machine.session_turn_diff`. */
  machineSessionTurnDiff(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `machine.session_turns`. */
  machineSessionTurns(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `machine.sweep.apply`. */
  machineSweepApply(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `machine.worktree.reclaim`. */
  machineWorktreeReclaim(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.connector_grants`. */
  meetingConnectorGrants(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.connector_revoke`. */
  meetingConnectorRevoke(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.find`. */
  meetingFind(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.folder_create`. */
  meetingFolderCreate(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.folder_delete`. */
  meetingFolderDelete(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.folder_list`. */
  meetingFolderList(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.folder_rename`. */
  meetingFolderRename(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.folder_set_rules`. */
  meetingFolderSetRules(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.get`. */
  meetingGet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.get_settings`. */
  meetingGetSettings(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.import`. */
  meetingImport(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.list`. */
  meetingList(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.move`. */
  meetingMove(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.push_audio`. */
  meetingPushAudio(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.read`. */
  meetingRead(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.search`. */
  meetingSearch(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.set_notes`. */
  meetingSetNotes(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.set_settings`. */
  meetingSetSettings(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.start`. */
  meetingStart(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.stop`. */
  meetingStop(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `meeting.summarize`. */
  meetingSummarize(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `memory.set_admission_table`. */
  memorySetAdmissionTable(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `messaging.config.get`. */
  messagingConfigGet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `messaging.config.set`. */
  messagingConfigSet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `messaging.pairing.start`. */
  messagingPairingStart(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `messaging.pairing.status`. */
  messagingPairingStatus(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `messaging.status`. */
  messagingStatus(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `messaging.test_send`. */
  messagingTestSend(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `models.adopt`. */
  modelsAdopt(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `models.install`. */
  modelsInstall(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `models.pull`. */
  modelsPull(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `models.remove`. */
  modelsRemove(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `models.resource_policy.set`. */
  modelsResourcePolicySet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `models.retire`. */
  modelsRetire(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `models.storage_roots`. */
  modelsStorageRoots(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `openai_codex.auth_cancel`. */
  openaiCodexAuthCancel(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `openai_codex.auth_start`. */
  openaiCodexAuthStart(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `openai_codex.sign_out`. */
  openaiCodexSignOut(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `openai_codex.status`. */
  openaiCodexStatus(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `openrouter.auth_cancel`. */
  openrouterAuthCancel(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `openrouter.auth_start`. */
  openrouterAuthStart(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `openrouter.disconnect`. */
  openrouterDisconnect(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `openrouter.status`. */
  openrouterStatus(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `parslee.inference_usage`. */
  parsleeInferenceUsage(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `peers.cert_conflict_clear`. */
  peersCertConflictClear(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `peers.cert_status`. */
  peersCertStatus(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `permission.approve`. */
  permissionApprove(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `permission.reject`. */
  permissionReject(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `permission.set_tier`. */
  permissionSetTier(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `scout.accept`. */
  scoutAccept(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `scout.configure`. */
  scoutConfigure(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `scout.disposition`. */
  scoutDisposition(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `scout.retire`. */
  scoutRetire(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `scout.status`. */
  scoutStatus(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `scout.watch`. */
  scoutWatch(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `session.clear_halt`. */
  sessionClearHalt(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `spend.assign_class`. */
  spendAssignClass(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `spend.limits`. */
  spendLimits(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `spend.set_limit`. */
  spendSetLimit(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `sync.approve_join`. */
  syncApproveJoin(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `sync.assistant_action.list`. */
  syncAssistantActionList(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `sync.chat_model.set`. */
  syncChatModelSet(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `sync.decline_join`. */
  syncDeclineJoin(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `sync.devices`. */
  syncDevices(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `sync.enable_remote`. */
  syncEnableRemote(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `sync.join_start`. */
  syncJoinStart(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `sync.join_status`. */
  syncJoinStatus(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `sync.remove_device`. */
  syncRemoveDevice(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `tasks.schedule`. */
  tasksSchedule(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `tasks.unschedule`. */
  tasksUnschedule(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ui.sign_in`. */
  uiSignIn(paramsJson: string): Promise<string>;

  /** Generated host wrapper for `ui.sign_out`. */
  uiSignOut(paramsJson: string): Promise<string>;

}
// END GENERATED daemon wrappers: HostClient

// ---------------------------------------------------------------------------
// Standalone functions
// ---------------------------------------------------------------------------

/**
 * Execute a proposal through a CarRuntime with a JS tool callback.
 * The callback receives
 * `{"tool":"name","params":{...},"action_id":"<id>","request_id":"<id>","timeout_ms":<ms|null>,"session_id":"<id>|null","attempt":<n>}`
 *
 * `attempt` is the engine's retry counter, 1-based — which retry you are
 * serving. (Correlate a specific in-flight call by `request_id` instead.) It
 * was hardcoded to 1 on the wire and dropped here before car#928.
 *
 * `session_id` is the daemon-stamped execution session (car#904) — the
 * attribution key for which mission a callback belongs to. Null when the
 * caller has no session. Prefer it over reconstructing attribution from
 * `action_id`, which is client-authored and not unique across concurrent or
 * retried attempts.
 * as a JSON string and must return a JSON string. `action_id` is the
 * originating `Action.id` from the proposal — useful for routing
 * when the same callback closes over multiple in-flight calls.
 * `request_id` is the daemon's callback-routing id, which a
 * `tools.cancel` notification repeats so the host can abort the right
 * in-flight call. `timeout_ms` is the action's declared budget in
 * milliseconds when the action declared one (`null` otherwise); the
 * host's tool runner may use it to bound its own work. Throwing an ordinary
 * value is an ordinary proposal-scoped failure; throw `TerminalToolError` to
 * request fail-stop session handling.
 *
 * `sessionId`, when provided, scopes per-action policy validation to
 * the named session opened via `CarRuntime.openSession()`. Global
 * policies still apply, plus the session's. Without a session id the
 * behavior matches the no-scope path bit-for-bit. See
 * `docs/proposals/per-session-policy-scoping.md`.
 *
 * `scopeJson`, when provided, is a serialized `RuntimeScope` —
 * `{ callerId?: string, tenantId?: string, claims?: Record<string, any> }`
 * — attaching per-execution caller / tenant identity. When `tenantId`
 * is set, the runtime routes per-action state R/W through the
 * tenant-scoped view so distinct tenants can't observe each other's
 * keys (Parslee-ai/car#187 phase 3). Single-tenant in-process callers
 * pass `null` / omit and see no behaviour change.
 *
 * The returned JSON string is a serialized `ProposalResult`. An
 * `ActionResult` includes `rolled_back: true` when it succeeded before an
 * abort restored proposal state; false is omitted. Use this field, not the
 * human-readable warning in `error`, to detect rollback.
 * Owner `messaging.send` output always includes `topic_id`, `queued`, and
 * `delivered` on acceptance. A soft non-send returns `delivered:false` with
 * `reason`; poll `conversation.get` while the floor retries until deadline.
 */
export function executeProposal(
  rt: CarRuntime,
  proposalJson: string,
  toolFn: (callJson: string) => Promise<string>,
  sessionId?: string | null,
  scopeJson?: string | null,
): Promise<string>;

/**
 * @deprecated Unsupported ABI-compatibility stub. This function always
 * rejects and never calls `onEvent`. Connect to `car-server` directly and use
 * the `infer_stream` JSON-RPC method plus `inference.stream.event`
 * notifications. See `docs/websocket-protocol.md`.
 */
export function inferStream(
  rt: CarRuntime,
  requestJson: string,
  onEvent: (eventJson: string) => void,
): Promise<never>;

// --- Caller-facing routing intent (parslee-ai/car-releases#18) ---

/**
 * Coarse-grained task hint the adaptive router maps to its internal
 * `InferenceTask`. A closed set so adding a new task type is a
 * deliberate, FFI-visible change rather than a silent fallback.
 */
export type TaskHint =
  | 'chat'
  | 'classify'
  | 'summarize'
  | 'reasoning'
  | 'code'
  | 'extract';

/**
 * Hard model-capability filters the router enforces in addition to
 * any prompt-derived requirements. Mirrors `ModelCapability` in the
 * registry; values must be one of these snake_case strings.
 */
export type ModelCapabilityRequirement =
  | 'generate'
  | 'embed'
  | 'rerank'
  | 'classify'
  | 'code'
  | 'reasoning'
  | 'summarize'
  | 'tool_use'
  | 'multi_tool_call'
  | 'vision'
  | 'video_understanding'
  | 'audio_understanding'
  | 'grounding'
  | 'speech_to_text'
  | 'text_to_speech'
  | 'image_generation'
  | 'video_generation';

/**
 * Caller-facing routing intent — express requirements, not model IDs.
 *
 * All fields are optional. An IntentHint with no fields set is
 * equivalent to omitting the hint entirely (adaptive routing as today).
 *
 * @example
 *   await rt.infer(
 *     prompt,
 *     null,
 *     null,
 *     JSON.stringify({ task: 'chat', prefer_local: true } satisfies IntentHint),
 *   );
 */
export interface IntentHint {
  /** What the caller is doing. Maps to `InferenceTask` server-side. */
  task?: TaskHint;
  /**
   * Hard filter — every required capability must be present on the
   * candidate before scoring runs.
   */
  require?: ModelCapabilityRequirement[];
  /**
   * Bias the score profile toward local on-device models. Maps to a
   * dedicated `RoutingWorkload::LocalPreferred` weight profile —
   * quality-aware with a strong local_bonus so the hint wins ties.
   */
  prefer_local?: boolean;
  /**
   * Bias the score profile aggressively toward time-to-first-token.
   * Maps to `RoutingWorkload::Fastest` — heavy latency weight, near-zero
   * quality and cost weight. Designed for the fast track in voice-turn
   * dispatch (sub-500ms first-audio target). Takes precedence over
   * `prefer_local` if both are set.
   */
  prefer_fast?: boolean;
  /**
   * Bias the score profile toward the most capable model — quality
   * dominates, latency and cost near-floor (maps to
   * `RoutingWorkload::Quality`). For quality-critical, infrequent work
   * (building/verifying an agent, deriving a contract, structured
   * extraction) where a weak model fails. Precedence: `prefer_fast` wins,
   * then `prefer_quality`, then `prefer_local`.
   */
  prefer_quality?: boolean;
  /**
   * The operation is high-stakes — consequential or irreversible (e.g. the
   * session is authorized for FullAccess actions). Forces the strongest
   * quality posture regardless of task or any cost/latency preference: never
   * economize on what you can't take back. Highest precedence — wins over
   * `prefer_fast`, `prefer_quality`, and `prefer_local`. The daemon sets this
   * automatically for FullAccess-granted sessions.
   */
  high_stakes?: boolean;
}

// --- Voice streaming (stored-callback pattern) ---

export type AudioSourceSpec =
  | { kind: 'mic' }
  | { kind: 'system' }
  | { kind: 'file'; path: string }
  | { kind: 'fifo'; path: string }
  | { kind: 'pcm_push'; sample_rate: number; channels?: 1 | 2 };

export interface TranscribeStreamOptions {
  model?: string;
  language?: string;
  prompt?: string;
  emit_audio_meta?: boolean;
  /**
   * Enable native streaming partials. Today only takes effect for
   * `mic` sources when the runtime was compiled with the `parakeet`
   * feature; the listener uses Parakeet TDT for transcription and
   * emits `partial` events per non-blank token before each canonical
   * `transcript` event. Without the feature or for non-Mic sources
   * this flag is silently ignored.
   */
  streaming?: boolean;
  /**
   * Attach the prepared speaker diarizer to this session so
   * `transcript` events carry `role: "other:speaker_N"` rather than
   * `"unknown"`. Caller must `prepareDiarizer()` first. Silently
   * ignored if no diarizer has been prepared, or if the source isn't
   * `mic`.
   */
  diarizer?: boolean;
  /**
   * Attach the enrollment-based speaker pipeline so segments matching
   * an enrolled voiceprint get `role: "enrolled_user"`. Pipeline is
   * built lazily from `~/.car/voiceprints/`.
   */
  enrolled?: boolean;
  /**
   * Voice-context prompt overlay prepended to system prompts on the
   * voice-invoked inference path. Omit (or pass `null`) to use the
   * built-in default. An empty string disables the overlay (e.g. for
   * callers who already supply their own voice-tuned system prompt).
   */
  voice_prompt_overlay?: string | null;
  /**
   * Streaming STT provider override. Currently only meaningful with
   * `pcm_push` sources. `'elevenlabs'` opens an ElevenLabs Realtime
   * websocket and forwards pushed PCM frames to it instead of running
   * the in-process VAD + batch STT pipeline. Requires
   * `ELEVENLABS_API_KEY` in env, config, or keychain. `'local'` is the
   * explicit form of the default behavior. Unrecognised values fail at
   * `transcribeStreamStart` time with a clear error.
   */
  provider?: 'elevenlabs' | 'local';
}

export type VoiceStreamEvent =
  | { type: 'speech_start' }
  | { type: 'speech_end' }
  | { type: 'transcript'; text: string; duration_ms: number; role: string }
  | { type: 'partial'; text: string; duration_ms: number }
  | { type: 'audio_chunk'; sample_rate: number; frame_count: number }
  | { type: 'barge_in' }
  | { type: 'enrollment_captured'; label: string; save_path: string }
  | { type: 'enrollment_failed'; reason: string }
  | { type: 'done' }
  | { type: 'error'; message: string };

export function registerVoiceEventHandler(
  onEvent: (sessionId: string, eventJson: string) => void,
): void;

/**
 * Register the JS handler that serves daemon-initiated `agent.chat`
 * reverse-calls — the agent-chat surface. A supervised agent (running in
 * `--serve` mode, attached via `session.auth`) calls this once; the daemon
 * reverse-calls `agent.chat` for every host `agents.chat`, the bridge acks
 * `{accepted:true}` immediately, and fires this handler.
 *
 * `handlerFn(paramsJson)` receives `{"session_id":"...","prompt":"...",
 * "attachments":[...]?,"context":{...}?,"history":[...]?,"history_omitted":n?,
 * "cwd":"..."?,"turn_id":"..."?,"last_accepted_turn_id":string|null?}` as a JSON string.
 * When present, `last_accepted_turn_id` identifies the last retained terminal
 * accepted by the daemon on this connection for this session, or null if unknown.
 * Only promote a pending turn that matches it. A resolved `chatTurnEvent`
 * promise alone provides no acceptance evidence. Run one conversational turn — keep a
 * per-`session_id` message thread, run the agent loop, and stream the reply
 * back via `CarRuntime.chatEvent` — then return. `history` is the chat's earlier
 * turns (`{ role: "user" | "assistant", content }`, oldest first), sent when
 * the host's chat moved to a new session: seed the thread of a session you
 * have none for from it, and ignore it for one you already have.
 * `history_omitted` counts older messages the host and daemon left out. `cwd`,
 * when present, is the absolute folder the host's conversation works in;
 * resolve the turn's relative paths there. It is fire-and-forget (the ack already went back), so a rejected
 * Promise is logged, not surfaced to the host. Process-wide setter,
 * symmetric to `registerVoiceEventHandler`; pair with
 * `unregisterChatHandler` to clear.
 *
 * The handler may call any runtime method and should run the turn inline.
 * NAPI dispatches through a non-blocking `ThreadsafeFunction` and `chatEvent`
 * is async, so this side never had the reentrancy hazard that made the same
 * surface unusable from Python before Parslee-ai/car#905 — noted here because
 * the two bindings' handlers now carry the same contract for the same reason,
 * arrived at differently.
 */
export function registerChatHandler(
  handlerFn: (paramsJson: string) => void,
): void;

/**
 * Clear the registered `agent.chat` handler. Subsequent reverse-calls are
 * refused so the daemon learns this agent is no longer conversational.
 */
export function unregisterChatHandler(): void;

/**
 * Register the JS `tools.execute` handler for `submitProposal`
 * (Parslee-ai/car-releases#38). When the daemon dispatches a
 * proposal carrying host-owned tools, every tool routes through
 * this handler.
 *
 * `handlerFn(callJson)` receives
 * `{"tool":"name","params":{...},"action_id":"<id>","request_id":"<id>","timeout_ms":<ms|null>,"session_id":"<id>|null","attempt":<n>}`
 *
 * `attempt` is the engine's retry counter, 1-based — which retry you are
 * serving. (Correlate a specific in-flight call by `request_id` instead.) It
 * was hardcoded to 1 on the wire and dropped here before car#928.
 *
 * `session_id` is the daemon-stamped execution session (car#904) — the
 * attribution key for which mission a callback belongs to. Null when the
 * caller has no session. Prefer it over reconstructing attribution from
 * `action_id`, which is client-authored and not unique across concurrent or
 * retried attempts.
 * as a JSON string and MUST return a Promise resolving to the tool's
 * JSON-encoded result. Throwing an ordinary value rejects only the current
 * proposal. Throw `TerminalToolError` when retry cannot recover: CAR aborts
 * and rolls back the proposal, marks its failed action `terminal: true`, and
 * rejects later proposals on this daemon session until a host clears the halt
 * or the client reconnects.
 *
 * `request_id` is the daemon's callback-routing id, repeated by the
 * `tools.cancel` notification so the host can abort the right
 * in-flight call. `timeout_ms` is the action's declared budget in
 * milliseconds when the action declared one (`null` otherwise); the
 * host's tool runner may use it to bound its own work.
 *
 * `action_id` carries the originating `Action.id` from the
 * proposal so process-wide handlers can route concurrent
 * callbacks back to the right per-call closure. Empty string when
 * the daemon's `tools.execute` payload omits it (legacy daemons;
 * not expected on >=0.9.x).
 *
 * Process-wide setter — re-calling overwrites the previous
 * handler. Pair with `unregisterToolHandler` to clear. Symmetric
 * to `registerInferenceRunner` / `registerAgentRunner`: only one
 * handler can be active at a time.
 *
 * Required before `submitProposal`. `executeProposal` continues
 * to accept a per-call handler and does not use this registration.
 */
export function registerToolHandler(
  handlerFn: (callJson: string) => Promise<string>,
): void;

/** Distinguished fail-stop error for tool callbacks. */
export class TerminalToolError extends Error {
  constructor(message: string);
}

/**
 * Clear the registered `tools.execute` handler. `submitProposal`
 * calls after this will fail if the proposal carries any
 * host-tool actions.
 */
export function unregisterToolHandler(): void;

/**
 * Register the callback fired when a tool callback is reaped
 * (Parslee-ai/car#264). When a `tools.execute` callback exceeds its budget the
 * daemon emits a `tools.cancel` notification; this callback receives the
 * reaped call's `requestId` (the same `request_id` surfaced on the originating
 * `tools.execute` call_json) so the host can abort the in-flight child it
 * registered under that id (e.g. `AbortController.abort()` / `child.kill()`).
 *
 * Fire-and-forget — no return value. Process-wide setter; re-calling
 * overwrites. Pair with `unregisterToolCancelHandler` to clear.
 */
export function registerToolCancelHandler(
  handlerFn: (requestId: string) => void,
): void;

/**
 * Clear the registered `tools.cancel` handler. Subsequent reaps are no longer
 * routed to the host (the daemon has already abandoned the call regardless).
 */
export function unregisterToolCancelHandler(): void;

export function transcribeStream(
  rt: CarRuntime,
  sessionId: string,
  audioSourceJson: string,
  optionsJson?: string | null,
): Promise<string>;

/**
 * Stop a streaming transcription session. Rejects an id that starts with
 * `meeting:`, which is reserved for a meeting's audio.
 */
export function transcribeStreamStop(rt: CarRuntime, sessionId: string): Promise<string>;

/**
 * Push a PCM frame into a `pcm_push` session. Rejects an id that starts
 * with `meeting:`.
 */
export function transcribeStreamPush(
  rt: CarRuntime,
  sessionId: string,
  pcmFrame: Buffer,
): Promise<string>;

/** List ids of currently active voice sessions, without meetings' sessions. */
export function listVoiceSessions(rt: CarRuntime): string;

/**
 * Start a streaming TTS synthesis.
 *
 * Stub: not exposed in the FFI bindings. Connect to the daemon's
 * WebSocket and use `voice.tts_stream.start`; chunks arrive as
 * `voice.event` notifications with `type = "tts_chunk"`.
 */
export function ttsStreamStart(
  rt: CarRuntime,
  streamId: string,
  text: string,
  optionsJson?: string | null,
): Promise<string>;

/** Cancel an in-flight TTS stream. Idempotent. */
export function ttsStreamCancel(rt: CarRuntime, streamId: string): Promise<string>;

/** List the ids of all in-flight TTS streams. */
export function listTtsStreams(rt: CarRuntime): string;

// --- Voice turn dispatch (two-track sidecar pattern) ---

export interface DispatchVoiceTurnRequest {
  /** Finalized utterance text (typically from STT). */
  utterance: string;
  /** Optional voice session id this turn belongs to. */
  session_id?: string | null;
  /**
   * Optional override for the voice-context overlay.
   * `null`/omitted uses the default; an empty string disables.
   */
  config_overlay?: string | null;
  /** Optional sidecar wait timeout in milliseconds. Default 30000. */
  sidecar_timeout_ms?: number | null;
}

export interface DispatchVoiceTurnResponse {
  turn_id: number;
}

export type VoiceTurnEvent =
  | { type: 'voice.turn.fast_delta'; turn_id: number; text: string }
  | {
      type: 'voice.turn.fast_done';
      turn_id: number;
      /** Present (true) only when the on-device last resort answered the fast track. */
      local_last_resort?: true;
      /** The model the request was routed to, when the last resort stood in for it. */
      substituted_from?: string;
      /** Why `substituted_from` did not serve. */
      substitution_reason?:
        | 'credential_rejected'
        | 'credential_absent'
        | 'rate_limited'
        | 'quota_exhausted'
        | 'timed_out'
        | 'failed';
    }
  | {
      type: 'voice.turn.bridge';
      turn_id: number;
      kind: 'email' | 'calendar' | 'search' | 'unknown';
      phrase: string;
    }
  | { type: 'voice.turn.sidecar'; turn_id: number; text: string }
  | { type: 'voice.turn.error'; turn_id: number; error: string }
  | { type: 'voice.turn.cancelled'; turn_id: number };

/**
 * Dispatch a voice-turn utterance through the two-track sidecar pattern.
 *
 * Returns `{"turn_id": N}` (JSON-encoded) once the utterance is routed:
 * where the OS's on-device model is available it classifies the utterance
 * first (~0.4 s, at most ~2 s). A dispatch superseded while it is being
 * classified, by a newer dispatch or `cancelVoiceTurn`, rejects instead of
 * returning a turn id. Subsequent
 * fast deltas, bridge phrases, sidecar results, errors, and
 * cancellations flow through the JS callback registered via
 * `registerVoiceEventHandler` as JSON-encoded `VoiceTurnEvent` objects.
 * The host plays audio (or otherwise renders) from those events —
 * CAR does NOT own the speaker on this path.
 *
 * Not available in Daemon mode (no in-process inference engine);
 * connect to `ws://127.0.0.1:9100/` for the WebSocket flow there.
 */
export function dispatchVoiceTurn(rt: CarRuntime, requestJson: string): Promise<string>;

/** Cancel the in-flight voice turn (if any). Idempotent. */
export function cancelVoiceTurn(rt: CarRuntime): Promise<void>;

/**
 * Issue a 1-token probe with `prefer_fast: true` so the fast model is
 * loaded into memory before the first user turn. Best-effort and
 * idempotent — call at app startup.
 *
 * Not available in Daemon mode.
 */
export function prewarmVoiceTurn(rt: CarRuntime): Promise<void>;

/**
 * Voice providers (STT + TTS) compiled into this build.
 *
 * Returns a JSON-encoded array of objects with shape:
 * `{ id: string, kind: "stt" | "tts", available: boolean, description: string }`.
 *
 * `available` reflects build-time presence (cfg-target, build features) —
 * runtime readiness (API key set, permission granted, model downloaded)
 * surfaces via per-provider error paths when you actually use them.
 *
 * Stateless; safe to call before constructing a `CarRuntime`.
 */
export function listVoiceProviders(): string;

// --- Meeting capture ---

export interface StartMeetingRequest {
  id?: string;
  sources: Array<'mic' | 'system'>;
  title?: string;
  model?: string;
  language?: string;
  persist_audio?: boolean;
  root?: string;
  /**
   * Enable native streaming partials on the mic source. Effective
   * only when the runtime was built with `--features parakeet`;
   * silently ignored otherwise. `transcript` events still arrive at
   * segment end — `partial` events are emitted incrementally per
   * non-blank token in between.
   */
  streaming?: boolean;
  /**
   * Attach the prepared diarizer to the mic source so transcripts
   * carry per-speaker roles. Call `prepareDiarizer()` first.
   */
  diarizer?: boolean;
  /**
   * Attach the enrollment-based pipeline so segments matching an
   * enrolled voiceprint get `role: "enrolled_user"`.
   */
  enrolled?: boolean;
  /**
   * Keep recording into the finished meeting `id` instead of starting a
   * new one. New segments append to its transcript and the next stop
   * summarizes all of it.
   */
  resume?: boolean;
}

/** Eagerly download + load the Parakeet TDT model (~600 MB). Idempotent. */
export function prepareParakeet(rt: CarRuntime): Promise<string>;

/** Eagerly download + load the speaker diarizer (~28 MB). Idempotent. */
export function prepareDiarizer(rt: CarRuntime): Promise<string>;

/**
 * Enroll a speaker. `audioJson` shape:
 * - `{"kind":"wav","path":"/abs/path.wav"}` — decoded via hound
 * - `{"kind":"pcm","sample_rate":48000,"channels":1,"data_b64":"<base64>"}`
 *
 * Saves to `~/.car/voiceprints/<label>.toml`. Returns
 * `{"label":...,"path":...,"model_id":...}`.
 */
export function enrollSpeaker(
  rt: CarRuntime,
  label: string,
  audioJson: string,
): Promise<string>;

/** List saved enrollments. Returns `{"enrollments":[{label,path,model_id},...]}`. */
export function listEnrollments(rt: CarRuntime): string;

/**
 * Delete a saved enrollment by label. Idempotent. Returns
 * `{"label","removed"}`; `removed` is false when no enrollment has that label.
 */
export function removeEnrollment(rt: CarRuntime, label: string): string;

// --- Workflow ---

/**
 * Run a multi-stage workflow definition. Reuses the agent runner
 * registered via `registerAgentRunner` for any agent stages in the
 * workflow.
 *
 * `initialStateJson`, when given, is a JSON object seeded into workflow state
 * before the run starts — the inter-workflow chaining hook (hand a prior
 * result's `final_state` to the next workflow). Omitted = prior behavior.
 * The reserved `goal` drift anchor cannot be injected this way.
 */
export function runWorkflow(
  workflowJson: string,
  initialStateJson?: string | undefined | null,
): Promise<string>;

/**
 * Run a JSON array of workflow definitions sequentially as a chain: each next
 * workflow's initial state is the previous result's `final_state`, merged
 * over `initialStateJson` (the previous result wins). Every workflow is
 * statically pre-validated before any executes — structural garbage rejects
 * the chain up front. Stops at the first non-`completed` result. Returns
 * `{ results: [WorkflowResult, ...], status, paused_at_index?, error?,
 * failed_at_index? }` JSON; a paused intermediate carries its `paused`
 * checkpoint inside its result (checkpoint persistence stays caller-owned,
 * like `runWorkflow`), and a mid-chain runtime engine error preserves the
 * results so far (with top-level `error` + `failed_at_index`) instead of
 * throwing. Reuses the agent runner registered via `registerAgentRunner`.
 */
export function workflowChain(
  workflowsJson: string,
  initialStateJson?: string | undefined | null,
): Promise<string>;

/**
 * Resume a workflow that paused at a human-in-the-loop approval gate.
 * `pausedJson` is the `paused` checkpoint object from a prior `runWorkflow`
 * (or `resumeWorkflow`) result; `inputJson` is a JSON object of the human's
 * response fields. Returns the next workflow result JSON, which may itself be
 * paused again at another gate.
 */
export function resumeWorkflow(pausedJson: string, inputJson: string): Promise<string>;

/** List resumable workflow checkpoints under `runsDir` (H1). Returns a JSON
 * array of `{run_id, paused_stage_id, prompt, created_at}` — rediscover
 * resumable runs after a restart. */
export function listPausedWorkflows(runsDir: string): string;

/** Bind (or clear) the memory namespace for subsequent daemon connections
 * (car-releases#81). Returns the namespace now in effect, or `null` for the
 * daemon's shared graph.
 *
 * Prefer this over setting `CAR_MEMORY_NAMESPACE` when the namespace is
 * per-project. An env var cannot carry a per-project value: the host learns
 * which project it is *after* the process starts, and on **bun** a JS-side
 * `process.env` write never reaches the C `environ` this library reads — the
 * write is silently ignored and the session falls back to the shared graph.
 *
 * Blank or `null` clears the override, falling back to `CAR_MEMORY_NAMESPACE`
 * and then the shared graph.
 *
 * **Takes effect on the next connection.** The namespace is negotiated during
 * `session.auth`, so an already-established connection keeps the graph it
 * bound. Call this before your first CAR call, or disconnect afterwards to
 * force a rebind — otherwise you keep writing to the previous project's
 * graph. */
export function setMemoryNamespace(namespace?: string | null): string | null;

/** The memory namespace currently in effect — the explicit override if set,
 * otherwise `CAR_MEMORY_NAMESPACE`, otherwise `null` (shared graph). */
export function getMemoryNamespace(): string | null;

/** NLP (F4): identify the dominant language of `text`. Returns
 * `{language, backend}` JSON (Apple NaturalLanguage on macOS, pure-Rust
 * fallback elsewhere). */
export function nlpIdentifyLanguage(text: string): string;

/** NLP (F4): word-tokenize `text`. Returns `{tokens, backend}` JSON. */
export function nlpTokenize(text: string): string;

/** NLP (F4): extract named entities from `text`. Returns `{entities, backend}`
 * JSON; entities are `{text, kind, byte_range}`. */
export function nlpExtractEntities(text: string): string;

/** Static analysis on a workflow definition. Returns verification report JSON. */
export function verifyWorkflow(workflowJson: string): string;

/**
 * Build the external-item automation recipe (poll → dedup → per-item agent →
 * deliver) from an `AutomationSpec` JSON into a runnable workflow JSON. Hand the
 * result to `runWorkflow`, typically on a schedule. Stateless.
 */
export function buildAutomationWorkflow(specJson: string): string;

export interface StartMeetingResponse {
  id: string;
  title: string;
  started_at: string;
  voice_session_ids: string[];
}

export function startMeeting(rt: CarRuntime, requestJson: string): Promise<string>;

export function stopMeeting(
  rt: CarRuntime,
  meetingId: string,
  summarize?: boolean | null,
): Promise<string>;

export function listMeetings(
  rt: CarRuntime,
  rootOverride?: string | null,
): Promise<string>;

export function getMeeting(
  rt: CarRuntime,
  meetingId: string,
  rootOverride?: string | null,
): Promise<string>;

// --- Agent registry (file-based, no daemon) ---

/**
 * Register or replace an agent's entry in the user-default registry
 * (`~/.car/registry/`) or at the path supplied as `registryPath`.
 *
 * `entryJson` is a JSON-serialised `AgentEntry`:
 * ```json
 * {
 *   "name": "trader-paper",
 *   "dashboard_url": "http://127.0.0.1:8731",
 *   "status": "running",
 *   "display_name": "Trader (paper)",
 *   "capability": "places stock trades through Alpaca",
 *   "port": 8731,
 *   "pid": 12345
 * }
 * ```
 * `name` and `dashboard_url` are required; the rest are optional.
 * `capability` is a natural-language description that lets
 * `discoveryResolve` rank this service against a need — without it the
 * service still resolves but ranks on its label alone.
 * Returns `"null"` on success.
 */
export function registerAgent(
  entryJson: string,
  registryPath?: string | null,
): string;

/**
 * Bump `last_heartbeat_at` for the named agent. Returns
 * `'{"refreshed": true}'` if the agent was registered, or
 * `'{"refreshed": false}'` if the caller should re-register.
 */
export function agentHeartbeat(
  name: string,
  registryPath?: string | null,
): string;

/** Remove an agent's entry. Idempotent. */
export function unregisterAgent(
  name: string,
  registryPath?: string | null,
): string;

/**
 * List all currently-registered agents. Returns a JSON array of
 * `AgentEntry` objects, sorted by name.
 */
export function listAgents(registryPath?: string | null): string;

/**
 * Reap entries whose last heartbeat is older than `maxAgeSecs`.
 * Returns a JSON array of names that were reaped.
 */
export function reapStaleAgents(
  maxAgeSecs: number,
  registryPath?: string | null,
): string;

// --- car-a2a server lifecycle ---
//
// Expose CAR as an Agent2Agent (A2A) v1.0 peer programmatically,
// without shelling out to `car-server --a2a-bind`. These proxy to the
// daemon the `CarRuntime` is connected to, so each takes the runtime as
// its first argument.
//
// NOTE ON NAMING: napi-rs (heck) splits at digit→letter boundaries, so
// the Rust `start_a2a_server` camelCases to `startA2AServer` (the `a2a`
// segment becomes `A2A`), NOT `startA2aServer`. The exported names are
// `startA2AServer` / `stopA2AServer` / `a2AServerStatus` /
// `sendA2AMessage` / `a2ADispatch`. (Earlier versions of this file
// declared `…A2a…`, which did not exist at runtime — car-releases#65.)

/**
 * Start an A2A listener on the daemon `rt` is connected to.
 *
 * `paramsJson` shape:
 * ```jsonc
 * {
 *   "bind": "127.0.0.1:8731",        // required
 *   "public_url": "https://...",     // optional; defaults to http://<bound>
 *   "agent_name": "...",             // optional
 *   "agent_description": "...",      // optional
 *   "organization": "...",           // optional
 *   "organization_url": "...",       // optional
 *   "share_session_runtime": false   // optional, default false
 * }
 * ```
 *
 * `share_session_runtime` — when `true`, the A2A dispatcher uses
 * the calling `CarRuntime`'s session runtime instead of spawning a
 * fresh one. Tools registered on the session via
 * `registerToolSchema` then appear on the Agent Card's `skills`
 * list, and A2A peer `message/send` calls that carry an explicit
 * tool invocation (a `data` part `{ "tool": "...", "parameters": {...} }`)
 * route back to the handler installed via `registerToolHandler`. This is
 * the canonical path for host-language agents to project themselves
 * over A2A. Default `false` serves a fresh runtime that registers no
 * tools at all: the listener has no credential, so any local process
 * can reach it, and a file tool there would write as CAR's user (car#3643).
 *
 * A purely *conversational* `message/send` (free text, no tool `data`
 * part) is routed to the host's `agent.chat` handler — the daemon
 * reverse-calls `agent.chat` on this session, aggregates the streamed
 * reply, and returns it as the A2A agent message (car-releases#65). So
 * register an `agent.chat` handler to serve conversational turns, and/or
 * a `registerToolHandler` for explicit tool `data` parts.
 *
 * `allow_non_loopback_bind` (boolean, default `false`) is required to bind
 * anything but loopback. This listener serves NO authentication — there
 * is no auth parameter, and its router is `NoAuth` — so a reachable
 * bind publishes whatever it serves (with `share_session_runtime`, the
 * session's tools) to anyone who can route to the port. A wildcard bind
 * (`0.0.0.0:...`) is refused too. To be reachable by other CAR daemons
 * you want the peer-authenticated, messaging-only listener `car-server`
 * already runs by default, not this.
 *
 * Returns `'{"bound":"127.0.0.1:8731"}'` on success. Errors if a
 * server is already running, the bind fails, the bind is non-loopback
 * without `allow_non_loopback_bind`, `share_session_runtime` is set but no
 * session runtime is available (e.g. invoked from a non-WS path), or
 * `paramsJson` is malformed.
 */
export function startA2AServer(rt: CarRuntime, paramsJson: string): Promise<string>;

/**
 * Stop the running A2A listener. Returns `'{"stopped":true}'` on
 * success. Errors if no server is running.
 */
export function stopA2AServer(rt: CarRuntime): Promise<string>;

/**
 * Report whether the A2A listener is up. Always returns a JSON
 * object — `{"running":true,"bound":"...","uptime_secs":N}` when
 * running, `{"running":false}` otherwise.
 */
export function a2AServerStatus(rt: CarRuntime): Promise<string>;

/**
 * Send a message to a remote A2A peer at `endpoint`.
 *
 * `paramsJson` shape: `{ endpoint, message, blocking?, ingest_a2ui?,
 * route_auth?, allow_untrusted_endpoint? }`. The daemon enforces a
 * loopback-or-explicit-allow rule on `endpoint` — non-loopback URLs
 * require `allow_untrusted_endpoint: true`.
 */
export function sendA2AMessage(rt: CarRuntime, paramsJson: string): Promise<string>;

// --- Verification (stateless) ---

/**
 * Statically verify a proposal.
 *
 * `toolNames` checks tool existence only. To also validate each
 * `tool_call`'s parameters against the tool's JSON Schema — catching
 * type mismatches (`{path: 42}` for a `string`) and missing required
 * fields — pass `toolSchemasJson`: a JSON array of tool schemas, e.g.
 * `JSON.stringify([{ name: "echo", parameters: { type: "object",
 * properties: { msg: { type: "string" } }, required: ["msg"] } }])`.
 * When both are given, `toolSchemasJson` takes precedence.
 *
 * Returns a JSON string:
 * `{ valid, issues, simulated_state, execution_levels, conflicts,
 * evidence }`. `evidence` is the verifier's declared scope (survey
 * "Code as Agent Harness" §5.2.2): `{ checks: [{ name, ran, verifies,
 * cannot_verify, findings, tier }], assumptions, untested_regions,
 * residual_risks, confidence }` — so a `valid: true` verdict can be read
 * with its scope (what was checked, what was not, coverage confidence)
 * rather than as a blanket guarantee.
 *
 * Each issue is `{ action_id, severity, message, tier }`. `tier` is the
 * **evidence tier** — `"decision_procedure" | "heuristic" | "sampled"` —
 * naming which kind of check produced the finding, so you don't have to
 * pattern-match the message to tell them apart. All of `verify`'s
 * findings are `decision_procedure` (set membership, the STRIPS-style
 * forward walk, write-conflict detection) except the
 * repeated-identical-call rule, which is `heuristic`: the count is
 * exact, "runaway loop" is a proxy, and a legitimate 3× poll trips it.
 * The tier is orthogonal to `severity` (how bad, not how derived), and
 * `decision_procedure` is not a proof or a soundness claim — it means
 * the check decides the property it reports over the inputs it was
 * given, which for the state-dependent checks is a forward model built
 * only from *declared* effects. Each `CheckRecord` carries the same
 * `tier` as the findings it contributed.
 */
export function verify(
  proposalJson: string,
  initialStateJson?: string | null,
  toolNames?: string[] | null,
  maxActions?: number | null,
  toolSchemasJson?: string | null,
): string;

export function simulate(
  proposalJson: string,
  initialStateJson?: string | null,
): string;

/**
 * Runs one `sessions.*` method (`start`, `turn`, `resume`, `release`,
 * `gates`, `answer`, `transcript`, `list`) against an in-process harness
 * store, with no daemon. `store` defaults to `harness` under the CAR state
 * root, the store the daemon shares. Params and results are the daemon
 * method's (docs/websocket-protocol/sessions.md); a failure rejects with
 * `<code>: <message>`. `require('car-runtime/sessions')` drives it with an
 * in-process turn loop and typed callback tools.
 */
export function harnessSessionsCall(
  method: string,
  paramsJson: string,
  store?: string | null,
): Promise<string>;

/**
 * Sample N rollouts of a proposal with tools allowed to fail.
 *
 * `simulate` answers "what state does this plan leave behind, assuming every
 * dispatched tool succeeds?" This answers "how often does it actually work,
 * and when it doesn't, what breaks first?" Each `tool_call` succeeds with the
 * probability given in `toolSuccessRatesJson` (a JSON object mapping tool name
 * to a rate in `0.0..=1.0` — the shape produced by the planner's per-tool
 * trajectory feedback). Failures cascade through the dependency graph exactly
 * as they would at runtime: an action whose dependency never landed is
 * rejected before dispatch, not retried.
 *
 * `goalJson` is an optional `GoalCondition` evaluated against each trial's
 * final state. Conditions a simulation cannot decide — tool receipts, command
 * exits, model judges — fail closed and are named in
 * `goal_underivable_conditions`, so a `p_goal_reached` of 0 is never silently
 * mistaken for "this plan cannot work".
 *
 * `configJson` is an optional `{ trials?, seed?, defaultSuccessRate?,
 * retryAttempts? }` — note these are **snake_case** on the wire
 * (`default_success_rate`, `retry_attempts`), since the payload is serde JSON
 * rather than a napi-converted object. Defaults: 1000 trials, a fixed seed,
 * 0.5 for tools with no recorded history, no retries. The seed is fixed rather
 * than time-derived so runs are reproducible, and is echoed back in the result.
 *
 * Returns JSON:
 * `{ trials, seed, p_goal_reached, goal_underivable_conditions,
 * p_all_effects_landed, tool_calls: {mean, min, p50, p95, max},
 * actions_executed: {...}, state_distribution: [{key, p_present,
 * values: [{value, probability}]}], action_outcomes: [{action_id, p_rejected,
 * p_failed, p_effects_landed, mean_blast_radius}] }`.
 *
 * Independence caveat: draws are uncorrelated, so a plan that calls one flaky
 * tool repeatedly reads more optimistically here than it will behave when that
 * tool's backing service is down.
 */
export function simulateMonteCarlo(
  proposalJson: string,
  initialStateJson?: string | null,
  toolSuccessRatesJson?: string | null,
  goalJson?: string | null,
  configJson?: string | null,
): string;

export function optimize(proposalJson: string): string;

export function equivalent(proposal1Json: string, proposal2Json: string): boolean;

/**
 * Wire protocol version this binding speaks to the `car-server` daemon,
 * exchanged via the `server.handshake` RPC. Bumped only on a
 * backward-incompatible JSON-RPC change — independent of the package semver.
 */
export function protocolVersion(): number;

/**
 * Oldest wire protocol version this binding speaks. The binding sends the range
 * `protocolVersionMin()..=protocolVersion()` in `server.handshake`, and the
 * daemon settles on the highest version both sides speak; only a daemon whose
 * range shares no version with this one refuses the connection.
 */
export function protocolVersionMin(): number;

/**
 * Version of THIS `car-runtime` npm package — the client library that talks to
 * the daemon, and the number the version-skew notice compares against
 * `car-server`.
 *
 * Not the same thing as `car --version`: on macOS `/usr/local/bin/car` is a
 * symlink into `CarHost.app`, so that reports the bundled CLI. When the stale
 * component is this package the CLI's version is the wrong one to check
 * (Parslee-ai/car#1050).
 */
export function clientVersion(): string;

/**
 * Check a proposal for transactional conflicts against the current shared
 * state (survey "Code as Agent Harness" §4.3/§5.2.4 — the shared
 * code-centric harness substrate). `versionsJson` is a JSON object mapping
 * state key → current version (from the runtime's versioned state store);
 * `stateJson` (optional) maps key → current value for value-level
 * assumption checks.
 *
 * Returns the `TransactionReport` JSON: `{ consistent: boolean, conflicts:
 * [{ kind, key, actions, explanation, resolution }] }` where `kind` is
 * `"write_write" | "read_write" | "stale_assumption"`. Detects write-write
 * races and read-write hazards between unordered actions, and stale
 * assumptions (an action planned against a key at a version/value the
 * shared state has since moved past — belief divergence). Each conflict
 * carries a human-actionable explanation and a suggested resolution.
 */
export function transactionCheck(
  proposalJson: string,
  versionsJson?: string | null,
  stateJson?: string | null,
): string;

/**
 * Like `transactionCheck`, but unions each action's write set with the keys a
 * verified Code World Model predicts it writes (Code World Models Slice 3b —
 * pre-flight conflict detection; `docs/proposals/code-world-models.md`).
 * `transactionCheck` reasons over *declared* effects; a tool that writes a key
 * it didn't declare produces a hazard that only surfaces at runtime. Once a
 * model is verified you can predict those writes and fold them in here.
 *
 * `predictionsJson` is a JSON object mapping `actionId` → array of predicted
 * write keys (the caller produced them by running the generated model). Returns
 * the same `TransactionReport` JSON as `transactionCheck` `{ consistent,
 * conflicts }`.
 */
export function transactionCheckWithPredictions(
  proposalJson: string,
  versionsJson: string | null | undefined,
  stateJson: string | null | undefined,
  predictionsJson: string,
): string;

/**
 * Score a Code World Model against recorded trajectories (Slice 1 of
 * `docs/proposals/code-world-models.md`, applying arXiv 2510.04542 "Code
 * World Models for General Game Playing"). The paper validates an
 * LLM-generated world model by unit-testing its `apply(state, action)`
 * against recorded transitions; this is that transition-accuracy metric.
 *
 * `transitionsJson` is a JSON array of `{ stateBefore, action, stateAfter }`
 * records (e.g. from `cwmTransitionsFromEvents`). `predictionsJson` is an
 * index-aligned JSON array; each element is the model's predicted post-state
 * object, or `{ "error": "<stack trace>" }` when running the generated code
 * threw. Code execution is the caller's responsibility (e.g. a sandbox), so
 * this stays a pure scoring function.
 *
 * Returns the `ScoreReport` JSON `{ total, correct, errored, accuracy,
 * failures: [{ index, action, expected, predicted?, error? }] }`. A
 * length mismatch between transitions and predictions is an error, not a
 * silent truncation.
 */
export function cwmScore(
  transitionsJson: string,
  predictionsJson: string,
): string;

/**
 * Gate a skill's deployment capability against its provenance
 * (`docs/proposals/skill-trust-governance.md`, applying arXiv 2602.12430 "Agent
 * Skills"). Maps a skill's provenance to a trust tier and caps the
 * `PermissionTier` capability that tier permits — the supply-chain governance
 * lens motivated by the paper's finding that 26.1% of community skills are
 * vulnerable.
 *
 * `provenanceJson` is a `SkillProvenance` `{ signed?, signer_trusted?, scanned?,
 * vulnerabilities?, source?: "official" | "first_party" | "community" |
 * "unknown", success_count?, fail_count? }`; `requestedTier` is `"read_only" |
 * "sandbox_edit" | "full_access"`. Returns the `SkillDeploymentDecision` JSON
 * `{ trust: "untrusted" | "community" | "verified" | "official", ceiling,
 * granted, outcome: "allow" | "downgrade" | "deny", reason }`. A vulnerable,
 * unsigned, or degraded skill is denied regardless of the requested tier.
 */
export function gateSkillDeployment(
  provenanceJson: string,
  requestedTier: string,
): string;

/**
 * Static information-flow + tool-sequence safety check over a plan
 * (`docs/proposals/verifiable-tool-safety.md`, applying arXiv 2601.08012
 * "Towards Verifiably Safe Tool Use for LLM Agents"). Catches hazards no
 * per-action check covers: sensitive data reaching an exfiltration/untrusted
 * sink, and forbidden tool orderings — statically, before execution.
 *
 * `labelsJson` is a JSON object mapping `toolName` → capability-enhanced-MCP
 * labels `{ capability?: string, confidentiality?: "public" | "internal" |
 * "secret", trust?: "trusted" | "untrusted", sink?: boolean, declassifier?:
 * boolean }` (all fields default to public/trusted/non-sink). `policyJson`
 * (optional) is `{ minConfidential?: "public" | "internal" | "secret",
 * forbiddenSequences?: [string, string][] }` — the minimum confidentiality
 * guarded at sinks and forbidden ordered `(before, after)` capability pairs.
 *
 * Returns the `FlowReport` JSON `{ safe: boolean, violations: [{ kind:
 * "sensitive_to_sink" | "forbidden_sequence", actions: string[], key?: string,
 * explanation: string, mitigation: string }] }`. Tools absent from `labelsJson`
 * are unconstrained, so an empty map is trivially safe. Reasons over declared
 * `state_dependencies`/`expected_effects` (the edges the executor sequences on);
 * flows through undeclared channels are out of scope.
 */
export function checkInformationFlow(
  proposalJson: string,
  labelsJson: string,
  policyJson?: string | null,
): string;

/**
 * Map an information-flow `FlowReport` (from `checkInformationFlow`) to an
 * enforcement decision (Slice 2 of `docs/proposals/verifiable-tool-safety.md`).
 * Turns the advisory check into a gate: clear data exfiltration is blocked,
 * ambiguous forbidden orderings are escalated to a human, the rest proceed.
 *
 * `gatePolicyJson` (optional) is `{ onSensitiveToSink?: "allow" |
 * "require_approval" | "block", onForbiddenSequence?: "allow" |
 * "require_approval" | "block" }` (defaults: block exfiltration, escalate
 * orderings). Returns the `FlowGateDecision` JSON `{ action: "allow" |
 * "require_approval" | "block", blocked: FlowViolation[], needs_approval:
 * FlowViolation[], reason: string }`, where `action` is the most severe across
 * violations. Wiring `require_approval` to the permission-tier HITL ledger is
 * the engine step.
 */
export function gateInformationFlow(
  reportJson: string,
  gatePolicyJson?: string | null,
): string;

/**
 * Enforce a `FlowGateDecision` (from `gateInformationFlow`) against the durable
 * human-in-the-loop approval ledger (Slice 3 of
 * `docs/proposals/verifiable-tool-safety.md`). A `require_approval` hazard a
 * human previously **approved** (by its stable flow fingerprint) is allowed
 * through, one **rejected** is blocked, and an unseen one becomes pending — so
 * the runtime confirms only the hazardous flows, and only once.
 *
 * `approvalsJson` (optional) is a JSON array of prior `ApprovalRecord`s
 * (`{ fingerprint, required_tier, decision: "approved" | "rejected", reviewer,
 * reason, evidence?, decided_at }`). Returns the `FlowEnforcement` JSON `{ allow:
 * boolean, blocked: FlowViolation[], pending: [{ fingerprint, violation }],
 * reason }`. Stateless — the ledger is rebuilt from `approvalsJson` each call.
 */
export function enforceInformationFlow(
  decisionJson: string,
  approvalsJson?: string | null,
): string;

/**
 * Analyze a schedule of multi-agent read-generate-write operations for the four
 * concurrency anomalies of *Verified Detection and Prevention of Concurrency
 * Anomalies in Multi-Agent LLM Systems* (`docs/proposals/concurrency-anomalies.md`,
 * applying arXiv 2606.17182) and classify the achieved consistency level. The
 * time-extended, inter-agent complement to `transactionCheck`.
 *
 * `opsJson` is a JSON array of `AgentOp` (serde snake_case keys): `{ id, agent?,
 * read_set?, write_set?, tools_read?, tools_written?, depends_on?, read_at?,
 * commit_at? }` (omitted fields default). Returns the `ConcurrencyReport` JSON:
 * `{ level: "l0" | "l1" | "l2" | "l3" | "l4", serializable, anomalies: [{
 * anomaly: "stale_generation" | "phantom_tool" | "causal_cascade" |
 * "tool_effect_reorder", key, ops, explanation }] }` — `level` is set by the
 * most severe *named* anomaly present (causal-cascade → l0 … none → l4).
 *
 * `serializable` is a separate, real conflict-serializability decision: the
 * schedule's serialization graph (write-write, write-read, anti-dependency, and
 * declared `depends_on` edges) is tested for a cycle. It is NOT `level === "l4"`.
 * The two deliberately disagree on write skew — concurrent ops reading
 * overlapping state and writing disjoint keys match no named anomaly, so such a
 * schedule reports `level: "l4"` with `serializable: false`. Read `level` for
 * which anomaly to remediate, `serializable` for whether an equivalent serial
 * order exists.
 */
export function analyzeConcurrency(opsJson: string): string;

/**
 * Gate a concurrency report (from `analyzeConcurrency`) into remediations under a
 * policy (`docs/proposals/concurrency-anomalies.md`, arXiv 2606.17182 Slice 2 —
 * the analogue of `gateInformationFlow` for concurrency). Maps each anomaly to a
 * structural fix and a dispatch disposition by severity.
 *
 * `reportJson` is the `ConcurrencyReport`; `policyJson` (optional) is a
 * `ConcurrencyGatePolicy` `{ abort_at_or_below, require_approval_at_or_below }`
 * (levels `"l0".."l4"`; defaults abort on `l0`, approval on `l1`). Returns the
 * `ConcurrencyGate` JSON: `{ safe, level, abort, remediations: [{ anomaly,
 * remediation: { kind: "reread_and_regenerate" | "pin_tool_registry" |
 * "enforce_causal_order" | "serialize_writers", ... }, disposition:
 * "auto_remediate" | "require_approval" | "abort" }] }`.
 */
export function gateConcurrency(
  reportJson: string,
  policyJson?: string | null,
): string;

/**
 * Statically verify a workflow graph for structural defects
 * (`docs/proposals/workflow-graph-verification.md`, applying arXiv 2603.20356
 * "Agentproof"). Catches topology-level defects a schema check misses — a
 * dead-end stage, an unreachable exit, a trap loop — before execution, each with
 * a witness path (the counter-example for a repair loop).
 *
 * `graphJson` is a `WorkflowGraph` `{ entry: string, terminals: string[],
 * stages: string[], edges: [{ from, to, condition? }] }`. Returns the
 * `WorkflowVerifyReport` JSON `{ sound: boolean, defects: [{ kind:
 * "missing_entry" | "dangling_edge" | "unreachable_stage" | "dead_end" |
 * "no_exit_reachable" | "unreachable_terminal", subject, witness: string[],
 * explanation }] }`.
 */
export function verifyWorkflowGraph(graphJson: string): string;

/**
 * Check temporal safety policies over a workflow graph
 * (`docs/proposals/workflow-graph-verification.md`, arXiv 2603.20356 "Agentproof"
 * Slice 2 — the static half of the policy layer). The headline policy is the
 * human-gate: a guard stage must precede a sensitive stage on *every* path.
 *
 * `graphJson` is a `WorkflowGraph`; `policiesJson` is a JSON array of
 * `TemporalPolicy` (`{ kind: "precedes", earlier: string, later: string, name?:
 * string }`). Returns the `PolicyReport` JSON `{ compliant: boolean, violations:
 * [{ policy, stage, witness: string[], explanation }] }` — each violation's
 * witness is a path that reaches the guarded stage without the required
 * predecessor.
 */
export function checkWorkflowPolicies(
  graphJson: string,
  policiesJson: string,
): string;

/**
 * Verify a plan's sequential feasibility by symbolic forward simulation
 * (`docs/proposals/plan-precondition-verification.md`, applying arXiv 2603.14730
 * "GNNVerifier" — the deterministic, training-free counterpart). Catches a step
 * whose preconditions the earlier steps never establish, and an unreached goal,
 * before anything runs (the STRIPS applicability check).
 *
 * `requestJson` is a `PlanCheckRequest` `{ initial: string[], steps: [{ id:
 * string, preconditions?: string[], add_effects?: string[], del_effects?:
 * string[] }], goal: string[] }`. Returns the `PlanCheckReport` JSON `{ valid:
 * boolean, defects: [{ kind: "unmet_precondition" | "goal_not_achieved", step?,
 * fact, explanation }], final_state: string[] }`. Effects apply even when a
 * precondition fails, so one pass surfaces every defect.
 */
export function checkPlan(requestJson: string): string;

/**
 * Deterministic goal-condition evaluation — the Evaluator half of CAR's goal
 * loop (`docs/proposals/goal-loop.md`), CAR's answer to `/goal`. Decides "am I
 * done?" over runtime ground truth instead of a model reading its own
 * transcript.
 *
 * `requestJson` is `{ condition, inputs }`. `condition` is a composable
 * `GoalCondition`: `{ kind: "all_of" | "any_of", conditions: GoalCondition[] }`
 * or a leaf `{ kind: "tool_receipts_grounded" | "plan_achieved" |
 * "state_consistent" }` / `{ kind: "state_predicate", key: string, equals: any }`
 * / `{ kind: "command", id: string, expect_exit: number }` / `{ kind:
 * "model_judge", id: string }`. `inputs` is the gathered `GoalInputs` `{
 * receipts_grounded?: boolean, plan_achieved?: boolean, state_consistent?:
 * boolean, state?: Record<string, any>, command_exits?: Record<string, number>,
 * model_verdicts?: Record<string, boolean> }`. Returns the `GoalVerdict` JSON
 * `{ met: boolean, grounded: boolean, reason: string }` — `grounded` is false
 * iff a met verdict relied on a `model_judge`. A leaf whose input wasn't
 * gathered fails closed (unmet). Pure.
 */
export function evaluateGoal(requestJson: string): string;

/**
 * Intent-grounded verify-before-commit (arXiv 2601.05755 "VIGIL" — defending
 * against tool stream injection). Flags actions that drift outside the user's
 * declared intent, blocking commit when the drifting action is influenced by an
 * untrusted tool result (the injection signature). `requestJson` is `{ intent: {
 * allowed_tools?: string[], allowed_resources?: string[], forbidden_capabilities?:
 * string[] }, actions: [{ id: string, tool?: string, targets?: string[],
 * capabilities?: string[], depends_on?: string[], untrusted?: boolean }] }`.
 * Returns the `IntentReport` JSON `{ safe: boolean, commit_blocked: string[],
 * violations: [{ action, kind: "tool_out_of_intent" | "target_out_of_intent" |
 * "forbidden_capability", detail, tool_influenced: boolean, explanation }] }`.
 * Pure, zero-inference.
 */
export function checkIntent(requestJson: string): string;

/**
 * Intent-grounded verify-before-commit straight from a plan's IR actions (VIGIL
 * Slice 4 — the IR populater + check in one call). `requestJson` is `{ intent,
 * actions: Action[], untrusted_tools?: string[], untrusted_ids?: string[] }`. The
 * runtime derives the `IntentAction`s from its own IR (tool, `expected_effects` →
 * targets, dependency edges → `depends_on`, `metadata.capabilities` →
 * capabilities, `untrusted` from the supplied provenance) then runs the intent
 * check. Returns the same `IntentReport` JSON.
 */
export function checkIntentPlan(requestJson: string): string;

/**
 * Map an intent report to an enforcement disposition (VIGIL Slice 2 — the gate).
 * `reportJson` is a `checkIntent` report; `gatePolicyJson` is an optional
 * `IntentGatePolicy` `{ on_untainted_drift: "allow" | "require_approval" | "block"
 * }` (default `require_approval`). Injections (tool-stream-influenced drift) and
 * forbidden capabilities always block regardless of policy. Returns the
 * `IntentGateDecision` JSON `{ action, blocked, needs_approval, reason }`.
 */
export function gateIntent(reportJson: string, gatePolicyJson?: string): string;

/**
 * Enforce an `IntentGateDecision` against the durable approval ledger (VIGIL
 * Slice 3 — the HITL bridge). `decisionJson` is a `gateIntent` decision;
 * `approvalsJson` is an optional `ApprovalRecord[]` seeding the ledger. An
 * out-of-intent action a human approved commits; one they rejected is blocked; a
 * novel one is pending. Hard blocks (injections / forbidden capabilities) are
 * never committable. Returns the `IntentEnforcement` JSON `{ commit, blocked,
 * pending: [{ fingerprint, violation }], reason }`.
 */
export function enforceIntent(decisionJson: string, approvalsJson?: string): string;

/**
 * Plan a deterministic, budget-bounded context eviction over typed trajectory
 * episodes (`docs/proposals/context-eviction.md`, applying arXiv 2606.11213
 * "CWL" + the Governance-Decay guard, arXiv 2606.22528). The cheaper-than-
 * summarization first move when the context window fills: shed action results
 * whose effects are already persisted, preserve user turns and the active
 * reasoning frontier, and never evict a pinned constraint.
 *
 * `episodesJson` is a JSON array of `ContextEpisode` `{ id, kind: "constraint" |
 * "user_turn" | "agent_reasoning" | "action_result" | "observation", tokens?,
 * persisted?, pinned?, recency? }`; `budget` is the token ceiling. Returns the
 * `EvictionPlan` JSON `{ evicted: string[], retained_tokens, pinned_tokens,
 * within_budget }`. `within_budget = false` means even the pinned/retained floor
 * exceeds budget — the caller must fall back to summarizing compaction.
 */
export function planContextEviction(
  episodesJson: string,
  budget: number,
): string;

/**
 * Merge divergent replicas of a CRDT shared state into the single state they
 * all converge to, with strong eventual consistency
 * (`docs/proposals/convergent-shared-state.md`, applying arXiv 2510.18893
 * "CodeCRDT"). Supplies the deterministic *resolution* that complements
 * `transactionCheck`'s conflict *detection*, and the merge layer the
 * multi-device-sync design defers to.
 *
 * `replicasJson` is a JSON array of last-writer-wins maps, each `{ "<key>": {
 * value: any, version: number, replica: string } }` (per-key version, e.g. from
 * the versioned state store, plus the writing replica/agent id). Per shared key
 * the dominating `(version, replica)` wins. Returns `{ registers, state }`: the
 * merged LWW map (tags retained, so it can be merged again) and a materialized
 * `key → value` state for feeding `verify`/`simulate`. Order-independent and
 * idempotent (zero merge failures by construction).
 */
export function crdtMerge(replicasJson: string): string;

/**
 * Export a device/agent's state as a CRDT LWW map for replication — the *export*
 * half of multi-device sync (`docs/proposals/convergent-shared-state.md`).
 * `snapshotJson` is the plain state `{ key: value }` (e.g. from the state
 * store's snapshot); `versionsJson` is `{ key: version }` (per-key versions);
 * `replica` is this device/agent id. Returns the LWW map JSON `{ "<key>": {
 * value, version, replica } }`, ready to exchange between replicas and feed to
 * `crdtMerge`. Keys absent from `versionsJson` default to version 0.
 */
export function crdtExport(
  snapshotJson: string,
  versionsJson: string,
  replica: string,
): string;

/**
 * Merge replicas of a first-claim-wins claim registry for observation-driven
 * multi-agent task coordination (Slice 3 of
 * `docs/proposals/convergent-shared-state.md`). `registriesJson` is a JSON array
 * of registries `{ "<task>": { claimant, version, replica } }`; per shared task
 * the earliest `(version, replica)` claim wins. Returns `{ registry, owners: {
 * [task]: claimant } }` — the merged CRDT plus the resolved one-owner-per-task
 * view agents read to self-partition work without a coordinator. Order-independent
 * and idempotent.
 */
export function crdtMergeClaims(registriesJson: string): string;

/**
 * Rank memory-retrieval candidates by utility-aware UCB — the deterministic
 * variant of U-Mem's Semantic-Aware Thompson Sampling
 * (`docs/proposals/autonomous-memory-agents.md`, applying arXiv 2602.22406).
 * Blends each candidate's semantic `relevance` with a learned utility posterior
 * (`Beta(success+1, fail+1)`): proven-useful memories rise, untried ones get an
 * exploration bonus from their uncertainty, and it's reproducible (no RNG).
 *
 * `candidatesJson` is a JSON array of `{ id: string, relevance: number,
 * success?: number, fail?: number }`. `exploration` weights the cold-start
 * uncertainty bonus; `utilityWeight` (0..1) blends utility vs. raw relevance
 * (`0` = pure relevance, so enabling this never changes ranking unless opted
 * in). Returns the ranked JSON array `[{ id, score, relevance, utility }]`,
 * highest score first.
 */
export function utilityRank(
  candidatesJson: string,
  exploration: number,
  utilityWeight: number,
): string;

/**
 * Decide U-Mem's cost-aware knowledge cascade — the *Evolve* escalation
 * (`docs/proposals/autonomous-memory-agents.md`, applying arXiv 2602.22406).
 * Given the current confidence in a piece of knowledge and an escalation policy,
 * returns the cheapest tier (self-reflect → tool-verify → human-expert) that
 * reaches the confidence target within a cost budget — or that the answer is
 * already confident enough, or that the budget is exhausted.
 *
 * `policyJson` is `{ confidence_target: number, budget: number, tiers: [{ tier:
 * "self_reflect" | "tool_verify" | "human_expert", cost: number,
 * expected_confidence: number }] }` (tiers cheapest-first). Returns the outcome
 * JSON — one of `{ decision: "already_confident", confidence }`, `{ decision:
 * "accept", tier, confidence, cost_spent }`, or `{ decision: "exhausted",
 * best_tier, confidence, cost_spent }`. Pure decision core; the caller runs the
 * chosen tier (`reflect()`, tools, or the HITL approval ledger).
 */
export function cascadeDecide(
  currentConfidence: number,
  policyJson: string,
): string;

/**
 * Diagnose a memory system along the four system-level dimensions of *Are We
 * Ready For An Agent-Native Memory System?*
 * (`docs/proposals/agent-native-memory-diagnostic.md`, applying arXiv
 * 2606.24775): representation fidelity, retrieval precision, update correctness,
 * long-horizon stability. Scores the memory store as a data system rather than
 * by end-to-end task success, and names the bottleneck module to invest in next.
 *
 * `statsJson` is aggregate counters (parsed by serde — keys are snake_case):
 * `{ total_facts, structured_facts, total_edges, total_retrievals,
 * total_proactive_injections, helpful_retrievals, conflicts_resolved,
 * outstanding_outdated, facts_created, facts_superseded }` (omitted fields
 * default to 0). `total_retrievals` counts DELIBERATE recalls only;
 * harness-initiated proactive injections are reported separately as
 * `total_proactive_injections` and never feed ranking (car#816).
 * `helpful_retrievals` is always 0 today — `record_fact_helpful` has no
 * production caller — so read a 0 there as "not wired", not "nothing helped". Returns the report JSON:
 * `{ representation_fidelity, retrieval_precision, update_correctness,
 * long_horizon_stability, overall }` (each 0..1), `bottleneck` (one of
 * `"representation" | "retrieval" | "update_correctness" |
 * "long_horizon_stability" | "none"`), `recommendation`, and `evaluated`.
 */
export function memorySystemDiagnose(statsJson: string): string;

/**
 * Decide localized-vs-global memory maintenance
 * (`docs/proposals/agent-native-memory-diagnostic.md`, applying arXiv
 * 2606.24775's finding that localized maintenance is more cost-efficient than
 * global reorganization). Both strategies resolve the dirty regions; global only
 * wins when its store-wide structural gain (valued) clears the extra cost of
 * touching the whole store.
 *
 * `inputJson` is (serde snake_case keys) `{ dirty_regions, total_regions,
 * localized_cost_per_region, global_cost_per_region, global_structural_gain,
 * gain_value }` (omitted fields default to 0). Returns the decision JSON:
 * `{ strategy: "no_op" | "localized" | "global", localized_cost, global_cost,
 * global_extra_value, global_net_advantage, rationale }`.
 */
export function maintenanceDecide(inputJson: string): string;

/**
 * Plan an evolution cycle — the survey's *when + what to evolve* (arXiv
 * 2507.21046, *A Survey of Self-Evolving Agents*). `requestJson` is `{ components:
 * [{ component: "memory" | "skills" | "harness" | "context" | "tools", pressure?,
 * evidence?, min_evidence?, cost? }], policy?: { pressure_threshold?, budget? } }`.
 * Returns the `EvolutionPlan` JSON `{ decisions: [{ component, action:
 * "evolve_now" | "defer" | "skip", priority, defer_reason?, reason }], spent,
 * evolve_now }`. Evolves only under pressure, only with enough evidence,
 * prioritized by `pressure / cost` within the budget.
 */
export function planEvolution(requestJson: string): string;

/**
 * Rebuild `(stateBefore, action, stateAfter)` transitions from a JSONL tail
 * of a session's event log — the trajectories CAR already records, turned
 * into the unit-test records `cwmScore` consumes. Folds the recorded
 * `StateChanged` deltas (`data.changes`) over `initialStateJson` in log
 * order.
 *
 * `actionsJson` (optional) is a JSON object mapping an action id → the action
 * JSON to attach (pass a proposal's actions so a transition carries
 * `tool`/`parameters`); absent a match the action is `{ id }`. Lines that
 * don't parse as events are skipped. Returns a JSON array of transitions.
 */
export function cwmTransitionsFromEvents(
  eventsJsonl: string,
  initialStateJson?: string | null,
  actionsJson?: string | null,
): string;

/**
 * Predictive simulation (Code World Models Slice 2 of
 * `docs/proposals/code-world-models.md`). Like the static simulator, but
 * applies per-action effect predictions from a verified Code World Model,
 * gated by accuracy — turning `simulate`'s placeholder-propagation into a
 * predicted final state.
 *
 * `proposalJson` is an `ActionProposal`; `initialStateJson` (optional) seeds
 * state; `predictionsJson` maps `actionId` → `{ effects: { key: value, ... },
 * accuracy: number }`, where `effects` are what the caller's run of the
 * generated model predicts the action writes. A prediction is applied only
 * when `accuracy >= minAccuracy`; otherwise — and for any action with no
 * prediction — the simulator falls back to that action's declared
 * `expectedEffects` (i.e. the static `simulate` behavior). An under-accurate
 * model therefore can never worsen the result; at worst it is ignored.
 *
 * Returns the final state as a JSON object.
 */
export function simulateWithPredictions(
  proposalJson: string,
  initialStateJson: string | null | undefined,
  predictionsJson: string,
  minAccuracy: number,
): string;

/**
 * Compute harness-level evaluation metrics (survey "Code as Agent Harness"
 * §5.2.1) from a JSONL tail of a session's event log (one event per line).
 * Returns the `HarnessMetrics` JSON with six operational-substrate
 * dimensions — `trajectory_efficiency` (actions, tokens, cost, wall-clock,
 * success_rate), `verification_strength` (validated/rejected, rejection_rate),
 * `recovery` (replans, branch decisions, rejected alternatives),
 * `state_consistency` (changes, snapshots, rollbacks), `safety`
 * (permission escalations/denials/approvals), and `replayability` — to
 * complement task-success accuracy when comparing harness variants.
 *
 * The optional `task_pass_rate` field — and its two companions,
 * `task_pass_denominator` (how many tasks that rate is over) and
 * `tasks_unrunnable` (how many the runner could not measure) — are **always
 * absent** from this result: end-task success is not in the event stream (the
 * log records what ran, not whether the task was satisfied), and inventing any
 * of the three here would hand the regression gate a fabricated number. Only a
 * runner holding the task suite and its grading criteria can supply them —
 * `car-bench-harness --metrics-out` does. Absent means *not measured*, never
 * zero.
 */
export function harnessMetrics(eventsJsonl: string): string;

/**
 * Detect tool-result hallucinations by cross-checking the model's claims about
 * tool use against the runtime's receipts of what actually executed
 * (`docs/proposals/tool-receipt-verification.md`, applying arXiv 2603.10060
 * "Tool Receipts"). Deterministic and zero-inference — the runtime owns the
 * ground truth, so the model can't fake a receipt.
 *
 * `claimsJson` is a JSON array of `ToolClaim` `{ kind: "invoked" | "count" |
 * "absence", tool: string, call_id?, count?, text? }`; `receiptsJson` is a JSON
 * array of `ToolReceipt` `{ tool: string, call_id?, ok?, result_count? }`.
 * `windowComplete` (default `true`) declares whether the receipts cover the
 * full window the claims are about — pass `false` when they were projected
 * from a retention-trimmed log, so a receiptless claim is reported in
 * `ungroundable` ("window evicted") instead of accused as fabricated.
 * Returns the `ReceiptReport` JSON `{ grounded: boolean, hallucinations: [{
 * kind: "fabricated_tool_reference" | "count_misstatement" | "false_absence",
 * tool, claim_text?, explanation }], ungroundable?: [{ tool, claim_text?,
 * explanation }] }`.
 */
export function verifyToolReceipts(
  claimsJson: string,
  receiptsJson: string,
  windowComplete?: boolean | undefined | null,
): string;

/**
 * Diagnose runtime-harness interventions from a JSONL event-log tail
 * (`docs/proposals/runtime-harness-adaptation.md`, applying arXiv 2605.22166
 * "Adapting the Interface, Not the Model"). Converts *recurring* interaction
 * failures into typed, reusable fixes across Life-Harness's four lifecycle
 * layers — `environment_contract` (calibrate a tool's description/constraints),
 * `action_realization` (normalize malformed calls), `trajectory_regulation`
 * (circuit-break runtime-failure / retry / replan thrash), and
 * `procedural_skill` — i.e. "fix the harness, not the model". Complements
 * `evolutionDiagnose` (which gates/applies mutations); this is the diagnosis
 * pass over trajectories.
 *
 * `minOccurrences` is the recurrence threshold (one-offs are noise; pass 2 for
 * "recurring"). Returns the `AdaptationReport` JSON `{ interventions: [{ layer,
 * target, trigger, intervention, evidence_count }], parse_errors }`, sorted by
 * evidence descending.
 */
export function diagnoseHarnessInterventions(
  eventsJsonl: string,
  minOccurrences: number,
): string;

// --- Agentic Harness Engineering: Evolution Agent (survey §3.5, §5.2.3) ---
//
// A governed meta-agent that proposes harness mutations from telemetry and
// gates their adoption. Every mutation carries a change contract; promotion
// is regression-gated; safety-affecting changes require human approval.

/**
 * Diagnose harness telemetry into governed mutation proposals. `metricsJson`
 * is a `HarnessMetrics` (from {@link harnessMetrics}); `configJson`
 * optionally overrides the diagnosis thresholds. Returns a JSON array of
 * `HarnessMutation`, each `{ id, rationale, contract: { component,
 * target_failure, predicted_improvement, invariants, falsifying_eval,
 * rollback } }`. Nothing is applied — proposals must pass
 * {@link evolutionEvaluate} and, when safety-affecting, human approval.
 */
export function evolutionDiagnose(
  metricsJson: string,
  configJson?: string | null,
): string;

/**
 * Regression-gate a candidate harness mutation. `mutationJson` is a
 * `HarnessMutation`; `baselineJson`/`candidateJson` are `HarnessMetrics`
 * measured before/after applying it on held-out telemetry. Returns the
 * `PromotionDecision` JSON `{ decision: "promote" | "needs_approval" |
 * "reject" | "incomparable", reason }` — a mutation is promoted only if its
 * target improved without regressing guarded metrics; safety-affecting
 * mutations route to `needs_approval` even when they pass.
 *
 * Reliability is guarded twice, because the two available measures are
 * different quantities. `task_pass_rate` is end-task success and is checked
 * first, but only when BOTH documents carry it (absent on either side = not
 * measured, so the guard does not fire rather than defaulting to 0.0 or 1.0).
 * `trajectory_efficiency.success_rate` is tool-attempt success and is always
 * checked. A candidate that cuts tokens by abandoning hard tasks earlier holds
 * a perfect attempt-level rate while solving fewer tasks — only the first guard
 * sees that.
 *
 * Before either guard, the two pass rates must be over the SAME task set.
 * `HarnessMetrics` carries two optional companions to `task_pass_rate`:
 * `task_pass_denominator` (how many tasks the rate is over) and
 * `tasks_unrunnable` (how many the runner could not measure). When both
 * documents carry a denominator and they differ, the result is
 * `incomparable` — no verdict, nothing applied. That is not pedantry: a
 * harness that loses a capability also loses the ability to *measure* the
 * tasks needing it, so those tasks leave the denominator and the surviving
 * rate goes up. Both fields are optional and absent from documents written
 * before they existed, in which case the check is skipped rather than
 * failing.
 */
export function evolutionEvaluate(
  mutationJson: string,
  baselineJson: string,
  candidateJson: string,
  configJson?: string | null,
): string;

/**
 * Apply a mutation's concrete patch to a `HarnessConfig` under governed
 * authorization (survey §3.5/§5.2.3). `humanApproved=true` applies under the
 * HITL path — the only path that may land a safety-affecting mutation;
 * otherwise `decisionJson` (a `PromotionDecision`) must be `promote` and the
 * mutation must be non-safety — which means both a non-safety-affecting
 * component AND a patch that leaves model-facing text (`prompt_overlay`,
 * `tool_description_overlay`) alone. Returns `{ config, rollback }` (the
 * updated config and the inverse patch that restores it), or throws when
 * refused. The patch is written as given; for a mutation computed against an
 * earlier config, use `evolutionApplyFrom`.
 */
export function evolutionApply(
  configJson: string,
  mutationJson: string,
  decisionJson?: string | null,
  humanApproved?: boolean,
): string;

/**
 * `evolutionApply` for a mutation whose patch was computed against
 * `baseJson` (a `HarnessConfig`) rather than `configJson`: the patch is
 * rebased onto `configJson` first, so two approvals computed from the same
 * base both survive instead of the later one erasing the earlier.
 * Authorization is `evolutionApply`'s, unchanged. Returns
 * `{ config, rollback }`, or throws when refused.
 */
export function evolutionApplyFrom(
  configJson: string,
  mutationJson: string,
  baseJson: string,
  decisionJson?: string | null,
  humanApproved?: boolean,
): string;

// --- Permission-tier gate (survey "Code as Agent Harness" §3.4.3, §5.2.5) ---
//
// The harness as safety governor: classify each action's risk tier
// (read_only | sandbox_edit | full_access), gate it against the session's
// granted standing tier, and record human-in-the-loop approvals as durable,
// auditable state (a JSONL ledger keyed by a stable action fingerprint).
//
// Two axes, not one. The tier answers "who may authorize this?" and says
// nothing about whether the effect can be undone — a `git push`, a production
// INSERT, and a charged card are all `full_access` with three different
// rollback contracts. Every row below therefore carries a `reversibility`
// alongside its `required_tier`.
//
// The matching Action IR fields (any `proposalJson` this package accepts, and
// the full spec in docs/agent-ir-spec.md):
//
//   "reversibility": "reversible" | "compensable" | "irreversible"
//       Optional. The rollback contract for this action's effects.
//       `reversible` is undone by restoring the scope it ran in;
//       `compensable` needs a compensating action run against it;
//       `irreversible` cannot be undone once it reaches the world.
//       **Defaults to "irreversible"** when omitted — deliberately, because
//       the default decides what the runtime believes about an unclassified
//       action and the two directions fail asymmetrically. Guessing
//       "reversible" wrongly means silently believing a sent email can be
//       unsent; guessing "irreversible" wrongly means over-asking for an
//       approval on something recoverable, which is annoying, visible, and
//       fixed locally by annotating the action.
//
//   "compensation": { "type": "tool", "tool": string, "parameters"?: object }
//                 | { "type": "action_ref", "action_id": string }
//       Optional. How to undo the action once it has run — the action-level
//       analogue of car-workflow's saga CompensationHandler. Meaningful only
//       with `"reversibility": "compensable"`; omitted from the serialized
//       form when absent, so older consumers see the payload they saw before.
//       Declaring one is a *claim*: nothing checks that the named tool is a
//       true inverse, exactly as nothing checks `expected_effects`.
//
// Nothing in the runtime enforces on either field yet — they are typed,
// classified, and audited. Do not read `"reversible"` as a promise that the
// runtime will undo anything for you: rollback restores the state map and
// leaves whatever a tool wrote to disk where it is. See
// docs/proposals/shepherd-substrate-adoption.md.

/**
 * Classify each action in a proposal on both authorization-adjacent axes.
 * Returns a JSON array of `{ action_id, tool, required_tier, reversibility,
 * missing_compensation }`. The keys live inside a JSON string, so they stay
 * snake_case — napi-rs camelCases function and parameter names, not payload
 * contents.
 *
 * - `required_tier` — **who may authorize this**: `"read_only" |
 *   "sandbox_edit" | "full_access"`.
 * - `reversibility` — **can this be undone**: `"reversible" | "compensable" |
 *   "irreversible"`. Independent of the tier and not derived from it:
 *   `read_secret` is `full_access` and perfectly reversible (a read leaves
 *   nothing to undo), while `send_email` and `deploy_service` are both
 *   `full_access` and differ completely. This is the classifier's answer from
 *   the tool name and flattened parameters — **not** an echo of the action's
 *   declared `reversibility` field, which defaults to `"irreversible"` and so
 *   would tell you only what you sent. It is a keyword heuristic: an
 *   unrecognized tool comes back `"irreversible"`, deliberately.
 * - `missing_compensation` — the action **declared** `"compensable"` and
 *   supplied no `compensation`, the one incoherent combination the IR cannot
 *   exclude by construction. Keyed off the declared field, so it stays `false`
 *   for proposals that never opted into the axis.
 *
 * Severity ascends `"reversible" < "compensable" < "irreversible"`, so the
 * rollback contract of a whole batch is the worst row — a plan is only as
 * recoverable as its least recoverable step. (The daemon's `permission.classify`
 * returns that roll-up precomputed as `declared_rollback_contract`, over the
 * *declared* fields; this function returns a bare array with nowhere to hang
 * it, so compute it from the column you care about.)
 *
 * Nothing in the runtime gates on the second axis yet — it is typed,
 * classified, and audited, not enforced.
 */
export function permissionClassify(proposalJson: string): string;

/**
 * Evaluate each action against a granted standing tier, consulting the
 * durable approval ledger JSONL at `ledgerPath` when supplied. Returns a
 * JSON array of per-action decisions, each `{ decision, required, granted,
 * action_id, fingerprint, reversibility, ... }` where `decision` is `"allow" |
 * "needs_approval" | "deny"`. A `needs_approval` decision means autonomy is
 * suspended pending a human decision; resolve it with
 * {@link permissionRecordForFingerprint}.
 *
 * `reversibility` is orthogonal to `decision` and rides on **every** row, the
 * `allow`s included: the gate's verdict says whether the action may run, not
 * whether it could be taken back afterwards, and a caller that only learns the
 * rollback contract of the actions it was stopped on is missing exactly the
 * rows an incident review reads first. Same field, labels, and classifier as
 * the `PermissionDecision` event the engine writes to its audit log.
 */
export function permissionEvaluate(
  proposalJson: string,
  grantedTier: string,
  ledgerPath?: string | null,
): string;

/**
 * Record a durable human-in-the-loop approval (`approve=true`) or rejection
 * for the operation an action represents, appending it to the JSONL ledger
 * at `ledgerPath`. The decision persists and overrides future evaluations
 * of the same operation. Returns the stored approval record JSON.
 */
export function permissionRecordDecision(
  actionJson: string,
  approve: boolean,
  reviewer: string,
  reason: string,
  evidence: string | undefined | null,
  ledgerPath: string,
): string;

/**
 * Like {@link permissionRecordDecision} but keyed by an explicit
 * `fingerprint` (from a prior `needs_approval` decision) with an annotating
 * `requiredTier`. Returns the stored approval record JSON.
 */
export function permissionRecordForFingerprint(
  fingerprint: string,
  requiredTier: string,
  approve: boolean,
  reviewer: string,
  reason: string,
  evidence: string | undefined | null,
  ledgerPath: string,
): string;

// --- Multi-agent coordination ---

/**
 * Register the agent runner callback for multi-agent and scheduler functions.
 * Call once before using `runSwarm`, `runPipeline`, `runSupervisor`, etc.
 *
 * `agentFn(specJson, taskJson) => Promise<AgentOutput JSON>`
 */
export function registerAgentRunner(
  agentFn: (specJson: string, taskJson: string) => Promise<string>,
): Promise<void>;

// --- Inference runner (delegated inference, closes car-releases#24) ---
//
// In-process registration is not exposed in the FFI bindings (car-releases#55).
// The v0.8+ daemon-only architecture moves delegated inference to the
// WebSocket protocol: a runner client connects to car-server and calls
// `inference.register_runner`; the daemon then sends
// `inference.runner.invoke` notifications for every delegated call.
// See docs/websocket-protocol.md §"Inference runner" for the wire shape.
// `car-server` is shipped as a binary in this npm package (`bin/car-server`).

/**
 * Coordination budget — a runtime-enforced spend ceiling for one multi-agent
 * run. Passed to the `run*` functions as a JSON string (`JSON.stringify`).
 * Every field is optional; an omitted field is unbounded.
 *
 * The runtime sums the token/cost spend reported by the agent runner and
 * refuses to START further agents once a limit is crossed (overshoot is bounded
 * by the in-flight work already launched). `maxAgents` is a hard cap on agents
 * started. Note: these are snake_case JSON keys, matching the Rust `BudgetLimits`.
 *
 * ```ts
 * const budget = JSON.stringify({ max_total_tokens: 200000, max_agents: 12 });
 * await runSwarm("parallel", agents, task, null, budget);
 * ```
 */
export interface BudgetLimits {
  max_input_tokens?: number | null;
  max_output_tokens?: number | null;
  max_total_tokens?: number | null;
  max_cost_usd?: number | null;
  max_agents?: number | null;
}

/**
 * Run a Swarm pattern. `mode` is "parallel", "sequential", or "debate".
 * `budgetSpec` is an optional JSON-encoded {@link BudgetLimits}.
 */
export function runSwarm(
  mode: string,
  agents: string,
  task: string,
  synthesizerSpec?: string | null,
  budgetSpec?: string | null,
): Promise<string>;

export function runPipeline(
  stages: string,
  task: string,
  budgetSpec?: string | null,
): Promise<string>;

export function runSupervisor(
  workers: string,
  supervisor: string,
  task: string,
  maxRounds: number,
  budgetSpec?: string | null,
): Promise<string>;

export function runMapReduce(
  mapper: string,
  reducer: string,
  task: string,
  items: string,
  budgetSpec?: string | null,
): Promise<string>;

export function runVote(
  agents: string,
  task: string,
  synthesizerSpec?: string | null,
  budgetSpec?: string | null,
): Promise<string>;

/**
 * Run a Tournament pattern: rank `competitors` (AgentSpec[] JSON) by
 * single-elimination pairwise judging with a `judge` (AgentSpec JSON). Returns
 * TournamentResult JSON ({ winner_name, winner_answer, ranking, matches, ... }).
 * `budgetSpec` is an optional JSON-encoded {@link BudgetLimits}.
 */
export function runTournament(
  competitors: string,
  judge: string,
  task: string,
  budgetSpec?: string | null,
): Promise<string>;

/**
 * Run an agent that can spawn isolated, tool-constrained sub-agents via the
 * `spawn_subtask` tool. `mainAgent` is the main AgentSpec JSON; a spawned
 * sub-agent may only use a subset of its tools (enforced by the tool schema's
 * `enum` and re-checked at execution). `budgetSpec` is an optional JSON-encoded
 * {@link BudgetLimits} that also caps the sub-agents this agent may spawn.
 * Returns SpawnSubtaskResult JSON.
 */
export function runSubtask(
  mainAgent: string,
  task: string,
  budgetSpec?: string | null,
): Promise<string>;

// --- Scheduler ---

/** Create a task definition. Returns task JSON. */
export function createTask(
  name: string,
  prompt: string,
  trigger?: string | null,
  schedule?: string | null,
  systemPrompt?: string | null,
): string;

/**
 * Preview the durable OS-level schedule (launchd plist + crontab line) a task
 * would install, without installing it. `program` + `argsJson` (a JSON string
 * array) are the command the OS runs to execute the task once. Returns
 * `{ label, launchdPlist, launchdError, crontabLine, crontabError }`.
 */
export function renderOsSchedule(taskJson: string, program: string, argsJson: string): string;

/**
 * Analyze a static execution DAG as a scheduler
 * (`docs/proposals/scheduler-graph-analysis.md`, applying arXiv 2604.11378 "From
 * Agent Loops to Structured Graphs"). Makes a plan's schedule inspectable before
 * running it: critical path, makespan, available parallelism, topological waves,
 * cycle detection, and the serial "Agent-Loop pathology" flag.
 *
 * `graphJson` is a `ScheduleGraph` `{ units: [{ id: string, duration?: number,
 * depends_on?: string[] }] }`. Returns the `ScheduleAnalysis` JSON `{ has_cycle:
 * boolean, critical_path: string[], makespan: number, max_parallelism: number,
 * levels: string[][], serial: boolean }`. `serial` is true when the plan
 * collapses to one-unit-at-a-time; `has_cycle` flags a never-terminating plan.
 */
export function analyzeSchedule(graphJson: string): string;

/**
 * Install a durable OS-level schedule (launchd on macOS, crontab on Linux) so
 * the task fires even when the CAR daemon is down. Idempotent. Returns the
 * installed-schedule JSON: `{ label, backend, detail, conflict_preserved? }`.
 * On macOS, `conflict_preserved` (present only when it happened) is the
 * sibling path where the prior plist's bytes were preserved after a
 * concurrent writer changed them through a pre-opened file descriptor during
 * replacement — they are never deleted or overwritten. Reinstalling a stored
 * task keeps its stored run history; if the install fails, its prior record
 * is restored, and on macOS a plist that `launchctl load` refuses is replaced
 * by the prior one, loaded again.
 */
export function installOsSchedule(taskJson: string, program: string, argsJson: string): string;

/** Remove a task's OS-level schedule (full label or bare task id). Returns `{ label, removed }`. */
export function uninstallOsSchedule(labelOrId: string): string;

/** List labels of all CAR-managed OS-level schedules on this host (JSON string array). */
export function listOsSchedules(): string;

/**
 * Reap orphaned OS-level schedules — uninstall every CAR-managed launchd/cron
 * entry whose task is gone from `~/.car/tasks/` or whose trigger is no longer
 * schedulable — and reinstall durable command schedules installed before run
 * recording so they fire through `car schedule run-recorded`. Returns the
 * reconcile report `{ removed, kept, errors, reinstalled, refreshed, deferred }`
 * (`refreshed`: recorded launchd jobs reinstalled for the `car` binary they now
 * launch; `deferred`: jobs due that refresh that were running, left for the
 * next reconcile).
 */
export function reconcileOsSchedules(): string;
/** Parse the supported cadence phrase grammar without inference.
 *  Returns `{ cadence, reason? }`; unsupported input has `cadence: null`. */
export function suggestSchedule(phrase: string, timezone?: string | null): string;
/** Schedule a deterministic command on a cadence, hiding the OS backend (#72).
 *  specJson = { name, program, args?, cadence: { intervalSecs? | cron? },
 *  durable?, runAtLoad?, workingDir?, env?, timeoutSecs?, stdoutPath?, stderrPath? }
 *  `runAtLoad` (durable, launchd only) also fires the job once each time it is loaded.
 *  (snake_case spellings are accepted too). A durable task's OS job fires
 *  through `car schedule run-recorded --digest <hex>`, which runs only the
 *  command the job was installed with, records every run on the task
 *  (`last_run_at`, `run_count`, `executions`) and appends the command's stdout
 *  and stderr to `stdoutPath` / `stderrPath` (absolute; default
 *  `<CAR_HOME>/logs/tasks/<id>.log`, stderr sharing the stdout file).
 *  Returns { id, durable, backend: "launchd"|"cron"|"schtasks"|"daemon",
 *  stdout_path, stderr_path, task }. */
export function scheduleTask(specJson: string): string;
/** List every scheduled task record and what runs it. Each row is
 *  { id, name, kind: "command"|"agent"|"dream"|"prompt"|"unreadable", program, args,
 *  trigger, schedule, durable, backend: "os"|"daemon"|"orphaned"|"none", enabled,
 *  status, last_run_at, run_count, last_exit_code, last_error, stdout_path,
 *  stderr_path }. `last_error` says, in CAR's own words, why a command's latest
 *  run ended without an exit code (stopped, killed or never started); it never
 *  holds the command's output and is null when `last_exit_code` is set.
 *  `orphaned` = a durable task whose OS job is gone, so nothing runs it. An
 *  `unreadable` row is a task file that could not be parsed; it carries `file`
 *  and `error` instead of a command. */
export function listScheduledTasks(): string;
/** Unschedule a deterministic task — remove any OS schedule + delete from the store.
 *  Returns { id, os_removed, deleted, orphaned } (`orphaned`: the task was durable
 *  but its OS job was already gone). */
export function unscheduleTask(idOrLabel: string): string;

/** Run a task once using the registered agent runner. */
export function runTask(taskJson: string): Promise<string>;

/** Run a task loop using the registered agent runner. */
export function runTaskLoop(
  taskJson: string,
  maxIterations?: number | null,
): Promise<string>;

/**
 * Ensure a dream (memory consolidation) task exists in `~/.car/tasks/`.
 * Returns true if a new task was created, false if one already existed.
 */
export function ensureDreamTask(): boolean;

// --- Planner ---

/**
 * Score and rank candidate proposals. Returns JSON array of ScoredProposal.
 * `candidatesJson` is a JSON array of ActionProposal objects.
 * `tools` is an optional array of registered tool names.
 */
export function rankProposals(
  candidatesJson: string,
  tools?: string[] | null,
  costWeight?: number | null,
): string;

// --- macOS automation (car-automation) ---
//
// AppleScript / JXA / Shortcuts bridges. Subprocess-backed so the
// surface is uniform across binding layers. On non-macOS hosts each
// call rejects with a PlatformUnsupported error.

/**
 * Run an AppleScript or JXA snippet via `osascript`.
 *
 * `argsJson` shape:
 * ```jsonc
 * {
 *   "script": "return 1 + 2",
 *   "language": "applescript" | "javascript",  // optional, default applescript
 *   "args": ["positional", "args"],             // optional
 *   "timeout_ms": 5000,                         // optional
 *   "imessage_send": null | { "to": "+15551234567", "body": "hi" } // optional
 * }
 * ```
 *
 * `imessage_send` declares an iMessage the script sends: the script is run
 * with `argv = [to, tagged]` and must send the tagged text (body plus an
 * invisible tag) once, never retyped, so its echo is marked `own_echo`. It
 * cannot be combined with `args`, and is required when
 * `CAR_APPLESCRIPT_IMESSAGE=required`.
 *
 * Returns JSON `{stdout, stderr, exit_code}`, plus
 * `imessage_send: {declared: true}` for a declared send. Rejects with the
 * subprocess stderr on non-zero exit.
 */
export function runApplescript(argsJson: string): Promise<string>;

/**
 * Run a Windows PowerShell script via `powershell.exe` — the Windows analog
 * of `runApplescript`. Drives the host desktop and its apps (toast, clipboard,
 * COM, UI Automation).
 *
 * `argsJson` shape:
 * ```jsonc
 * {
 *   "script": "Get-Date",
 *   "timeout_ms": 5000   // optional
 * }
 * ```
 *
 * Returns JSON `{stdout, stderr, exit_code}`. Rejects with a
 * PlatformUnsupported error on non-Windows hosts.
 */
export function runPowershell(argsJson: string): Promise<string>;

/**
 * Enumerate Shortcuts (user-authored *and* AppShortcuts donated by
 * apps via the App Intents framework). Returns an array of
 * `{name, identifier?, tool_slug, tool_description, parameters_schema}`,
 * suitable for registering each as a runtime tool.
 *
 * `argsJson` shape: `{ folder?: string, with_identifiers?: boolean }`.
 */
export function listShortcuts(argsJson: string): Promise<string>;

/**
 * Invoke a Shortcut by name or UUID. `argsJson` shape:
 * ```jsonc
 * {
 *   "name_or_id": "Shazam shortcut" | "43E9-...",
 *   "input": "optional text input",            // optional
 *   "output_type": "public.plain-text",         // optional UTI
 *   "timeout_ms": 30000                         // optional
 * }
 * ```
 * Returns JSON `{stdout, stderr, exit_code}`.
 */
export function runShortcut(argsJson: string): Promise<string>;

// --- Local notifications ---

/**
 * Deliver a user-visible local notification.
 *
 * `argsJson` shape: `{ title: string, body: string, subtitle?: string, sound?: string, open_url?: string }`.
 * Returns JSON `{delivered, platform, backend, reason?}`. iOS delivery is owned
 * by the signed host app via UserNotifications.
 *
 * `open_url` (an `http` link on 127.0.0.1 or localhost) needs CarHost, so this
 * in-process call reports `delivered: false` for it. Use
 * `daemonCall("notifications.local", argsJson)` to have a click open the page.
 */
export function localNotification(argsJson: string): Promise<string>;

// --- Vision OCR (car-vision) ---

/**
 * Apple Vision-framework on-device text recognition.
 *
 * `argsJson` shape:
 * ```jsonc
 * {
 *   "image_path": "/path/to/screen.png",
 *   "fast_path": false,                  // optional; true = .fast vs .accurate
 *   "languages": ["en-US"],              // optional BCP-47 hints
 *   "language_correction": true,         // optional, default true
 *   "minimum_text_height": 0.0           // optional, normalized; floors tiny noise
 * }
 * ```
 *
 * Returns JSON `{available, observations}`. `available` is `false`
 * when the Vision shim wasn't built into this binary (non-macOS or
 * skipped Swift compile); in that case `observations` is an empty
 * array rather than an error.
 */
export function visionOcr(argsJson: string): Promise<string>;

// --- In-process A2A dispatcher (car_a2a) ---

/**
 * Dispatch one A2A v1.0 method against the in-process singleton
 * dispatcher. `method` is the spec method name (`"message/send"`,
 * `"tasks/get"`, etc., or PascalCase aliases like `"SendMessage"`);
 * `paramsJson` is the per-method `params` payload. Returns the
 * JSON-stringified result.
 *
 * Streaming methods (`message/stream`, `tasks/resubscribe`) return
 * a `MethodNotFound` error from the dispatcher's transport-neutral
 * surface. HTTP+SSE is the supported transport for streaming and
 * lives outside this FFI wrapper.
 *
 * Distinct from the daemon's WS A2A surface — both are valid; using
 * both in one process gives you two task stores (task ids are
 * unique per dispatcher).
 */
export function a2ADispatch(rt: CarRuntime, method: string, paramsJson: string): Promise<string>;

// --- Lifecycle-managed agents (car_registry::supervisor) ---

/**
 * List every supervised agent along with its runtime status and the
 * daemon-compatible `manifest_path`, `log_path`, and `stderr_log_path`
 * location metadata. Returns JSON `[ManagedAgent]`.
 *
 * Each row includes `AgentListCollaborationFields`. The local fallback
 * reports that the collaboration daemon is unavailable. Daemon-managed
 * spend fields are typed as `ManagedAgentSpendFields`.
 */
export function agentsList(): Promise<string>;

/**
 * Re-validate every managed agent's `command` against the
 * supervisor's `validate_command` rules — used to surface specs that
 * broke after a system upgrade (Node moved versions, Homebrew pruned
 * a symlink). Returns JSON `[{ id, command, ok, reason? }]`.
 *
 * Pairs with the `interpreter` sugar on `agentsUpsert`: hosts that
 * resolve at upsert can re-resolve when health fires `ok: false`.
 */
export function agentsHealth(): Promise<string>;

/**
 * Add or replace an agent's spec. Persists `~/.car/agents/<id>/manifest.toml` (and the legacy `~/.car/agents.json` only where it already exists).
 * The agent is NOT auto-started — call `agentsStart` (or
 * `auto_start: true` will pick it up on the next boot via the
 * supervisor's `start_all`).
 *
 * `specJson`:
 * ```jsonc
 * {
 *   "id": "trader",                 // filename-safe
 *   "name": "Trader",
 *   "command": "/opt/homebrew/bin/node", // absolute path required
 *   // OR: omit `command` and pass `interpreter: "node" | "python" | ...`
 *   //     and the supervisor resolves the interpreter against $PATH
 *   //     once at upsert and stores the absolute path in `command`.
 *   "args": ["server.js"],
 *   "cwd": "/path/to/project",       // optional
 *   "env": { "K": "V" },             // applied on top of the reduced base env
 *   "restart": "on_failure",         // never | on_failure | always
 *   "max_restarts": 10,
 *   "backoff_secs": 5,
 *   "auto_start": true,              // included by start_all on boot
 *   "method_allowlist": ["mail.accounts", "mail.messages"],
 *                                      // optional; absent = unrestricted
 *   "secrets": ["ANTHROPIC_API_KEY"], // optional; names fetched from CAR's
 *                                      // secret store into the agent's env
 *   "delegate_for": ["human:matt"],   // optional; the people this agent may
 *                                      // answer for on the Lattice (a human
 *                                      // delegate, car-releases#109). The
 *                                      // operator's grant: omit it to revoke
 *   "models": ["provider/model-a"],   // optional; ordered registered model
 *                                      // rows. With no models and no
 *                                      // choose_model, the owner's set default
 *                                      // model serves the agent; omitting
 *                                      // either keeps the stored value
 *   "choose_model": false,            // optional; true asks CAR to choose
 *                                      // (refused beside models)
 *   "host": "this"                    // optional; the one machine the agent
 *                                      // may run on: "this", { id, name? },
 *                                      // or null to unbind; omitting it keeps
 *                                      // the stored binding (car#10034)
 * }
 * ```
 *
 * Returns JSON `ManagedAgent`.
 */
export function agentsUpsert(specJson: string): Promise<string>;

/**
 * Install a contributed-agent `AgentManifest` (Parslee-ai/car#182
 * phase 3). Runs install-time validation against the daemon's
 * default host capability advertisement:
 *
 * - `runtime.car_min_version` must be satisfied by the runtime's
 *   own semver.
 * - Every `capabilities.required[namespace][feature]` must be
 *   advertised by the host. Fail-closed on any miss.
 * - `capabilities.optional` is reported back as `missingOptional`
 *   when the host can't satisfy it — informational, not blocking.
 *
 * For `external_process` manifests with a `command`, the
 * supervisor adopts the agent and returns it. For `pure_data`
 * and `health_url`-only manifests, the manifest is written to
 * `~/.car/agents/<id>/manifest.toml` but no `AgentSpec` is
 * adopted (the supervisor only spawns command-shaped externals
 * in this phase).
 *
 * An agent already installed under the manifest's id is never
 * replaced unasked: the install rejects, changing nothing, naming
 * the installed agent and version. The same version is always
 * rejected as "this version is already installed". To replace it
 * with a different version, add `"upgrade": true` beside the
 * manifest's own top-level keys in `manifestJson` (car#3264).
 *
 * Returns JSON
 * `{report: {missingOptional: [{namespace, feature}]}, agent: ManagedAgent|null, method_allowlist?: string[]}`.
 * `method_allowlist` is the daemon method scope bound to the agent's token,
 * present whenever the manifest declares one (`[]` denies every method);
 * absent means every agent-role method. `shared_secrets`
 * (`[{key, declared_by}]`) names each declared key another installed agent
 * declares too: the new agent is handed the same stored value.
 */
export function agentsInstall(manifestJson: string): Promise<string>;

/**
 * Remove an agent's spec. Stops the running child first if it's up.
 * Idempotent — `{removed: false}` when nothing matched.
 * Returns JSON `{removed: boolean, log_scrub_error?: string}`;
 * `log_scrub_error` is present when the secrets delivered to the agent could
 * not be removed from its log files. Rejects, removing nothing, when that
 * stop is declined (see `agentsStop`).
 */
export function agentsRemove(id: string): Promise<string>;

/**
 * Spawn the agent's child if not already running. No-op when
 * already `Running` or `Starting`. Resets `restart_count`.
 * Returns JSON `ManagedAgent`.
 *
 * On Linux, when this process supervises agents itself (no daemon holds the
 * registry), an agent that runs walled (every agent but CAR's own assistant)
 * is not started: a walled agent needs a helper process of the CAR daemon's
 * own binary, which a Node host cannot provide. Its status becomes `errored`
 * with a reason saying so. Run it under `car-server` instead.
 */
export function agentsStart(id: string): Promise<string>;

/**
 * Stop the agent and prevent the supervisor from respawning it.
 * `signal` is `"term"` (SIGTERM with grace, default) or `"kill"`
 * (SIGKILL immediately). Returns JSON `ManagedAgent`. Rejects with a
 * "stop of agent <id> declined" error when an adopted agent's pid could not
 * be verified as its process (an unreadable start token): it stays running
 * and supervised and keeps its pid file. The token read is transient: retry
 * the stop. If the SIGKILL was withheld, the error says the SIGTERM may
 * already have been sent, and the exit it causes leaves the agent stopped
 * rather than restarted. Windows records no token, so it never declines. When a SIGKILL's exit is not observed
 * in time, the returned agent is stopped but keeps its `pid`.
 */
export function agentsStop(id: string, signal?: string | null): Promise<string>;

/**
 * Stop then start. Equivalent to `agentsStop` followed by
 * `agentsStart`. Returns JSON `ManagedAgent`. Rejects with the declined
 * error, restarting nothing, when the stop is declined.
 */
export function agentsRestart(id: string): Promise<string>;

/**
 * Block until a managed agent reaches one of `targetsJson` (a JSON string array
 * of statuses like `["running"]` or `["stopped","errored"]`, or `["ended"]` for
 * stopped or errored; default `["running"]`) or `timeoutSecs` (default 30)
 * elapses, polling every `pollMs` (default 200). Returns the matching
 * `ManagedAgent` JSON; rejects on timeout or unknown id. A worker's row also
 * carries how it ended: `end_reason` (`finished`, `stopped_by`,
 * `orchestrator_stopped`, `timed_out`, `kept_crashing`,
 * `interrupted_by_restart`, `restart_refused`, `environment_failed`, or
 * `null`), CAR's `end_message`, `last_error`
 * (`{ kind: "exit" | "signal" | "timed_out" | "kept_crashing" | "spawn_failed" |
 * "environment_failed", exit_code?, signal? }` or `null`) and its last structured
 * `report` (or `null`), plus `end_record_error` when the end could not be
 * written to disk and is held in memory. None of them is text the worker wrote.
 */
export function agentsWait(
  id: string,
  targetsJson?: string | null,
  timeoutSecs?: number | null,
  pollMs?: number | null,
): Promise<string>;

/**
 * Read a window of an agent's logs under
 * `~/.car/logs/<id>.{stdout,stderr}.log`.
 *
 * - `n` caps lines per included stream (default 100; `0` ⇒ whole file,
 *   still bounded by the tail byte ceiling below).
 * - `stream` selects `"stdout"`, `"stderr"`, or `"combined"` (default).
 *   Each stream is tailed independently, so a long stale stderr can no
 *   longer bury live stdout (Parslee-ai/car#273).
 * - `offset` pages back: skip this many lines from the end of each
 *   stream before taking the window (`offset = n` ⇒ previous page).
 *   Combined-view paging is not order-preserving — page within a single
 *   stream to scroll back.
 *
 * Each stream is read via a bounded backward seek (at most an 8 MiB
 * tail across its runs), not a whole-file slurp. A stream larger than the
 * ceiling is truncated to its last 8 MiB and `more` is forced `true`.
 *
 * Returns JSON `{ lines: string[], stdout: string[], stderr: string[],
 * stdoutTotal: number, stderrTotal: number, stdoutPath: string,
 * stderrPath: string, more: boolean }`. `lines` keeps the legacy
 * stdout-then-stderr combined view for back-compat. `stdoutTotal` /
 * `stderrTotal` count lines in the scanned tail (exact within the
 * ceiling).
 *
 * Each start of the agent (a run) writes files of its own, and a stream
 * reads as the kept runs one after another, oldest first; `stdoutPath` /
 * `stderrPath` name the newest finished run's redacted file, never a
 * running run's raw file. Secret values delivered to the
 * agent are replaced with `[redacted]`: in memory for the run still
 * writing, and in the redacted file each finished run leaves. A stream's
 * first page (`offset` 0) can end with extra lines starting `[car: `
 * naming what is not shown: a run's files withheld because no daemon could
 * vouch that it held the values to redact them, a run an earlier daemon
 * left that is not yet recovered, or an adopted run whose values this
 * daemon does not hold. These lines are on top of `n`, are not counted in
 * `stdoutTotal`/`stderrTotal`, and in `lines` they end the stdout part, so
 * they can sit in the middle of the combined list. Not redacted: a value in
 * a form no text match finds (car#3637).
 */
export function agentsTailLog(id: string, n?: number | null, stream?: string | null, offset?: number | null): Promise<string>;

// --- External-agent detection (car-external-agents) ---
//
// Phase 1 of docs/proposals/external-agent-detection.md — discover
// installed agentic CLIs (Claude Code, Codex, Gemini) and report
// version + auth-kind heuristic. Per-task invocation lands in Phase 2
// alongside `agents.invoke_external`. Wire shape:
//
//   {
//     "id": "claude-code" | "codex" | "gemini" | "grok" | "mini-swe-agent",
//     "displayName": "Claude Code" | ...,
//     "binaryPath": "/usr/local/bin/claude",
//     "version": "1.0.51" | null,
//     "authKind": "subscription" | "api_key" | "unknown" | "unauthenticated",
//     "capabilities": { toolUse, mcp, hooks, sessions, streaming },
//     "detectedAt": <unix-secs>
//   }

/**
 * Cached snapshot of installed external agents. First call triggers
 * a detection pass; subsequent calls return the cached list. Pass
 * `includeHealth: true` to also populate each spec's `health` field
 * via the tool's auth-status command — slower (one subprocess
 * spawn per detected adapter) but gives a one-stop "what's
 * installed AND ready to use" answer. Returns JSON
 * `[ExternalAgentSpec]` (empty array when nothing installed).
 *
 * `ExternalAgentSpec.execution` (car#746) is the authoritative answer to
 * "can this binary run at all":
 *     { state: "runnable" }
 *   | { state: "unusable", reason: string, checked_at: number }
 * Written by detection, never revised by a health refresh. `health`
 * answers a different question (is it authenticated) and is owned by
 * refreshers that may rewrite it. Prefer `execution` over
 * `health.status === "not_executable"`, which is still emitted for one
 * compatibility window. An absent `execution` reads as "runnable".
 *
 * `ExternalAgentSpec.health` shape (when populated):
 *   { id, status, details, reason?, checked_at }
 *   status: "ready" | "not_configured" | "expired" | "network_error"
 *         | "not_executable" | "unknown"
 *
 * `health` is also populated **without** `includeHealth` in one case:
 * when detection finds the binary but proves it cannot be executed,
 * the spec comes back with `status: "not_executable"` and a `reason`
 * naming the path. Do not invoke a spec in that state — it will be
 * killed at exec. Typical cause on macOS is Gatekeeper quarantine on
 * a binary installed outside the App Store.
 *
 * The `auth_kind` field is **deprecated** (Phase 2 stage 1) — modern
 * builds keep credentials in OS keystores so the heuristic falls
 * through to "unknown" for the most common installs. Prefer `health`.
 */
export function agentsListExternal(
  includeHealth?: boolean | null,
): Promise<string>;

/**
 * Force re-detection of installed external agents. Updates the
 * presence cache and returns the new snapshot. Pass
 * `includeHealth: true` to also run ground-truth health checks
 * (force-refreshing the per-tool 30s TTL cache). Returns JSON
 * `[ExternalAgentSpec]`.
 */
export function agentsDetectExternal(
  includeHealth?: boolean | null,
): Promise<string>;

/**
 * Ground-truth health check via each tool's own auth-status command
 * (`claude auth status`, `codex login status`). Replaces the Phase 1
 * credential-file shape heuristic as the primary signal for "is this
 * tool ready to invoke." Pass an `id` to check one adapter; omit it
 * to check every detected adapter. `force: true` bypasses the 30s
 * per-tool TTL cache.
 *
 * Wire shape: `[ExternalAgentHealth]` (when `id` omitted) or
 * `ExternalAgentHealth` (when `id` supplied), where:
 *
 *   {
 *     "id": "claude-code" | "codex" | "gemini" | "grok" | "mini-swe-agent",
 *     "status": "ready" | "not_configured" | "expired" |
 *               "network_error" | "not_executable" | "unknown",
 *     "details": <tool-specific JSON object>,
 *     "reason": <human-readable string when not Ready>,
 *     "checked_at": <unix-secs>
 *   }
 *
 * `not_executable` is set by *detection*, not by an auth-status
 * command — a binary the OS won't run can't report its own auth
 * state. It means the install is broken, not that the user is signed
 * out, so don't prompt for a login flow.
 */
export function agentsHealthExternal(
  id?: string | null,
  force?: boolean | null,
): Promise<string>;

/**
 * Per-task invocation of an external CLI agent (Phase 2 stage 3).
 * `id` selects the adapter (`"claude-code"`, `"codex"`,
 * `"gemini"`, `"grok"`, `"mini-swe-agent"`). `"grok"` runs Grok Build over
 * the Agent Client Protocol through the daemon's `car acp run`, so each
 * command it asks to run goes to the person in CarHost and on the phone; it
 * takes no `model`, `mcp_tools` or `isolate_network`, and is never chosen
 * when no engine is named. `"mini-swe-agent"` is a measurement
 * baseline for `car coder-ab`, not a production engine: it must be named
 * explicitly (unnamed coder engine resolution never selects it), it has no
 * default backbone of its own so an invocation with no `model` is refused,
 * and its model ids are litellm ids needing the provider prefix
 * (`openai/gpt-5.5`). `task` is the prompt. `optionsJson`
 * is a JSON-encoded `InvokeOptions` — pass `"{}"` or `null` to accept
 * defaults.
 *
 * `InvokeOptions` shape:
 *
 *   {
 *     "cwd"?: string,                  // working directory
 *     "allowed_tools"?: string[],      // tool allowlist; [] denies all
 *     "max_turns"?: number,            // turn cap
 *     "isolate_network"?: boolean,     // no web, browser, connectors, MCP; shell offline
 *     "isolate_config"?: boolean,      // none of the user's CLI config (MCP, plugins,
 *                                      // connectors, memory); keeps the web. Codex only
 *     "api_key_credential"?: boolean,  // authenticate with an API key, not the CLI's
 *                                      // login; default false strips provider keys
 *     "timeout_secs"?: number,         // hard deadline (default 300s)
 *     "mcp_endpoint"?: string,         // MCP server URL passed via
 *                                      // --mcp-config; daemon callers
 *                                      // auto-fill from car-server's
 *                                      // bound /mcp URL. "" opts out.
 *     "mcp_bearer"?: string,           // your own bearer token for that
 *                                      // endpoint, sent as Authorization:
 *                                      // Bearer (never echoed back). The
 *                                      // daemon's own endpoint gets a
 *                                      // minted run credential instead.
 *     "mcp_tools"?: string[],          // daemon's agents.invoke_external
 *                                      // only: scope the minted run
 *                                      // credential to these MCP tools
 *                                      // (car#4113). Ignored in-process.
 *     "conversation_id"?: string,      // daemon's agents.invoke_external,
 *                                      // host + stream only: continue one
 *                                      // Claude Code session per chat.
 *                                      // Ignored in-process.
 *     "resume_task"?: string,          // daemon only: the request sent in
 *                                      // place of the task on a resume.
 *     "fresh_session"?: boolean,       // daemon only (host + stream): clear
 *                                      // any saved Claude Code session for
 *                                      // this chat before starting; cannot be
 *                                      // combined with resume_task.
 *     "attachments"?: [               // images attached to the prompt
 *       { "path": string,             // abs path on the daemon's fs
 *         "media_type"?: string }     // advisory; the runner derives
 *     ]                               // the real type from content
 *   }
 *
 * `attachments` are image files the runner hands to the CLI in its
 * native form: Claude Code reads + inlines a base64 image block on
 * stdin, Codex passes each via `--image`, Gemini references it with
 * `@path`. Paths must be readable by the daemon process. The runner
 * caps reads at 32 MB and (on the read/stage paths) verifies the bytes
 * are a real image by magic signature, deriving `media_type` from
 * content — non-image / oversized / unreadable paths are skipped, so a
 * file that isn't an image is never inlined. Adapters whose CLI lacks
 * image input ignore them.
 *
 * Returns JSON `InvokeResult`:
 *
 *   {
 *     "answer": string,                // final agent response
 *     "session_id"?: string,
 *     "cli_version"?: string,          // version of the CLI that ran, when it said
 *     "api_key_source"?: string,       // credential Claude Code used: "none" = its login, else the key's name
 *     "credential"?: string,           // what CAR selected: "login", "api_key" or "cloud"
 *     "turns": number,
 *     "tool_calls": number,            // tool_use blocks observed
 *     "duration_ms": number,
 *     "total_cost_usd"?: number,       // would-be API cost (subscription users don't pay)
 *     "dropped_attachments"?: number,  // images dropped (unreadable/oversized/not an image); omitted when 0
 *     "policy_gated": boolean,         // CAR attached its policy hook to the run
 *     "policy_decisions"?: Array<{     // each call the hook refused or asked about; omitted when none
 *       "verdict": "deny" | "ask",     // either way the call did not run
 *       "tool": string,                // the CLI's own tool name, such as "Bash"
 *       "reason": string,              // what the hook told the CLI, naming the rule
 *       "tool_use_id"?: string
 *     }>,
 *     "policy_decisions_unreadable"?: number, // record lines that could not be read; omitted when 0
 *     "is_error": boolean,
 *     "error"?: string
 *   }
 *
 * When `.car/policies/` (or the operator's `~/.car/policies/`) holds rules
 * for the run's `cwd`, a Claude Code or Codex run gets the first `car` on
 * `PATH` as its `PreToolUse` hook (`car policy-check-hook`), which decides each of its
 * tool calls; `policy_gated: true` says the hook was attached, not that that
 * `car` is new enough to check anything. When such policies apply and no
 * `car` CLI is on `PATH`, the call rejects instead of running unchecked. A
 * mini-swe-agent run is checked the same way through an environment class
 * CAR writes for the run, and an Antigravity run through CAR's Antigravity
 * plugin when it is installed and enabled. On Unix, a Gemini CLI 0.72.0+ run
 * gets a per-run `BeforeTool` hook when the selected `car` executable passes
 * CAR's policy-hook enforcement probe; older Gemini versions, unsupported
 * `car` executables, Windows, and runs with no policies run unchecked
 * (`policy_gated: false`). Every call that hook refuses or asks about is listed
 * in `policy_decisions`, in the order it decided them (car#8199, car#9980,
 * car#10182).
 *
 * Cost note: each invocation burns subscription quota. The runner
 * doesn't gate cost; callers are responsible for rate limiting.
 */
export function agentsInvokeExternal(
  id: string,
  task: string,
  optionsJson?: string | null,
): Promise<string>;

// --- A2UI surface store (car-a2ui) ---
//
// NOTE: Rust source names these `a2_ui_*` (extra underscore before
// `ui`) so napi-rs's heck casing converter produces `a2Ui*` *by
// construction* — matching the declarations below. Earlier
// `a2ui_*` Rust names also happened to camelCase to `a2Ui*` because
// heck split at the digit→letter boundary, but that was accidental
// drift; Parslee-ai/car#177 made it deliberate.

/**
 * Process-singleton in-process A2UI v0.9.1 surface store. Wire shapes
 * match the daemon's WebSocket `a2ui.*` methods exactly, so a host
 * can move between transports without reshaping payloads.
 *
 * Embedded callers share one store across all calls in the process.
 * Daemon-shared state (across processes) flows over the WebSocket
 * surface — these functions do NOT proxy to the daemon.
 *
 * Returns JSON `A2uiCapabilities` (version, mimeType, catalogs,
 * components, limits).
 */
export function a2UiCapabilities(): string;

/**
 * Apply a single A2UI envelope (`createSurface` | `updateComponents`
 * | `updateDataModel` | `deleteSurface`). `envelopeJson` is the
 * direct envelope shape (one message field set). Returns JSON
 * `A2uiApplyResult` `{surfaceId, deleted, surface?}`.
 */
export function a2UiApply(envelopeJson: string): Promise<string>;

/**
 * Extract A2UI envelopes from a carrier payload (`{a2ui: {...}}`,
 * A2A `DataPart`, artifact `parts`, etc.) and apply each in order.
 * Owner is auto-extracted from A2A `taskId`/`contextId` shapes.
 * Returns JSON `{applied: [A2uiApplyResult]}`.
 */
export function a2UiIngest(payloadJson: string): Promise<string>;

/**
 * List all live A2UI surfaces in the in-process store. Returns
 * JSON `[A2uiSurface]`.
 */
export function a2UiSurfaces(): Promise<string>;

/**
 * Fetch a surface by id. Returns JSON `A2uiSurface` or `null` if
 * the surface doesn't exist.
 */
export function a2UiGet(surfaceId: string): Promise<string>;

/**
 * Reap surfaces older than `limits.maxSurfaceAgeSecs`. Returns JSON
 * `{removed: [surfaceId]}` — empty array when nothing was due.
 */
export function a2UiReap(): Promise<string>;

/**
 * Submit an A2UI user action (e.g. button click) back to the action
 * handler. `actionJson` is the action payload. Returns JSON
 * `{accepted: boolean, result?: any}`.
 */
export function a2UiAction(actionJson: string): Promise<string>;

/**
 * Validate a JSON payload against the store's size limits. Returns
 * JSON `null` on success; rejects with a limit-exceeded error
 * message otherwise.
 */
export function a2UiValidatePayload(valueJson: string): string;

/** Read the daemon-compiled session brief; absent or stale output is refused. */
export function agentsSessionBrief(id: string): Promise<string>;

/**
 * Extract strictly validated, freshly projected `BrowserElementRecord` entries
 * from a `browserRun` trace JSON string, parsed `BrowserRunTrace`, single
 * `observe` `BrowserRunStep`, `BrowserObserveData`, `BrowserObserveToolResult`,
 * or element array. For a trace, inspects only the latest `observe` step: if
 * that latest observation failed or omitted `elements`, returns `[]` instead
 * of falling back to stale element IDs from an earlier observation.
 */
export function observedElements(source: BrowserObserveSource): BrowserElementRecord[];

/**
 * Find every observed element matching `query` (`role`, `name`, `exact`,
 * `interactable`) without parsing summary text.
 */
export function findBrowserElements(
  source: BrowserObserveSource,
  query?: BrowserElementQuery,
): BrowserElementRecord[];

/**
 * Find the first observed element matching `query` (`role`, `name`, `exact`,
 * `interactable`) without parsing summary text.
 */
export function findBrowserElement(
  source: BrowserObserveSource,
  query?: BrowserElementQuery,
): BrowserElementRecord | undefined;
