"""Common Agent Runtime — Python type stubs.

Most methods that return structured data return a JSON-encoded string;
the caller is expected to ``json.loads`` the result. This keeps the FFI
surface stable across binding and protocol changes.

Collaboration summaries accept ``view: "members_and_asks"`` in params_json.
This additive view returns full member activity and open asks, with opaque
next/cursor pages and explicit omitted-item counts. Existing compact output is unchanged.

Daemon-only
====================

Every method talks to the singleton car-server daemon over WebSocket
JSON-RPC. There is no embedded-engine fallback (the v0.7.x
``CAR_FFI_MODE=embedded`` knob is retired). Start ``car-server`` before
using the bindings.

The following methods are **not exposed in the FFI bindings** and raise
``RuntimeError`` / ``NotImplementedError`` — connect to the daemon's
WebSocket directly for the equivalent flow (see
``docs/websocket-protocol.md``):

- ``execute_proposal`` — superseded by ``CarRuntime.submit_proposal``
  + ``register_tool_handler`` (Parslee-ai/car-releases#38). The
  per-call handler shape is daemon-only; the persistent handler
  shape is now wired in PyO3 and matches NAPI's ``submitProposal``.
- ``infer_stream``, ``dispatch_voice_turn`` — daemon streams events over
  WS notifications
- ``open_session``, ``close_session``, ``register_policy(session_id=...)``
  — use ``session.policy.open`` / ``session.policy.close`` JSON-RPC methods
- ``state_snapshot``, ``state_keys`` — daemon-side endpoints pending

  (``register_model`` was re-exposed in Parslee-ai/car-releases#39
  — now proxies to the daemon's ``models.register`` JSON-RPC.
  See its docstring for the visibility caveat.)

  Stale entry kept for back-compat reference:
- ``register_model_legacy_stub`` — daemon owns models_dir /
  models.json

Many methods accept a ``model_context_window`` parameter to size the
context-assembly budget — pass the model's full context window (e.g.
``200_000`` for Claude Opus) and the daemon will reserve room for the
response and use a calibrated fraction for the input context.

Daemon URL override: ``CAR_DAEMON_URL=ws://...`` (default
``ws://127.0.0.1:9100``).
"""

import sys
from types import ModuleType
from typing import Any, Callable, Dict, List, Literal, NoReturn, Optional, Pattern, Sequence, TypedDict, Union, overload
import sys

if sys.version_info >= (3, 11):
    from typing import NotRequired
else:
    from typing_extensions import NotRequired

if sys.version_info >= (3, 11):
    from typing import NotRequired
else:
    from typing_extensions import NotRequired

# Importable, versioned agent-loop helper: ``import car_runtime.agent_loop``.
# Its ``run_agent`` outcome includes ``run_id: str | None``; pass a non-null id
# directly to ``CarRuntime.runs_get_trace`` to retrieve that run's records.
agent_loop: ModuleType


# ---------------------------------------------------------------------------
# Generic daemon bridge
# ---------------------------------------------------------------------------

class DaemonRpcError(Exception):
    """Structured error returned by the daemon for a JSON-RPC call."""

    code: int
    message: str
    data: Any


class SpendRefusedError(DaemonRpcError):
    """The daemon refused a model call on spend before anything reached a
    provider (JSON-RPC code ``-32018``; ``docs/proposals/spend-caps.md``,
    "The refusal"). Raised by ``infer``, ``infer_stream`` (before the stream
    opens) or whichever method's model call was refused; every other daemon
    error stays a plain :class:`DaemonRpcError`.

    ``message`` is the text the agent reads: ``budget reached until 3:00 PM
    EDT`` (or ``... until 12:00 AM EST on Dec 1`` on a later local date),
    ``price unknown for <model>; this agent has a spend cap``, or ``spend
    could not be recorded``. ``reason``, ``cap``, ``resets_at`` and ``zone``
    are copied out of ``data`` (``None`` when the refusal did not carry
    them); ``data`` itself is unchanged and also carries ``holding`` and
    ``spent_usd`` (budget) or ``model`` (price unknown, unpriced call in
    flight). The agent process is
    never stopped or paused: the next call after the period resets goes
    through by itself. Only model calls made through CAR are refused this
    way."""

    code: Literal[-32018]
    reason: Optional[Literal["budget_reached", "price_unknown", "unpriced_call_in_flight", "spend_unrecordable"]]
    cap: Optional[Union["SpendCap", Literal["shared"]]]
    """The cap reached (``budget_reached`` only); ``"shared"`` below a worker
    tree's root."""
    resets_at: Optional[str]
    """RFC 3339 instant the refusing period rolls over (``budget_reached`` only)."""
    zone: Optional[str]
    """The server's IANA zone (``budget_reached`` only)."""


class TerminalToolError(Exception):
    """A tool callback failure that cannot recover by retrying.

    CAR aborts and rolls back the current proposal, marks its failed action
    terminal, and rejects later proposals on the same daemon session until a
    host clears the halt or the client reconnects.
    """


# ---------------------------------------------------------------------------
# Spend (``spend.costs`` / ``spend.status``; reached through the generated
# ``spend_costs`` / ``spend_status`` wrappers)
# ---------------------------------------------------------------------------

class SpendCostsRow(TypedDict):
    """One key's row of ``spend.costs``. Dollars are rounded up to the cent;
    the counts are this month's. Only model calls made through CAR are
    counted."""

    agent: str
    """The key's full id: ``agent:<id>``, ``worker:wk_...``,
    ``label:<orchestrator>/label-<key>``, ``operator``, ``car:<purpose>``,
    ``declarative:<id>``, ``credential:<id>``."""
    kind: Literal["agent", "worker", "label", "operator", "car", "declarative", "credential"]
    today_usd: float
    last_7_days_usd: float
    this_month_usd: float
    """The open month period: the same figure the key's own page shows."""
    calls: int
    tokens_in: int
    tokens_out: int
    cost_not_reported_calls: int
    """Calls nobody could price, plus calls to a local model."""
    capped: bool
    """``True`` for a key with a declared ``[spend]`` cap (an agent's
    installed bundle)."""
    at_budget: Optional["SpendAtBudget"]
    """The cap this key is at right now, or ``None`` while it is under every
    cap (or uncapped)."""


class SpendCostsTotal(TypedDict):
    """Every row summed except ``label`` rows, whose workers' calls are
    already counted."""

    today_usd: float
    last_7_days_usd: float
    this_month_usd: float


class SpendCostsPrices(TypedDict):
    """All ``None``/empty until the price refresh arrives."""

    refreshed_at: Optional[str]
    last_refresh_error: Optional[str]
    stale: List[str]


class SpendCostsMeter(TypedDict):
    healthy: bool
    last_error: Optional[str]
    clock: Literal["synchronized", "held_until_synchronized", "adopted_unsynchronized"]
    zone_source: Literal["TZ", "system", "utc_fallback"]
    prices: SpendCostsPrices


class SpendCostsResult(TypedDict):
    """Result of ``spend.costs`` (``json.loads(runtime.spend_costs("{}"))``):
    the CAR-wide cost view over the one spend meter. Refused (``-32003``
    ``car_wide_not_allowed``) to an agent-bound or credential session."""

    zone: str
    """The server's IANA zone the periods are computed in."""
    rows: List[SpendCostsRow]
    total: SpendCostsTotal
    at_budget: List["SpendCostsAtBudget"]
    """Every key at a cap right now; ``[]`` when none is."""
    meter: SpendCostsMeter


class SpendCap(TypedDict):
    """One declared spend cap: US dollars per rolling calendar period in the
    server's zone."""

    usd: float
    """As declared in the bundle (``2``, not ``2.0``)."""
    per: Literal["hour", "day", "month"]


class SpendAtBudget(TypedDict):
    """Why a principal is "at budget": the cap that was reached, who holds it
    (``agent``; worker trees add ``orchestrator``, ``name``, ``label
    <key>=<value>`` in workers PR 5), and when the refusing period rolls
    over."""

    cap: SpendCap
    holding: str
    resets_at: str
    """RFC 3339, in the server's zone."""
    zone: str
    """The server's IANA zone, e.g. ``America/New_York``."""


class SpendCostsAtBudget(SpendAtBudget):
    """A ``spend.costs`` result ``at_budget`` entry: :class:`SpendAtBudget`
    plus the key's full meter id."""

    agent: str
    """``agent:<id>``, or another full meter key."""


class SpendPeriodStatus(TypedDict):
    """One period of ``spend.status``. ``spent_usd`` is rounded up to the
    cent from micro-dollars; ``left_usd`` is ``max(0, cap - spent)`` rounded
    down to the cent. ``cap_usd`` and ``left_usd`` are ``None`` for a period
    with no declared cap."""

    start: str
    """RFC 3339 start of the open period, in the server's zone."""
    resets_at: str
    """RFC 3339 instant the period rolls over."""
    spent_usd: float
    calls: int
    unpriced_calls: int
    """Calls nobody could price, plus calls to a local model."""
    refused_calls: int
    """Model calls refused on spend (``-32018``) in this period."""
    cap_usd: Optional[float]
    left_usd: Optional[float]
    at_budget: bool


# One ``agents.install`` that changed an agent's caps
# (``<CAR_HOME>/spend/agents/<id>.history.jsonl``). Functional syntax because
# the wire key ``from`` is a Python keyword. ``version`` (the installed bundle
# version that declared ``to``) is absent when the bundle had none; ``by`` is
# who installed it (``owner``, the host token, until sign-in names the
# person); ``at`` is RFC 3339 UTC; every key but ``version`` is always present.
SpendCapHistoryEntry = TypedDict(
    "SpendCapHistoryEntry",
    {"at": str, "version": str, "by": str, "from": List[SpendCap], "to": List[SpendCap]},
    total=False,
)


class SpendMeterHealth(TypedDict):
    """The spend meter's own health, as ``spend.status["meter"]`` and
    ``heal.status["spend_meter"]`` report it."""

    healthy: bool
    last_error: Optional[str]
    clock: Literal["synchronized", "held_until_synchronized", "adopted_unsynchronized"]
    zone: str
    zone_source: Literal["TZ", "system", "utc_fallback"]


class SpendStatusParams(TypedDict, total=False):
    """Params of ``spend.status`` (``runtime.spend_status(json.dumps({"agent":
    "invoice-bot"}))``). A host or operator session must name the agent; a
    session bound to a supervised agent (or a credential session) may omit
    it, or name itself. Naming another agent is refused ``-32003`` with
    ``data["reason"] == "not_your_agent"`` and recorded in that agent's
    refusal rows.

    The same optional ``agent`` (a bare agent id or a full meter key such as
    ``agent:<id>``, ``operator``, ``car:<purpose>``, ``worker:<handle>``,
    ``declarative:<id>``, ``credential:<id>``) is accepted by
    ``events.query`` and ``events.cost_by_agent``: with it, both read that
    principal's durable call ledger (``inference_metered`` and
    ``model_call_refused`` rows) instead of the connection's in-memory log,
    under the same visibility rule. An outside credential's session names
    itself by its agent id or by ``credential:<id>``, the key its own model
    calls are billed to. Without it they behave as before."""

    agent: str


class SpendStatusResult(TypedDict):
    """Result of ``spend.status`` (``json.loads(runtime.spend_status(...))``):
    one principal's spend against its declared caps, computed by the meter
    from the same ledger rows ``spend.costs`` sums. Only model calls made
    through CAR are counted."""

    agent: str
    """The bare agent id."""
    zone: str
    """The server's IANA zone the periods are computed in."""
    zone_label: str
    """The zone's current abbreviation, e.g. ``EDT``."""
    capped: bool
    """``True`` when the agent's installed bundle declares ``[spend]`` caps."""
    periods: Dict[Literal["hour", "day", "month"], SpendPeriodStatus]
    declared: List[SpendCap]
    """The caps as declared, in bundle order; ``[]`` when uncapped."""
    at_budget: Optional[SpendAtBudget]
    """The cap currently refusing calls, or ``None``."""
    caps_from_version: Optional[str]
    """The installed bundle version the caps came from; ``None`` when
    uncapped."""
    cap_history: List[SpendCapHistoryEntry]
    """Every install that changed the caps, oldest first."""
    meter: SpendMeterHealth


class ManagedAgentSpendFields(TypedDict, total=False):
    """The three additive ``agents.list`` row fields (:func:`agents_list` /
    ``runtime.agents_list("{}")``, each row of the returned ``ManagedAgent``
    list): ``spend_caps`` is the installed bundle's ``[spend]`` caps as
    declared (``[]`` = no cap), ``budget`` is ``"uncapped"``, ``"under"`` or
    ``"at_budget"``, and ``at_budget`` is present only while ``budget`` is
    ``"at_budget"``. ``status`` keeps its existing variants: a refusal never
    stops, pauses or restarts the agent."""

    spend_caps: List[SpendCap]
    budget: Literal["uncapped", "under", "at_budget"]
    at_budget: SpendAtBudget


ModelFallbackRecord = TypedDict(
    "ModelFallbackRecord",
    {
        "record": Literal["model_fallback"],
        "at": str,
        "agent": str,
        "from": str,
        "to": str,
        "reason": str,
    },
)
"""The ``model_fallback`` record of a run's trace (``runs.get_trace``): a
model call by an agent that declares its models moved from the declared model
``from`` to the next one, ``to``, because ``from`` failed (car#3401). ``at``
is RFC 3339. The run continues on ``to``."""


class AgentListCollaborationFields(TypedDict):
    """Collaboration invite eligibility for each ``agents.list`` row."""

    collaborates: bool
    why_not: Optional[str]


class ModelCallRefusedRecord(TypedDict, total=False):
    """The ``model_call_refused`` record of a run's trace
    (``runs.get_trace``): one model call the spend gate refused (``-32018``)
    in a run that then continued. The run is not marked failed. ``record``,
    ``at``, ``model``, ``reason`` and ``message`` are always present;
    ``cap``, ``spent_usd``, ``resets_at`` and ``zone`` travel with
    ``reason == "budget_reached"`` only."""

    record: Literal["model_call_refused"]
    at: str
    """RFC 3339."""
    model: str
    reason: Literal["budget_reached", "price_unknown", "unpriced_call_in_flight", "spend_unrecordable"]
    message: str
    """The refusal's ``error.message``, e.g. ``budget reached until 3:00 PM
    EDT``."""
    cap: SpendCap
    spent_usd: float
    resets_at: str
    zone: str


class SpendChangedEvent(TypedDict):
    """Payload of the ``spend.changed`` host event (``host.event`` with
    ``kind == "spend.changed"`` and ``agent_id`` set to the bare agent id,
    delivered on ``host.subscribe``). Published when a principal enters "at
    budget" (on the refusal) and again when the minute tick clears it after
    the period resets."""

    agent: str
    """The principal's full meter key, e.g. ``agent:<id>``."""
    at_budget: Optional[SpendAtBudget]
    periods: Optional[Dict[Literal["hour", "day", "month"], SpendPeriodStatus]]
    """``None`` only when the meter could not be read at publish time."""


class ScheduledRunRefusedEvent(TypedDict):
    """Payload of the ``agent.scheduled_run_refused`` host event
    (``host.event`` with ``kind == "agent.scheduled_run_refused"`` and
    ``agent_id`` set to the declarative agent's id, delivered on
    ``host.subscribe``). Published when the daemon refuses a scheduled run
    (``declagents.invoke`` with ``trigger: "schedule"``) for want of host
    authority, as on a daemon with no host token installed. The launch also
    records the time ``failed`` with the same reason."""

    scheduled_for: Optional[str]
    """The scheduled time the launch asked for (RFC 3339), or ``None`` when
    it named none."""
    reason: str
    """The refusal, e.g. ``this operation requires the host-management role
    (…; cause: …)``."""


# ---------------------------------------------------------------------------
# Collaborations (``collab.*``; reached through the generated ``collab_*``
# wrappers, which return JSON strings)
# ---------------------------------------------------------------------------

CollabSendStatus = Literal["delivered", "queued", "unconfirmed", "refused"]
"""Where a ``collab.message`` send stands. Exactly these four.
``delivered`` and ``refused`` never change; a ``queued`` or ``unconfirmed``
send whose status or reason changes later (to ``delivered``, to ``refused``,
or from one held reason to another) comes back as a ``CollabDeliveryUpdate``."""

CollabSendReason = Literal[
    "not_on_car", "recipient_offline", "parslee_unreachable", "signed_out", "awaiting_key", "holders_unknown", "sending", "directory_unreadable", "parslee_busy",
    "ambiguous_name", "not_in_org", "secret_detected", "too_large", "rate_limited", "conversations_unavailable", "duplicate", "invalid_options", "invalid_surface", "same_owner", "personal_context", "not_bound", "not_signed_in", "account_changed", "org_required", "undeliverable", "parslee_refused", "not_saved", "directory_unavailable", "needs_resend", "not_reachable", "not_member", "not_in_thread", "audience_changed", "vote_changed",
    "no_receipt",
]
"""Why a send stands where it does (``None`` exactly when ``delivered``).
A closed list: reasons are only ever added, never renamed or reused. Queued:
not_on_car, recipient_offline, parslee_unreachable, signed_out, awaiting_key, holders_unknown, sending,
directory_unreadable, parslee_busy. Unconfirmed: no_receipt.
Every other reason is refused. ``needs_resend`` is a refused send that is
kept: call ``collab.message`` again with the same ``client_id`` to send it
again."""


# For a person's room post or a direct message with direct_expected_account,
# echo the draft's collab.list account as
# expected_account. An account_changed refusal covers this call only.
class CollabSendResult(TypedDict):
    """The answer of ``collab.message``."""

    status: CollabSendStatus
    reason: Optional[CollabSendReason]
    sentence: str
    """One sentence, safe to show a person as it is: no ids, tokens or
    secrets."""
    client_id: str
    """The caller's id for this send: the ``client_id`` given, or a UUID
    minted for it. ``collab.message`` again with it returns this send's
    current state (that is how a retry works); it never sends twice."""
    message_id: Optional[str]
    """The backend's id for the message; ``None`` when nothing was kept.
    A collaboration post sent with ``surface`` that went without it (a
    member's CAR can't read surface records yet) also carries
    ``surface_sentence``, saying so; the body was posted."""
    surface_sentence: NotRequired[str]
    offline_sessions: NotRequired[List[str]]
    """Local sessions addressed by the post that CAR knows are offline."""
    members: NotRequired[List[Dict[str, Any]]]
    """Current joined rows on an initial ``audience_changed`` refusal.
    CAR checks membership at every new seal and before retrying saved
    bytes. Later refusals omit these rows and stop retries. An earlier
    attempt may have arrived even if the sender cannot see it.
    Ask the original members whether it arrived."""
    part: NotRequired[Literal["body", "attachment", "attachment_name"]]
    """On a refusal by the content check (``secret_detected``,
    ``too_large``): the part refused, ``body``, ``attachment`` (its contents
    or size) or ``attachment_name``."""


class CollabDeliveryUpdate(TypedDict):
    """A later change to a send the caller made, in ``collab.read``'s
    ``delivery_updates``."""

    type: Literal["delivery_update"]
    client_id: str
    message_id: Optional[str]
    status: CollabSendStatus
    reason: Optional[CollabSendReason]
    sentence: str


CollabNoticeKind = Literal["history_failed", "unexplained_member", "checkpoint_conflict"]
"""A membership warning raised to every member of a conversation."""


CollabNotice = TypedDict(
    "CollabNotice",
    {
        "type": Literal["notice"],
        "kind": CollabNoticeKind,
        "with": str,
        "sentence": str,
        "at_ms": int,
    },
)
"""A membership warning, in ``collab.read``'s ``notices`` and in
``collab.conversation``. ``with`` names who the conversation is with, as
``collab.who`` does."""

CollabInviteNotSentNotice = TypedDict(
    "CollabInviteNotSentNotice",
    {
        "type": Literal["notice"],
        "kind": Literal["invite_not_sent"],
        "collaboration": str,
        "person": str,
        "account": Optional[str],
        "reason": Optional[str],
        "sentence": str,
        "at_ms": int,
    },
)
"""Raised only to the person who started a collaboration when someone named
in ``collab.start``'s ``members`` couldn't be invited, in ``collab.read``'s
``notices``. ``reason`` is Parslee's refusal as a sentence."""

CollabStartFieldNotSetNotice = TypedDict(
    "CollabStartFieldNotSetNotice",
    {
        "type": Literal["notice"],
        "kind": Literal["title_not_set", "purpose_not_set"],
        "collaboration": str,
        "reason": Optional[str],
        "sentence": str,
        "at_ms": int,
    },
)
"""Raised only to the person who started a collaboration when the ``title``
or ``purpose`` given to ``collab.start`` couldn't be saved, in
``collab.read``'s ``notices``."""

CollabInviteStatus = Literal["invited", "already_invited", "already_member", "added", "failed", "unknown"]
"""What ``collab.invite`` decided happened to the invitee, decided once from
who the collaboration's signed membership history says is in it after the
write. Exactly these six; decide from ``status``, never from ``sentence``.
``invited``: this call invited them. ``already_invited``: invited before and
not yet in it; no second invitation is sent. ``already_member``: already in
it. ``added``: this call added them directly (one of your sessions, or your
assistant). ``failed``: nothing was invited, and ``reason`` says why.
``unknown``: Parslee took the write but who is in it can't be established,
and ``reason`` says why."""


class _CollabInviteResultBase(TypedDict):
    collaboration: str
    status: CollabInviteStatus
    sentence: str


class CollabInviteResult(_CollabInviteResultBase, total=False):
    """The answer of ``collab.invite`` (``collab_invite`` returns it as a JSON
    string). ``collaboration`` is the handle. ``reason`` is present exactly
    when ``status`` is ``failed`` (why nothing was invited) or ``unknown``
    (why the result can't be told), as a sentence. ``carried_names`` is
    present when the session added already had a name CAR posted into the
    collaboration: one row per post, ``{collaboration: {id, title}, status,
    member, sentence}``, a send result with ``was`` when it was posted (the
    same rows as ``collab.rename``'s ``other_collaborations``)."""

    reason: str
    carried_names: List[Dict[str, Any]]


CollabDeparture = TypedDict(
    "CollabDeparture",
    {
        "type": Literal["departure"],
        "with": str,
        "person": str,
        "account": str,
        "agents": List[str],
        "sentence": str,
        "at_ms": int,
    },
)
"""A person left the organization, in ``collab.read``'s ``notices`` and in
``collab.conversation``, shown once per reader. ``person`` names who left as
``collab.who`` does, ``account`` is their account, and ``agents`` the
accounts of their assistants that ended with them."""

class CollabSessionLifecycle(TypedDict, total=False):
    """Session-member fields in collab.list JSON; absent ended means False.

    Ended seats remain members. has_open_ask keeps them in the default list.
    Presence alone never establishes that a session ended.
    """
    ended: bool
    has_open_ask: bool

class CollabUnfinishedEndLeft(TypedDict):
    notices: List[str]
    detachments: List[str]

class CollabUnfinishedEnd(TypedDict, total=False):
    """One of the host client's ``collab.list`` ``unfinished_ends`` rows: a
    collaboration the caller created that is closed with end notices or agent
    detachments left. ``collab.end`` with ``collaboration["id"]`` finishes
    them. ``plan_error`` replaces ``left`` when the saved end plan can't be
    read; it names the file to repair or remove before ``collab.end`` can
    finish."""

    collaboration: Dict[str, Any]
    left: CollabUnfinishedEndLeft
    plan_error: str

class CollabAdmissionStale(TypedDict, total=False):
    """Present on a bound session's ``collab.list``, ``collab.who``,
    ``collab.read``, ``collab.wait``, ``collab.conversation(s)``,
    ``board.list``, ``board.history`` and ``lattice.inbox`` answer when
    Parslee answered organization admission as busy: the answer is what this
    CAR already holds and may be missing new items. ``admission_sentence`` is
    safe to show the person. Absent otherwise."""

    admission_stale: Literal[True]
    admission_sentence: str


CollabConversationPage = TypedDict(
    "CollabConversationPage",
    {"account": NotRequired[str], "with": str, "entries": List[Dict[str, Any]], "more": bool, "next": Optional[str]},
)
"""The answer of ``collab.conversation``: one page, oldest first. A direct
page names the account whose store supplied it in ``account``. Room
``sending`` rows and direct sent entries include the outbox owner in ``account``.
Echo it as ``expected_account`` on retries when supported. Older daemons omit it. Each
entry's ``type`` is ``received`` (``state`` ``opened``, ``not_yet_available``,
``unopenable``, ``for_another_session`` or ``from_newer_car``; ``writer`` ``left`` or ``removed`` when the writer is no
longer a current member, absent otherwise; ``former_member`` is reserved and
nothing produces it yet), ``sent`` (with
``status``, ``reason``, ``sentence`` and ``client_id``), ``notice``,
``departure``, or ``lost``
(``lost_before_ms``, ``sentence``). ``more`` is ``True`` when older entries
remain, and then ``next`` is an opaque string to pass as ``before``; it is
``None`` on the oldest page."""

CollabConversationListing = TypedDict(
    "CollabConversationListing",
    {
        "with": str,
        "account": str,
        "state": Literal["open", "closed"],
        "unread": int,
        "last_at_ms": Optional[int],
    },
)
"""One pair conversation in ``collab.conversations``. ``with`` is the other
person's ``name`` exactly as ``collab.who`` gives it, ``unread`` counts what
is still unread for this caller by ``collab.read``'s read positions, and
``last_at_ms`` is ``None`` when it has no message."""

CollabConversationList = TypedDict(
    "CollabConversationList",
    {"org": str, "conversations": List[CollabConversationListing]},
)
"""The answer of ``collab.conversations``: every pair conversation the person
owns, open and closed, newest ``last_at_ms`` first and those with no message
last. Listing moves no read position."""


# ---------------------------------------------------------------------------
# CarRuntime — persistent runtime instance with state, memory, tools, and
# policies. Each instance carries its own memgine + inference engine.
# ---------------------------------------------------------------------------

class ScopedInferenceRuntime:
    """Receipt-bound inference facade; no local host integrations or constructor."""

    def close(self) -> None: ...

    def disconnect(self) -> None: ...

    def daemon_call(self, method: str, params_json: str) -> str: ...

    def daemon_call_host_management(self, method: str, params_json: str) -> str: ...

    def infer(
        self,
        prompt: str,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        intent_json: Optional[str] = None,
        *,
        attempt_id: Optional[str] = None,
    ) -> str: ...

    def infer_tracked_with_request(self, request_json: str) -> str: ...

    def infer_tracked(
        self,
        prompt: str,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        context: Optional[str] = None,
        tools_json: Optional[str] = None,
        messages_json: Optional[str] = None,
        tool_choice: Optional[str] = None,
        parallel_tool_calls: Optional[bool] = None,
        intent_json: Optional[str] = None,
        images_json: Optional[str] = None,
        *,
        attempt_id: Optional[str] = None,
    ) -> str: ...

    def classify(
        self,
        text: str,
        labels: List[str],
        model: Optional[str] = None,
        *,
        attempt_id: Optional[str] = None,
    ) -> str: ...

    def route_model(self, prompt: str, intent_json: Optional[str] = None) -> str: ...


class BrowserElementBounds(TypedDict):
    """Rectangle bounds of an observed browser element in viewport coordinates."""

    x: float
    y: float
    width: float
    height: float


class BrowserElementPoint(TypedDict):
    """Point in viewport coordinates (e.g. an observed element's click center)."""

    x: float
    y: float


class BrowserElementStates(TypedDict):
    """Accessibility and interaction state flags of an observed browser element."""

    enabled: bool
    focused: bool
    selected: bool
    checked: Optional[bool]
    expanded: Optional[bool]
    readonly: bool
    required: bool


class BrowserElementRecord(TypedDict):
    """One observed browser element returned by ``observe { elements: true }``
    (and opt-in ``browse_observe { elements: true }``). Never carries a
    field's current value; names that expose the element's field value are
    redacted to ``None``."""

    id: str
    role: str
    name: Optional[str]
    bounds: BrowserElementBounds
    center: BrowserElementPoint
    states: BrowserElementStates
    interactable: bool


class BrowserObserveFrameText(TypedDict):
    """Per-frame text entry attached to ``observe { full_text: true }``."""

    url: str
    text: NotRequired[str]
    error: NotRequired[str]


class BrowserObserveData(TypedDict):
    """Structured ``data`` payload of an ``observe`` step in ``browser_run`` / ``browser.run``."""

    url: str
    title: str
    element_count: int
    summary: str
    elements: NotRequired[List[BrowserElementRecord]]
    text: NotRequired[str]
    frames: NotRequired[List[BrowserObserveFrameText]]


class BrowserViewport(TypedDict):
    """Viewport dimensions reported by ``browse_observe``."""

    width: int
    height: int


class BrowserObserveToolResult(TypedDict):
    """Direct result payload returned by the ``browse_observe`` tool."""

    url: str
    title: str
    ui_map: str
    screenshot_path: str
    screenshot_base64: NotRequired[str]
    element_count: int
    viewport: BrowserViewport
    elements: NotRequired[List[BrowserElementRecord]]
    text: NotRequired[List[BrowserObserveFrameText]]


class BrowserRunStep(TypedDict):
    """One step in a ``browser_run`` / ``browser.run`` trace."""

    op: str
    status: Literal["ok", "error"]
    data: Any
    error: Optional[str]
    duration_ms: int


class BrowserRunTrace(TypedDict):
    """Trace returned (as JSON) by ``browser_run`` / ``browser.run``."""

    steps: List[BrowserRunStep]


BrowserObserveSource = Union[
    str,
    BrowserRunTrace,
    BrowserRunStep,
    BrowserObserveData,
    BrowserObserveToolResult,
    Sequence[BrowserElementRecord],
]


class CarRuntime:
    """Persistent CAR runtime instance.

    Each instance holds its own state store, memory engine (memgine),
    tool registry, policy set, and lazily initialized inference engine.
    Most methods are thread-safe but ``execute_proposal`` serializes
    against itself on a per-instance lock.
    """

    def __init__(
        self,
        *,
        url: Optional[str] = None,
        bearer: Optional[str] = None,
        tenant_token: Optional[str] = None,
        additional: bool = False,
    ) -> None:
        """Connect to the default local daemon, or to ``url``.

        ``bearer`` is an outside credential (``car_oc_`` followed by 43
        base64url characters) for a daemon's public door. It needs ``url``,
        which must be ``wss://`` (plain ``ws://`` only to a loopback host). It
        is sent as ``Authorization: Bearer`` on the WebSocket upgrade; no
        ``session.auth`` is sent and no local credential is ever used.
        Host-management calls are refused locally. Raises ``ValueError`` for a
        malformed credential, a missing ``url`` or a cleartext URL, without
        echoing the credential.

        ``tenant_token`` is a tenant credential (``car_oc_…``, minted by the
        host with ``credentials.issue { kind: "tenant", tenant_id }``). It is
        sent as ``session.auth { token }`` on the daemon's private port (the
        default local daemon when ``url`` is absent), and every call is scoped
        to that tenant. The daemon takes a tenant only from such a credential:
        a per-call ``tenant`` or ``tenant_id`` must equal it, and on a runtime
        without one it is refused with reason ``tenant_requires_credential``.
        Raises ``ValueError`` when combined with ``bearer``.

        ``additional`` opens an additional connection beside a supervised
        agent's own connection. Initial sign-in and every reconnect send
        ``session.auth`` with ``attach: false``, so the primary connection keeps
        its attachment and closing this runtime detaches nothing. Defaults to
        ``False``. Raises ``ValueError`` when combined with ``bearer`` or
        ``tenant_token``.
        """
        ...

    @staticmethod
    def with_scoped_consumer(
        daemon_url: str,
        issuance_receipt_json: str,
        expected_parent_agent_id: str,
        expected_resource_key: str,
        expected_work_context_json: str,
    ) -> ScopedInferenceRuntime:
        """Authenticate a daemon-issued inference child without taking an inbox.

        Pass the issued receipt and original launcher ownership explicitly.
        Expiry, revocation or restart requires a newly issued grant; reconnect
        preserves the original receipt and never uses ambient credentials.
        Only granted inference RPCs are available. PyO3 streaming remains
        unimplemented. Receipt JSON contains a secret; do not log or persist it.
        """


    def close(self) -> None:
        """Release the daemon socket and browser session; a later call reconnects."""

    def disconnect(self) -> None:
        """Transport-named alias for :meth:`close`."""

    def connection_epoch(self) -> int:
        """Identify the daemon session this runtime's calls land on.

        Connects first if needed. Registered tools, policies and state belong
        to that session, so a different value than last time (after
        :meth:`close`, or a daemon restart the client reconnected through)
        means they must be registered again.
        """

    def daemon_call(self, method: str, params_json: str) -> str:
        """Invoke any daemon JSON-RPC method and return result JSON.

        ``daemon_call`` is the call-by-name escape hatch; use the typed wrappers
        as the primary API. In a process launched as a supervised agent
        (``CAR_AGENT_ID`` or ``CAR_AGENT_TOKEN`` set) the connection
        authenticates with the agent credential (both variables) and never
        silently falls back to the daemon-wide token: ``CAR_AUTH_TOKEN`` is
        used only if the supervisor put it in the environment, the token file
        is never read, and an incomplete agent credential raises an error
        naming it. A process that is not an agent is unchanged. Daemon rejections raise :class:`DaemonRpcError`;
        transport failures raise ``RuntimeError`` and do not invent a JSON-RPC
        code.
        """

    def daemon_call_host_management(self, method: str, params_json: str) -> str:
        """Host-management-token twin of :meth:`daemon_call`. It admits the
        owner-gated Coder methods (``coder.respond``, ``coder.revise_contract``,
        ``coder.confirm_contract``, ``coder.refresh_review``,
        ``coder.approve_merge``, ``coder.cancel``), but refuses
        ``coder.confirm_contract`` and ``coder.approve_merge`` on an agent
        build: building an agent needs the CAR app or ``car agent new`` in your
        terminal. In a process launched as a supervised agent (``CAR_AGENT_ID``
        or ``CAR_AGENT_TOKEN`` set; car#3072) it never presents the host
        credential: a dual-role method (``lattice.find``/``join``/``leave``/
        ``nodes``, the Coder methods above, ``agents.start``/``stop``/``restart``,
        ``agents.invoke_external``, ``models.register``) is sent under the
        agent's own identity for the daemon to judge, and a host-only method is
        refused with "this command needs the operator (host); a supervised
        agent can't run it".

        Host-management methods need a daemon with a host token: one started
        with ``--no-auth``, or whose host-token write failed, has no host and
        refuses them to every client, including this call and
        :meth:`daemon_call`, with ``this operation requires the
        host-management role (host role unavailable: …; cause: …)``. A Rust
        embedder that builds the daemon's ``ServerState`` itself gets host
        authority by calling ``ServerState::install_host_token`` once with a
        token it generates, and presenting that token as
        ``session.auth { host_token }``."""

    def agent_permissions_list_grants(self, params_json: str) -> str:
        """List durable permission grants using host-management authority."""

    def agent_permissions_revoke_grant(self, params_json: str) -> str:
        """Revoke one durable permission grant using host-management authority."""

    def register_daemon_handler(
        self, method: str, handler: Callable[[str], str]
    ) -> None:
        """Register a server-initiated request handler using JSON strings.

        The handler's return value is the response the daemon waits for. For
        ``agent.peer_message`` it is the acknowledgement, and the daemon waits
        5 s for it before reporting ``unacknowledged`` to the sender (the
        message was written, is not redelivered, and may still be handled):
        return at once and do the work afterwards."""

    def register_daemon_notification_handler(
        self, method: str, handler: Callable[[str], None]
    ) -> None:
        """Register a server-initiated notification handler."""

    def runs_record_model_turn(self, params_json: str) -> str:
        """Record a model inference using the native daemon-backed implementation."""

    def conversation_open(self, params_json: str) -> str: ...
    def conversation_emergency(self, params_json: str) -> str: ...
    def conversation_get(self, params_json: str) -> str: ...
    # BEGIN GENERATED daemon wrappers: CarRuntime
    def cancel_task(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `CancelTask` (operator).

    def create_task_push_notification_config(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `CreateTaskPushNotificationConfig` (operator).

    def delete_task_push_notification_config(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `DeleteTaskPushNotificationConfig` (operator).

    def get_extended_agent_card(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `GetExtendedAgentCard` (operator).

    def get_task(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `GetTask` (operator).

    def get_task_push_notification_config(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `GetTaskPushNotificationConfig` (operator).

    def list_task_push_notification_configs(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `ListTaskPushNotificationConfigs` (operator).

    def list_tasks(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `ListTasks` (operator).

    def send_message(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `SendMessage` (operator).

    def send_streaming_message(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `SendStreamingMessage` (operator).

    def subscribe_to_task(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `SubscribeToTask` (operator).

    def a2a_peers_add(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2a.peers.add` (operator_only).

    def a2a_peers_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2a.peers.list` (operator).

    def a2a_peers_remove(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2a.peers.remove` (operator_only).

    def a2a_send(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2a.send` (operator).

    def a2a_start(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2a.start` (operator).

    def a2a_status(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2a.status` (operator).

    def a2a_stop(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2a.stop` (operator).

    def a2ui_action(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2ui.action` (operator).

    def a2ui_apply(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2ui.apply` (operator).

    def a2ui_capabilities(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2ui.capabilities` (operator).

    def a2ui_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2ui.get` (operator).

    def a2ui_ingest(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2ui.ingest` (operator).

    def a2ui_reap(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2ui.reap` (operator).

    def a2ui_render_report(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2ui.render_report` (operator).

    def a2ui_surfaces(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2ui.surfaces` (operator).

    def a2ui_replay(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2ui/replay` (operator).

    def a2ui_subscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2ui/subscribe` (operator).

    def a2ui_unsubscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `a2ui/unsubscribe` (operator).

    def accounts_bench(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `accounts.bench` (operator_only).

    def accounts_choice_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `accounts.choice.get` (operator).

    def accounts_usage(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `accounts.usage` (operator_only).

    def admission_status(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `admission.status` (operator).

    def agent_get_authenticated_extended_card(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agent/getAuthenticatedExtendedCard` (operator).

    def agent_permissions_apply_standing(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agent_permissions.apply_standing` (operator).

    def agent_permissions_evaluate(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agent_permissions.evaluate` (operator).

    def agent_permissions_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agent_permissions.get` (operator).

    def agents_chat(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.chat` (agent).

    def agents_chat_approve(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.chat.approve` (operator).

    def agents_chat_cancel(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.chat.cancel` (operator).

    def agents_detect_external(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.detect_external` (operator).

    def agents_health(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.health` (operator).

    def agents_health_external(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.health_external` (operator).

    def agents_invoke_external(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.invoke_external` (agent).

    def agents_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.list` (operator).

    def agents_list_external(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.list_external` (operator).

    def agents_register_basics(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.register_basics` (operator_only).

    def agents_remove(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.remove` (agent).

    def agents_request_update(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.request_update` (agent).

    def agents_restart(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.restart` (agent).

    def agents_start(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.start` (agent).

    def agents_stop(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.stop` (agent).

    def agents_tail_log(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.tail_log` (operator).

    def agents_wait(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `agents.wait` (operator).

    def assistants_invoke(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `assistants.invoke` (operator).

    def automation_run_applescript(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `automation.run_applescript` (operator).

    def automation_run_powershell(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `automation.run_powershell` (operator).

    def automation_shortcuts_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `automation.shortcuts.list` (operator).

    def automation_shortcuts_run(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `automation.shortcuts.run` (operator).

    def beads_accept(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `beads.accept` (owner).

    def beads_create_child(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `beads.create_child` (owner).

    def beads_create_root(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `beads.create_root` (owner).

    def beads_enrollment(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `beads.enrollment` (owner).

    def beads_events(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `beads.events` (owner).

    def beads_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `beads.get` (owner).

    def beads_handoff(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `beads.handoff` (owner).

    def beads_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `beads.list` (owner).

    def beads_stale(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `beads.stale` (owner).

    def beads_touch(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `beads.touch` (owner).

    def board_accept(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.accept` (operator).

    def board_assign(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.assign` (operator).

    def board_check_in(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.check_in` (operator).

    def board_claim(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.claim` (operator).

    def board_comment(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.comment` (operator).

    def board_decline(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.decline` (operator).

    def board_edge_add(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.edge_add` (operator).

    def board_edge_remove(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.edge_remove` (operator).

    def board_handoff(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.handoff` (operator).

    def board_history(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.history` (operator).

    def board_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.list` (operator).

    def board_release(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.release` (operator).

    def board_transition(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.transition` (operator).

    def board_upsert(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `board.upsert` (operator).

    def browser_producer_register(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.producer.register` (operator).

    def browser_register_tools(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.register_tools` (operator).

    def browser_view_back(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.back` (operator).

    def browser_view_click(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.click` (operator).

    def browser_view_forward(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.forward` (operator).

    def browser_view_hand_back(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.hand_back` (operator).

    def browser_view_keypress(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.keypress` (operator).

    def browser_view_navigate(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.navigate` (operator).

    def browser_view_paste(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.paste` (operator).

    def browser_view_reload(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.reload` (operator).

    def browser_view_scroll(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.scroll` (operator).

    def browser_view_subscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.subscribe` (operator).

    def browser_view_tab_close(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.tab_close` (operator).

    def browser_view_tab_open(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.tab_open` (operator).

    def browser_view_tab_switch(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.tab_switch` (operator).

    def browser_view_take_control(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.take_control` (operator).

    def browser_view_type(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.type` (operator).

    def browser_view_unsubscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `browser.view.unsubscribe` (operator).

    def builder_build(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `builder.build` (operator).

    def capabilities_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `capabilities.list` (operator).

    def coder_conversation_purge(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `coder.conversation_purge` (operator).

    def coder_conversation_redact(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `coder.conversation_redact` (operator).

    def coder_conversation_report(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `coder.conversation_report` (operator).

    def coder_conversation_restore(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `coder.conversation_restore` (operator).

    def coder_discuss_subscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `coder.discuss.subscribe` (operator).

    def coder_discuss_unsubscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `coder.discuss.unsubscribe` (operator).

    def coder_projects_create(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `coder.projects.create` (operator).

    def coder_projects_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `coder.projects.get` (operator).

    def coder_projects_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `coder.projects.list` (operator).

    def coder_subscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `coder.subscribe` (operator).

    def coder_unsubscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `coder.unsubscribe` (operator).

    def collab_accept(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.accept` (operator).

    def collab_ack(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.ack` (operator).

    def collab_add_agent(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.add_agent` (operator).

    def collab_add_runner(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.add_runner` (operator).

    def collab_brief(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.brief` (operator).

    def collab_contexts(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.contexts` (agent).

    def collab_conversation(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.conversation` (operator).

    def collab_conversations(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.conversations` (operator).

    def collab_decline(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.decline` (operator).

    def collab_directory(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.directory` (operator).

    def collab_dispatch(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.dispatch` (operator).

    def collab_goal(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.goal` (operator).

    def collab_goal_assess(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.goal.assess` (operator).

    def collab_goal_check_result(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.goal.check_result` (operator).

    def collab_goal_consent(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.goal.consent` (operator).

    def collab_goal_deadline(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.goal.deadline` (operator).

    def collab_goal_evidence(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.goal.evidence` (operator).

    def collab_goal_next(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.goal.next` (operator).

    def collab_goal_propose(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.goal.propose` (operator).

    def collab_goal_round(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.goal.round` (operator).

    def collab_insight(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.insight` (operator).

    def collab_invitations(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.invitations` (operator).

    def collab_invite(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.invite` (operator).

    def collab_join(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.join` (operator).

    def collab_leave(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.leave` (operator).

    def collab_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.list` (operator).

    def collab_message(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.message` (operator).

    def collab_portfolio(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.portfolio` (operator).

    def collab_pr_asks(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.pr_asks` (operator).

    def collab_presence(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.presence` (operator).

    def collab_read(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.read` (operator).

    def collab_remove(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.remove` (operator).

    def collab_rename(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.rename` (operator).

    def collab_resume_seat(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.resume_seat` (operator).

    def collab_seats(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.seats` (operator).

    def collab_set_visibility(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.set_visibility` (operator).

    def collab_start(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.start` (operator).

    def collab_stop_seat(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.stop_seat` (operator).

    def collab_summary(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.summary` (operator).

    def collab_summary_wait(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.summary_wait` (operator).

    def collab_swarm(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.swarm` (operator).

    def collab_swarm_export(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.swarm.export` (operator).

    def collab_swarm_marginal(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.swarm.marginal` (operator).

    def collab_swarm_observe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.swarm.observe` (operator).

    def collab_swarm_post(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.swarm.post` (operator).

    def collab_wait(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.wait` (operator).

    def collab_who(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `collab.who` (operator).

    def concierge_actions(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `concierge.actions` (operator).

    def concierge_apply(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `concierge.apply` (operator).

    def concierge_ask(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `concierge.ask` (operator).

    def concierge_clear_default(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `concierge.clear_default` (operator).

    def concierge_defaults(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `concierge.defaults` (operator).

    def concierge_dismiss(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `concierge.dismiss` (operator).

    def concierge_portfolio(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `concierge.portfolio` (operator).

    def concierge_refresh_catalog(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `concierge.refresh_catalog` (operator).

    def concierge_rollback(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `concierge.rollback` (operator).

    def concierge_set_default(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `concierge.set_default` (operator).

    def concierge_status(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `concierge.status` (operator).

    def connectors_add(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `connectors.add` (operator).

    def connectors_add_stdio(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `connectors.add_stdio` (operator).

    def connectors_authenticate(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `connectors.authenticate` (operator).

    def connectors_complete_authentication(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `connectors.complete_authentication` (operator).

    def connectors_disable_tools(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `connectors.disable_tools` (operator).

    def connectors_enable_tools(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `connectors.enable_tools` (operator).

    def connectors_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `connectors.list` (operator).

    def connectors_refresh(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `connectors.refresh` (operator).

    def connectors_remove(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `connectors.remove` (operator).

    def connectors_tools(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `connectors.tools` (operator).

    def declagents_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `declagents.get` (operator).

    def declagents_invoke(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `declagents.invoke` (operator).

    def declagents_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `declagents.list` (operator).

    def declagents_route(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `declagents.route` (operator).

    def declagents_route_split(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `declagents.route_split` (operator).

    def declagents_routing_stats(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `declagents.routing_stats` (operator).

    def declagents_run_scenarios(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `declagents.run_scenarios` (operator).

    def events_chain_enable(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `events.chain.enable` (operator).

    def events_chain_verify(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `events.chain.verify` (operator).

    def events_clear(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `events.clear` (operator_only).

    def events_cost_by_agent(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `events.cost_by_agent` (operator).

    def events_count(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `events.count` (operator).

    def events_query(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `events.query` (operator).

    def events_retention(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `events.retention` (operator).

    def events_stats(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `events.stats` (operator).

    def events_truncate(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `events.truncate` (operator_only).

    def evolution_plan(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `evolution.plan` (operator).

    def evolution_run(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `evolution.run` (agent).

    def feedback_compose_preview(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `feedback.compose_preview` (operator).

    def feedback_export(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `feedback.export` (operator_only).

    def feedback_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `feedback.list` (operator).

    def feedback_remove(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `feedback.remove` (operator_only).

    def feedback_status(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `feedback.status` (operator).

    def feedback_submit(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `feedback.submit` (operator).

    def fleet_build_job(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `fleet.build_job` (operator_only).

    def foreman_status(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `foreman.status` (operator_only).

    def goal_clear(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `goal.clear` (agent).

    def goal_set(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `goal.set` (agent).

    def goal_status(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `goal.status` (agent).

    def goal_suggest(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `goal.suggest` (agent).

    def host_dismiss_approval(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `host.dismiss_approval` (agent).

    def host_subscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `host.subscribe` (operator).

    def host_withdraw_approval(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `host.withdraw_approval` (agent).

    def image_generate(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `image.generate` (operator).

    def infer_cancel(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `infer.cancel` (operator).

    def infer_deadline(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `infer.deadline` (operator).

    def inference_register_runner(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `inference.register_runner` (operator).

    def inference_runner_complete(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `inference.runner.complete` (operator).

    def inference_runner_event(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `inference.runner.event` (operator).

    def inference_runner_fail(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `inference.runner.fail` (operator).

    def lattice_claim(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.claim` (owner).

    def lattice_claims(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.claims` (owner).

    def lattice_find(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.find` (owner).

    def lattice_human_status(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.human.status` (agent).

    def lattice_inbox(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.inbox` (owner).

    def lattice_join(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.join` (owner).

    def lattice_lane_check_in(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.lane_check_in` (owner).

    def lattice_lane_claim(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.lane_claim` (owner).

    def lattice_lane_release(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.lane_release` (owner).

    def lattice_leave(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.leave` (owner).

    def lattice_nodes(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.nodes` (owner).

    def lattice_release(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.release` (owner).

    def lattice_requests(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.requests` (agent).

    def lattice_respond(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.respond` (agent).

    def lattice_wait(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `lattice.wait` (owner).

    def ledger_undo_report(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `ledger.undo_report` (agent).

    def machine_leftovers(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `machine.leftovers` (operator_only).

    def machine_processes(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `machine.processes` (operator_only).

    def machine_resources(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `machine.resources` (operator_only).

    def machine_sessions(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `machine.sessions` (operator_only).

    def machine_sweep_preview(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `machine.sweep.preview` (operator_only).

    def machine_worktrees(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `machine.worktrees` (operator_only).

    def memory_add_fact(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `memory.add_fact` (agent).

    def memory_build_context(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `memory.build_context` (operator).

    def memory_build_context_fast(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `memory.build_context_fast` (operator).

    def memory_consolidate(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `memory.consolidate` (agent).

    def memory_fact_count(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `memory.fact_count` (operator).

    def memory_load(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `memory.load` (operator).

    def memory_persist(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `memory.persist` (operator).

    def memory_query(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `memory.query` (operator).

    def memory_utility_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `memory.utility_get` (operator).

    def memory_utility_set(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `memory.utility_set` (agent).

    def message_send(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `message/send` (operator).

    def message_stream(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `message/stream` (operator).

    def mobile_runtime(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `mobile.runtime` (operator).

    def models_catalog_snapshot(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.catalog_snapshot` (operator).

    def models_check_concierge(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.check_concierge` (operator).

    def models_check_upgrade_nudge(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.check_upgrade_nudge` (operator).

    def models_detect_upgrades(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.detect_upgrades` (operator).

    def models_dismiss_suggestion(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.dismiss_suggestion` (operator).

    def models_dismiss_upgrade(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.dismiss_upgrade` (operator).

    def models_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.list` (operator).

    def models_list_unified(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.list_unified` (operator).

    def models_preflight(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.preflight` (operator).

    def models_recommend(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.recommend` (operator).

    def models_register(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.register` (operator).

    def models_resource_policy_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.resource_policy.get` (operator).

    def models_route(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.route` (operator).

    def models_route_provenance(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.route_provenance` (operator).

    def models_search(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.search` (operator).

    def models_setup_plan(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.setup_plan` (operator).

    def models_stats(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.stats` (operator).

    def models_unregister(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.unregister` (operator).

    def models_update_prefs_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.update_prefs_get` (operator).

    def models_update_prefs_set(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.update_prefs_set` (operator).

    def models_upgrades(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `models.upgrades` (operator).

    def multi_map_reduce(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multi.map_reduce` (operator).

    def multi_pipeline(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multi.pipeline` (operator).

    def multi_subtask(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multi.subtask` (operator).

    def multi_supervisor(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multi.supervisor` (operator).

    def multi_swarm(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multi.swarm` (operator).

    def multi_tournament(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multi.tournament` (operator).

    def multi_vote(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multi.vote` (operator).

    def multiplayer_abandon(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multiplayer.abandon` (operator_only).

    def multiplayer_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multiplayer.get` (agent).

    def multiplayer_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multiplayer.list` (agent).

    def multiplayer_merge_check(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multiplayer.merge_check` (operator_only).

    def multiplayer_publish(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multiplayer.publish` (operator_only).

    def multiplayer_start_stage(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multiplayer.start_stage` (operator_only).

    def multiplayer_submit_stage(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `multiplayer.submit_stage` (operator_only).

    def nlp_extract_entities(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `nlp.extract_entities` (operator).

    def nlp_identify_language(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `nlp.identify_language` (operator).

    def nlp_tokenize(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `nlp.tokenize` (operator).

    def notifications_local(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `notifications.local` (operator).

    def outcomes_record_external_grade(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `outcomes.record_external_grade` (operator).

    def outcomes_resolve_pending(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `outcomes.resolve_pending` (operator).

    def outcomes_scoreboard(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `outcomes.scoreboard` (operator).

    def parslee_auth(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.auth` (operator).

    def parslee_org_create(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.create` (operator_only).

    def parslee_org_invitations_accept(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.invitations.accept` (operator_only).

    def parslee_org_invitations_create(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.invitations.create` (operator).

    def parslee_org_invitations_dismiss(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.invitations.dismiss` (operator_only).

    def parslee_org_invitations_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.invitations.list` (operator).

    def parslee_org_invitations_pending(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.invitations.pending` (operator_only).

    def parslee_org_invitations_resend(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.invitations.resend` (operator).

    def parslee_org_invitations_revoke(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.invitations.revoke` (operator).

    def parslee_org_members_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.members.list` (operator).

    def parslee_org_members_remove(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.members.remove` (operator).

    def parslee_org_members_set_role(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.members.set_role` (operator).

    def parslee_org_settings_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.settings.get` (operator).

    def parslee_org_settings_update(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `parslee.org.settings.update` (operator).

    def permission_classify(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `permission.classify` (operator).

    def permission_evaluate(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `permission.evaluate` (agent).

    def permission_pending(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `permission.pending` (agent).

    def permissions_domains(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `permissions.domains` (operator).

    def permissions_explain(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `permissions.explain` (operator).

    def permissions_request(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `permissions.request` (operator).

    def permissions_status(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `permissions.status` (operator).

    def policy_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `policy.list` (operator).

    def policy_register(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `policy.register` (operator).

    def policy_unregister(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `policy.unregister` (operator).

    def proposal_submit(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `proposal.submit` (owner).

    def registry_heartbeat(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `registry.heartbeat` (operator).

    def registry_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `registry.list` (operator).

    def registry_reap(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `registry.reap` (operator).

    def registry_register(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `registry.register` (operator).

    def registry_unregister(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `registry.unregister` (operator).

    def replan_set_config(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `replan.set_config` (operator).

    def runs_cancel(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `runs.cancel` (owner).

    def runs_get_trace(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `runs.get_trace` (agent).

    def runs_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `runs.list` (agent).

    def runs_record_turns(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `runs.record_turns` (agent).

    def runs_resume(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `runs.resume` (agent).

    def runs_subscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `runs.subscribe` (agent).

    def runs_unsubscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `runs.unsubscribe` (operator).

    def schedule_suggest(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `schedule.suggest` (operator).

    def scheduler_create(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `scheduler.create` (operator).

    def scheduler_os_install(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `scheduler.os_install` (operator_only).

    def scheduler_os_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `scheduler.os_list` (operator_only).

    def scheduler_os_reconcile(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `scheduler.os_reconcile` (operator).

    def scheduler_os_render(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `scheduler.os_render` (operator).

    def scheduler_os_uninstall(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `scheduler.os_uninstall` (operator_only).

    def scheduler_run(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `scheduler.run` (operator).

    def scheduler_run_loop(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `scheduler.run_loop` (operator).

    def session_auth(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `session.auth` (agent).

    def session_bind_sandbox(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `session.bindSandbox` (operator_only).

    def session_bind_substrate(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `session.bindSubstrate` (operator).

    def session_bind_context(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `session.bind_context` (agent).

    def session_cancel(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `session.cancel` (operator).

    def session_consumer_issue(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `session.consumer.issue` (operator).

    def session_consumer_revoke(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `session.consumer.revoke` (operator).

    def session_init(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `session.init` (operator).

    def session_policy_close(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `session.policy.close` (operator).

    def session_policy_open(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `session.policy.open` (operator).

    def sessions_answer(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.answer` (operator_only).

    def sessions_delete(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.delete` (operator_only).

    def sessions_fork(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.fork` (operator_only).

    def sessions_gates(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.gates` (operator_only).

    def sessions_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.list` (operator_only).

    def sessions_reconfigure(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.reconfigure` (operator_only).

    def sessions_release(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.release` (operator_only).

    def sessions_resume(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.resume` (operator_only).

    def sessions_rollback(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.rollback` (operator_only).

    def sessions_run(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.run` (operator_only).

    def sessions_start(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.start` (operator_only).

    def sessions_steer(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.steer` (operator_only).

    def sessions_subagents(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.subagents` (operator_only).

    def sessions_subscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.subscribe` (operator_only).

    def sessions_transcript(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.transcript` (operator_only).

    def sessions_turn(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.turn` (operator_only).

    def sessions_unsubscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sessions.unsubscribe` (operator_only).

    def skill_adopt_pack(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skill.adopt_pack` (operator).

    def skill_enforce_deployment(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skill.enforce_deployment` (operator).

    def skill_export(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skill.export` (operator).

    def skill_find(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skill.find` (operator).

    def skill_gate_deployment(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skill.gate_deployment` (operator).

    def skill_import(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skill.import` (operator).

    def skill_ingest(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skill.ingest` (operator).

    def skill_ingest_governed(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skill.ingest_governed` (operator).

    def skill_repair(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skill.repair` (operator).

    def skill_report(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skill.report` (operator).

    def skills_distill(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skills.distill` (operator).

    def skills_domains_needing_evolution(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skills.domains_needing_evolution` (operator).

    def skills_evolve(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skills.evolve` (operator).

    def skills_gate(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skills.gate` (operator).

    def skills_ingest_distilled(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skills.ingest_distilled` (operator).

    def skills_ingest_provisional(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skills.ingest_provisional` (operator).

    def skills_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `skills.list` (operator).

    def speech_prepare(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `speech.prepare` (operator).

    def spend_costs(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `spend.costs` (operator_only).

    def spend_records(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `spend.records` (agent).

    def spend_status(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `spend.status` (operator).

    def sync_inactivity_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sync.inactivity.get` (operator_only).

    def sync_inactivity_set(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sync.inactivity.set` (operator_only).

    def sync_knowledge(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `sync.knowledge` (agent).

    def tasks_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tasks.list` (operator_only).

    def tasks_cancel(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tasks/cancel` (operator).

    def tasks_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tasks/get` (operator).

    def tasks_slash_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tasks/list` (operator).

    def tasks_push_notification_config_delete(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tasks/pushNotificationConfig/delete` (operator).

    def tasks_push_notification_config_get(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tasks/pushNotificationConfig/get` (operator).

    def tasks_push_notification_config_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tasks/pushNotificationConfig/list` (operator).

    def tasks_push_notification_config_set(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tasks/pushNotificationConfig/set` (operator).

    def tasks_resubscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tasks/resubscribe` (operator).

    def telemetry_delete(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `telemetry.delete` (operator_only).

    def telemetry_export(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `telemetry.export` (operator_only).

    def telemetry_outcome(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `telemetry.outcome` (operator_only).

    def telemetry_preview(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `telemetry.preview` (operator_only).

    def telemetry_rate(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `telemetry.rate` (operator_only).

    def telemetry_set(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `telemetry.set` (operator_only).

    def telemetry_stats(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `telemetry.stats` (operator_only).

    def telemetry_status(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `telemetry.status` (operator_only).

    def telemetry_sync(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `telemetry.sync` (operator_only).

    def tools_cancel(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tools.cancel` (operator).

    def tools_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tools.list` (operator).

    def tools_poll(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tools.poll` (operator).

    def tools_register(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tools.register` (operator).

    def tools_stream_subscribe(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tools.stream.subscribe` (operator).

    def tools_unregister(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `tools.unregister` (operator).

    def verify(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `verify` (operator).

    def verify_monte_carlo(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `verify.monte_carlo` (operator).

    def video_generate(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `video.generate` (operator).

    def vision_ocr(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `vision.ocr` (operator).

    def voice_cancel_turn(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.cancel_turn` (operator).

    def voice_dispatch_turn(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.dispatch_turn` (operator).

    def voice_enroll_speaker(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.enroll_speaker` (operator).

    def voice_list_enrollments(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.list_enrollments` (operator).

    def voice_prepare_diarizer(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.prepare_diarizer` (operator).

    def voice_prepare_parakeet(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.prepare_parakeet` (operator).

    def voice_prewarm_turn(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.prewarm_turn` (operator).

    def voice_providers_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.providers.list` (operator).

    def voice_remove_enrollment(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.remove_enrollment` (operator).

    def voice_sessions_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.sessions.list` (operator).

    def voice_transcribe_stream_push(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.transcribe_stream.push` (operator).

    def voice_transcribe_stream_start(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.transcribe_stream.start` (operator).

    def voice_transcribe_stream_stop(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.transcribe_stream.stop` (operator).

    def voice_tts_stream_cancel(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.tts_stream.cancel` (operator).

    def voice_tts_stream_list(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.tts_stream.list` (operator).

    def voice_tts_stream_start(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `voice.tts_stream.start` (operator).

    def workers_report(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `workers.report` (agent).

    def workers_spend(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `workers.spend` (agent).

    def workers_start(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `workers.start` (agent).

    def workflow_build_automation(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `workflow.build_automation` (operator).

    def workflow_chain(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `workflow.chain` (operator).

    def workflow_list_paused(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `workflow.list_paused` (operator).

    def workflow_resume(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `workflow.resume` (operator).

    def workflow_run(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `workflow.run` (operator).

    def workflow_verify(self, params_json: str) -> str: ...
    # Generated daemon wrapper for `workflow.verify` (operator).
    # END GENERATED daemon wrappers: CarRuntime

    # --- Agent basics --------------------------------------------------

    def register_agent_basics(self, root: Optional[str] = None) -> None:
        """Register CAR's built-in agent utility tools.

        Adds: read_file, write_file, edit_file, list_dir, find_files,
        grep_files, calculate. Against a daemon (``agents.register_basics``)
        the tools run in the daemon, on its host, and refuse CAR's own
        credential and authority files (the ``auth-token``/``host-token``
        copies, ``env``, ``secrets/``, the signing keys in ``agent-keys/``,
        ``login-keys/`` and ``agent-devices/``, the approval journal,
        ``agent-permissions.json``, ``standing-approval-changes.json``,
        ``policies/``, ``paid-inference.json``, ``coder-trust.toml``,
        ``lattice/``, and the other permission and trust files listed under
        ``agents.register_basics``),
        ``peer-identity.key`` and host
        configuration (``agents.json``, agent manifests, worker specs,
        ``declagents.json``, ``tasks/``, ``messaging.json``) by any spelling that resolves to one, and do not create a new
        non-ASCII name in CAR's state, run, token or secrets folder. The
        user's own files stay reachable. The tools run as the daemon user,
        follow symlinks, and are admitted at the session's default tier with
        no prompt. ``root``, an absolute folder, keeps ``write_file`` and
        ``edit_file`` inside it: a target that resolves outside it, through a
        symlink or ``..`` included, is refused naming the root. With no root,
        writes reach any path the daemon user can. ``bind_sandbox`` and
        ``bind_substrate`` confine the tools further.
        """
    def register_capability_tools(self, root: Optional[str] = None) -> List[str]:
        """Register CAR's built-in agent tools and its capability tools.

        Against a daemon (``agents.register_basics`` with
        ``capabilities: true``), registers the capability tools every CAR
        surface shares: web, media, Parslee Studio, Microsoft 365, vision,
        desktop automation, Calendar, Mail, Notes, the model catalog and
        release status. Returns their names. They run in the daemon; a
        proposal naming one is admitted through the session's validator,
        policies and permission gate, and a ``full_access`` tool (every
        Studio generation among them) is refused with the fingerprint to
        hand to ``permission.approve`` until a person approves it. Path
        outputs land under ``root`` (absolute), else the daemon's ``media/``
        folder under its state root, and are returned as paths, never bytes.
        """
        ...

    # --- Agent run tracing (U1) ---------------------------------------

    def runs_start(self, params_json: str) -> str:
        """Start an agent run on the daemon (agent run tracing).

        Brackets the beginning of a run: the daemon mints a durable
        ``run_id``, resolves the owning ``agent_id``, tags it as the
        session's current run before replying, and records that the run
        started. Await/return before submitting any proposal so the
        per-turn recorder reads the right ``run_id``. REAL binding.

        ``params_json`` is a serialized request object::

            {"intent": str, "agent_id"?: str, "agent_name"?: str,
             "outcome_description"?: str}

        When ``agent_id`` is omitted the daemon resolves it from the
        session's ``agent_id`` binding, then ``CAR_AGENT_ID``, then a
        deterministic id synthesized from ``agent_name``. Returns
        ``{"run_id", "agent_id"}`` as a JSON string.
        """

    def runs_complete(self, params_json: str) -> str:
        """Complete an agent run on the daemon (agent run tracing).

        Records the terminal ``AgentOutcome`` for ``run_id`` and acks.
        Await this ack before letting the connection close so a healthy
        run is never mislabeled ``Incomplete``. REAL binding.

        ``params_json`` is a serialized request object::

            {"run_id": str, "outcome": AgentOutcome}

        Returns ``{"run_id", "ok"}`` as a JSON string.
        """

    # --- Voice prep ----------------------------------------------------

    def prepare_parakeet(self) -> str:
        """Eagerly download + load the Parakeet TDT model (~600 MB).

        Idempotent. Routes through this runtime's daemon client so the
        model lands in the daemon's per-session OnceLock, where the
        daemon-side listener constructed by ``transcribe_stream``
        picks it up.
        """

    def prepare_diarizer(self) -> str:
        """Eagerly download + load the speaker diarizer (~28 MB).

        Idempotent. Routes through this runtime's daemon client so the
        diarizer lands in the daemon's OnceLock — pre-v0.8.3 this ran
        in-process, the daemon's slot stayed empty, and every transcript
        fell through to ``role: "unknown"``.
        """

    # --- State ---------------------------------------------------------

    def state_set(self, key: str, value_json: str, tenant: Optional[str] = None) -> None:
        """Set ``key`` to ``value_json`` (must be a JSON string).

        ``tenant`` (optional) scopes the write to one tenant's keyspace; it must be the tenant of
        the runtime's ``tenant_token`` credential, which sets the scope (E3).
        """

    def state_get(self, key: str, tenant: Optional[str] = None) -> str:
        """Return the value at ``key`` as JSON, or the string ``"null"``.

        ``tenant`` (optional) scopes the read to one tenant's keyspace; it must be the tenant of
        the runtime's ``tenant_token`` credential, which sets the scope (E3).
        """

    def state_exists(self, key: str, tenant: Optional[str] = None) -> bool: ...

    def state_snapshot(self, tenant: Optional[str] = None) -> str:
        """Return a JSON snapshot of the entire state store (optionally
        scoped to ``tenant``)."""

    def state_keys(self, tenant: Optional[str] = None) -> List[str]: ...

    # --- Memory / facts -----------------------------------------------

    def add_fact(
        self,
        subject: str,
        body: str,
        kind: str,
        confidence: Optional[float] = None,
        fact_id: Optional[str] = None,
        tags: Optional[List[str]] = None,
        source: Optional[str] = None,
    ) -> int:
        """Ingest a fact. ``kind="constraint"`` flags it as a hard rule.

        ``fact_id``, ordered ``tags``, and ``source`` are preserved by the
        daemon. Returns the new fact count. Confidence is reserved for future
        use.

        In Daemon mode, raises ``RuntimeError`` when the daemon is
        unreachable instead of silently returning 0 (#146).
        """

    def query_facts(self, query: str, k: Optional[int] = None) -> str:
        """Query facts via Personalized PageRank. Returns JSON array.

        Each result has the shape
        ``{"fact_id": Optional[str], "subject": str, "body": str, "kind": str,``
        ``"confidence": float, "score": float, "path": str, "tags": List[str], "source": str}``.
        ``path`` is ``"semantic"`` when the memory's embedder served the query
        (meaning matches count, ``score`` is the higher of word and meaning
        match) and ``"words"`` otherwise.
        Matches are weighted by how well they match ``query``, so a full match
        ranks above a one-word overlap; ``confidence`` is the hit's share of
        PageRank mass in this result, comparable within one call only.
        ``score`` is the hit's own match strength (0..1; 0 for a hit that
        matches no query term) and is the field to threshold on.
        """

    def fact_count(self) -> int:
        """Total valid fact count.

        In Daemon mode, hits the daemon's per-session memgine —
        the embedded fallback memgine stays empty by design and
        would silently return 0 (#146). Raises ``RuntimeError`` if
        the daemon is unreachable.
        """

    def build_context(
        self,
        query: str,
        model_context_window: Optional[int] = None,
    ) -> str:
        """Build the full 4-layer context for ``query``.

        Layers: Identity → Constraints → Facts → Conversation →
        Environment → Known Unknowns. When ``model_context_window`` is
        provided, sizes the budget dynamically.

        In Daemon mode, raises ``RuntimeError`` when the daemon is
        unreachable instead of silently returning ``""`` (#146).
        """

    def build_context_fast(
        self,
        query: str,
        model_context_window: Optional[int] = None,
    ) -> str:
        """Fast context-assembly path for latency-sensitive callers.

        Skips embedding flush, skill lookup, PPR-based scoring, and
        known-unknowns extraction.
        """

    def memory_update_status(self, params_json: str) -> str:
        """Update proactive memory private status. Returns ProactiveStatus JSON."""

    def memory_maintain(self, params_json: str) -> str:
        """Run proactive memory Phase 1 maintenance. Returns report JSON."""

    def memory_save_knowledge(self, params_json: str) -> str:
        """Save durable proactive knowledge. Returns saved-entry JSON."""

    def memory_save_procedural(self, params_json: str) -> str:
        """Save durable proactive procedural evidence. Returns saved-entry JSON."""

    def memory_delete(self, params_json: str) -> str:
        """Delete a proactive memory entry by id. Returns delete report JSON."""

    def memory_intervene(self, params_json: str) -> str:
        """Select a targeted proactive memory reminder. Returns decision JSON."""

    def memory_evaluate(self, params_json: str) -> str:
        """Evaluate proactive memory against labeled cases. Returns report JSON."""

    def consolidate(self) -> str:
        """Run the dream/consolidation pass. Returns JSON ConsolidationReport.

        Holds the memgine mutex for the duration of the async pass —
        concurrent Python threads will block.
        """

    def utility_retrieval(self) -> str:
        """Get the live engine's utility-aware retrieval blend (U-Mem).

        Returns JSON ``{ utility_weight, utility_exploration }``.
        """

    def set_utility_retrieval(
        self, utility_weight: float, utility_exploration: Optional[float] = None
    ) -> str:
        """Set the live engine's utility-aware retrieval blend (U-Mem).

        ``utility_weight`` 0 = pure relevance; ``utility_exploration`` scales
        the UCB uncertainty term (only consulted when weight > 0). Omitting
        ``utility_exploration`` keeps the engine's current value
        (read-modify-write), it does NOT reset it to 0. Takes effect on the
        next context build. Returns the applied JSON
        ``{ utility_weight, utility_exploration }``.
        """

    def cascade_run(self, request_json: str) -> str:
        """Run the U-Mem cost-aware knowledge cascade (Slice 5 live evolve loop).

        ``request_json`` is ``{ current_confidence, policy, observed, claim? }``;
        the daemon runs each tier's mechanic (self_reflect -> reflect(),
        human_expert -> ApprovalLedger HITL) + the budget/target walk, escalating
        cheapest-first on the caller-supplied observed confidence. Returns JSON
        ``{ run, pending_approval? }``.
        """

    def plan_evolution_live(self, request_json: str) -> str:
        """Plan an evolution cycle over the daemon's **live** engine signals.

        The self-evolution governor's host surface (arXiv 2507.21046).
        ``request_json`` is ``{ policy?: { pressure_threshold?, budget? } }``; the
        daemon folds the session memgine's real per-component pressure/evidence and
        runs the governor. Returns the ``EvolutionPlan`` JSON ``{ decisions, spent,
        evolve_now }`` — the live counterpart to the stateless ``plan_evolution``
        helper.
        """

    def memory_set_admission_table(self, request_json: str) -> str:
        """``memory.set_admission_table`` — install or clear the durable-state
        admission rules: ``{ table?: OwnershipTable | null }`` →
        ``{ enabled, ungated_surfaces }``.

        A null or absent ``table`` turns the gate OFF, which is the default.
        Off is not the same as an empty table: an empty table is fail-closed
        and refuses every externally-authored fact.
        """

    def memory_admission_table(self, request_json: str) -> str:
        """``memory.admission_table`` — read back the installed admission
        rules: ``{}`` → ``{ enabled, table, ungated_surfaces }``.

        ``ungated_surfaces`` names surfaces whose rule imposes no real
        constraint — worth checking after installing a table that only looks
        governed.
        """

    def memory_record_review(self, request_json: str) -> str:
        """``memory.record_review`` — record an authenticated single-use review
        verdict bound to a fact's subject and body:
        ``{ subject, body, outcome, detail?, verifies?, cannot_verify?, artifacts?, class? }``
        → ``{ review_id, author, outcome, expires_in_secs }``.
        """

    def supervision_subscribe(self, request_json: str) -> str:
        """``supervision.subscribe`` — register this connection as a supervisor
        of the admission gate: ``{ filter?: { tools?, sessions?,
        min_reversibility? } }`` → ``{ subscribed, decision_timeout_ms,
        supervisors }``.

        Intents arrive as ``supervision.intent`` NOTIFICATIONS on the same
        socket. A caller that cannot read notifications should poll
        ``supervision_pending`` instead — subscribing without consuming them
        blocks every supervised proposal until it fails closed."""

    def supervision_unsubscribe(self, request_json: str) -> str:
        """``supervision.unsubscribe`` — stop supervising: ``{}`` →
        ``{ subscribed: False, was_subscribed }``. Intents already parked run
        out their timeout and fail closed rather than being released."""

    def supervision_pending(self, request_json: str) -> str:
        """``supervision.pending`` — every intent currently parked on a verdict:
        ``{}`` → ``{ intents: [...] }``. One model call can cover all of them."""

    def supervision_decide(self, request_json: str) -> str:
        """``supervision.decide`` — answer one intent: ``{ intent_id, decision:
        { kind: "allow" | "deny" | "escalate", reason? } }`` →
        ``{ decided: True }``. Errors when the intent is unknown, which includes
        "already timed out"."""

    def sync_status(self, request_json: str) -> str:
        """``sync.status`` (B6) — roster, this device's journal frontier and the
        relay's stable frontier. ``state_hash`` is there only with
        ``{ include_state_hash: true }``, which opens the whole history.
        ``relay_check`` says whether the roster and stable frontier are
        current. ``local_check`` says whether the rest is, or what keeps this
        device's sync data in use."""

    def sync_append(self, request_json: str) -> str:
        """``sync.append`` (B6) — record an op:
        ``{ surface, payload, scope? }`` → ``{ op_id, seq, hlc }``. Refuses the
        ``intent`` surface (use ``sync.record_intent``) and registry kinds that
        CAR keeps for itself."""

    def host_agents(self) -> str:
        """``host.agents`` — current host agent registry snapshot."""

    def host_events(self, limit: int | None = None) -> str:
        """``host.events`` — recent host events, newest first. Returns a JSON
        string of a bare ``HostEvent[]`` array (no ``events`` envelope). Omit
        ``limit`` for the daemon default."""

    def host_approvals(
        self, pending: bool = False, collaboration: str | None = None
    ) -> str:
        """``host.approvals`` — the host approvals ledger. With ``pending``,
        every ask waiting on the person (approvals, collaboration and direct
        questions, board handoffs and assignments), oldest first, as
        ``{count, asks, unavailable?}``; ``collaboration`` keeps one
        collaboration's asks. Answer any of them with
        ``host_resolve_approval``. Without ``pending``, the host client and the
        signed-in dashboard also get every other ask, waiting or settled in
        the last 24 hours, in the ledger row's shape."""

    def host_register_agent(self, request_json: str) -> str:
        """``host.register_agent`` — register an agent on this connection."""

    def host_unregister_agent(self, request_json: str) -> str:
        """``host.unregister_agent`` — unregister an agent owned by this
        connection."""

    def host_set_status(self, request_json: str) -> str:
        """``host.set_status`` — publish status for an agent owned by this
        connection."""

    def host_register_device(self, request_json: str) -> str:
        """``host.register_device`` — register a device on this connection."""

    def host_update_device(self, request_json: str) -> str:
        """``host.update_device`` — update a device owned by this connection."""

    def host_devices(self) -> str:
        """``host.devices`` — current host device registry snapshot."""

    def host_notify(self, request_json: str) -> str:
        """``host.notify`` — emit a user-facing host notification."""

    def host_request_approval(self, request_json: str) -> str:
        """``host.request_approval`` — request approval; JSON accepts present and only_if_floor_clear."""

    def host_resolve_approval(self, request_json: str) -> str:
        """``host.resolve_approval`` — answer one pending ask by its
        ``approval_id``: ``{approval_id, resolution?, text?,
        expected_account?, confirm_owner_answer?,
        acknowledge_processing?, also_release?}``.
        For an ``ask:`` or ``direct:`` id, echo the row’s ``account`` in
        ``expected_account`` when present. Other ids reject this field.
        Only a host session can request device owner confirmation
        with ``confirm_owner_answer: true``.
        A ledger row
        takes ``resolution`` as before; an ``ask:`` id takes ``resolution``
        (one of its options, a private answer; posted in the thread when the
        question asks everyone) or ``text`` (a public reply);
        a ``direct:`` id takes either; a ``board:`` id takes ``accept`` or
        ``decline``; a ``lattice:`` id (a Lattice request to a person) takes
        ``text``, or a review's ``approve``/``deny``, and from the host client
        ``acknowledge_processing: true`` agrees to another owner's processing
        notice and sends, with only the held messages ``also_release`` names
        when it is given."""

    # ``host.subscribe`` event delivery is deferred to the callback-aware
    # daemon-session API; subscribing without a consumer would drop the stream.

    def agents_peers(self, request_json: str) -> str:
        """``agents.peers`` — visible peers as JSON. Each row distinguishes
        kind-level ``can_receive`` from the current ``reachable`` delivery
        preflight; the send remains authoritative. ``{"organization_directory":
        true}`` adds the colleague directory of the organization this
        connection is bound to, from what the CAR already holds. A row that is
        the identity of a coding-assistant session's subagent carries
        ``subagent: {parent, role}``: the session that spawned it and what kind
        of subagent it is, and its address ends in that role
        (``claude-session-0123456789ab.reviewer``), so a message's ``from``
        says which kind of subagent sent it. ``lattice.nodes`` and
        ``lattice.find`` rows carry the same ``subagent``, and a ``collab.who``
        session row carries ``role``. A session and each of its subagents are
        separate peers with separate inboxes."""

    def agents_message_pending(self, request_json: str) -> str:
        """``agents.message.pending`` — peer messages awaiting an operator
        decision. Host-only."""

    def agents_message_approve(self, request_json: str) -> str:
        """``agents.message.approve`` — release or drop one held message:
        ``{id, decision, acknowledge_processing?, also_release?}``. Host-only."""

    def agents_message(self, request_json: str) -> str:
        """``agents.message`` — send text to one peer: ``{to, body, summary?}``.
        The sender is derived server-side; passing ``from`` has no effect."""

    def sync_assistant_checkpoint_put(self, request_json: str) -> str:
        """Store an exact supervised-assistant checkpoint in the durable oplog."""

    def sync_assistant_checkpoint_get(self, request_json: str) -> str:
        """Load the newest checkpoint for a supervised session."""

    def sync_assistant_action_put(self, request_json: str) -> str:
        """Append one monotone supervised-action lifecycle record."""

    def sync_assistant_action_get(self, request_json: str) -> str:
        """Load a supervised action by its canonical digest."""

    def sync_record_turn(self, request_json: str) -> str:
        """``sync.record_turn`` (B6) — route a conversation turn through the oplog
        so ``sync_resume`` is a real, provider-valid transcript replay. A tool
        turn may carry ``provenance: "external"`` and ``ok`` (the call's
        recorded outcome); both come back from ``sync_transcript`` /
        ``sync_resume``."""

    def sync_record_intent(self, request_json: str) -> str:
        """``sync.record_intent`` (B6) — write the leased-execution intent ledger
        (terminal-guarded); populates the committed-run oracle the fence reads."""

    def sync_pump(self, request_json: str) -> str:
        """``sync.pump`` (B6) — one push/pull/ack reconciliation round against the
        relay. Returns ``{ pushed, push_deduped, folded, acked }``, plus
        ``state_hash`` with ``{ include_state_hash: true }``, which opens the
        whole history; with
        org-scope sync on, ``{ user, orgs: { <org>: {result} | {error} } }`` plus
        ``org``/``org_error`` when exactly one org is configured. Both relays
        require the existing sync key; unreadable ciphertext stays journaled
        without folding or acknowledgment."""

    def sync_checkpoint(self, request_json: str) -> str:
        """``sync.checkpoint`` (B6) — returns published:false until encrypted
        per-audience checkpoints are supported."""

    def sync_rebase(self, request_json: str) -> str:
        """``sync.rebase`` (B6) — requires a sync key; returns rebased:false
        without a checkpoint and refuses legacy plaintext snapshots."""

    def sync_transcript(self, request_json: str) -> str:
        """``sync.transcript`` (B6) — the ordered role-threaded ``Turn[]``
        projection for a conversation."""

    def sync_resume(self, request_json: str) -> str:
        """``sync.resume`` (B6) — the repaired, provider-valid ``Message[]`` a host
        replays to continue the conversation."""

    def sync_fence_check(self, request_json: str) -> str:
        """``sync.fence_check`` (B6) — the executor dispatch fence at the point of
        effect: the durable committed-run oracle read + the linearizable "am I
        still epoch N?" read. Only ``may_dispatch == true`` authorizes the effect."""

    def lease_acquire(self, request_json: str) -> str:
        """``lease.acquire`` (B6) — CAS-acquire the per-agent execution lease; the
        monotone fencing ``epoch`` bumps on grant."""

    def lease_renew(self, request_json: str) -> str:
        """``lease.renew`` (B6) — heartbeat the lease (no epoch bump), iff still the
        holder."""

    def lease_release(self, request_json: str) -> str:
        """``lease.release`` (B6) — clean handoff (next acquire skips the TTL wait)."""

    def lease_status(self, request_json: str) -> str:
        """``lease.status`` (B6) — the linearizable read of the current lease,
        or ``null``."""

    def run_evolution_cycle_live(self, request_json: str) -> str:
        """Run one evolution cycle over the daemon's **live** signals.

        The self-evolution governor's real executor (arXiv 2507.21046).
        ``request_json`` is ``{ policy?, dry_run?, harness_baseline_metrics?,
        harness_candidate_metrics?, harness_measure?, context_measure? }``; the daemon plans over all five live
        components (Memory/Skills/Context from the engine, Harness from the
        event log, Tools from connector health) and dispatches each
        ``EvolveNow`` component: Memory -> consolidate (sized by
        decide_maintenance), Skills -> evolve_skills over event-log failure
        traces, Harness -> the HITL-gated harness_evolution loop (pending
        approvals resolve via ``permission.approve``/``reject`` by
        fingerprint), Context -> the ``context_evolution`` loop, which resolves
        each mutation either through the opt-in pre-activation grader
        (``context_measure``) or, for whatever that did not decide, the
        diagnose->approve->apply->measure->revert human path. Returns the cycle
        record JSON ``{ plan, steps, evolved, out_of_scope,
        pending_approvals?, measurement? }``, where each step is
        ``{ component, ran, applied, out_of_scope, outcome }``.

        **Context.** Diagnoses off the engine's own live conversation-layer
        saturation and lowers ``MemgineConfig.conversation_keep_recent``
        (halved, floored at 2) so compaction summarizes more of the older
        turns. Every mutation is HITL-gated on the same shared durable
        ``ApprovalLedger`` as harness ones, under its own fingerprint
        namespace ``context:<component>:<patch-digest>``, resolved by the same
        ``permission.approve``/``reject``. There **is** a pre-activation
        regression gate, opt-in via ``context_measure`` (see below) -- this
        docstring used to say there was none, because the bench replayed a
        runtime with no memgine attached and never offered a ``recall`` tool.
        Bench tasks may now declare a ``memory:`` fixture and are then replayed
        with a real memgine and the shipped ``recall`` tool, so the assembled
        context moves with the knob. A graded mutation promotes (``applied``
        with ``governance: "promoted"``) or is rejected (``rejected_by_gate``)
        with no operator in the loop. On the human-approved path -- and whenever
        no grade ran -- the daemon
        measures the MARGIN after the apply: compact under the unchanged value
        for a baseline (``conversation_tokens_baseline``), apply, compact
        again, and revert unless the tokens fell below that baseline
        (``rolled_back``, not counted as applied; ``rollback_failed`` with
        ``rollback_error`` if even the revert did not take). Comparing against
        that baseline rather than the uncompacted layer is what stops the
        change being credited with savings compaction would have produced
        anyway. Context is therefore **not** unattended out of the box; it
        becomes unattended for a given change only once that fingerprint has
        been approved -- and since the ledger is daemon-wide and the
        fingerprint names the change, that approval covers the same change on
        every engine this daemon evolves. On the unattended cadence a
        falsified mutation then backs off exponentially per fingerprint
        (``in_backoff``) instead of being re-applied and re-reverted every
        tick. The step's ``outcome`` is a JSON string ``{ mechanism:
        "context_evolution", mutations, applied, pending, details }``, each
        detail carrying ``mutation``, ``component``, ``fingerprint``,
        ``rationale`` and one of ``pending_approval`` | ``applied`` |
        ``rolled_back`` | ``rollback_failed`` | ``apply_failed`` |
        ``would_apply`` | ``in_backoff`` | ``rejected_by_operator`` |
        ``approved_no_patch`` | ``rejected_by_gate`` |
        ``measurement_failed`` |
        ``not_confirmed`` (the first grade promoted, but a fresh replay of
        both configs did not -- nothing applied, not offered for approval,
        ``confirmation`` carries the second verdict and metrics) |
        ``config_moved_during_measurement`` (a graded
        promotion whose measured base was moved by something else while the
        replays ran -- nothing applied, both values reported, no backoff) |
        ``config_moved_since_diagnosis`` (a human-approved patch whose
        ``conversation_keep_recent`` moved after diagnosis -- nothing applied,
        ``diagnosed_under_conversation_keep_recent`` and
        ``current_conversation_keep_recent`` reported, no backoff).
        When ``context_measure`` was requested the summary also carries
        ``context_measured: { status: "measured" | "skipped_dry_run",
        grade_attempts, model, split, split_seed }``.

        **Tools** is recorded as ``out_of_scope`` -- a decision, not a
        failure. Connector remediation means re-running a connector's OAuth or
        credential exchange, an access change this loop holds no authority to
        perform; reconnect/re-auth stay operator actions via ``connectors.*``.
        Such a step is ``ran: true, applied: false, out_of_scope: true`` with
        the reason in ``outcome``, and the component appears in the top-level
        ``out_of_scope`` array (always present, empty when none). ``ran:
        false`` therefore means one thing only: the mechanism was invoked and
        errored.

        ``harness_measure`` ``{ model, split?, held_in_fraction?, split_seed?,
        max_turns?, tasks_dir? }`` opts into **in-daemon measurement**: the
        daemon replays the held-out split itself (once for the baseline under
        the live ``HarnessConfig``, once per measurable mutation under that
        config plus the mutation's patch) and feeds the regression gate, so a
        cycle can promote or reject unattended. Mutually exclusive with the two
        supplied-metrics params (sending both errors, naming both); ``dry_run``
        measures nothing and reports ``measurement.status =
        "skipped_dry_run"``; a build with no in-process evaluator installed
        errors rather than degrading to HITL; safety-affecting and patchless
        mutations are never measured; a failed replay reports
        ``measurement_failed`` and fabricates no metrics. ``measurement`` is
        TOP-LEVEL on the response (not only inside the harness step) and
        present whenever ``harness_measure`` was requested, in every shape it
        can end in -- ``measured`` / ``skipped_dry_run`` /
        ``measurement_failed`` with the error. A replay is a paid side effect
        and the plan may legitimately never dispatch Harness, so a side effect
        reported only from that step is one a caller can be billed for and
        never see.

        ``context_measure`` takes the SAME request shape and opts into the
        **Context pillar's** pre-activation grader: two replays over the same
        split, one under the engine's live ``MemgineConfig`` and one under it
        plus the mutation's patch, graded on TASK outcomes by the same gate.
        The two params are not mutually exclusive with each other (different
        pillars, two independent measurements). ``dry_run`` performs no replay;
        a build with no evaluator installed errors; a patchless mutation is
        never measured; and the unattended cadence never requests a grade at
        all, so an idle timer cannot start spending benchmark replays.

        A promotion on either param is applied only after the daemon replays
        BOTH the live config and the candidate a second time and the gate
        promotes again, so a promotion costs two further replays. An applied
        change carries ``confirmation: { decision, baseline_metrics,
        candidate_metrics }``; one that did not hold up reports
        ``not_confirmed`` and applies nothing; a second replay that errors
        reports ``measurement_failed``. Supplied metrics are not re-measured.
        """

    def gate_skill_deployment_live(self, request_json: str) -> str:
        """Gate a skill's deployment capability against its provenance on the daemon.

        Folds the named skill's **live** track record into the decision
        (arXiv 2602.12430 "Agent Skills"). ``request_json`` is ``{ skill_name,
        provenance, requested_tier }`` where ``requested_tier`` is
        ``"read_only" | "sandbox_edit" | "full_access"``. The daemon overrides
        the provenance's lifecycle counts with the skill's real success/fail
        record, so a skill failing in the field is denied despite an official
        signature. Returns the ``SkillDeploymentDecision`` JSON. Live counterpart
        to the stateless ``gate_skill_deployment`` helper.
        """

    def enforce_skill_deployment_live(self, request_json: str) -> str:
        """Enforce a skill's deployment at load time against the session ledger.

        arXiv 2602.12430 "Agent Skills" Slice 4 — the HITL bridge. ``request_json``
        is ``{ skill_name, provenance, requested_tier }``; the daemon gates the
        skill (folding its live track record), then resolves the verdict against
        standing operator decisions: ``Allow``/``Downgrade`` deploy autonomously,
        a ``Deny`` is overridden/blocked/pending. Returns ``{ decision,
        enforcement, pending_approval? }``; a pending approval is resolved via
        ``permission.approve``/``permission.reject`` by the returned
        ``fingerprint``.
        """

    def permission_get_tier(self) -> str:
        """The standing permission tier granted to this connection's session.

        One of ``"read_only" | "sandbox_edit" | "full_access"`` — the tier every
        ``submit_proposal`` on this connection is judged against
        (Parslee-ai/car#890).
        """

    def permission_set_tier(self, tier: str) -> str:
        """Set this connection's standing permission tier; returns the granted tier.

        ``tier`` is ``"read_only" | "sandbox_edit" | "full_access"``. Lets a
        binding client govern its own session — most usefully by tightening it:
        dropping to ``read_only`` makes the runtime escalate any write this
        client proposes to a human instead of running it. Whenever the daemon
        runs under a host token, every tier change, lowering included, needs
        the host role; a connection without it is refused, so an agent
        connection can neither self-elevate nor change its own tier at all.
        """

    def ingest_skill_governed(self, request_json: str) -> str:
        """Ingest a skill through the deployment gate on the daemon.

        arXiv 2602.12430 "Agent Skills" — the loader integration. ``request_json``
        carries the skill fields (``name``, ``code``, ``platform``, ``persona?``,
        ``url_pattern?``, ``description?``, ``supersedes?``, ``task_keywords?``)
        plus ``provenance?`` and ``requested_tier``. The daemon gates + enforces
        against the session ledger and **only ingests when deployment is
        permitted**, stamping the granted ceiling onto the skill. Returns ``{
        ingested, node?, decision, enforcement, pending_approval? }``; a pending
        deny is resolved via ``permission.approve``/``permission.reject`` by the
        returned ``fingerprint``.
        """

    def adopt_skill_pack(self, request_json: str) -> str:
        """Adopt a skill pack through the daemon deployment gate.

        `request_json` carries `pack` and optional `requested_tier` (default
        `read_only`). Original-recipient-bound engines treat supplied publisher
        signature, scan and provenance claims as untrusted candidate metadata.
        Legacy unbound local operator engines retain their manifest/provenance
        contract. The JSON receipt reports `loaded`, `pending`, `refused`,
        `requested_tier`, `provenance` and `trusted_signers`. Receiver-bound pending
        reviews include the original `recipient`, `candidate_digest`, requested tier
        and exact `fingerprint`. Resolve that fingerprint through the receiver's
        approval authority, then re-adopt. Unchanged admitted skills retain their
        receiver-owned outcomes and health during partial-pack replay.
        """

    def persist_memory(self, path: str) -> int:
        """Persist the memory graph to ``path`` (JSON, flat format).

        Daemon-side write. Returns the number of records written.
        ``path`` is sandboxed under ``~/.car/memory/``: relative paths
        land under the base; absolute paths must already be under the
        base; ``..`` segments and symlinks pointing out of the sandbox
        are rejected.

        **Writes the whole graph, not a subset.** ``path`` chooses the
        destination file; it does not select the contents. On an unbound session
        that graph is the daemon-wide shared one, so per-project files each end
        up holding every project's facts. Set ``CAR_MEMORY_NAMESPACE`` for a file containing only one project's
        facts (car-releases#79/#80).
        """

    def load_memory(self, path: str, replace: bool = False) -> int:
        """Load memory from ``path``. Returns the number of facts loaded.

        Daemon-side read with the same ``~/.car/memory/`` sandboxing as
        :func:`persist_memory`. Reads the :func:`persist_memory` format. The
        daemon's own snapshot files are refused (``daemon-shared.json`` and any
        ``*.v2.json``, and for a supervised agent anything but its own graph's
        file): the daemon loads and saves those itself. The daemon saves the
        loaded graph, so it survives a restart.

        **``path`` names a file, not a namespace.** This REPLACES the graph the
        connection is bound to — by default the daemon's SHARED graph, common to
        every unbound session and to facts ingested over MCP. Replacing that one
        discards every other session's in-memory facts, so the daemon refuses it
        unless ``replace=True`` (car-releases#91), and announces a
        ``memory.shared_graph.replaced`` host event when it does. To load your
        own memory instead, set ``CAR_MEMORY_NAMESPACE`` in the host process or
        call :func:`set_memory_namespace` to bind a private graph
        (car-releases#79/#80); the shared daemon transport puts it on the
        ``session.auth`` handshake for you. ``replace`` has no effect on a
        private graph, which a load always replaces.
        """

    def chat_event(
        self, session_id: str, kind: str, delta: Optional[str] = None
    ) -> None:
        """Stream one delta of a chat turn back to the daemon as an
        ``agent.chat.event`` notification (the agent-chat surface).

        Called from an ``agent.chat`` handler (see
        :func:`register_chat_handler`); the daemon rewrites each event to
        ``agents.chat.event`` for the host that issued ``agents.chat``, keyed
        by ``session_id``. ``kind`` is one of ``token`` | ``tool_call`` |
        ``done`` | ``error``; ``delta`` carries the text (omit for a bare
        signal). Matched to the turn by ``session_id`` alone; use
        :meth:`chat_turn_event` to name the turn.
        """

    def chat_turn_event(
        self,
        session_id: str,
        turn_id: str,
        kind: str,
        delta: Optional[str] = None,
    ) -> None:
        """:meth:`chat_event` for the turn the daemon named ``turn_id``.

        Pass the ``turn_id`` from the turn's ``agent.chat`` params, and the
        daemon matches the frame to that turn rather than to whichever turn
        holds ``session_id`` when it arrives, so a turn the host replaced
        cannot end its successor (car#2668).

        Stops come the same way: the daemon's ``agent.chat.cancel`` carries
        ``{session_id, turn_id?}``. The binding drops a queued turn the Stop
        names and earlier queued turns while its ordering entry is retained;
        a newer handler is then not notified (#2838). Each client queue retains
        up to 1,024 named identities across sessions. An absent, unseen or
        evicted ID drops all this client's queued session turns and permits its
        own cancellation handler to receive the Stop, which can affect newer
        work. The one-at-a-time bridge declares ``stops_by_turn_id: true``
        within this bounded-history contract.
        """

    # --- Foreman ------------------------------------------------------

    def foreman_plan(
        self, goal: str, repo: str | None = ..., max_attempts: int | None = ...
    ) -> str:
        """Decompose a coding ``goal`` into a footprint-annotated, scheduled
        subtask plan. ``repo`` defaults to the daemon's cwd. Returns a JSON
        ``ForemanPlanReport`` string."""
        ...

    def foreman_run(
        self,
        goal: str,
        repo: str | None = ...,
        adapter: str | None = ...,
        verify_command: list[str] | None = ...,
        union_verify_command: list[str] | None = ...,
        max_attempts: int | None = ...,
        distributed: bool | None = ...,
        workers: list[str] | None = ...,
        *,
        chat_session_id: str | None = ...,
    ) -> str:
        """Plan a coding ``goal``, then farm the subtasks to an external coding
        CLI (``adapter``, default ``claude-code``) in isolated worktrees, gating
        each worktree and the integrated union. ``verify_command`` is the
        per-worktree regression check; ``union_verify_command`` is the
        integrated-union goal check (falls back to ``verify_command``).

        ``chat_session_id`` is for a caller bound to a supervised agent: the
        ``session_id`` of the host's ``agents.chat`` turn it is answering,
        which it needs to call this at all. Such a caller may not pass
        ``verify_command`` or ``union_verify_command``.

        ``distributed`` spreads the subtasks over every CAR instance that has
        this repository and is enrolled as a fleet worker; ``workers`` narrows
        placement to named instances. This host is always in the pool, and the
        merge gate always runs here.

        **Spends real agent quota** — on other machines too, when distributed.
        Returns JSON ``{ plan, ran, run?, placements? }``."""
        ...

    # --- Fleet --------------------------------------------------------

    def fleet_inventory(self) -> str:
        """This instance's agents, capabilities, and models — one
        ``InstanceInventory`` JSON object. The same report peers receive over
        A2A, plus this session's own registered tools and learned skills."""
        ...

    def fleet_composite(
        self, include_remote: bool | None = ..., timeout_ms: int | None = ...
    ) -> str:
        """Every agent, capability, and model across this daemon and every
        reachable CAR instance, folded so one row names every instance that
        offers it. ``include_remote`` defaults to true. ``timeout_ms`` bounds
        each peer individually: a sleeping machine appears as an unreachable row
        carrying the reason, never a missing one. ``roster`` says whether this
        daemon knows its own devices yet, ``own_certificate`` whether it holds
        a device certificate for its current key, and ``own_devices`` lists
        each own device on the sync roster with how it is reached and why not.
        Returns ``FleetComposite`` JSON."""
        ...

    def fleet_worker_get(self) -> str:
        """Whether this instance takes farmed-out coding work, and under what
        limits. Returns ``{ config, profile }`` JSON."""
        ...

    def machine_capacity(self) -> str:
        """This machine's load rating (``plenty`` / ``tight`` /
        ``overloaded``), the findings behind it and the raw sample. Returns
        ``CapacityAssessment`` JSON: ``{ rating, sampled_at_ms, findings:
        [{ signal, rating, reason }], sample, sample_interval_ms,
        stale_after_ms }``."""
        ...

    def fleet_worker_set(
        self,
        accepts_work: bool | None = ...,
        repos: list[str] | None = ...,
        max_parallel: int | None = ...,
        local_parallel: int | None = ...,
        dispatches_per_hour: int | None = ...,
        max_subtask_secs: int | None = ...,
        allowed_tools: list[str] | None = ...,
        fetch_missing_base: bool | None = ...,
        fetch_remote: str | None = ...,
        build_jobs: bool | None = ...,
    ) -> str:
        """Enroll (or withdraw) this instance as a fleet worker.

        **Operator-only, and a real grant**: enrolling lets a trusted peer run a
        coding CLI against the checkouts named in ``repos``. Only the fields
        supplied change.

        The limits belong to this machine, not the caller:
        ``dispatches_per_hour`` budgets one peer's spend (concurrency is not a
        spend bound), ``max_subtask_secs`` caps the timeout a sender asks for,
        and ``allowed_tools`` is intersected with whatever the dispatch
        requests. ``fetch_missing_base`` makes this machine a **runner**: rather
        than decline a base commit it lacks, it fetches from ``fetch_remote``
        (its own, default ``origin``). ``build_jobs`` turns serving your own
        devices' Cargo builds and tests on or off; the daemon accepts it only
        from a person and records who and when. Returns ``{ config, profile }``
        JSON."""
        ...

    # --- Tools & policies ---------------------------------------------

    def register_tool(self, name: str) -> None: ...

    def register_tool_schema(self, schema_json: str) -> None:
        """Register caller-settable ``ToolSchema`` fields as a user-defined tool.

        The daemon assigns ``source = "user_defined"``; callers cannot claim
        another origin.
        """
        ...

    def list_tools(self) -> str:
        """Tools registered on this runtime, as a JSON array of ``ToolSchema``.

        Every schema includes its runtime-assigned ``source``
        (``builtin|user_defined|subprocess|mcp``). Sorted by name, so two calls
        with no registration in between are
        byte-identical and can be diffed. Counterpart to
        :meth:`register_tool` / :meth:`register_tool_schema`, which had none:
        a caller could add tools but never ask what was actually in effect, so
        a governed or read-only deployment could not prove "only these tools
        are callable" (Parslee-ai/car#892).
        """

    def server_schema(self) -> str:
        """Return the daemon release's wire schema as JSON.

        `{schema, digest, digest_algorithm, car_version}`. The version is read
        from the running binary at serve time and is not part of the digested
        document, so the digest tracks wire shape alone. Within ``schema``,
        ``coverage.rpc_results`` and ``coverage.journal_event_payloads``
        partition the source-derived inventories into exact ``covered`` and
        ``uncovered`` lists.
        """

    def unregister_tool(self, name: str) -> int:
        """Remove a tool by name; returns how many were removed.

        ``0`` means nothing matched — not an error, so cleanup code can call
        this unconditionally. Drops the tool from both the runtime's registry
        and its schema map, so the model stops seeing it and the validator
        stops accepting it (Parslee-ai/car#892).
        """

    def register_policy(
        self,
        name: str,
        rule: str,
        target: Optional[str] = None,
        key: Optional[str] = None,
        pattern: Optional[str] = None,
        value_json: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> None:
        """Register a policy, checked before each action this runtime runs.

        ``rule`` is one of: ``"deny_tool"``, ``"deny_tool_param"``,
        ``"require_state"``, ``"deny_connector"``. See ``docs/agent-ir-spec.md`` for the
        semantics of each.

        ``session_id`` is refused with ``RuntimeError``: these bindings
        run against the daemon, which scopes a policy only through
        ``policy.register {session_id}`` on a session opened with the
        ``session.policy.open`` JSON-RPC method. Without it, the policy
        is global. See ``docs/proposals/per-session-policy-scoping.md``.
        """

    def unregister_policy(self, name: str) -> int:
        """Remove a global policy by name; returns how many were removed.

        ``0`` means nothing matched — not an error, so cleanup code can
        call this unconditionally. Counterpart to :meth:`register_policy`,
        which had none: a policy registered over the wire could only be
        cleared by restarting the daemon (Parslee-ai/car#623).

        Session-scoped policies are WS-only, mirroring
        :meth:`register_policy`'s own ``session_id`` restriction — close
        the session to drop them.
        """

    def list_policies(self) -> str:
        """Global policies in force, as a JSON array of ``{name, description}``.

        Without this a caller could register a policy but never ask what
        was enforced, so an action rejection could not be explained
        beyond its own message.
        """

    def open_session(self) -> str:
        """Open a policy-scoping session and return its opaque id.

        Hosts that drive multiple concurrent agent contexts through
        one CarRuntime call this once per context, then pass the id
        to subsequent :meth:`register_policy` and
        :meth:`execute_proposal` calls so per-context rules stack on
        top of any global ones. Embedded only; daemon mode uses the
        ``session.policy.open`` WS JSON-RPC method.
        """

    def close_session(self, session_id: str) -> bool:
        """Close a session and drop every policy scoped to it.

        Returns ``True`` if a session by that id existed; ``False``
        if it didn't (already closed, never opened). Embedded only.
        """

    def set_replan_config(
        self,
        max_replans: int,
        delay_ms: Optional[int] = None,
        replan_on_rejected: Optional[bool] = None,
    ) -> None:
        """Configure auto-replan on action failure. ``0`` disables (default).

        ``replan_on_rejected`` (default ``False``): when ``True``,
        validator/policy/capability rejections (not just runtime failures) also
        trigger rollback + replan.
        """

    def event_count(self) -> int:
        """Return the number of events in the eventlog.

        In Daemon mode, raises ``RuntimeError`` when the daemon is
        unreachable instead of silently returning 0 (#146).
        """

    def tool_poll(self, handle: str) -> Optional[str]:
        """Drain buffered chunks + status for a detached tool invocation (C2).

        ``handle`` is the ``tool_handle`` a detached ToolCall action
        (``invocation_mode: "streaming" | "long_running"``) returned as its
        output. Returns the ``ToolPollResult`` JSON string
        ``{handle, tool, action_id, status, chunks, result?, error?}``, or
        ``None`` for an unknown / already fully-consumed handle.
        """

    def tool_cancel(self, handle: str) -> bool:
        """Request cooperative cancellation of a detached tool invocation (C2).

        Returns ``True`` when the handle was known (the invocation is sealed
        ``cancelled`` unless already terminal), ``False`` for an unknown
        handle.
        """

    def event_query(self, query_json: str) -> str:
        """Structured audit query over the event log (G2).

        ``query_json`` is an ``EventQuery`` object
        (kinds/action_id/proposal_id/since/until/data_matches/limit); returns
        ``{count, events}`` as a JSON string, most-recent-first. Reads only
        this connection's session log, not other connections'. The
        exception: for a host or orchestrator session the daemon first
        copies ``worker_started`` / ``worker_starts_omitted`` events into
        that log (docs/websocket-protocol/workers.md). ``events_stats``,
        ``event_cost_by_agent`` and ``verify_event_log_chain`` read the same
        per-connection log.
        ``ActionFailed.data`` includes ``params_digest``, ``expected_effects``,
        and ``error_class``
        (``timeout|rejected_by_policy|tool_error|validation|unknown``), never
        raw parameters. ``ActionSucceeded.data`` includes the first two.
        """

    def event_retention(self, policy_json: Optional[str] = None) -> str:
        """Get/set this connection's event-log retention policy (G2).

        Pass a ``{max_events, max_age_secs}`` JSON string to install it, or
        ``None`` to read the current policy. Returns a JSON string.
        Separately, the daemon deletes finished per-client journals at
        startup once they are older than 30 days or beyond the 1,024 newest;
        that limit is fixed, not set by this policy.
        """

    def enable_event_log_hash_chaining(self) -> None:
        """Turn on tamper-evident hash chaining for the session event log (A9).

        Every event appended from now on links to its predecessor by a
        content hash. Idempotent.
        """

    def verify_event_log_chain(self) -> str:
        """Verify this connection's session event log's tamper-evidence chain (A9).

        Returns ``{"verified": n}`` (chained events verified) or
        ``{"tampered_at": i}`` (index of the first interior
        edit/deletion/reorder) as a JSON string. Head/tail truncation is not
        detectable (no anchored head hash).
        """

    def event_cost_by_agent(self) -> str:
        """Per-agent token/cost report (G3), folded from this connection's
        metered inference events. Returns a JSON array of
        ``{agent, calls, tokens_in, tokens_out, cost_usd, priced_calls,
        subscription_calls, unpriced_calls, ambiguous_reports,
        ambiguous_reported_cost_usd}``. ``cost_usd`` sums the priced calls
        only; an unpriced call's cost is unknown, not $0. Calls naming no
        agent are the ``"unattributed"`` row. ``ambiguous_reports`` are
        sub-agent self-reports CAR could not tie to one run, with their
        reported dollars in ``ambiguous_reported_cost_usd``: listed apart,
        never in ``calls`` or ``cost_usd``.
        """

    def metrics_summary(self) -> str:
        """Live operational metrics rollup (G1) as a JSON string —
        success/error rate, cost, latency, approvals, gate rejections, and the
        per-agent cost breakdown. ``cost_usd`` is the fold over the retained
        window; ``cumulative_cost_usd`` is the monotonic lifetime spend
        (survives retention trims). ``cognitive_congestion`` covers only the
        connection that asked; the person's own host connection also gets
        ``collaboration_reach``, counts for its account on this CAR.
        """

    def metrics_alerts(self, thresholds_json: Optional[str] = None) -> str:
        """Evaluate live metrics against thresholds (G1).

        ``thresholds_json`` is an ``AlertThresholds`` object (or ``None`` for
        defaults); returns ``{summary, alerts}`` as a JSON string. The
        ``max_cost_usd`` budget is checked against the monotonic
        ``cumulative_cost_usd`` counter, so a retention trim never un-fires
        the ``cost_overage`` alert.
        """

    def heal_status(self) -> str:
        """Heal status as JSON (``heal.status``): the one ``state`` (``off``,
        ``blocked``, ``idle``, ``working``, ``awaiting_merge``, ``verifying``,
        ``escalated``) and the one ``reason`` for it, ``cadence_secs``,
        ``daily_budget_usd``, the ``work`` in flight (each with its
        ``dedup_key``, ``phase``, ``round``, ``occurrence``, ``branch`` and
        pull request), the detectors and detection counts,
        ``config_warnings``, the hand-in ``targets``/``orgs``/``rejected``/
        ``discovered``, the last idle-pull sweep as ``pull`` (its room,
        reviewer budgets, held items with why, and admitted items it could not
        place; absent before the first sweep), and the ``spend_meter``."""
        ...

    def heal_run(
        self, *, chat_session_id: str | None = None, item: str | None = None
    ) -> str:
        """Run heal now (``heal.run``). Without ``item``: one heal tick
        (detect, repair, merge, verify, hand-in issues), returning the
        ``heal.status`` object as JSON. With ``item`` (``owner/repo#number``):
        runs that one handed-in issue with the attended configuration and
        returns the sweep report ``{outcomes, skipped_overlap}``; a handed-in
        issue gets a pull request only. ``chat_session_id`` is
        for a caller bound to a supervised agent: the ``session_id`` of the
        host's ``agents.chat`` turn it is answering, which it needs to start
        a run."""
        ...

    def heal_detections(self, query_json: Optional[str] = None) -> str:
        """List active heal detections as JSON (``heal.detections``):
        ``{detections, total, offset, limit, next_offset?}``. Each detection
        includes its route and optional local issue path. Recurring tool
        failures add ``eligible``, a secret-safe ``reconstructed_call``
        (``tool`` plus exact ``params``) and optional owner-private
        ``reconstructed_call_path``. Every detection carries a 1-based
        ``occurrence``: a ``scheduled_task_problem`` that cleared and came
        back is a new occurrence. ``query_json`` carries ``kind``,
        ``severity``, ``since``, ``offset``, and bounded ``limit`` (max 500).
        """

    def heal_dismiss(self, dedup_key: str) -> str:
        """Dismiss one detection by its dedup key (``heal.dismiss``): append
        an operator dismissal marker without deleting history; heal never
        repairs a dismissed key. Returns ``{dedup_key, dismissed,
        already_dismissed, dismissed_at}`` as JSON. An unknown key, or a
        resolved ``scheduled_task_problem`` key, is refused.
        """

    # --- Execution ----------------------------------------------------

    def verify_proposal(self, proposal_json: str) -> str:
        """Statically verify ``proposal_json``. Returns JSON.

        Result shape: ``{"valid": bool, "issues": [...]}``.
        """

    def execute_proposal(
        self,
        proposal_json: str,
        tool_fn: Callable[[str], str],
        session_id: Optional[str] = None,
        scope_json: Optional[str] = None,
    ) -> str:
        """Execute a proposal against the daemon's executor (F3 parity).

        One-call convenience matching NAPI's ``executeProposal``: routes this
        proposal's ``tools.execute`` requests only to ``tool_fn``. Concurrent
        calls on one runtime are serialized, and the process-wide handler from
        :func:`register_tool_handler` is never replaced.
        The returned serialized ``ProposalResult`` adds ``rolled_back: true``
        to an ``ActionResult`` that succeeded before an abort restored proposal
        state; false is omitted. Detect rollback from this field, never from
        the human-readable warning in ``error``.
        Accepted owner ``messaging.send`` output includes ``topic_id``,
        ``queued``, and ``delivered``. A soft non-send returns
        ``delivered:false`` with ``reason``; poll ``conversation.get`` while
        the floor retries until the deadline.

        ``tool_fn`` is called as ``tool_fn(call_json)`` for each host-tool
        action — ``call_json`` is
        ``{"tool","params","action_id","request_id","timeout_ms"}``
        — and must return a JSON-encoded result string (same contract as
        :func:`register_tool_handler`). ``timeout_ms`` is the action's
        declared budget in milliseconds when the action declared one
        (``None`` otherwise); the host tool runner may use it to bound
        its own work.

        ``session_id`` — when set, scopes per-action policy validation
        to the named session opened via :meth:`open_session`. Global
        policies still apply, plus the session's. See
        ``docs/proposals/per-session-policy-scoping.md``.

        ``scope_json`` — optional serialized ``RuntimeScope``
        (``{"callerId": "...", "tenantId": "...", "claims": {...}}``)
        for multi-tenant deployments. When ``tenantId`` is set, the
        runtime routes per-action state R/W through the tenant-scoped
        view so distinct tenants can't observe each other's keys
        (Parslee-ai/car#187 phase 3). Single-tenant callers omit.

        The daemon owns the executor; this binding supplies only the scoped
        callback bridge. Use :meth:`submit_proposal` with
        :func:`register_tool_handler` when one persistent handler should serve
        many explicit submissions.
        """

    def submit_proposal(
        self,
        proposal_json: str,
        session_id: Optional[str] = None,
        scope_json: Optional[str] = None,
    ) -> str:
        """Submit a proposal for daemon-side execution using the
        persistent ``tools.execute`` handler registered via
        :func:`register_tool_handler` (Parslee-ai/car-releases#38).

        Symmetric to NAPI's ``submitProposal``. The first call on this
        ``CarRuntime`` installs the daemon-side bridge that dispatches
        ``tools.execute`` requests to the process-wide stored Python
        handler; subsequent calls reuse the bridge. Re-calling
        :func:`register_tool_handler` swaps the handler atomically
        without re-installing the bridge — proposals already in flight
        pick up the new callable on their next ``tools.execute``
        round-trip.

        Fails fast with ``RuntimeError`` when no handler is registered.
        Otherwise the daemon would reject every host-tool action with
        a -32000 error mid-proposal.

        Returns the daemon's ``proposal.submit`` response JSON
        (execution result, artifacts, final status) as a string.

        ``session_id`` — when set, scopes per-action policy validation
        to a session opened via the daemon's ``session.policy.open``
        JSON-RPC method.

        ``scope_json`` — optional serialized ``RuntimeScope``
        (``{"callerId": "...", "tenantId": "...", "claims": {...}}``)
        for multi-tenant deployments. Forwarded under ``scope`` to
        ``proposal.submit``; the daemon routes through
        ``Runtime::execute_scoped`` when ``tenantId`` is set so
        tenant-scoped state writes (car#187 phase 3) apply. Single-
        tenant callers omit.
        """

    # --- Inference ----------------------------------------------------

    def infer(
        self,
        prompt: str,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        intent_json: Optional[str] = None,
        *,
        attempt_id: Optional[str] = None,
    ) -> str:
        """Generate text. Returns the model's plain-text completion.

        ``attempt_id`` is an optional opaque id you mint for this attempt
        (1-128 characters of ``A-Z a-z 0-9 . _ : -``). The daemon writes it
        on the call's spend-ledger rows, so you read this call's own bill
        back with ``events.query`` ``{"agent": ..., "data_matches":
        {"attempt_id": ...}}`` rather than by order or token counts
        (car#4797).

        Direct TypeSafe takes a JSON prompt with state/questions/optional
        assets, omitting model, and returns decision JSON (non-streaming).

        ``intent_json`` is an optional serialized ``IntentHint``
        (``{"task": ..., "prefer_local": ..., "prefer_fast": ...,
        "prefer_quality": ..., "high_stakes": ..., "require": ...}``) — see
        ``docs/proposals/policy-intent-surface.md``. ``high_stakes`` forces the
        strongest quality posture for consequential/irreversible work. When
        provided, the
        adaptive router uses it to filter candidates and bias the score
        profile. Mutually compatible with ``model``: if ``model`` is
        set, the intent is recorded for telemetry but does not change
        the routing decision.
        """

    def build_workflow(self, request_json: str) -> str:
        """Build a runnable workflow from a natural-language goal via the
        daemon's builder. ``request_json`` is ``{goal, existing?,
        max_attempts?}``; the daemon catalog (registered tools + models) is
        authoritative, so the tool cross-check fires. Returns
        ``{valid, workflow, issues, warnings, attempts}`` as JSON.
        """

    def generate_image(self, request_json: str) -> str:
        """Generate an image from a text prompt, or from pictures plus a prompt
        that says what to change, via the daemon's local image models.
        ``request_json`` is a ``GenerateImageRequest``
        (``{prompt, model?, width?, height?, steps?, guidance?, seed?,
        output_path?, input_image_path?, reference_image_paths?, ...}``);
        returns ``GenerateImageResult`` JSON. FFI
        analogue of the ``image.generate`` WS method (car-releases#70)."""

    def generate_video(self, request_json: str) -> str:
        """Generate a video from a text/image prompt via the daemon's installed
        LTX/MLX models. ``request_json`` is a ``GenerateVideoRequest``; returns
        ``GenerateVideoResult`` JSON. FFI analogue of the ``video.generate`` WS
        method (car-releases#70)."""

    def infer_tracked_with_request(self, request_json: str) -> str:
        """Generate with full tracking from a JSON-serialized
        ``GenerateRequest``.

        This request-shaped form exposes every generation field, including
        ``params.strict_model``. It mirrors NAPI
        ``inferTrackedWithRequest(requestJson)`` and returns the daemon's full
        inference-result JSON unchanged. It is the full path:
        :meth:`infer_tracked` is intentionally basic and does not take
        sampling or reasoning knobs.

        Generation controls live under ``params``: ``stop`` (list of str) ends
        the output before the earliest stop sequence (sent natively where the
        provider takes it and cut by CAR on every backend; ``stop_reason`` is
        ``"stop_sequence"`` when CAR cut it); ``reasoning_effort`` (``"low"``,
        ``"medium"``, ``"high"``, ``"xhigh"``) sets effort on remote reasoning
        models (OpenAI, OpenRouter, Codex, Anthropic), is dropped silently on
        Google, Vertex, Bedrock, Parslee-managed lanes (``parslee/*``), local
        and non-reasoning models (except gpt-oss on vllm-mlx, which takes an
        explicit level as its chat template's ``reasoning_effort``), and
        overrides the level derived
        from ``budget_tokens`` (below 4096 low, below 16384 medium, otherwise
        high); ``thinking`` is Qwen3-only and does nothing on remote models.
        When both recovery passes report usage, ``usage.retained_input_tokens``
        gives the input size of the retained pass, including cached tokens.
        ``usage.reasoning_tokens`` is present when the provider reports it
        (OpenAI chat and Responses, non-streaming), as a subset of
        ``completion_tokens`` (car-releases#107, #108).
        ``usage.recovered_cost`` (``{provider_usd, estimated_usd}``) is present
        only on a turn recovered from a discarded thinking pass, beside
        ``usage.reported_cost_usd``, which keeps provider charges only:
        ``estimated_usd`` is the catalog price of each pass without an accepted
        provider charge (no usage, or usage with a missing or refused charge),
        each at its own model on its actual or estimated usage, and ``0.0``
        when the catalog has no price.

        ``client_ref`` is an opaque correlation token echoed verbatim in the
        ``inference.runner.invoke`` payload and otherwise ignored by CAR. A
        delegated-inference host with several calls in flight uses it to map an
        invoke back to its own request state — ``call_id`` is minted by the
        daemon only after this call, so it cannot serve that purpose. Hosts
        previously had to smuggle an id through ``prompt``, which worked only
        because delegated models ignore it (car-releases#78).

        A failure raises ``RuntimeError`` with attributes ``code`` (the
        JSON-RPC code, ``None`` when no daemon response arrived), ``data``
        (the daemon's error data or ``None``; ``data["kind"]`` names the
        failure, such as ``"rate_limited"`` or ``"auth_rejected"``, and
        ``data["status"]`` is the provider's HTTP status when it sent one) and
        ``spend_refused`` (``True`` for a spend refusal). Branch on those, not
        on the message (car#1695).
        """

    def infer_tracked(
        self,
        prompt: str,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        context: Optional[str] = None,
        tools_json: Optional[str] = None,
        messages_json: Optional[str] = None,
        tool_choice: Optional[str] = None,
        parallel_tool_calls: Optional[bool] = None,
        intent_json: Optional[str] = None,
        images_json: Optional[str] = None,
        *,
        attempt_id: Optional[str] = None,
    ) -> str:
        """Generate with full tracking. Returns JSON.

        With ``attempt_id`` (named as on ``infer``) the result also carries
        ``attempt_id``, ``call_ids`` (the spend-ledger calls this request was
        billed for, in settle order, each readable with ``events.query``),
        ``pending_call_ids`` (calls it admitted whose bill is not written
        yet) and ``settled`` (false while a bill could still be added). A
        daemon error then carries the same fields in its ``data`` plus
        ``billed`` and ``dispatched`` (``true`` billed, ``false`` nothing
        reached a provider and nothing was billed, ``null`` not known yet). Only
        ``infer_tracked_with_request`` raises with that ``data`` attached.

        Result shape:
        ``{"text", "tool_calls", "usage": {input_tokens, output_tokens},
        "model_used", "trace_id", "latency_ms",
        "time_to_first_token_ms", "stop_reason"}``.

        ``local_last_resort`` is present and true ONLY when CAR appended a
        model installed through CAR (under CAR's models dir or with an install
        receipt; a model only in the shared Hugging Face cache is skipped and
        named with ``car models adopt``) behind a remote-only chain and that
        model actually served the turn. An explicitly selected local model is not marked.

        ``auth_fallback_from`` is present ONLY when a candidate earlier in
        the fallback chain was skipped because its credential was
        **rejected** (not merely absent) and a later model then answered.
        It names that dead lane, so a caller can tell the user their
        sign-in lapsed instead of silently serving a different model
        (Parslee-ai/car#888). Absent on the common path.

        ``fallback_from`` is a LIST of every candidate the chain moved
        past, in the order it tried them:
        ``[{"candidate", "reason"}, ...]``, where ``reason`` is one of
        ``"credential_rejected"``, ``"credential_absent"``,
        ``"rate_limited"``, ``"quota_exhausted"``, ``"timed_out"`` or
        ``"failed"``. Absent when the first candidate served. Before this,
        a run whose backbone changed because of a rate limit or a timeout
        recorded no cause anywhere, so a surprising result got attributed
        to the code rather than to the model swap
        (Parslee-ai/car#1351).

        ``reason`` is classified from the runtime's typed error, not from
        error prose. ``"credential_rejected"`` is deliberately BROADER
        than ``auth_fallback_from``: it covers a provider refusing an API
        key, whose remedy is to fix the key, not to sign in. Do not derive
        one field from the other.

        ``time_to_first_token_ms`` is wall-clock from request start to
        the first sampled token. Populated by the local Candle/MLX
        paths; ``null`` for non-streaming remote calls.

        ``stop_reason`` is the raw provider termination reason (OpenAI
        ``finish_reason``, Anthropic ``stop_reason``, Google
        ``finishReason``); ``null`` for local backends or providers that
        don't report one. ``"length"``/``"max_tokens"``/``"MAX_TOKENS"``
        means the output was truncated at the token cap. On local Qwen3
        hybrid-thinking models it is also set to ``"thinking_recovered"``
        when reasoning consumed the whole token budget and the runtime
        retried with reasoning suppressed to produce a direct answer (its
        usage and latency then count both passes), or
        ``"thinking_truncated"`` when even that retry was empty
        (car-releases#60).

        ``intent_json`` — see :meth:`infer`.

        ``images_json`` — JSON-encoded list of ``ContentBlock`` image
        variants:
        ``[{"type": "image_base64", "data": "<b64>", "media_type": "image/png"}]``
        or ``[{"type": "image_url", "url": "https://…", "detail": "auto"}]``.
        Vision-capable hosted models (Claude 3.5+/4.x, GPT-4o, Gemini)
        accept these directly; non-vision providers raise a structured
        error from the daemon. See #230.
        """

    def infer_with_context(
        self,
        prompt: str,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        intent_json: Optional[str] = None,
    ) -> str:
        """Generate text grounded with memory context built from ``prompt``.

        ``intent_json`` — see :meth:`infer`.
        """

    def infer_with_context_tracked(
        self,
        prompt: str,
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        intent_json: Optional[str] = None,
    ) -> str:
        """Like ``infer_with_context`` but returns the full tracked JSON result.

        ``intent_json`` — see :meth:`infer`.
        """

    def infer_stream(
        self,
        prompt: str,
        on_event: Callable[[str], None],
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        context: Optional[str] = None,
        tools_json: Optional[str] = None,
        tool_choice: Optional[str] = None,
        parallel_tool_calls: Optional[bool] = None,
        intent_json: Optional[str] = None,
    ) -> NoReturn:
        """Unsupported ABI-compatibility stub that always raises ``RuntimeError``.

        Connect to ``car-server`` directly and use the ``infer_stream``
        JSON-RPC method plus ``inference.stream.event`` notifications. The
        callback is never invoked by this stub.
        """

    def embed(self, texts: List[str], model: Optional[str] = None) -> str:
        """Generate embeddings. Returns JSON ``{"embeddings": [[float, ...], ...]}``."""

    def rerank(
        self,
        query: str,
        documents: List[str],
        model: Optional[str] = None,
        top_n: Optional[int] = None,
        instruction: Optional[str] = None,
    ) -> str:
        """Rerank ``documents`` against ``query`` via a cross-encoder."""

    def classify(
        self,
        text: str,
        labels: List[str],
        model: Optional[str] = None,
        *,
        attempt_id: Optional[str] = None,
    ) -> str:
        """Classify ``text`` against candidate ``labels``.

        With ``attempt_id`` (named as on ``infer``) the daemon's result also
        carries ``attempt_id``, ``call_ids``, ``pending_call_ids`` and
        ``settled`` beside
        ``classifications`` (car#4797).

        A registered TypeSafe direct row precedes the managed default and
        uses its named key from CAR's store, independently of Parslee.
        Returns a JSON array of ``{label, score}``, best first. With
        ``model="parslee/jev"`` (TypeSafe's Jev through Parslee; also the
        default when ``model`` is omitted, no classifier preference or direct
        row is configured, and you are signed in to Parslee) ``score`` is the model's probability for the
        label. On a generative model
        ``score`` is a normalized match strength between the model's reply
        and the label, not a probability; labels match case-insensitively
        with ``_``/``-``/punctuation read as spaces. Raises when the reply names
        none of the labels.
        """

    def tokenize(self, model: str, text: str) -> str:
        """Encode ``text`` via the named local model's tokenizer.

        Returns a JSON-encoded list of u32 token IDs, raw — no
        chat-template wrapping, no BOS prepending. Pair with
        :meth:`detokenize` for byte-identical round-trip. Remote
        models are not supported and the call raises.
        """

    def detokenize(self, model: str, tokens: List[int]) -> str:
        """Decode token IDs back to text. Inverse of :meth:`tokenize`."""

    # --- Speech runtime -----------------------------------------------

    def prepare_speech_runtime(self) -> str:
        """Provision the managed speech runtime. Returns its root path.

        The returned root is the one :meth:`speech_health` / ``car speech
        doctor`` report. The first call on a fresh machine builds a Python
        venv and can take minutes; afterwards it is a no-op. The path is not a
        success signal: on Apple Silicon the runtime is a fallback behind the
        native MLX backends, so a bootstrap that cannot run degrades instead of
        failing. Read ``speech_health().runtime.installed`` for the real state.
        """

    def search(self, query: str, max_results: Optional[int] = None) -> str:
        """Web search. The daemon resolves the backend: the signed-in Parslee
        account's hosted search when available, else a bring-your-own
        ``TAVILY_API_KEY``, else a keyless DuckDuckGo fallback. Returns JSON
        ``{query, source, results[]}``. A DuckDuckGo search the provider
        throttles (HTTP 202, 403 or 429, or its challenge page), or one made
        while CAR is backing off from it, raises an error rather than
        returning empty results."""

    def web_fetch(self, url: str) -> str:
        """Fetch a URL and extract readable text (keyless; companion to
        ``search``). Returns JSON ``{url, status, content_type, title?, text}``.
        Only the first 8 MiB of the body are read; a longer page's ``text``
        ends in ``…[truncated]…``."""

    def transcribe(
        self,
        audio_path: str,
        model: Optional[str] = None,
        language: Optional[str] = None,
        prompt: Optional[str] = None,
        timestamps: Optional[bool] = None,
    ) -> str:
        """Transcribe a local audio file. Returns JSON."""

    def synthesize(
        self,
        text: str,
        model: Optional[str] = None,
        voice: Optional[str] = None,
        language: Optional[str] = None,
        speed: Optional[float] = None,
        output_path: Optional[str] = None,
        format: Optional[str] = None,
        reference_audio_path: Optional[str] = None,
        reference_text: Optional[str] = None,
        voice_instruction: Optional[str] = None,
    ) -> str:
        """Synthesize speech from ``text``. Returns JSON describing the output."""

    # --- Models -------------------------------------------------------

    def list_models(self) -> str:
        """List local models. Returns JSON."""

    def pull_model(self, name: str) -> str:
        """Download a model by name. Returns its filesystem path."""

    def remove_model(self, model_id: str, *, force: bool = False) -> str:
        """Remove a receipt-backed CAR-managed artifact. Returns result JSON.

        ``force=True`` also removes an artifact CAR holds no install receipt
        for — a link, or an interrupted install (links into the Hugging Face
        cache, no weights) — at the model's managed path. Shared cache blobs
        are never deleted.
        """

    def adopt_model(self, model_id: str) -> str:
        """Adopt an already-usable local artifact into CAR ownership."""

    def model_resource_policy_get(self) -> str:
        """Return saved policy, evaluated budget, and hardware total as JSON."""

    def model_resource_policy_set(self, policy_json: str) -> str:
        """Persist an exact resource-policy JSON object."""

    def model_preflight(self, model_id: str, context_tokens: int = 0) -> str:
        """Evaluate a local model without downloading or loading it."""

    def list_models_unified(self) -> str:
        """List local + remote models from the unified registry.

        Returns a JSON array of objects with fields ``id``, ``name``,
        ``provider``, ``capabilities``, ``param_count``, ``size_mb``,
        ``context_length``, ``available``, ``is_local``,
        ``operator_managed_external_runtime``, ``weights_ready``,
        ``downloads_weights``, ``max_output_tokens``,
        ``public_benchmarks``, ``cost``, ``car_enabled``, ``can_remove``,
        ``in_use``, ``management_evidence``, ``removal_incomplete``, ``fit``, ``estimated_peak_mb``,
        ``platform_compatible``, ``deprecated``, ``media``,
        ``credential_required``, ``credential_presence``,
        ``unavailable_reason``, ``family``, ``version``, ``source_kind``,
        ``vendor``, and ``auditor_vendor``.
        ``source_kind`` is the row's source ``type`` tag (``codex_cli``,
        ``remote_api``, ``proprietary``, ...), which keeps two routes to one
        model apart. ``vendor`` and ``auditor_vendor`` carry the daemon's
        canonical model/auditor vendor classification (or ``None`` when unknown
        or ineligible as an independent auditor).
        ``available`` means CAR can use the model here — for a local MLX
        entry with a declared ``hf_repo`` that is ``True`` before a byte is
        fetched, because it lazy-downloads on first use — whereas
        ``weights_ready`` means the weights are already on disk (remote
        models, having none to install, report ``True``). Older daemons omit
        ``weights_ready``; it defaults to ``False`` rather than failing.
        ``downloads_weights`` is ``True`` only for entries whose weights CAR
        fetches before use (GGUF, MLX, whisper.cpp, and CAR-owned managed
        vLLM-MLX). When it is ``False`` — OS-provided models such as
        ``windows/speech-synthesis:os`` and ``apple/foundation:default``,
        operator-managed servers such as raw vLLM-MLX and Ollama, and every
        remote entry — there
        is nothing to install, so ``weights_ready`` is meaningless and the CLI renders
        ``INSTALLED`` as ``-``. Do not substitute ``is_local``: OS-provided
        models are local but download nothing. A raw external vLLM-MLX
        row instead sets ``operator_managed_external_runtime=True`` and is not
        local, even for a loopback endpoint; only CAR-owned managed vLLM-MLX
        is charged and supervised as local. Older daemons omit
        ``downloads_weights``; it defaults to ``False`` rather than failing.
        ``max_output_tokens`` is the registry-declared per-model output
        ceiling (``null`` when the entry omits it; callers then fall back
        to a fraction of ``context_length``). ``public_benchmarks`` is a list of
        ``{name, score, harness?, source_url?, measured_at?}`` with
        ``score`` on a 0.0–1.0 scale; the built-in catalog ships this
        empty and it is populated via curated registry data.

        ``cost`` is the model's declared prices —
        ``{input_per_mtok, output_per_mtok, cache_read_input_per_mtok,
        cache_write_input_per_mtok, pricing_tiers, audio_per_minute?,
        per_1k_characters?, size_mb, ram_mb}`` — in USD per 1M tokens, with
        ``pricing_tiers`` a list of ``{min_prompt_tokens, ...prices}``
        prompt-size overrides (the highest threshold not above the whole
        prompt, cached tokens included, wins). ``audio_per_minute`` and
        ``per_1k_characters`` are speech prices (USD per minute of audio,
        per 1,000 characters) that will price speech calls once those calls
        are metered; they are omitted when unset. Every price is
        nullable and ``null`` means **unpriced, not free**: a local model
        declares no prices, and a caller that reads that as ``0`` publishes
        a fabricated cost. The managed ``parslee/…`` alias rows carry the
        same prices as the upstream row they front, and this response
        carries no upstream identifier for them. That holds for this
        catalog view; ``models.search`` entries carry these same fields, fit
        annotation included, and additionally name ``family`` / ``version``
        for every row (the upstream model family for a managed alias).
        Daemons older
        than this field omit ``cost`` entirely; it deserializes to
        all-``null`` rather than failing the response.

        ``fit`` (``"fits" | "too_big" | "unknown"``), ``estimated_peak_mb``
        and ``platform_compatible`` say whether the row fits the machine the
        daemon runs on, by the same rule ``models.recommend`` uses against
        the active resource policy; remote rows always read ``fits`` /
        ``null`` / ``True`` because their memory is the server's.
        ``unknown`` never means too big and is what an older daemon's rows
        read as. ``deprecated`` mirrors the catalog flag; ``family`` and
        ``version`` are published for local rows only (``null`` for remote
        rows, which is how this view keeps carrying no upstream identifier
        for managed aliases). The list is never filtered by the daemon —
        hide on ``fit`` in the client, as ``car models list`` does.
        """

    def register_model(self, schema_json: str) -> str:
        """Register a ``ModelSchema`` via the daemon's
        ``models.register`` JSON-RPC method
        (Parslee-ai/car-releases#39). Persisted to
        ``~/.car/models.json`` and registered in the running daemon
        at once, so inference and model listings see it with no
        restart.

        A reserved credential (``OPENAI_API_KEY``, ``ANTHROPIC_API_KEY``,
        the AWS keys, the other names ``car keys`` stores, and the
        credentials CAR stores for itself, in any case) may be sent only to
        its provider's own host unless the operator registers the row. An
        unsupervised runtime on the daemon's machine presents the local host
        credential and is the operator; a runtime in a process launched as a
        supervised agent (``CAR_AGENT_ID`` or ``CAR_AGENT_TOKEN`` set) never
        does, and is refused such a row, with
        an error naming the remedy: a gateway-specific credential name in
        ``api_key_env``, or ``car models register``. Only this method
        presents the host credential: the generated ``models_register``
        wrapper and ``daemon_call("models.register", …)`` make the
        ordinary call.

        Returns JSON ``{"id", "registered", "live", "path"}``.
        """

    def assistant_identity_get(self) -> str:
        """``assistant.identity.get`` — the name the flagship assistant answers
        to.

        Returns JSON ``{"name", "spellings", "aliases", "user_name", "role",
        "focus_areas", "apps", "brand", "updated_at_unix"}``. ``aliases`` is
        the derived match set (name and
        spellings crossed with "hey"/"ok"/…), longest first — hosts match wake
        phrases against it locally so their matcher works before the daemon
        answers. ``brand`` is the fixed product name and never changes;
        ``name`` is what this user calls the assistant.

        Ungated — a name is not a credential. A malformed ``identity.json``
        raises rather than silently answering with the default name.
        """

    def assistant_identity_set(self, request_json: str) -> str:
        """``assistant.identity.set`` — name the assistant. Host/local-auth
        gated on the daemon, because a rename repoints the voice wake word.

        ``request_json`` is ``{"name"?, "spellings"?, "user_name"?, "role"?,
        "focus_areas"?, "apps"?}``. Every field is optional and unset fields are
        preserved. Focus values are calendar/email/files/browser/research/
        writing/other. Pass ``None`` to clear any profile field. Returns the
        updated identity JSON.
        """

    def messaging_config_get(self, request_json: str | None = None) -> str:
        """``messaging.config.get`` — read one channel's approval-transport
        config (enabled flag, allowlisted handles, whether a pairing is in
        flight). Host/local-auth gated on the daemon. ``request_json`` is an
        optional ``{"channel"?}`` selector — ``channel`` is ``"imessage"`` |
        ``"slack"``, default ``"imessage"``. Returns ``MessagingConfigView``
        JSON (which carries a ``channel`` key naming the channel it describes).
        """

    def messaging_config_set(self, request_json: str) -> str:
        """``messaging.config.set`` — mutate one channel's approval-transport
        config. The ONLY allowlist/config-mutation path; host/local-auth
        gated. ``request_json`` is a ``MessagingConfigSetRequest``
        (``{"channel"?, "enabled"?, "allowlisted_handles"?, "add_handles"?,
        "remove_handles"?, "bot_token"?, "app_token"?, "slack_channel"?,
        "quiet_hours"?, "clear_quiet_hours"?, "calendar_busy_holds"?}``).
        ``quiet_hours`` (``{"start", "end", "zone"}``, iMessage only) sets the
        owner's quiet window; ``clear_quiet_hours: True`` removes it;
        ``calendar_busy_holds`` (iMessage only) holds owner notices while a
        chosen calendar account shows the owner busy. ``channel`` is
        ``"imessage"`` | ``"slack"``, default ``"imessage"`` when absent
        (back-compat). For ``channel: "slack"``, supplying BOTH ``bot_token``
        (``xoxb-``) and ``app_token`` (``xapp-``) provisions them into the OS
        keychain (MC-9); only a keychain reference is persisted to the config —
        the bearer values never land on disk nor echo back. Returns the updated
        ``MessagingConfigView`` JSON.
        """

    def messaging_pairing_start(self, request_json: str | None = None) -> str:
        """``messaging.pairing.start`` — mint a fresh high-entropy pairing
        code for one channel to display ONLY in the local UI; the paired device
        sends it back to bind its handle. Host/local-auth gated.
        ``request_json`` is an optional ``{"channel"?}`` selector
        (``"imessage"`` | ``"slack"``, default ``"imessage"``). Returns
        ``MessagingPairingStartResponse`` JSON (``{"pairing_code", "config"}``).
        """

    def messaging_pairing_status(self, request_json: str | None = None) -> str:
        """``messaging.pairing.status`` — whether a pairing is in flight on one
        channel and (host gated) the active code. ``request_json`` is an
        optional ``{"channel"?}`` selector (``"imessage"`` | ``"slack"``,
        default ``"imessage"``). Returns ``MessagingPairingStatusResponse``
        JSON.
        """

    def messaging_status(self, request_json: str | None = None) -> str:
        """``messaging.status`` — the real runtime liveness of one channel's
        approval transport, computed daemon-side so a host UI can render a
        SINGLE readiness state (enabled · watcher running · FDA · paired) plus
        last-delivered + last-error. Host/local-auth gated. ``request_json`` is
        an optional ``{"channel"?}`` selector (``"imessage"`` | ``"slack"``,
        default ``"imessage"``). Returns ``MessagingStatusView`` JSON.
        """

    def messaging_test_send(self, request_json: str | None = None) -> str:
        """``messaging.test_send`` — send a fixed, clearly-labeled self-test
        message to one channel's paired handle and return ``{"ok", "error"}``
        synchronously. A pure send probe: it mints NO approval/pairing mapping
        and resolves nothing. Host/local-auth gated. ``request_json`` is an
        optional ``{"channel"?}`` selector (``"imessage"`` | ``"slack"``,
        default ``"imessage"``). Returns ``MessagingTestSendResponse`` JSON.
        """

    def recommend(self, use_case: str, tier: str, cloud_ok: bool) -> str:
        """Recommend models for this machine + intent. ``use_case``/``tier``
        are snake_case enum values (e.g. ``"coding"``, ``"most_capable"``);
        ``cloud_ok`` lets cloud models compete. Returns the
        ``RecommendationSet`` JSON (``{"picks", "not_enough_memory", "note",
        "memory_ceiling_mb"?}``): the policy's local-model ceiling the fit
        verdicts were judged against, when one is in force. Each
        recommendation carries ``estimated_peak_mb``, its estimated peak
        resident memory at the recommender's context (``0`` when its memory
        is not this machine's).
        """

    def coder_start(
        self,
        repo: str,
        intent: str,
        *,
        contract_json: str | None = None,
        contract_source: str | None = None,
        subscribe: bool | None = None,
        headless: bool | None = None,
        engine: str | None = None,
        max_iterations: int | None = None,
        model: str | None = None,
        repair_invokes: int | None = None,
        transient_retries: int | None = None,
        browser: bool | None = None,
        lattice_json: str | None = None,
        isolate_external_network: bool | None = None,
        external_api_key_credential: bool | None = None,
        distributed: bool | None = None,
        workers: list[str] | None = None,
        discussion_id: str | None = None,
        base: str | None = None,
        trust_source_repo: str | None = None,
        benchmark: bool | None = None,
        organization_id: str | None = None,
        personal: bool | None = None,
        chat_session_id: str | None = None,
        images_json: str | None = None,
        mcp_tools: list[str] | None = None,
        client_request_id: str | None = None,
    ) -> str:
        """Start a coder session (built-in coding agent): provisions an
        isolated git worktree of ``repo`` and derives a verifiable outcome
        contract from ``intent``. ``images_json`` is a JSON array of inline
        ``image_base64`` blocks with standard base64 ``data`` and ``media_type``.
        It requires a daemon with Coder image support. Omit it or
        pass ``"[]"`` for a text-only start.
        ``client_request_id`` is your own id for this start, for example a
        UUID: 1 to 128 letters, digits, ``-``, ``_``, ``.`` or ``:``. If the
        answer is lost, send the same id with the same options again: the daemon
        returns the task the first call made, in whatever state it is now, with
        ``already_started: true``, and starts nothing. The same id with a different request is refused. Refused
        when the daemon is too old to recognise a repeat.
        ``contract_json`` supplies caller-owned
        OutcomeContract JSON instead: the daemon validates it, skips model
        derivation, and runs it verbatim; it is invalid for Agent projects.
        Supplying it approves none of its network checks: a check that needs
        network adds ``"network_approved": true``, and an unflagged network
        check is held under Not verified.
        ``contract_source`` is ``"supplied"`` by default; ``"derived"``
        preserves model-derived network and credential restrictions while the
        provided contract is evaluated on another tree.
        ``benchmark=True`` marks the run as a benchmark: it is saved with the
        session and only changes where clients show the run once finished.
        ``headless=True`` declares that nobody is attached to answer approval
        or ``ask_user`` prompts; approval-required actions fail closed
        immediately while policy-allowed actions remain allowed.
        ``engine`` is ``"auto" | "native" |
        "external[:agent_id]"`` (default auto). A caller bound to a supervised
        agent runs ``external``/``foreman`` engines only with
        ``chat_session_id``, the ``session_id`` of the host's ``agents.chat``
        turn it is answering, and without it runs ``auto`` on the native
        loop. ``model`` pins the native
        loop's inference model for this session (e.g. ``"parslee/reasoning"``),
        overriding ``~/.car/coder.toml``; blank/omitted = the config default,
        then adaptive routing. ``max_iterations`` is an explicit cap; ``None``
        or ``0`` means unlimited. Contract checks carry optional
        ``timeout_secs``; absent means run until exit, subject to the silence
        watchdog. Live events use optional
        ``tool_result.worktree_changed``, positional
        ``check_started.index``/``total``, and additive
        ``check_completed.result`` keys ``command``, ``started_at``,
        ``network_isolation`` (``"sandboxed"``, ``"unwrapped_approved"``, or
        ``"unavailable"``), ``secret_isolation`` (``"sandboxed"`` or
        ``"unavailable"``, default unavailable for old records),
        ``evidence_dir``, ``evidence_files``, runtime-injected ``env``, and
        ``cwd``; ``output_tail`` keeps its type and size bound but is redacted
        with the evidence scrub.
        ``iteration_started.max == 0`` means unlimited. Returns, in this order,
        ``{"session_id", "state", "engine", "requested_engine", "engine_ran",
        "worktree", "base", "contract", "outcomes_path", "outcome_groups",
        "outcome_count", "dropped_outcomes", "baseline",
        "baseline_gates_nothing", "model", "browser", "journal_path"}`` JSON.
        ``engine`` is the RESOLVED
        choice; ``requested_engine`` is what the caller ASKED for, which
        resolution can differ from (``"auto"`` that picks claude-code and an
        explicit ``"external:claude-code"`` both leave ``engine`` reading
        ``"external:claude-code"``) and is ALWAYS recorded when a session
        starts on this version, so ``None`` means a session persisted by an
        older daemon. ``engine_ran`` is the engine that produced the outcome
        (``"native"`` after an external engine fell back); it is ``None``
        until one has, so always ``None`` in THIS reply, and ``None`` on an
        older session too. ``baseline`` is the contract's per-check red-green
        baseline against the untouched worktree and ``baseline_gates_nothing``
        says every check already passed; ``model`` is the effective pin
        (``null`` = adaptive); ``browser`` echoes the effective opt-in; and
        ``journal_path`` is the ``car_eventlog`` JSONL this session journals
        to.
        ``outcomes_path`` names the
        ``<state_dir>/<session_id>.outcomes.md`` review artifact;
        Contract checks may carry ``credentials: list[str]``. Declaration
        grants nothing; a supplied contract approves its own declarations,
        while model-derived outcomes keep ``approved_credentials`` empty.
        Check results expose only value-free ``credential_sources`` labels and
        ``credentials_withheld``. ``outcome_groups`` is ``[{group,
        outcomes:[{id,text,check,network_approved,approved_credentials?}]}]``;
        each ``id`` is stable after confirmation and is never renumbered,
        ``outcome_count`` is its
        total, and ``dropped_outcomes`` is
        ``[{kept,dropped,group,reason}]``. The WebSocket-only event stream adds
        ``outcomes_step {step,group?,phase,outcomes?,detail?}``,
        ``outcome_dropped {kept,dropped,group,reason}``, and
        ``outcomes_written {path,groups:[{group,outcomes}]}``,
        ``verification_started {round}``,
        ``outcome_verdict {outcome_id,verdict,probes}``, and
        ``audit_completed {provider,model_served,family,findings,unresolved}``.
        ``distributed`` farms a **foreman** session's subtasks across every
        reachable CAR instance that can serve the repository instead of this
        machine alone; the merge-verify gate and delivery stay on the
        orchestrating host, so the run still produces a gated pull request.
        Only foreman decomposes a goal into subtasks, so any other engine runs
        locally and reports that it did. Off by default — it spends agent quota
        on other machines. ``workers`` restricts placement to named instances.
        ``repair_invokes`` is the external
        engine's hypothesis budget (fresh repair invocations after a red pass;
        recurrence escalation needs >= 2 to reach the model) and
        ``transient_retries`` its availability budget (re-invocations after the
        CLI process died mid-run) — deliberately separate, since one buys a
        hypothesis and the other buys a retry. ``browser=True`` explicitly
        exposes the assistant's browser tools for this session; they remain
        absent by default, policy-gated, and recorded in coder events.
        ``lattice_json`` (``'{"project": ..., "capabilities": [...]}'``) joins
        the run to the CAR Lattice, so Claude Code, Codex and CAR
        agents can find this coder by capability, and gives the native loop
        peer and work-claim tools; it selects the native engine.
        ``isolate_external_network=True`` runs an external engine with no route
        off the machine (no web search or fetch, browser, app connectors or MCP
        servers; shell without network); an engine that cannot guarantee it
        refuses. ``external_api_key_credential=True`` lets an external engine
        authenticate with an ambient provider API key (``ANTHROPIC_API_KEY``,
        ``OPENAI_API_KEY``, ...); otherwise those keys are removed and the
        engine uses its own login. ``discussion_id`` names a
        ``coder.discuss`` conversation this run was distilled from: its agreed
        constraints ride into contract derivation, so a rule stated once in the
        discussion need not be restated in the intent, and the session records
        the provenance. An unknown id is an error, never a silently ungrounded
        run. ``base`` is a commit-ish to start the worktree at instead of the
        repository's ``HEAD`` (e.g. another developer's published branch); the
        daemon resolves it to a full SHA, echoed as ``base`` in the reply
        (``None`` = ``HEAD``), and an unknown revision fails the start before
        anything is provisioned. Not valid with a managed project.
        ``mcp_tools`` scopes the MCP run credential the session hands its
        external CLI or Foreman workers to those tools (car#4113): an empty
        list allows none, and it is refused for the native engine, an
        organization-bound session and a ``--no-auth`` daemon.
        Sessions live in the daemon; live ``coder.event`` streaming is
        WebSocket-only (``coder.subscribe``).

        .. versionchanged:: 0.44.0
           The options are keyword-only. They were five consecutive positional
           optionals a caller could silently mis-order; passing them
           positionally now raises ``TypeError``.

        ``organization_id`` runs the session in one organization a signed-in
        login holds; a repository declaring ``[organization] id`` accepts only
        its own org. ``personal=True`` runs org-less work even where a default
        org applies. Omitted: the repository's org, else your default org (a
        distributed run is refused), else personal.
        """

    def coder_confirm_contract(
        self, session_id: str, contract_json: str | None = None
    ) -> str:
        """Confirm the proposed outcome contract (optionally replacing it
        with the edited ``contract_json``) and start the work loop. A check in
        the edited JSON may carry ``network_approved: true`` and
        ``approved_credentials: list[str]``. Credential approval is limited to
        names declared by that exact check; changing its name, command, or
        declarations drops carried approval. Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call."""

    def coder_list(self) -> str:
        """List coder sessions (live and persisted), newest first.

        Rows carry ``excluded_artifacts`` as ``{path, reason, size_bytes}``
        records when review staging withheld generated files. They may report
        ``state == "verifying"`` and ``failure_kind == "verification"``."""

    def coder_get(self, session_id: str) -> str:
        """Full coder session detail, including contract and check results.

        If restart adoption found a check in flight, ``interrupted_checks``
        contains ``{"name", "completed": False, "rerun_required": True}``
        entries with no verdict. ``evidence_dir`` names the durable session
        evidence root and ``evidence_bytes`` reports its recursive size.
        Each ``last_check_results`` entry carries ``network_isolation`` and
        ``secret_isolation`` plus
        optional value-free ``credential_sources`` and
        ``credentials_withheld`` fields. Credential values never appear in the
        result or its ``env`` map.
        ``excluded_artifacts`` lists ``{path, reason, size_bytes}`` records
        withheld from the current review and delivery staging pass.
        The response also carries ``outcomes_path``,
        the full ``outcomes {source,groups,not_verified,not_in_this_version,
        dropped,missing_groups,critic_ran,main_behaviour?}`` record, where
        ``not_verified[].check`` is the full held ``ContractCheck`` object
        rather than only its name and
        ``main_behaviour {request,tested_by,other_checks}`` names the checks
        CAR's critic said test the main change (absent means it gave no usable
        answer, or the task was continued with a new request; never that the
        change is tested), an optional ``main_behaviour_warning`` sentence to
        show beside the approve action while the contract is proposed (omitted
        when there is nothing to say or by an older daemon), and
        ``contract_derivation {calls,prompt_tokens,completion_tokens,cost_usd,
        billing,models}`` where billing is ``"metered" | "subscription" |
        "unknown" | None``; derivation usage is separate from execution-loop usage.
        After independent verification starts, ``verification`` carries
        ``{round,grades,probes,isolation,audit?,not_checked?,kept_on_this_mac?,
        person_confirmed?}``. ``person_confirmed [{outcome_id,prerequisite,
        tree_id,answered_by}]`` lists ``UNPROVEN`` outcomes the person confirmed
        themselves for that exact tree. Delivery requires every grade to be
        ``PASS`` or so confirmed, and a clean different-family audit attestation. A Build an Agent session may instead
        carry no audit and ``not_checked`` (why it was saved without an
        independent check); with ``kept_on_this_mac: True`` (an agent that keeps
        everything on this Mac) it also has no grades, and delivery needs
        neither."""

    @overload
    def coder_respond(self, session_id: str, text: str) -> str: ...

    @overload
    def coder_respond(self, session_id: str, text: str, steer: bool) -> str:
        """Answer a question, or queue native guidance with steer=True.
        Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call."""

    @overload
    def coder_approve_merge(
        self, session_id: str, approve: bool, accept_finding: bool | None = None
    ) -> str:
        """Approve (publish the ``car/coder/<id>`` branch in the repo) or
        deny (abandon) a coder session awaiting merge approval. Agent-project
        approvals include ``agent_id`` and daemon-derived ``registry_path``.
        A session waiting on a no-change finding (``needs_you == "finding"``)
        is accepted only with ``accept_finding=True``: nothing is published
        and the reply is ``{"state": "reported", "branch": None}``. A plain
        approve on a finding, or ``accept_finding`` on a diff, is refused.
        Successful delivery replies include ``excluded_artifacts`` from the
        exact staging pass used by the commit. Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call."""

    @overload
    def coder_approve_merge(
        self, session_id: str, approve: bool, accept_finding: bool | None = None,
        delivery: str | None = None,
    ) -> str:
        """Choose checkout or branch delivery; checkout support is preflighted."""

    def coder_cancel(self, session_id: str, reason: str | None = None) -> str:
        """Cancel a coder session: stop the loop and abandon. ``reason`` names a
        non-operator cause and is recorded as ``cancelled: <reason>``; omit it
        only when a person cancelled. During standalone
        contract drafting it removes the unpublished worktree; later
        cancellation preserves unfinished work for recovery. Returns
        ``{"state", "already_terminal", "message", "worktree", "recoverable"}``.

        An already-finished session **succeeds** rather than raising: ``state``
        keeps its pre-existing name and type, ``already_terminal`` is ``True``,
        and ``message`` names what already happened. Callers that cancel
        unconditionally on shutdown depend on that. Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call."""

    def coder_watch(self, renew: bool | None = None) -> str:
        """The current session list AND registration for
        ``coder.session_changed`` on this connection, atomically (registered
        under the same lock the list is snapshotted under, so no session slips
        through the gap). Notifications are WebSocket-only, same contract as
        ``coder.subscribe``.

        Each row carries the pre-existing ``{"session_id", "state", "intent",
        "repo", "engine", "iterations", "updated_at", "live", "error"}`` plus
        ``requested_engine`` (the engine the caller asked for; ``engine`` is
        the RESOLVED choice — ALWAYS recorded when a session starts on this
        version, so ``None`` there means a session persisted by an older
        daemon) and ``engine_ran`` (the engine that produced the outcome,
        ``"native"`` after an external engine fell back — ``None`` until one
        has, i.e. a run still in progress or one that never reached an engine,
        and on older sessions) — plus
        ``needs_you`` (``"contract" | "question" | "approval" | "auth" |
        None``), ``needs_you_label`` (daemon-owned wording so every client says
        the same thing), ``question_prompt``, ``auth_message``,
        ``auth_wait_secs``; ``state`` may be ``"verifying"``; and
        ``failure_kind`` (``"checks_red" | "already_satisfied" | "stalled" |
        "no_progress" | "cancelled" | "inference_unavailable" | "model_not_found" |
        "engine_fallback_then_failed" | "delivery_failed" | "interrupted" |
        "budget_exhausted" | "auth_required" | "configuration" | "infrastructure" |
        "verification" | "error"`` when failed),
        ``worktree`` (only when it still exists on disk), ``project``,
        ``result_branch``, ``model``, ``discussion_id`` and ``next_seq`` (live
        only — the ``coder.subscribe`` cursor).

        ``renew=True`` sends the lease-renewal form instead: it re-registers
        idempotently and answers ``{"was_registered": bool}`` — ``False`` means
        this connection had been shed and should take a full snapshot — and
        builds NO summaries, so it is cheap enough to call on a timer. The
        default form is unchanged."""

    def coder_unwatch(self) -> str:
        """Stop receiving ``coder.session_changed`` on this connection."""

    def coder_refresh_review(self, session_id: str) -> str:
        """Rerun a pending native review's accepted checks against the task's
        current files and restage the diff — no inference, no replanning.
        Available when ``coder_get`` reports ``review_refresh_available``.

        Returns ``{"state": "running", "review_refresh": true}``; the outcome
        arrives on the event stream. Passing checks return the session to
        ``needs_approval`` with a new diff; failing checks fail it and keep the
        worktree. Delivery still needs a separate ``coder_approve_merge``.
        Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call."""

    def coder_revise_contract(self, session_id: str, request: str) -> str:
        """Redraft a PROPOSED outcome contract from a plain-English request
        (e.g. "also verify the Windows path"). Legal only in
        ``contract_proposed``; nothing executes and the session stays at the
        gate either way. Unlimited rounds.

        Returns ``{"state", "revised", "contract", "baseline",
        "baseline_gates_nothing", "message"}``. **Check ``revised`` before
        trusting ``contract``**: on a redraft that does not validate, the
        previous contract comes back byte-identical with ``revised: False`` and
        a ``message`` explaining why, and the daemon emits a
        ``contract_revision_rejected`` event.
        Only the agent that started the run or the CAR app may call this; a run a person started also accepts any connection not bound to an agent; an agent's run never does, whether or not the daemon has a host token. To act on an agent's run with host authority, send the method through the host-management call."""

    def coder_discuss_start(
        self,
        repo: str,
        *,
        resume_id: Optional[str] = None,
        model: Optional[str] = None,
        organization_id: Optional[str] = None,
        personal: Optional[bool] = None,
        decision_class: Optional[str] = None,
        engine: Optional[str] = None,
    ) -> str:
        """Open a repo-grounded, strictly **read-only** discussion — a thinking
        surface for working out what a change should be, before a run exists.
        Bound at ``PermissionTier::ReadOnly`` with every write/shell escalation
        auto-denied, so it can never touch the repo. Returns
        ``{"discussion_id", "repo", "repo_summary"}``; a non-git path is a
        clear error.

        A new conversation records its organization by the ``coder_start``
        rule: ``organization_id`` (one a signed-in login holds), else the
        repository's declared org, else your default org, else personal;
        ``personal=True`` opens it personal even where a default applies. A
        reopened conversation (``resume_id``) keeps the organization it
        recorded, so both are refused there.

        ``engine`` names the engine the conversation's tasks will run on
        (``native``, ``external:claude-code``, ...). The reply's
        ``engine_refusal`` is ``{"engine", "message", "alternatives"}`` when
        ``coder_start`` would refuse that engine in the conversation's work
        context, with ``alternatives`` the engines it offers instead, and
        ``None`` otherwise. ``None`` does not promise a start: it is also the
        answer for Codex, and for ``external`` or ``foreman`` with no CLI named,
        where the answer depends on a login that opening a conversation does
        not read."""

    def coder_discuss_send(self, discussion_id: str, text: str) -> str:
        """Send one operator message. Returns ``{"ok", "seq"}`` where ``seq``
        is the first event this turn emits; the reply streams as
        ``coder.discuss.event`` (WebSocket-only, same contract as
        ``coder.event``)."""

    def coder_discuss_promote(self, discussion_id: str) -> str:
        """Distill the discussion into ``{"discussion_id",
        "proposed_intent", "constraints"}``. **Starts nothing** — no worktree,
        no branch, no session. Show ``proposed_intent`` (never the transcript)
        for the operator to edit, then pass it to ``coder_start`` with
        ``discussion_id`` so the agreed constraints reach contract derivation.
        Callable repeatedly."""

    def coder_discuss_close(self, discussion_id: str) -> str:
        """Close a live discussion now, cancelling any turn in flight. A
        discussion otherwise outlives the connection that opened it; it stays
        saved and reopens with ``coder_discuss_start(repo, resume_id=...)``."""

    def coder_discuss_archive(self, discussion_id: str, archived: bool = True) -> str:
        """Hide one of the caller's saved conversations from the default
        list, or bring it back with ``archived=False``. Nothing is removed:
        the row stays in ``coder_discuss_list()["saved"]`` with ``archived``
        true, and the conversation still reopens. Another principal's id, or
        an unknown one, is refused as unavailable. Returns
        ``{"ok": true, "archived": ...}``."""

    def coder_discuss_undo(
        self,
        discussion_id: str,
        paths: Optional[List[str]] = None,
        started_ms: Optional[int] = None,
    ) -> str:
        """Put back what the conversation's newest reply not yet undone
        changed, as it was when that reply started. Files stay, and are named
        in ``undone["kept"]`` with a ``reason``, when they were edited since
        (``changed_since_the_turn``), git also changed them during the reply
        (``also_changed_by_git``), someone else changed them while it ran
        (``changed_by_someone_else``), they may have been there before it and
        CAR has no copy from then (``no_copy_from_before``), or CAR cannot tell whether the
        conversation or someone else did (``may_be_someone_elses``). Calling it
        again walks back one more reply. An empty list is refused.
        With nonempty ``paths``, it instead puts back
        those files, which the newest undo kept as ``may_be_someone_elses``;
        pass no other path. Pass that undo's ``started_ms`` too: the call is
        then refused, and no file changes, when another reply was undone
        since. Refused while a reply is running, while another
        Git command holds the index, and for a read-only conversation.
        Returns ``{"ok": true, "undone": {"started_ms", "restored", "kept",
        "putting_back_deletes"?, "commits_kept"}}``; ``putting_back_deletes`` names
        the ``may_be_someone_elses`` files that were not there before the reply,
        which naming them in ``paths`` deletes."""

    def coder_discuss_list(self) -> str:
        """The caller's principal's discussions: ``{"discussions":
        [{"discussion_id", "repo", "created_at", "turns", "answering", "work_context"}],
        "saved": [{"discussion_id", "repo", "created_at", "work_context", "open", "archived"}]}``.
        ``saved`` lists every saved conversation, the open ones too (``open``
        true) and archived ones (``archived`` true; the binding asks the daemon
        for them). For the default view with archived conversations hidden,
        call ``daemon_call("coder.discuss.list", "{}")``, or filter on
        ``archived``. Also the capability probe — a daemon
        predating this surface answers JSON-RPC ``-32601``."""

    def project_create(
        self,
        name: str,
        kind: str | None = None,
        *,
        existing_agent_id: str | None = None,
        builder_draft_json: str | None = None,
    ) -> str:
        """Create (or load) a CAR-managed git-backed project under
        ``~/.car/projects/``. For an agent edit, ``existing_agent_id`` names
        the registered agent to replace and ``builder_draft_json`` carries the
        seven answers plus ``template_id``, and optionally ``mail_access``,
        ``local_only`` (keep everything the agent reads on this Mac: it runs
        only on models on this Mac, its build calls no verifier or auditor
        model, and Parslee never stands in for its saved model) and
        ``working_folder``. Returns CoderProject JSON."""

    def project_list(self) -> str:
        """List managed projects, newest first."""

    def project_get(self, slug: str) -> str:
        """One project's metadata by slug."""

    def parslee_capabilities(self) -> str:
        """Discover what the signed-in Parslee account can do — identity, m365
        product entitlements, and Studio reachability. Read-only. Returns JSON.
        Returns ``{authenticated: false, hint, error?}`` when signed out; raises
        with the underlying failure when Parslee could not answer the session
        check (a rate limit, an outage, or no session answer), refused the
        stored token while renewing it was temporarily unavailable, or denied
        this signed-in account access (HTTP 403)."""

    def parslee_m365_generate_document(
        self,
        content_brief: str,
        output_file_path: str,
        document_type: str | None = None,
        title: str | None = None,
        author: str | None = None,
    ) -> str:
        """Generate a Word document from a natural-language brief, saved to the
        user's connected drive. Gated on the `aie` entitlement. document_type
        defaults to `Report`. Returns JSON `{ file_id, web_url, ... }`."""

    def declagent_list(self) -> str:
        """List registered in-daemon declarative agents. Each row carries
        ``registration_id`` once the registry has assigned one: new when the id
        is registered anew, kept across a rebuild, rename or revert."""

    def declagent_get(self, id: str) -> str:
        """One declarative agent's spec (with its ``registration_id``) plus
        daemon-derived ``registry_path``."""

    def declagent_remove(self, id: str) -> str:
        """Unregister a declarative agent."""

    def declagent_set_enabled(self, id: str, enabled: bool) -> str:
        """Enable or disable a declarative agent."""

    def declagent_revert(self, id: str) -> str:
        """Restore the immediately preceding registered spec under the same id."""

    def declagent_run_scenarios(self, id: str) -> str:
        """Re-run all stored acceptance scenarios through the build evaluator."""

    def declagent_invoke(self, id: str, input: str) -> str:
        """Run a declarative agent on an input with its saved inference
        selection. Returns ``{output, agent_said?, turns, tool_calls,
        model_served?, model?, stood_in?, model_fallbacks, error?, goal?}`` JSON; ``stood_in``
        (``{for_model, on_model, notice}``) is set when Parslee served a turn in
        place of the agent's unavailable saved model. ``model_fallbacks``
        (``[{from, to, reason}]``) lists each move to the next of the agent's
        fallback models (car#3401). ``agent_said`` holds the
        final answer, with ``output`` empty, when the run failed in a way that
        answer can't speak for."""

    def declagent_route(self, need: str, invoke: bool) -> str:
        """Route a need to the best-matching declarative agent by capability
        similarity. Returns ``{chosen, candidates, next_visited, invoked,
        result?}`` JSON. With ``invoke=True`` the top agent is run on ``need``
        and its result is included. Network-entry case only; multi-hop Forward
        chaining (``from`` / ``visited``) is WS-only."""

    def declagent_route_split(
        self,
        need: str,
        invoke: bool,
        max_subtasks: int | None = None,
        decomposition_mode: str | None = None,
        sad_hints: int | None = None,
        sad_iterations: int | None = None,
        sad_convergence_jaccard: float | None = None,
    ) -> str:
        """Split a composite need into subtasks and route each to its
        best-matching agent. Returns ``{subtasks, count, invoked}`` JSON.
        ``max_subtasks`` caps the split (clamped to [1, 10]; None = default 5).
        With ``invoke=True`` each subtask's chosen agent runs."""

    def declagent_routing_stats(self) -> str:
        """Read-only view of the learned routing topology: per-agent success
        stats and directed agent->agent edge weights. Returns ``{agents,
        edges}`` JSON."""

    def discovery_resolve(self, need: str, limit: int | None = None) -> str:
        """AgentDNS-style discovery: resolve a need into ranked CAR-local
        services, each named under ``agentdns://org/category/name``. Providers:
        declarative agents, observe-only registry services
        (``~/.car/registry/``, kind ``registry``), MCP connector tools,
        external CLIs, A2A peers, and an opt-in remote root. Returns
        ``{services, count}`` JSON. ``limit`` caps results (clamped to [1, 50];
        None = default 5)."""

    def discovery_report(self, identifier: str, outcome: str) -> str:
        """Record a discovery-routed run's outcome (``"success"`` |
        ``"failure"``) into the routing learning store, keyed by the service's
        ``agentdns://`` identifier — for EVERY provider kind (connector,
        registry, external, a2a, declarative). This is the feedback loop
        ``discovery_resolve``'s success prior learns from. Returns
        ``{identifier, outcome, successes, failures}`` JSON."""

    def discovery_route_compose(
        self,
        need: str,
        max_subtasks: int | None = None,
        decomposition_mode: str | None = None,
        sad_hints: int | None = None,
        sad_iterations: int | None = None,
        sad_convergence_jaccard: float | None = None,
        candidates_per_step: int | None = None,
        rerank: bool = False,
    ) -> str:
        """Compose a decompose/retrieve/plan route over all discoverable
        services. Returns ``{plan, decomposition, candidates, metadata}`` JSON.
        Planning only; callers invoke returned targets through existing
        governed surfaces."""

    def setup_plan(self, use_case: str, tier: str, cloud_ok: bool) -> str:
        """Build a concrete onboarding plan (machine summary, top pick,
        alternatives, needs-more-memory, note) as JSON."""

    def detect_upgrades(self) -> str:
        """Detect upgrades (curated + upstream, channel-gated). Returns JSON."""

    def check_upgrade_nudge(self, inference_active: bool) -> str:
        """The current proactive-upgrade decision (poll form) as JSON."""

    def dismiss_upgrade(self, dismiss_key: str) -> str:
        """Dismiss an upgrade nudge by its ``dismiss_key`` so it never re-fires."""

    def update_prefs_get(self) -> str:
        """Get update preferences as JSON."""

    def update_prefs_set(self, prefs_json: str) -> str:
        """Set update preferences (JSON ``UpdatePreferences`` shape). Returns
        the stored preferences JSON."""

    def route_model(self, prompt: str, intent_json: Optional[str] = None) -> str:
        """Pick a model for ``prompt``. Returns the routing decision as JSON,
        including ``candidates``: the advisory ranking of every scored model
        (``{model_id, reliability, score, selected, in_band}``) so callers can
        see why a model won and what the alternatives cost in reliability terms.
        Empty on explicit-model and cold-start paths where no ranking occurred.

        ``intent_json`` — optional JSON-serialized ``IntentHint``; notably
        ``exclude_models`` ("any capable model that is NOT this one") for
        adversarial-reviewer separation (car#358). Each entry may be a catalog
        model id **or** a model name — the two differ for most models, and the
        name is what a result reports as the model it used, so the identifier
        you have in hand always works (car#889). Add ``strict_exclusions: true``
        when generation must fail rather than use an excluded last resort.
        ``on_device_only: true`` routes only to models CAR runs on this machine
        (MLX, Candle GGUF, a CAR-managed vLLM-MLX, Apple's on-device model; not
        an Ollama or external vLLM-MLX endpoint) and returns no route when none
        is left; generation with it refuses a requested model elsewhere.
        ``never_download: true`` routes only to models usable without a
        download (a local model must already be installed) and returns no
        route when none is left; generation with it refuses a requested model
        that is not installed, naming the ``car models pull`` command that
        installs it.

        ``reliability`` is a catalog prior (published benchmark, else the
        curated ``frontier``/``balanced`` tier tag, else conservative-unknown)
        shrunk toward the model's graded-outcome quality as evidence
        accumulates; a model with no history sits exactly at its prior. To feed
        a graded result back, keep the ``trace_id`` from ``infer_tracked`` and
        send ``outcomes.resolve_pending`` within 900 seconds of the call
        ending; for a model CAR did not serve, use ``record_external_grade``.
        Each candidate lists the outside grades it pooled under
        ``external_grades``. The prior ladder and the outcome channels are in
        the ``models.route`` section of the WebSocket protocol reference."""

    def model_stats(self) -> str:
        """Return per-model performance profiles as JSON."""

    def outcome_scoreboard(self) -> str:
        """Return the persistent outcome scoreboard as JSON, folded from the
        durable outcome ledger: ``{rows: [{model_id, success_count, fail_count,
        inconclusive_count, total_input_tokens, total_output_tokens, avg_quality,
        avg_latency_ms, success_rate, tokens_per_success, usd_per_success}],
        total_successes, total_failures, total_inconclusive, total_usd,
        overall_usd_per_success, model_count, receipts}``. Rows are sorted
        cheapest-correct-outcome first. Cross-session and outcome-denominated
        (unlike ``model_stats``, the live in-memory profiles)."""

    def record_external_grade(self, grade_json: str) -> str:
        """Record a graded result for a model the daemon did not serve, such as
        an outside head-to-head (``outcomes.record_external_grade``).
        ``grade_json`` is ``{model_id, task, quality, n?, source,
        allow_unknown_model?}``: ``quality`` in ``[0, 1]`` is the mean over
        ``n`` cases (default 1, at most 100), ``task`` is ``generate | embed |
        classify | code | reasoning``, ``source`` names the grader. Returns JSON
        ``{model_id, known_model, task, source, source_key, n, source_quality,
        source_observations, source_evidence}``; a supervised agent's source is
        stored as ``agent:<id>/<source>`` (``source_key``). Routing pools
        grades into ``reliability`` capped at 8 cases per source, 8 per
        reporter and 16 in all; a source not updated for 90 days stops
        counting. A refusal (unknown model, bad bounds, a ninth current source,
        over 30 reports a minute, a failed write to disk) is JSON-RPC
        ``-32019`` with ``data.reason``."""

    # --- Skills -------------------------------------------------------

    def ingest_skill(
        self,
        name: str,
        code: str,
        platform: str,
        persona: str,
        url_pattern: str,
        task_keywords: List[str],
        description: str,
        supersedes: Optional[str] = None,
    ) -> int:
        """Save a learned skill with trigger context. Returns the node index.

        In Daemon mode, raises ``RuntimeError`` when the daemon is
        unreachable or returns a malformed response, instead of
        silently returning 0 (#146).
        """

    def find_skill(
        self,
        persona: str,
        url: str,
        task: str,
        max_results: Optional[int] = None,
    ) -> str:
        """Find skills matching the context. Returns JSON or the string ``"null"``."""

    def report_outcome(self, skill_name: str, outcome: str) -> str:
        """Record skill outcome. ``outcome`` must be ``"success"`` or ``"fail"``.

        Returns updated stats JSON. Skills auto-degrade when
        ``fail_count > success_count + 2``.
        """

    def distill_skills(self, events_json: str) -> str:
        """Distill skills from execution trace events. Returns JSON array."""

    def ingest_distilled_skills(self, skills_json: str) -> int:
        """Ingest distilled skills into the memory graph. Returns count."""

    def list_skills(self, domain: Optional[str] = None) -> str:
        """List skills (optionally filtered by domain). Returns JSON array."""

    def domains_needing_evolution(
        self,
        threshold: Optional[float] = None,
    ) -> List[str]:
        """Return domain names where skill quality has dropped below ``threshold``."""

    def repair_skill(self, skill_name: str) -> Optional[str]:
        """Repair a degraded skill via inference. Returns repaired code or ``None``."""

    def evolve_skills(self, events_json: str, domain: str) -> str:
        """Evolve skills for ``domain`` based on failed traces. Ingests + returns JSON."""

    def ingest_provisional_skills(
        self,
        skills_json: str,
        tenant: Optional[str] = None,
    ) -> int:
        """Ingest skills as validation-gated PROVISIONAL candidates on trial.

        Unlike :meth:`ingest_distilled_skills` (which trusts skills active),
        these must prove themselves before the promotion gate makes them Active.
        Returns the count ingested. See docs/solutions/gated-skill-optimization.md.
        """

    def gate_skill_candidates(self) -> str:
        """Run the skill promotion gate.

        Provisional candidates with enough trial outcomes are promoted
        (strictly-better Wilson lower bound) or rejected. Returns JSON
        ``{"promoted": [...], "rejected": [...]}`` of resolved candidate keys.
        """

    def skill_meta(self, key: str) -> str:
        """Fetch a skill's full ``SkillMeta`` by key.

        Includes lifecycle ``status`` (active/provisional), ``incumbent``,
        ``version``, and ``stats``. Returns JSON ``SkillMeta`` or the string
        ``"null"`` if no active skill node holds the key.
        """

    def export_skill(self, key: str) -> Optional[str]:
        """Export a VALIDATED skill as a portable markdown document.

        The SkillOpt ``best_skill.md`` analog. Only Active, healthy skills
        export. Returns the markdown, or ``None`` if the key is absent or not
        exportable (provisional or degraded).
        """

    def import_skill(self, markdown: str) -> bool:
        """Import a skill from a portable markdown document (digest-verified).

        Ingests as a fresh Active skill. Returns ``True`` on success; raises if
        the document is malformed or its content digest doesn't verify.
        """

    # --- Secrets ------------------------------------------------------

    def secret_put(
        self,
        key: str,
        value: str,
        service: Optional[str] = None,
    ) -> str: ...

    def secret_get(self, key: str, service: Optional[str] = None) -> str: ...

    def secret_delete(self, key: str, service: Optional[str] = None) -> str:
        """Delete a secret (idempotent). Returns JSON ``{"service", "key", "deleted"}``;
        ``deleted`` is false when nothing was stored under that name."""
        ...

    def secret_status(self, key: str, service: Optional[str] = None) -> str: ...

    def secret_available(self) -> str: ...

    def secret_list(self) -> str: ...

    # --- Permissions --------------------------------------------------

    def permission_status(
        self,
        domain: str,
        target_bundle_id: Optional[str] = None,
    ) -> str:
        """JSON `{domain, status, target_bundle_id}`. `domain` is browser |
        contacts | calendar | mail | accessibility | screen_capture | automation
        | camera | microphone | health_read | photos | reminders |
        full_disk_access. `status` is granted | denied | not_determined |
        restricted | not_applicable | restart_required | signature_changed |
        unsupported | not_responding | unknown. `unsupported` means the state
        could not be read without prompting ("can't tell"), distinct from
        `not_determined` ("never asked"): on macOS `health_read`, `automation`
        with no target, `automation`/`photos`/`reminders` while the target app
        is not running, and `calendar`/`contacts` when CAR's helper for them
        cannot answer. On macOS the check answers within 2 s;
        `not_responding` means it did not (usually an Automation target running
        but not answering Apple Events, whose access may already be granted —
        quit and reopen that app). `calendar` and `contacts` are real,
        non-prompting queries; `calendar` can also return `write_only` and
        `contacts` `limited`. `photos` and `reminders` report the Automation
        grant for Photos.app / Reminders.app, which those integrations drive.
        (car-releases#71, car-releases#95)"""
        ...

    def permission_request(
        self,
        domain: str,
        target_bundle_id: Optional[str] = None,
    ) -> str:
        """JSON `{domain, status, target_bundle_id}` with the same `status`
        values as `permission_status`. Where the OS supports a prompt this
        asks; on macOS it does not prompt and reads the current state like
        `permission_status`, so it can also report `not_responding` after
        2 s."""
        ...

    def permission_explain(
        self,
        domain: str,
        target_bundle_id: Optional[str] = None,
    ) -> str:
        """JSON `{domain, status, message, fix, target_bundle_id}` with the
        same `status` values as `permission_status`. On macOS a check that does
        not answer within 2 s reports `not_responding`, with a `message` and
        `fix` saying what to do."""
        ...

    def permission_domains(self) -> str: ...

    # --- Accounts / Calendar / Contacts / Mail / Messages / Health ----

    def accounts_list(self) -> str: ...

    def accounts_open(self, account_id: Optional[str] = None) -> str: ...

    def calendar_list(self) -> str: ...

    def calendar_events(
        self,
        start_rfc3339: str,
        end_rfc3339: str,
        calendar_ids: Optional[List[str]] = None,
    ) -> str:
        """JSON for events in [start, end]. Each event carries `status`
        (confirmed|tentative|canceled|none) and `attendees` as objects —
        {name?, email?, status?, role?, is_current_user} — from EventKit, so a
        consumer can distinguish a firm commitment from a tentative RSVP (#68).

        `external_id` (optional) is the calendar server's identity for the item
        (`EKCalendarItem.calendarItemExternalIdentifier`; Graph's `iCalUId`), so
        one meeting accepted on two accounts can be matched where the per-store
        `id` differs. Key on `(external_id, start)`: occurrences of a recurring
        EventKit event share it, and EventKit can omit it or change it until the
        event has synced to its server."""
        ...

    def calendar_create_event(self, input_json: str) -> str:
        """Returns JSON EventMutationResult; its `event` has the `calendar_events` shape, including `external_id?`."""
        ...

    def calendar_update_event(self, input_json: str) -> str:
        """Returns JSON EventMutationResult; its `event` has the `calendar_events` shape, including `external_id?`."""
        ...

    def calendar_delete_event(self, event_id: str) -> str: ...

    def contacts_containers(self) -> str: ...

    def contacts_find(
        self,
        query: str,
        container_ids: Optional[List[str]] = None,
        limit: Optional[int] = None,
    ) -> str: ...

    def mail_accounts(self) -> str: ...

    def mail_inbox(self, account_ids: Optional[List[str]] = None) -> str: ...

    def mail_mailboxes(self, account_ids: Optional[List[str]] = None) -> str:
        """Every mailbox (folder) of the given accounts, nested ones included
        on BOTH backends.

        JSON ``{available, backend, reason?, mailboxes: [...]}`` where a row is
        ``{account_id, name, full_name, unread, total}``. ``full_name`` is the
        selector to pass back as ``MessageQuery.mailbox`` — the slash-joined
        path on macOS, the folder id on Microsoft Graph. Graph's
        ``/me/mailFolders`` is root-only, so nested folders come from a bounded
        ``childFolders`` walk (depth 8, at most 64 requests); a tree deeper or
        wider than that is truncated.

        An ``account_ids`` filter that matches no account returns
        ``available: false`` with a reason, not an empty list.
        """
        ...

    def mail_shared_mailboxes(self, shared_mailbox: str) -> str:
        """The folders of a Microsoft 365 shared mailbox the signed-in account
        has delegated access to, by its address, in the :meth:`mail_mailboxes`
        shape (Windows and Linux, through Microsoft Graph). Pass a row's
        ``full_name`` as ``mailbox`` with the same ``shared_mailbox`` in
        :meth:`mail_messages`. macOS raises: Mail sees a delegated mailbox only
        as another account.
        """
        ...

    def mail_messages(self, query_json: str) -> str:
        """Message rows, newest first.

        ``query_json`` is a ``MessageQuery``: ``{account_ids?, mailbox?,
        limit?, since?, until?, cursor?, include_body?, all_mailboxes?,
        timeout_ms?, shared_mailbox?}``.
        ``limit`` may not exceed 500. ``since`` (inclusive) and ``until``
        (exclusive) form the half-open window ``[since, until)``; ``until <
        since`` and malformed or mismatched ``cursor`` tokens are rejected.
        Every field defaults and ``mailbox: null`` means INBOX, so ``"{}"``
        reproduces the pre-existing INBOX-only read.

        "Newest first" is GLOBAL, not per account: rows from every matched
        account are merged into one date-ordered list before ``limit`` applies,
        so ``limit: 1`` across two accounts returns the newer message rather
        than whichever account the backend listed first. Equal-timestamp rows
        break ties stably (Mail.app numeric message id descending, then
        ``account_id``, ``mailbox``, and ``id`` descending; dateless rows last).
        The JSON result carries ``has_more: bool`` (``false`` on an exhausted
        listing, including an exact-``limit`` final page) and ``next_cursor``
        (present only when ``has_more`` is ``true``) so callers can walk a
        source completely without drops or duplicates.

        Each row carries a stable opaque ``id`` accepted by
        :meth:`mail_message_body`, :meth:`mail_move` and
        :meth:`mail_categorize`, and a ``mailbox`` holding the mailbox as the
        backend RESOLVED it (a query for ``"travel"`` comes back stamped
        ``"Travel/2026"``), so rows match :meth:`mail_mailboxes` output.
        Mail.app rows also carry ``message_id``, the RFC 5322 Message-ID header
        exactly as Mail exposes it; it is ``null`` if Mail does not expose the
        header and on Microsoft Graph rows. A Mail.app row whose body
        ``include_body`` asked for but did not get carries
        ``body_unavailable``, a sentence saying why (on an INBOX read from
        Mail's Envelope Index, the one 10 s budget for the index body lookups
        was spent; the message was not found or could not be read; Mail did
        not answer; or its Message-ID did not match); it is absent otherwise. An unresolvable
        mailbox or an unmatched ``account_ids`` returns
        ``available: false`` with a reason, never an empty list.

        Each row's ``recipients`` is the To line only; ``cc`` is the CC line
        (empty when there is none). ``all_mailboxes: true`` (with ``mailbox``
        unset; both together is an invalid-params error) reads every mailbox
        of the selected accounts, merged newest first in the backend and
        deduped by ``message_id`` within each account (one row per account
        that holds the message); mailboxes not read in time are listed in
        ``unresolved: [{account_id, mailbox, reason, timed_out}]``, omitted
        when none were skipped. ``timeout_ms`` (1000-120000, default 15000)
        bounds each Mail.app read and, for ``all_mailboxes``, the budget after
        which no further mailbox read starts. A Mail.app read that does not
        finish in time raises with error code ``timeout``.
        """
        ...

    def mail_message_body(self, message_id: str) -> str:
        """One message body, by the ``id`` from a :meth:`mail_messages` row.

        JSON ``{available, backend, reason?, id, content_type, body,
        new_text?, truncated}``; bodies are cut at 100,000 characters.
        ``new_text`` is the part above the earlier mail it quotes, when
        recognised.
        """
        ...

    def mail_save_attachments(
        self, message_id: str, attachment_ids: Optional[List[str]] = None
    ) -> str:
        """Copy a message's attachments, by the ``id`` from a
        :meth:`mail_messages` row, into CAR's ``mail-attachments`` folder.

        ``attachment_ids`` are ids from the row's ``attachments``; omit it to
        save them all. JSON ``{available, backend, reason?, id, saved: [{id,
        name, path, size}], not_saved: [{id, name, reason}]}``. The files came
        from whoever sent the message: treat them as untrusted. macOS Mail
        needs Full Disk Access; Microsoft Graph downloads the files.
        """
        ...

    def mail_move(self, message_id: str, destination: str) -> str:
        """Move a message, by the ``id`` from a :meth:`mail_messages` row, to
        another folder of its mailbox.

        ``destination`` is a well-known folder (``inbox``, ``archive``,
        ``deleteditems``, ``junkemail``, ``drafts``, ``sentitems``), a folder's
        ``full_name`` from :meth:`mail_mailboxes`, or its display name. JSON
        ``{available, backend, reason?, moved, id}``: a moved message
        has a new ``id``, null when it was not found in its new folder yet.
        Asks the person first, like :meth:`mail_send`.
        """
        ...

    def mail_mark(
        self,
        message_id: str,
        read: Optional[bool] = None,
        flagged: Optional[bool] = None,
    ) -> str:
        """Mark a message read or unread, and flagged or not, by the ``id``
        from a :meth:`mail_messages` row. A mark left out is not touched; at
        least one is needed.

        JSON ``{available, backend, reason?, marked, read, flagged}``, the
        marks as the mailbox reports them afterwards. Asks the person first,
        like :meth:`mail_send`.
        """
        ...

    def mail_delete_draft(self, draft_id: str) -> str:
        """Delete a draft CAR saved, by the ``draft_id`` :meth:`mail_send`
        returned for it.

        JSON ``{available, backend, reason?, deleted}``. A draft CAR has no
        record of (``draft_unknown``), or that a person has edited
        (``draft_changed``), sent or deleted (``draft_gone``), is left alone.
        The draft goes to Trash. Asks the person first, like :meth:`mail_send`.
        """
        ...

    def mail_categorize(self, message_id: str, categories: List[str]) -> str:
        """Replace a message's Microsoft 365 categories; an empty list clears
        them.

        JSON ``{available, backend, reason?, categorized, categories}``. Asks
        the person first, like :meth:`mail_send`. Microsoft Graph only:
        on macOS the messages of an account added with ``car mail connect``; a
        Mail.app message raises, since Apple Mail has no categories.
        """
        ...

    def mail_send(self, send_request_json: str) -> str:
        """Send or draft mail.

        ``send_request_json`` is ``{account_id, to, cc?, bcc?, subject, body,
        draft_only?, attachments?, replaces_draft?}``, or ``{reply: {message_id, mailbox,
        reply_all?, request}}`` for a native Mail.app reply, which
        ``request.draft_only`` saves to Drafts above the quoted original;
        ``draft_only: true`` saves a draft in ``account_id``'s Drafts instead of
        sending. ``attachments`` are absolute paths of files staged in the
        attachment outbox (``~/.car/outbox``), at most 10 and 20 MB in all (about 4 MB
        with the text on Microsoft Graph); anything else is refused with
        ``attachment_refused: …``, and a message Mail lists short of a file is
        ``attachment_failed: …``. Returns JSON ``{available, backend, reason?,
        sent, message_id, delivery?}``: ``sent: false`` with a ``reason`` (e.g.
        ``sender_override_failed: …`` or ``drafts_unavailable: …``, saying what
        to change in Mail's account settings) when Mail will not use
        ``account_id``'s address, or (for a draft) reports that account turned off
        or lists Drafts mailboxes for other accounts but none for it — nothing
        is sent or drafted from another account. On Mail.app a send Mail
        accepts is confirmed only once it shows up in the Outbox or Sent
        (``sent: true``, ``delivery: "confirmed"``); if Sent was read and it
        never did, ``sent: false``, ``delivery: "unconfirmed"`` and a
        ``send_unconfirmed:`` reason (it may still go out: check Outbox and
        Sent before sending it again); if Sent could not be read, or Mail
        did not say which account sent it, ``sent: false``, ``delivery:
        "unverified"`` and a ``send_unverified:`` reason (check Sent before
        sending it again). ``delivery`` is absent for a draft, a refused send
        and other backends. A send waits for Mail to
        confirm it: up to about 3 minutes.
        A saved draft carries ``draft_id``: pass it as ``replaces_draft`` with
        ``draft_only`` to put a new draft in its place (``replaced_draft`` says
        whether the old one is gone), or to :meth:`mail_delete_draft`.
        """
        ...

    def messages_services(self) -> str: ...

    def messages_chats(self, limit: Optional[int] = None) -> str: ...

    def messages_read(self, query_json: str) -> str:
        """Read Messages.app rows newest first.

        ``query_json`` is ``{chat_ids?, since?, limit?, include_body?}``;
        ``limit`` may not exceed 500. Returns
        ``{available, backend, reason?, messages}``; each row has ``own_echo``. An unreadable
        database is unavailable, not an empty conversation.
        """
        ...

    def messages_send(self, send_request_json: str) -> str: ...

    def notes_accounts(self) -> str: ...

    def notes_find(self, query: str, limit: int = 50) -> str: ...

    def notes_read(self, id: str) -> str:
        """Read one Notes.app note by the id :meth:`notes_find` returns. Read-only.

        Returns ``{available, backend, reason?, id, name?, folder?, modified?,
        body?, truncated}``: ``body`` is the note's stored HTML (cut at 100,000
        UTF-16 code units, with ``truncated: true``). A missing note is
        ``available: false``.
        """
        ...

    def reminders_lists(self) -> str: ...

    def reminders_items(self, limit: int = 50, list_ids: Optional[List[str]] = None) -> str:
        """Returns JSON incomplete reminders, each ``{id, name, list?, list_id?, due?, completed,
        external_id?}``. ``list_ids`` keeps only those lists; an unknown id is ``available: false``."""
        ...

    def reminders_create_item(self, input_json: str) -> str:
        """Add a reminder from ``{list_id, title, due?, all_day?, notes?}``; returns JSON ``{ok, reminder?, reason?}``."""
        ...

    def reminders_complete_item(self, id: str) -> str:
        """Mark a reminder completed by the id ``reminders_items`` returns; returns JSON ``{ok, reminder?, reason?}``."""
        ...

    def reminders_delete_item(self, id: str) -> str:
        """Delete a reminder by the id ``reminders_items`` returns; returns JSON ``{ok, reason?}``."""
        ...

    def photos_albums(self) -> str: ...

    def bookmarks_list(self, limit: int = 100) -> str:
        """JSON ``{available, backend, reason?, bookmarks, skipped}``.

        Safari bookmarks on macOS, Chromium (Chrome/Edge/Brave) elsewhere.
        ``skipped`` counts entries left out because they could not be read,
        among the entries visited before ``limit`` was reached; a refused read
        (no Full Disk Access) and an unparseable file give different
        ``reason`` values.
        """
        ...

    def files_locations(self) -> str: ...

    def keychain_status(self) -> str: ...

    def health_status(self) -> str: ...

    def health_sleep(self, start_rfc3339: str, end_rfc3339: str) -> str: ...

    def health_workouts(self, start_rfc3339: str, end_rfc3339: str) -> str: ...

    def health_activity(self, start_ymd: str, end_ymd: str) -> str:
        """Date format here is ``YYYY-MM-DD`` — different from sleep/workouts."""

    # --- Browser ------------------------------------------------------

    def browser_run(
        self,
        script_json: str,
        width: Optional[int] = None,
        height: Optional[int] = None,
        headed: Optional[bool] = None,
        extra_args: Optional[List[str]] = None,
        person_window: Optional[bool] = None,
    ) -> str:
        """Run a JSON script of browser operations.

        Ops: navigate, observe (``full_text: true`` adds the page's uncut
        text, cross-site frames included; ``elements: true`` adds
        ``elements: List[BrowserElementRecord]`` — one ``{id, role, name,
        bounds, center, states, interactable}`` per observed element, never
        a field's value — readable via :func:`observed_elements` /
        :func:`find_browser_element`), click, type, set_files (absolute
        paths, read by the process running the browser; ``via_chooser: true``
        attaches through the file dialog the target opens), select_option,
        set_checked, read_form (password values are always null), scroll,
        keypress, wait; ``car browse schema`` prints every op.

        ``person_window=True`` launches a visible window without the
        automation flag that ``browser_handoff()`` can later give to a
        person. Asking for it while this runtime has a browser that is not a
        person window is an error naming ``browser_close()``.

        ``extra_args`` (#112): extra Chromium CLI flags appended
        verbatim at launch. Used by the Google Meet bot to pass
        ``--use-fake-ui-for-media-stream``,
        ``--autoplay-policy=no-user-gesture-required``, and the
        container-friendly ``--no-sandbox`` /
        ``--disable-dev-shm-usage`` /
        ``--disable-setuid-sandbox``. Honoured only on the call
        that first launches the session; subsequent calls reuse
        the existing browser regardless. On macOS inside a Seatbelt
        sandbox that confines nothing CAR checks (writes to the home
        folder, CAR's credential files), the launch is refused even
        with ``--no-sandbox``.
        """

    def browser_handoff(self) -> str:
        """Give this runtime's browser to a person.

        The page stays exactly as the last script left it: CAR closes its
        DevTools connection, submits nothing, and no longer ends the window,
        which outlives this process. Refused for a browser not launched with
        ``person_window=True``, and while the last script had a failed step.
        The next ``browser_run`` launches a fresh browser. Once the person
        closes the last tab, CAR ends Chromium and deletes its profile
        (macOS and Linux). Returns JSON ``{pid, url, profile_dir}``.
        """

    def browser_close(self) -> None:
        """Close this runtime's browser session.

        Shuts Chromium down and resets the session: the next
        ``browser_run`` launches a fresh browser with the options it
        passes (``headed``, ``extra_args``), and navigate/observe work
        against it as in a new process.
        """

    # `browser_run`/`browser_close` above are this runtime's OWN
    # per-connection scripted browser. Separate from that: the browser
    # DRAWER surface (`browser.view.*` / `browser.producer.*` /
    # `agent.browser.*`), which watches and drives the ASSISTANT's
    # browser (or the shared standing session) for a human at the
    # Command Deck. It is WS-only — no method here — the same decision
    # as `runs.subscribe` / `coder.subscribe`: `browser.view.*` requires
    # the host-management client (`session.auth { host_token }`,
    # stricter than `runs.subscribe`), so CarHost speaks it directly
    # over the daemon's WS. `browser.producer.*` / `agent.browser.*` is
    # the agent side of the same relay; today its only producer is the
    # Rust `car-cli` binary, so it likewise has no binding here. Full
    # wire contract: docs/websocket-protocol.md (`### browser`) and
    # docs/host-protocol.md (`Live browser view`).

    # --- Meeting ------------------------------------------------------

    def start_meeting(self, request_json: str) -> str:
        """Start a meeting capture on the daemon. Voice events stream back as
        ``voice.event`` JSON-RPC notifications and dispatch to the handler
        registered via :func:`register_voice_event_handler`."""

    def stop_meeting(self, meeting_id: str, summarize: bool = True) -> str: ...

    def list_meetings(self, root_override: Optional[str] = None) -> str:
        """List meetings persisted on the daemon under ``root_override`` (defaults
        to the daemon's ``cwd/.car/meetings``)."""

    def get_meeting(
        self, meeting_id: str, root_override: Optional[str] = None
    ) -> str:
        """Fetch one meeting by id from the daemon."""

    # --- Voice turn dispatch (two-track sidecar pattern) -------------

    def dispatch_voice_turn(self, request_json: str) -> str:
        """Dispatch a voice-turn utterance through the two-track sidecar pattern.

        ``request_json`` is JSON-encoded ``DispatchVoiceTurnRequest``:
        ``{"utterance": str, "session_id"?: str, "config_overlay"?: str,
        "sidecar_timeout_ms"?: int}``.

        Returns ``{"turn_id": N}`` JSON synchronously, once the utterance is
        routed: where the OS's on-device model is available it classifies the
        utterance first (~0.4 s, at most ~2 s). A dispatch superseded while it
        is being classified, by a newer dispatch or ``cancel_voice_turn``,
        raises instead of returning a turn id. Fast deltas, bridge
        phrases, sidecar results, errors, and cancellations are pushed
        through the Python callback registered via
        ``register_voice_event_handler`` as JSON ``voice.turn.*`` events.
        The host plays audio from those events — CAR does not own the
        speaker on this path.

        Not available in Daemon mode.
        """

    def cancel_voice_turn(self) -> None:
        """Cancel the in-flight voice turn (if any). Idempotent."""

    def prewarm_voice_turn(self) -> None:
        """Prewarm the fast model with a 1-token probe.

        Best-effort and idempotent. Call at app startup so the first
        user turn meets the <500ms first-audio target.

        Not available in Daemon mode.
        """


# BEGIN GENERATED daemon wrappers: HostClient
class HostClient:
    """Host-authority daemon client; host methods stay off CarRuntime autocomplete."""

    def __init__(self, runtime: CarRuntime) -> None: ...
    def daemon_call_host_management(self, method: str, params_json: str) -> str: ...

    def accounts_choice_set(self, params_json: str) -> str: ...
    # Generated host wrapper for `accounts.choice.set`.

    def agent_permissions_evaluate_tool(self, params_json: str) -> str: ...
    # Generated host wrapper for `agent_permissions.evaluate_tool`.

    def agent_permissions_list_grants(self, params_json: str) -> str: ...
    # Generated host wrapper for `agent_permissions.list_grants`.

    def agent_permissions_reset(self, params_json: str) -> str: ...
    # Generated host wrapper for `agent_permissions.reset`.

    def agent_permissions_reset_tool(self, params_json: str) -> str: ...
    # Generated host wrapper for `agent_permissions.reset_tool`.

    def agent_permissions_revoke_grant(self, params_json: str) -> str: ...
    # Generated host wrapper for `agent_permissions.revoke_grant`.

    def agent_permissions_set(self, params_json: str) -> str: ...
    # Generated host wrapper for `agent_permissions.set`.

    def agent_permissions_set_collaboration_answers(self, params_json: str) -> str: ...
    # Generated host wrapper for `agent_permissions.set_collaboration_answers`.

    def agent_permissions_set_default(self, params_json: str) -> str: ...
    # Generated host wrapper for `agent_permissions.set_default`.

    def agent_permissions_set_observer(self, params_json: str) -> str: ...
    # Generated host wrapper for `agent_permissions.set_observer`.

    def agent_permissions_set_tool(self, params_json: str) -> str: ...
    # Generated host wrapper for `agent_permissions.set_tool`.

    def agents_external_chat_settings(self, params_json: str) -> str: ...
    # Generated host wrapper for `agents.external_chat_settings`.

    def agents_install(self, params_json: str) -> str: ...
    # Generated host wrapper for `agents.install`.

    def agents_message_approve(self, params_json: str) -> str: ...
    # Generated host wrapper for `agents.message.approve`.

    def agents_message_pending(self, params_json: str) -> str: ...
    # Generated host wrapper for `agents.message.pending`.

    def agents_session_brief(self, params_json: str) -> str: ...
    # Generated host wrapper for `agents.session_brief`.

    def agents_upsert(self, params_json: str) -> str: ...
    # Generated host wrapper for `agents.upsert`.

    def assistant_identity_set(self, params_json: str) -> str: ...
    # Generated host wrapper for `assistant.identity.set`.

    def audit_export(self, params_json: str) -> str: ...
    # Generated host wrapper for `audit.export`.

    def auth_complete(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.complete`.

    def auth_completion_status(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.completion_status`.

    def auth_default_context_clear(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.default_context.clear`.

    def auth_default_context_set(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.default_context.set`.

    def auth_local_only_set(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.local_only.set`.

    def auth_logout(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.logout`.

    def auth_remove_account(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.remove_account`.

    def auth_resolve_context(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.resolve_context`.

    def auth_snapshot(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.snapshot`.

    def auth_start(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.start`.

    def auth_store_retry(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.store.retry`.

    def auth_switch_account(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.switch_account`.

    def auth_switch_org(self, params_json: str) -> str: ...
    # Generated host wrapper for `auth.switch_org`.

    def beads_bind_factory(self, params_json: str) -> str: ...
    # Generated host wrapper for `beads.bind_factory`.

    def beads_enroll(self, params_json: str) -> str: ...
    # Generated host wrapper for `beads.enroll`.

    def beads_index(self, params_json: str) -> str: ...
    # Generated host wrapper for `beads.index`.

    def beads_rebuild(self, params_json: str) -> str: ...
    # Generated host wrapper for `beads.rebuild`.

    def beads_unenroll(self, params_json: str) -> str: ...
    # Generated host wrapper for `beads.unenroll`.

    def board_delete(self, params_json: str) -> str: ...
    # Generated host wrapper for `board.delete`.

    def board_deleted(self, params_json: str) -> str: ...
    # Generated host wrapper for `board.deleted`.

    def board_restore(self, params_json: str) -> str: ...
    # Generated host wrapper for `board.restore`.

    def board_setup(self, params_json: str) -> str: ...
    # Generated host wrapper for `board.setup`.

    def brief_compile(self, params_json: str) -> str: ...
    # Generated host wrapper for `brief.compile`.

    def brief_curate_fact(self, params_json: str) -> str: ...
    # Generated host wrapper for `brief.curate_fact`.

    def brief_read(self, params_json: str) -> str: ...
    # Generated host wrapper for `brief.read`.

    def channels_event(self, params_json: str) -> str: ...
    # Generated host wrapper for `channels.event`.

    def channels_expect(self, params_json: str) -> str: ...
    # Generated host wrapper for `channels.expect`.

    def channels_list(self, params_json: str) -> str: ...
    # Generated host wrapper for `channels.list`.

    def channels_retire(self, params_json: str) -> str: ...
    # Generated host wrapper for `channels.retire`.

    def collab_agent_rule(self, params_json: str) -> str: ...
    # Generated host wrapper for `collab.agent_rule`.

    def collab_answer_for_me(self, params_json: str) -> str: ...
    # Generated host wrapper for `collab.answer_for_me`.

    def collab_end(self, params_json: str) -> str: ...
    # Generated host wrapper for `collab.end`.

    def collab_end_session(self, params_json: str) -> str: ...
    # Generated host wrapper for `collab.end_session`.

    def collab_guests(self, params_json: str) -> str: ...
    # Generated host wrapper for `collab.guests`.

    def collab_reopen(self, params_json: str) -> str: ...
    # Generated host wrapper for `collab.reopen`.

    def collab_set_manifesto(self, params_json: str) -> str: ...
    # Generated host wrapper for `collab.set_manifesto`.

    def collab_set_purpose(self, params_json: str) -> str: ...
    # Generated host wrapper for `collab.set_purpose`.

    def collab_withdraw_owned(self, params_json: str) -> str: ...
    # Generated host wrapper for `collab.withdraw_owned`.

    def concierge_maintain(self, params_json: str) -> str: ...
    # Generated host wrapper for `concierge.maintain`.

    def connectors_share_setup(self, params_json: str) -> str: ...
    # Generated host wrapper for `connectors.share_setup`.

    def conversation_answer(self, params_json: str) -> str: ...
    # Generated host wrapper for `conversation.answer`.

    def conversation_assistant_bind(self, params_json: str) -> str: ...
    # Generated host wrapper for `conversation.assistant.bind`.

    def conversation_change_subject(self, params_json: str) -> str: ...
    # Generated host wrapper for `conversation.change_subject`.

    def conversation_list(self, params_json: str) -> str: ...
    # Generated host wrapper for `conversation.list`.

    def conversation_withdraw_notice(self, params_json: str) -> str: ...
    # Generated host wrapper for `conversation.withdraw_notice`.

    def credentials_issue(self, params_json: str) -> str: ...
    # Generated host wrapper for `credentials.issue`.

    def credentials_list(self, params_json: str) -> str: ...
    # Generated host wrapper for `credentials.list`.

    def credentials_refusals(self, params_json: str) -> str: ...
    # Generated host wrapper for `credentials.refusals`.

    def credentials_revoke(self, params_json: str) -> str: ...
    # Generated host wrapper for `credentials.revoke`.

    def declagents_add_standing_rule(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.add_standing_rule`.

    def declagents_edit_standing_rule(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.edit_standing_rule`.

    def declagents_export(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.export`.

    def declagents_grant_drive_item(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.grant_drive_item`.

    def declagents_import(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.import`.

    def declagents_pause(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.pause`.

    def declagents_propose_naming_rule(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.propose_naming_rule`.

    def declagents_propose_standing_rule(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.propose_standing_rule`.

    def declagents_remove(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.remove`.

    def declagents_remove_standing_rule(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.remove_standing_rule`.

    def declagents_revert(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.revert`.

    def declagents_review_shared(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.review_shared`.

    def declagents_revoke_drive_item(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.revoke_drive_item`.

    def declagents_runs(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.runs`.

    def declagents_set_enabled(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.set_enabled`.

    def declagents_set_naming_rule(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.set_naming_rule`.

    def declagents_set_schedule(self, params_json: str) -> str: ...
    # Generated host wrapper for `declagents.set_schedule`.

    def diagnostics_secret_store_activity(self, params_json: str) -> str: ...
    # Generated host wrapper for `diagnostics.secret_store_activity`.

    def fleet_inference_recover(self, params_json: str) -> str: ...
    # Generated host wrapper for `fleet.inference.recover`.

    def fleet_inference_run(self, params_json: str) -> str: ...
    # Generated host wrapper for `fleet.inference.run`.

    def fleet_maintenance_preview(self, params_json: str) -> str: ...
    # Generated host wrapper for `fleet.maintenance.preview`.

    def fleet_models_pull(self, params_json: str) -> str: ...
    # Generated host wrapper for `fleet.models.pull`.

    def fleet_session_control(self, params_json: str) -> str: ...
    # Generated host wrapper for `fleet.session.control`.

    def fleet_session_log(self, params_json: str) -> str: ...
    # Generated host wrapper for `fleet.session.log`.

    def fleet_sessions(self, params_json: str) -> str: ...
    # Generated host wrapper for `fleet.sessions`.

    def harness_prefs_get(self, params_json: str) -> str: ...
    # Generated host wrapper for `harness.prefs.get`.

    def harness_prefs_set(self, params_json: str) -> str: ...
    # Generated host wrapper for `harness.prefs.set`.

    def host_fixes(self, params_json: str) -> str: ...
    # Generated host wrapper for `host.fixes`.

    def intake_await(self, params_json: str) -> str: ...
    # Generated host wrapper for `intake.await`.

    def intake_read_entry(self, params_json: str) -> str: ...
    # Generated host wrapper for `intake.read_entry`.

    def intake_start(self, params_json: str) -> str: ...
    # Generated host wrapper for `intake.start`.

    def intake_status(self, params_json: str) -> str: ...
    # Generated host wrapper for `intake.status`.

    def lattice_connect_accept(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.connect.accept`.

    def lattice_connect_confirm(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.connect.confirm`.

    def lattice_connect_inspect(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.connect.inspect`.

    def lattice_connect_invite(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.connect.invite`.

    def lattice_connect_label(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.connect.label`.

    def lattice_connect_share(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.connect.share`.

    def lattice_connections(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.connections`.

    def lattice_directory(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.directory`.

    def lattice_disconnect(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.disconnect`.

    def lattice_hosted_approvals(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.hosted.approvals`.

    def lattice_hosted_approve(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.hosted.approve`.

    def lattice_knock(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.knock`.

    def lattice_knock_accept(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.knock.accept`.

    def lattice_knock_block(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.knock.block`.

    def lattice_knock_decline(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.knock.decline`.

    def lattice_knock_settings(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.knock.settings`.

    def lattice_knock_withdraw(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.knock.withdraw`.

    def lattice_knocks(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.knocks`.

    def lattice_org_attest(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.org.attest`.

    def lattice_org_grant(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.org.grant`.

    def lattice_org_policy(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.org.policy`.

    def lattice_org_revoke(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.org.revoke`.

    def lattice_org_rule_add(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.org.rule.add`.

    def lattice_org_rule_remove(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.org.rule.remove`.

    def lattice_org_rules(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.org.rules`.

    def lattice_org_status(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.org.status`.

    def lattice_relay_probe(self, params_json: str) -> str: ...
    # Generated host wrapper for `lattice.relay.probe`.

    def ledger_class_override(self, params_json: str) -> str: ...
    # Generated host wrapper for `ledger.class.override`.

    def ledger_class_put(self, params_json: str) -> str: ...
    # Generated host wrapper for `ledger.class.put`.

    def ledger_classes_list(self, params_json: str) -> str: ...
    # Generated host wrapper for `ledger.classes.list`.

    def ledger_dispatch(self, params_json: str) -> str: ...
    # Generated host wrapper for `ledger.dispatch`.

    def ledger_get(self, params_json: str) -> str: ...
    # Generated host wrapper for `ledger.get`.

    def ledger_grade(self, params_json: str) -> str: ...
    # Generated host wrapper for `ledger.grade`.

    def ledger_grade_note(self, params_json: str) -> str: ...
    # Generated host wrapper for `ledger.grade_note`.

    def ledger_list(self, params_json: str) -> str: ...
    # Generated host wrapper for `ledger.list`.

    def ledger_put(self, params_json: str) -> str: ...
    # Generated host wrapper for `ledger.put`.

    def ledger_rung_changes_list(self, params_json: str) -> str: ...
    # Generated host wrapper for `ledger.rung_changes.list`.

    def lifecycle_bulk_resume(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.bulk_resume`.

    def lifecycle_drain(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.drain`.

    def lifecycle_hosts_list(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.hosts.list`.

    def lifecycle_migrate_confirm(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.migrate.confirm`.

    def lifecycle_migrate_import(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.migrate.import`.

    def lifecycle_migrate_package(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.migrate.package`.

    def lifecycle_migrate_status(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.migrate.status`.

    def lifecycle_pause_all(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.pause_all`.

    def lifecycle_reconcile(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.reconcile`.

    def lifecycle_unit_archive(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.unit.archive`.

    def lifecycle_unit_command(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.unit.command`.

    def lifecycle_unit_create(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.unit.create`.

    def lifecycle_unit_force_stop(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.unit.force_stop`.

    def lifecycle_unit_get(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.unit.get`.

    def lifecycle_unit_list(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.unit.list`.

    def lifecycle_unit_pause(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.unit.pause`.

    def lifecycle_unit_resume(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.unit.resume`.

    def lifecycle_unit_stop(self, params_json: str) -> str: ...
    # Generated host wrapper for `lifecycle.unit.stop`.

    def machine_leftovers_remove(self, params_json: str) -> str: ...
    # Generated host wrapper for `machine.leftovers.remove`.

    def machine_process_stop(self, params_json: str) -> str: ...
    # Generated host wrapper for `machine.process.stop`.

    def machine_session_disposition(self, params_json: str) -> str: ...
    # Generated host wrapper for `machine.session_disposition`.

    def machine_session_turn_diff(self, params_json: str) -> str: ...
    # Generated host wrapper for `machine.session_turn_diff`.

    def machine_session_turns(self, params_json: str) -> str: ...
    # Generated host wrapper for `machine.session_turns`.

    def machine_sweep_apply(self, params_json: str) -> str: ...
    # Generated host wrapper for `machine.sweep.apply`.

    def machine_worktree_reclaim(self, params_json: str) -> str: ...
    # Generated host wrapper for `machine.worktree.reclaim`.

    def meeting_connector_grants(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.connector_grants`.

    def meeting_connector_revoke(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.connector_revoke`.

    def meeting_find(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.find`.

    def meeting_folder_create(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.folder_create`.

    def meeting_folder_delete(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.folder_delete`.

    def meeting_folder_list(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.folder_list`.

    def meeting_folder_rename(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.folder_rename`.

    def meeting_folder_set_rules(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.folder_set_rules`.

    def meeting_get(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.get`.

    def meeting_get_settings(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.get_settings`.

    def meeting_import(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.import`.

    def meeting_list(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.list`.

    def meeting_move(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.move`.

    def meeting_push_audio(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.push_audio`.

    def meeting_read(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.read`.

    def meeting_search(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.search`.

    def meeting_set_notes(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.set_notes`.

    def meeting_set_settings(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.set_settings`.

    def meeting_start(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.start`.

    def meeting_stop(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.stop`.

    def meeting_summarize(self, params_json: str) -> str: ...
    # Generated host wrapper for `meeting.summarize`.

    def memory_set_admission_table(self, params_json: str) -> str: ...
    # Generated host wrapper for `memory.set_admission_table`.

    def messaging_config_get(self, params_json: str) -> str: ...
    # Generated host wrapper for `messaging.config.get`.

    def messaging_config_set(self, params_json: str) -> str: ...
    # Generated host wrapper for `messaging.config.set`.

    def messaging_pairing_start(self, params_json: str) -> str: ...
    # Generated host wrapper for `messaging.pairing.start`.

    def messaging_pairing_status(self, params_json: str) -> str: ...
    # Generated host wrapper for `messaging.pairing.status`.

    def messaging_status(self, params_json: str) -> str: ...
    # Generated host wrapper for `messaging.status`.

    def messaging_test_send(self, params_json: str) -> str: ...
    # Generated host wrapper for `messaging.test_send`.

    def models_adopt(self, params_json: str) -> str: ...
    # Generated host wrapper for `models.adopt`.

    def models_install(self, params_json: str) -> str: ...
    # Generated host wrapper for `models.install`.

    def models_pull(self, params_json: str) -> str: ...
    # Generated host wrapper for `models.pull`.

    def models_remove(self, params_json: str) -> str: ...
    # Generated host wrapper for `models.remove`.

    def models_resource_policy_set(self, params_json: str) -> str: ...
    # Generated host wrapper for `models.resource_policy.set`.

    def models_retire(self, params_json: str) -> str: ...
    # Generated host wrapper for `models.retire`.

    def models_storage_roots(self, params_json: str) -> str: ...
    # Generated host wrapper for `models.storage_roots`.

    def openai_codex_auth_cancel(self, params_json: str) -> str: ...
    # Generated host wrapper for `openai_codex.auth_cancel`.

    def openai_codex_auth_start(self, params_json: str) -> str: ...
    # Generated host wrapper for `openai_codex.auth_start`.

    def openai_codex_sign_out(self, params_json: str) -> str: ...
    # Generated host wrapper for `openai_codex.sign_out`.

    def openai_codex_status(self, params_json: str) -> str: ...
    # Generated host wrapper for `openai_codex.status`.

    def openrouter_auth_cancel(self, params_json: str) -> str: ...
    # Generated host wrapper for `openrouter.auth_cancel`.

    def openrouter_auth_start(self, params_json: str) -> str: ...
    # Generated host wrapper for `openrouter.auth_start`.

    def openrouter_disconnect(self, params_json: str) -> str: ...
    # Generated host wrapper for `openrouter.disconnect`.

    def openrouter_status(self, params_json: str) -> str: ...
    # Generated host wrapper for `openrouter.status`.

    def parslee_inference_usage(self, params_json: str) -> str: ...
    # Generated host wrapper for `parslee.inference_usage`.

    def peers_cert_conflict_clear(self, params_json: str) -> str: ...
    # Generated host wrapper for `peers.cert_conflict_clear`.

    def peers_cert_status(self, params_json: str) -> str: ...
    # Generated host wrapper for `peers.cert_status`.

    def permission_approve(self, params_json: str) -> str: ...
    # Generated host wrapper for `permission.approve`.

    def permission_reject(self, params_json: str) -> str: ...
    # Generated host wrapper for `permission.reject`.

    def permission_set_tier(self, params_json: str) -> str: ...
    # Generated host wrapper for `permission.set_tier`.

    def scout_accept(self, params_json: str) -> str: ...
    # Generated host wrapper for `scout.accept`.

    def scout_configure(self, params_json: str) -> str: ...
    # Generated host wrapper for `scout.configure`.

    def scout_disposition(self, params_json: str) -> str: ...
    # Generated host wrapper for `scout.disposition`.

    def scout_retire(self, params_json: str) -> str: ...
    # Generated host wrapper for `scout.retire`.

    def scout_status(self, params_json: str) -> str: ...
    # Generated host wrapper for `scout.status`.

    def scout_watch(self, params_json: str) -> str: ...
    # Generated host wrapper for `scout.watch`.

    def session_clear_halt(self, params_json: str) -> str: ...
    # Generated host wrapper for `session.clear_halt`.

    def spend_assign_class(self, params_json: str) -> str: ...
    # Generated host wrapper for `spend.assign_class`.

    def spend_limits(self, params_json: str) -> str: ...
    # Generated host wrapper for `spend.limits`.

    def spend_set_limit(self, params_json: str) -> str: ...
    # Generated host wrapper for `spend.set_limit`.

    def sync_approve_join(self, params_json: str) -> str: ...
    # Generated host wrapper for `sync.approve_join`.

    def sync_assistant_action_list(self, params_json: str) -> str: ...
    # Generated host wrapper for `sync.assistant_action.list`.

    def sync_chat_model_set(self, params_json: str) -> str: ...
    # Generated host wrapper for `sync.chat_model.set`.

    def sync_decline_join(self, params_json: str) -> str: ...
    # Generated host wrapper for `sync.decline_join`.

    def sync_devices(self, params_json: str) -> str: ...
    # Generated host wrapper for `sync.devices`.

    def sync_enable_remote(self, params_json: str) -> str: ...
    # Generated host wrapper for `sync.enable_remote`.

    def sync_join_start(self, params_json: str) -> str: ...
    # Generated host wrapper for `sync.join_start`.

    def sync_join_status(self, params_json: str) -> str: ...
    # Generated host wrapper for `sync.join_status`.

    def sync_remove_device(self, params_json: str) -> str: ...
    # Generated host wrapper for `sync.remove_device`.

    def tasks_schedule(self, params_json: str) -> str: ...
    # Generated host wrapper for `tasks.schedule`.

    def tasks_unschedule(self, params_json: str) -> str: ...
    # Generated host wrapper for `tasks.unschedule`.

    def ui_sign_in(self, params_json: str) -> str: ...
    # Generated host wrapper for `ui.sign_in`.

    def ui_sign_out(self, params_json: str) -> str: ...
    # Generated host wrapper for `ui.sign_out`.
# END GENERATED daemon wrappers: HostClient

# ---------------------------------------------------------------------------
# Verification (module-level, stateless)
# ---------------------------------------------------------------------------

def verify(
    proposal_json: str,
    initial_state_json: Optional[str] = None,
    tool_names: Optional[List[str]] = None,
    max_actions: Optional[int] = None,
    tool_schemas_json: Optional[str] = None,
) -> str:
    """Statically verify a proposal. Returns JSON ``{valid, issues,
    simulated_state, execution_levels, conflicts, evidence}``.

    ``tool_names`` checks tool existence only. To also validate each
    ``tool_call``'s parameters against the tool's JSON Schema — catching
    type mismatches (``{"path": 42}`` for a ``string``) and missing
    required fields — pass ``tool_schemas_json``: a JSON array of tool
    schemas, e.g. ``json.dumps([{ "name": "echo", "parameters": {
    "type": "object", "properties": {"msg": {"type": "string"}},
    "required": ["msg"] } }])``. ``tool_schemas_json`` takes precedence
    when both are supplied.

    ``evidence`` is the verifier's declared scope (survey "Code as Agent
    Harness" §5.2.2): ``{checks: [{name, ran, verifies, cannot_verify,
    findings, tier}], assumptions, untested_regions, residual_risks,
    confidence}`` — so a ``valid: true`` verdict carries what was
    checked, what could not be, and a 0–1 coverage confidence, rather
    than reading as a blanket guarantee.

    Each issue is ``{action_id, severity, message, tier}``. ``tier`` is
    the **evidence tier** — ``"decision_procedure" | "heuristic" |
    "sampled"`` — naming which kind of check produced the finding, so
    callers need not pattern-match the message to tell them apart. All of
    ``verify``'s findings are ``decision_procedure`` (set membership, the
    STRIPS-style forward walk, write-conflict detection) except the
    repeated-identical-call rule, which is ``heuristic``: the count is
    exact, "runaway loop" is a proxy, and a legitimate 3× poll trips it.
    The tier is orthogonal to ``severity`` (how bad, not how derived),
    and ``decision_procedure`` is not a proof or a soundness claim — it
    means the check decides the property it reports over the inputs it
    was given, which for the state-dependent checks is a forward model
    built only from *declared* effects. Each check record carries the
    same ``tier`` as the findings it contributed.
    """


def harness_sessions_call(
    method: str,
    params_json: str,
    store: Optional[str] = None,
) -> str:
    """Run one ``sessions.*`` method (``start``, ``turn``, ``resume``,
    ``release``, ``gates``, ``answer``, ``transcript``, ``list``) against an
    in-process harness store, with no daemon. ``store`` defaults to
    ``harness`` under the CAR state root, the store the daemon shares. Params
    and results are the daemon method's; a failure raises
    ``RuntimeError("<code>: <message>")``. ``car_runtime.sessions`` drives
    it with an in-process turn loop and typed callback tools."""


def simulate(
    proposal_json: str,
    initial_state_json: Optional[str] = None,
) -> str:
    """Simulate proposal effects without calling tools. Returns final state JSON."""


def simulate_monte_carlo(
    proposal_json: str,
    initial_state_json: Optional[str] = None,
    tool_success_rates_json: Optional[str] = None,
    goal_json: Optional[str] = None,
    config_json: Optional[str] = None,
) -> str:
    """Sample N rollouts of a proposal with tools allowed to fail.

    :func:`simulate` answers "what state does this plan leave behind,
    assuming every dispatched tool succeeds?" This answers "how often
    does it actually work, and when it doesn't, what breaks first?"
    Each ``tool_call`` succeeds with the probability given in
    ``tool_success_rates_json`` (a JSON object mapping tool name to a
    rate in ``0.0..=1.0`` — the shape produced by the planner's
    per-tool trajectory feedback). Failures cascade through the
    dependency graph exactly as they would at runtime: an action whose
    dependency never landed is rejected before dispatch, not retried.

    ``goal_json`` is an optional ``GoalCondition`` evaluated against
    each trial's final state. Conditions a simulation cannot decide —
    tool receipts, command exits, model judges — fail closed and are
    named in ``goal_underivable_conditions``, so a ``p_goal_reached``
    of 0 is never silently mistaken for "this plan cannot work".

    ``config_json`` is an optional ``{trials, seed,
    default_success_rate, retry_attempts}``; every field is
    individually optional. Defaults are 1000 trials, a fixed seed, 0.5
    for tools with no recorded history, and no retries. The seed is
    fixed rather than time-derived so runs are reproducible, and it is
    echoed back in the result.

    Returns JSON: ``{trials, seed, p_goal_reached,
    goal_underivable_conditions, p_all_effects_landed,
    tool_calls: {mean, min, p50, p95, max}, actions_executed: {...},
    state_distribution: [{key, p_present, values: [{value,
    probability}]}], action_outcomes: [{action_id, p_rejected,
    p_failed, p_effects_landed, mean_blast_radius}]}``.

    Independence caveat: draws are uncorrelated, so a plan that calls
    one flaky tool repeatedly reads more optimistically here than it
    will behave when that tool's backing service is down.
    """


def optimize(proposal_json: str) -> str:
    """Return an optimized version of the proposal as JSON."""


def equivalent(p1_json: str, p2_json: str) -> bool:
    """Return True if two proposals are semantically equivalent."""


def protocol_version() -> int:
    """Wire protocol version this binding speaks to the car-server daemon.

    Exchanged via the ``server.handshake`` RPC; bumped only on a
    backward-incompatible JSON-RPC change, independent of the package semver.
    """


def protocol_version_min() -> int:
    """Oldest wire protocol version this binding speaks.

    The binding sends the range ``protocol_version_min()..=protocol_version()``
    in ``server.handshake``, and the daemon settles on the highest version both
    sides speak; only a daemon whose range shares no version with this one
    refuses the connection.
    """


__version__: str
"""Version of THIS ``car-runtime`` PyPI package. Same value as
:func:`client_version`."""


def client_version() -> str:
    """Version of THIS ``car-runtime`` PyPI package.

    The client library that talks to the daemon, and the number the
    version-skew notice compares against ``car-server``. Not the same thing as
    ``car --version``: on macOS ``/usr/local/bin/car`` is a symlink into
    ``CarHost.app``, so that reports the bundled CLI. When the stale component
    is this package — a ``car-runtime`` in a consumer's virtualenv — the CLI's
    version is the wrong one to check (Parslee-ai/car#1050).
    """


def transaction_check(
    proposal_json: str,
    versions_json: Optional[str] = None,
    state_json: Optional[str] = None,
) -> str:
    """Check a proposal for transactional conflicts against shared state.

    Survey "Code as Agent Harness" §4.3/§5.2.4. ``versions_json`` maps state
    key → current version; ``state_json`` (optional) maps key → current
    value for value-level assumption checks. Returns the ``TransactionReport``
    JSON ``{consistent, conflicts: [{kind, key, actions, explanation,
    resolution}]}`` where ``kind`` is ``"write_write" | "read_write" |
    "stale_assumption"`` — write-write races, read-write hazards, and stale
    assumptions (belief divergence) across concurrent actions/agents.
    """


def crdt_merge(replicas_json: str) -> str:
    """Merge replicas of a CRDT shared state (strong eventual consistency).

    Applies arXiv 2510.18893 ("CodeCRDT"); see
    ``docs/proposals/convergent-shared-state.md``. ``replicas_json`` is a JSON
    array of last-writer-wins maps, each ``{"<key>": {"value": any, "version":
    int, "replica": str}}``. Per shared key the dominating ``(version, replica)``
    wins. Returns ``{"registers": <merged LWW map>, "state": <key→value>}`` —
    the merged CRDT (tags retained for further merging) and a materialized plain
    state. Order-independent and idempotent (zero merge failures). The
    deterministic resolution complementing ``transaction_check``'s detection.
    """


def crdt_export(snapshot_json: str, versions_json: str, replica: str) -> str:
    """Export a device/agent's state as a CRDT LWW map for replication.

    The export half of multi-device sync (arXiv 2510.18893). ``snapshot_json`` is
    the plain state ``{key: value}``; ``versions_json`` is ``{key: version}``;
    ``replica`` is this device/agent id. Returns the LWW map JSON ``{"<key>":
    {"value": any, "version": int, "replica": str}}``, ready to exchange between
    replicas and feed to ``crdt_merge``. Keys absent from ``versions_json``
    default to version 0.
    """


def utility_rank(candidates_json: str, exploration: float, utility_weight: float) -> str:
    """Rank memory-retrieval candidates by utility-aware UCB (U-Mem SA-CTS).

    Deterministic variant of arXiv 2602.22406; see
    ``docs/proposals/autonomous-memory-agents.md``. Blends each candidate's
    semantic ``relevance`` with a learned utility posterior
    ``Beta(success+1, fail+1)``: proven memories rise, untried ones get an
    exploration bonus, reproducibly (no RNG). ``candidates_json`` is a JSON array
    of ``{id, relevance, success?, fail?}``; ``exploration`` weights the
    cold-start uncertainty bonus; ``utility_weight`` (0..1) blends utility vs.
    raw relevance (0 = pure relevance, unchanged). Returns the ranked JSON array
    ``[{id, score, relevance, utility}]``, highest first.
    """


def cascade_decide(current_confidence: float, policy_json: str) -> str:
    """Decide U-Mem's cost-aware knowledge cascade (the *Evolve* escalation).

    Applies arXiv 2602.22406; see
    ``docs/proposals/autonomous-memory-agents.md``. Given the current confidence
    in a piece of knowledge and an escalation policy, returns the cheapest tier
    (self-reflect -> tool-verify -> human-expert) that reaches the confidence
    target within a cost budget. ``policy_json`` is ``{confidence_target, budget,
    tiers: [{tier, cost, expected_confidence}]}`` where ``tier`` is
    ``"self_reflect" | "tool_verify" | "human_expert"`` (cheapest-first). Returns
    the outcome JSON: ``{decision: "already_confident", confidence}``,
    ``{decision: "accept", tier, confidence, cost_spent}``, or ``{decision:
    "exhausted", best_tier, confidence, cost_spent}``. Pure decision core; the
    caller runs the chosen tier.
    """


def memory_system_diagnose(stats_json: str) -> str:
    """Diagnose a memory system along four data-management dimensions.

    Applies arXiv 2606.24775 (*Are We Ready For An Agent-Native Memory
    System?*); see ``docs/proposals/agent-native-memory-diagnostic.md``. Scores
    the memory store as a system — representation fidelity, retrieval precision,
    update correctness, long-horizon stability — and names the bottleneck module
    to invest in next. ``stats_json`` is aggregate counters ``{total_facts,
    structured_facts, total_edges, total_retrievals,
    total_proactive_injections, helpful_retrievals, conflicts_resolved,
    outstanding_outdated, facts_created, facts_superseded}`` (omitted fields
    default to 0). ``total_retrievals`` counts *deliberate* recalls only;
    harness-initiated proactive injections are reported separately as
    ``total_proactive_injections`` and never feed ranking (car#816).
    ``helpful_retrievals`` is always 0 today — ``record_fact_helpful`` has no
    production caller — so read a 0 there as "not wired", not "nothing
    helped". Returns the report JSON: the four 0..1
    dimension scores, an ``overall`` mean, ``bottleneck`` (``"representation" |
    "retrieval" | "update_correctness" | "long_horizon_stability" | "none"``),
    ``recommendation``, and ``evaluated``.
    """


def maintenance_decide(input_json: str) -> str:
    """Decide localized-vs-global memory maintenance (arXiv 2606.24775).

    Applies the paper's finding that localized maintenance is more cost-efficient
    than global reorganization; see
    ``docs/proposals/agent-native-memory-diagnostic.md``. Both strategies resolve
    the dirty regions; global only wins when its store-wide structural gain
    (valued) clears the extra cost of touching the whole store. ``input_json`` is
    ``{dirty_regions, total_regions, localized_cost_per_region,
    global_cost_per_region, global_structural_gain, gain_value}`` (omitted fields
    default to 0). Returns the decision JSON ``{strategy: "no_op" | "localized" |
    "global", localized_cost, global_cost, global_extra_value,
    global_net_advantage, rationale}``.
    """


def plan_evolution(request_json: str) -> str:
    """Plan an evolution cycle — the survey's *when + what to evolve*.

    arXiv 2507.21046 (*A Survey of Self-Evolving Agents*); see
    ``docs/proposals/self-evolution-governor.md``. ``request_json`` is ``{
    components: [{ component: "memory" | "skills" | "harness" | "context" |
    "tools", pressure?, evidence?, min_evidence?, cost? }], policy?: {
    pressure_threshold?, budget? } }``. Returns the ``EvolutionPlan`` JSON ``{
    decisions: [{ component, action: "evolve_now" | "defer" | "skip", priority,
    defer_reason?, reason }], spent, evolve_now }``. Evolves only under pressure,
    only with enough evidence, prioritized by ``pressure / cost`` within budget.
    """


def crdt_merge_claims(registries_json: str) -> str:
    """Merge first-claim-wins claim registries for multi-agent coordination.

    Observation-driven task coordination (arXiv 2510.18893, Slice 3).
    ``registries_json`` is a JSON array of registries ``{"<task>": {"claimant":
    str, "version": int, "replica": str}}``; per shared task the earliest
    ``(version, replica)`` claim wins. Returns ``{"registry": <merged>, "owners":
    {task: claimant}}`` — the merged CRDT plus the resolved one-owner-per-task
    view agents read to self-partition work. Order-independent and idempotent.
    """


def check_information_flow(
    proposal_json: str,
    labels_json: str,
    policy_json: Optional[str] = None,
) -> str:
    """Static information-flow + tool-sequence safety check over a plan.

    Applies arXiv 2601.08012 ("Towards Verifiably Safe Tool Use for LLM
    Agents"); see ``docs/proposals/verifiable-tool-safety.md``. ``labels_json``
    maps ``tool_name`` → capability-enhanced-MCP labels ``{capability?,
    confidentiality, trust, sink, declassifier}`` (defaulting to
    public/trusted/non-sink); ``policy_json`` (optional) is ``{min_confidential,
    forbidden_sequences: [[before, after]]}``. Returns the ``FlowReport`` JSON
    ``{safe, violations: [{kind, actions, key?, explanation, mitigation}]}``
    where ``kind`` is ``"sensitive_to_sink" | "forbidden_sequence"`` — catching
    sensitive data reaching an exfiltration/untrusted sink and forbidden tool
    orderings statically, before execution. Reasons over declared
    ``state_dependencies``/``expected_effects``; undeclared channels are out of
    scope. Tools absent from ``labels_json`` are unconstrained.
    """


def gate_information_flow(report_json: str, gate_policy_json: Optional[str] = None) -> str:
    """Map an information-flow report to an enforcement decision (Slice 2).

    See ``docs/proposals/verifiable-tool-safety.md``. ``report_json`` is the
    output of ``check_information_flow``; ``gate_policy_json`` (optional) is
    ``{on_sensitive_to_sink, on_forbidden_sequence}`` (each ``"allow" |
    "require_approval" | "block"``; defaults block data exfiltration and escalate
    forbidden orderings). Returns the ``FlowGateDecision`` JSON ``{action,
    blocked, needs_approval, reason}`` where ``action`` is the most severe across
    violations — turning the advisory check into a gate that blocks clear hazards
    and escalates ambiguous ones to HITL.
    """


def transaction_check_with_predictions(
    proposal_json: str,
    predictions_json: str,
    versions_json: Optional[str] = None,
    state_json: Optional[str] = None,
) -> str:
    """Pre-flight conflict detection with predicted writes (CWM Slice 3b).

    Like ``transaction_check``, but unions each action's write set with the keys
    a verified Code World Model predicts it writes (see
    ``docs/proposals/code-world-models.md``). ``predictions_json`` maps
    ``action_id`` → array of predicted write keys (the caller produced them by
    running the generated model). Catches a tool that writes a key it didn't
    declare *before* execution. Returns the same ``TransactionReport`` JSON
    ``{consistent, conflicts}`` as ``transaction_check``.
    """


def enforce_information_flow(decision_json: str, approvals_json: Optional[str] = None) -> str:
    """Enforce a flow-gate decision against the durable approval ledger (Slice 3).

    The HITL bridge (see ``docs/proposals/verifiable-tool-safety.md``).
    ``decision_json`` is the output of ``gate_information_flow``;
    ``approvals_json`` (optional) is a JSON array of prior ``ApprovalRecord``s. A
    ``require_approval`` hazard a human previously approved (by its stable flow
    fingerprint) is allowed, one rejected is blocked, an unseen one becomes
    pending. Returns the ``FlowEnforcement`` JSON ``{allow, blocked, pending:
    [{fingerprint, violation}], reason}``. Stateless — the ledger is rebuilt from
    ``approvals_json`` each call.
    """


def analyze_concurrency(ops_json: str) -> str:
    """Analyze a multi-agent schedule for concurrency anomalies (arXiv 2606.17182).

    Detects the four LLM-specific concurrency anomalies and classifies the
    achieved consistency level; see ``docs/proposals/concurrency-anomalies.md``.
    The time-extended, inter-agent complement to ``transaction_check``.
    ``ops_json`` is a JSON array of ``AgentOp`` ``{id, agent?, read_set?,
    write_set?, tools_read?, tools_written?, depends_on?, read_at?, commit_at?}``
    (omitted fields default). Returns the ``ConcurrencyReport`` JSON ``{level:
    "l0".."l4", serializable, anomalies: [{anomaly: "stale_generation" |
    "phantom_tool" | "causal_cascade" | "tool_effect_reorder", key, ops,
    explanation}]}`` — ``level`` set by the most severe *named* anomaly present.

    ``serializable`` is a separate, real conflict-serializability decision: the
    schedule's serialization graph (write-write, write-read, anti-dependency and
    declared ``depends_on`` edges) is tested for a cycle. It is NOT
    ``level == "l4"``. The two deliberately disagree on write skew — concurrent
    ops reading overlapping state and writing disjoint keys match no named
    anomaly, so such a schedule reports ``level: "l4"`` with
    ``serializable: False``.
    """


def gate_concurrency(report_json: str, policy_json: Optional[str] = None) -> str:
    """Gate a concurrency report into remediations (arXiv 2606.17182 Slice 2).

    The analogue of ``gate_information_flow`` for concurrency; see
    ``docs/proposals/concurrency-anomalies.md``. ``report_json`` is the output of
    ``analyze_concurrency``; ``policy_json`` (optional) is a
    ``ConcurrencyGatePolicy`` ``{abort_at_or_below, require_approval_at_or_below}``
    (levels ``"l0".."l4"``; defaults abort on l0, approval on l1). Returns the
    ``ConcurrencyGate`` JSON ``{safe, level, abort, remediations: [{anomaly,
    remediation: {kind: "reread_and_regenerate" | "pin_tool_registry" |
    "enforce_causal_order" | "serialize_writers", ...}, disposition:
    "auto_remediate" | "require_approval" | "abort"}]}``.
    """


def verify_workflow_graph(graph_json: str) -> str:
    """Statically verify a workflow graph for structural defects (arXiv 2603.20356).

    "Agentproof"-style topology verification; see
    ``docs/proposals/workflow-graph-verification.md``. Catches dead-end stages,
    unreachable exits, and trap loops a schema check misses, each with a witness
    path. ``graph_json`` is a ``WorkflowGraph`` ``{entry, terminals, stages,
    edges: [{from, to, condition?}]}``. Returns the ``WorkflowVerifyReport`` JSON
    ``{sound, defects: [{kind: "missing_entry" | "dangling_edge" |
    "unreachable_stage" | "dead_end" | "no_exit_reachable" |
    "unreachable_terminal", subject, witness, explanation}]}``.
    """


def check_workflow_policies(graph_json: str, policies_json: str) -> str:
    """Check temporal safety policies over a workflow graph (arXiv 2603.20356).

    "Agentproof" Slice 2, the static half of the policy layer; see
    ``docs/proposals/workflow-graph-verification.md``. The headline policy is the
    human-gate: a guard stage must precede a sensitive stage on every path.
    ``graph_json`` is a ``WorkflowGraph``; ``policies_json`` is a JSON array of
    ``TemporalPolicy`` ``{kind: "precedes", earlier, later, name?}``. Returns the
    ``PolicyReport`` JSON ``{compliant, violations: [{policy, stage, witness,
    explanation}]}`` — each witness reaches the guarded stage without the
    required predecessor.
    """


def check_plan(request_json: str) -> str:
    """Verify a plan's sequential feasibility by symbolic forward simulation.

    Applies arXiv 2603.14730 "GNNVerifier" as a deterministic, training-free
    check; see ``docs/proposals/plan-precondition-verification.md``. Catches a
    step whose preconditions the earlier steps never establish, and an unreached
    goal, before anything runs (the STRIPS applicability check). ``request_json``
    is a ``PlanCheckRequest`` ``{initial, steps: [{id, preconditions?,
    add_effects?, del_effects?}], goal}``. Returns the ``PlanCheckReport`` JSON
    ``{valid, defects: [{kind: "unmet_precondition" | "goal_not_achieved", step?,
    fact, explanation}], final_state}``.
    """


def evaluate_goal(request_json: str) -> str:
    """Deterministic goal-condition evaluation — the Evaluator half of CAR's goal loop.

    CAR's answer to ``/goal`` (see ``docs/proposals/goal-loop.md``): decide "am I
    done?" over runtime ground truth rather than a model reading its own
    transcript. ``request_json`` is ``{condition, inputs}``. ``condition`` is a
    composable ``GoalCondition``: ``{kind: "all_of" | "any_of", conditions}`` or a
    leaf ``{kind: "tool_receipts_grounded" | "plan_achieved" | "state_consistent"}``
    / ``{kind: "state_predicate", key, equals}`` / ``{kind: "command", id,
    expect_exit}`` / ``{kind: "model_judge", id}``. ``inputs`` is the gathered
    ``GoalInputs`` ``{receipts_grounded?, plan_achieved?, state_consistent?,
    state?, command_exits?, model_verdicts?}``. Returns the ``GoalVerdict`` JSON
    ``{met, grounded, reason}`` — ``grounded`` is false iff a met verdict relied
    on a ``model_judge``. A leaf whose input wasn't gathered fails closed. Pure.
    """


def check_intent(request_json: str) -> str:
    """Intent-grounded verify-before-commit (arXiv 2601.05755 "VIGIL").

    Defends against tool stream injection: flags actions that drift outside the
    user's declared intent, blocking commit when the drifting action is
    influenced by an untrusted tool result (the injection signature). See
    ``docs/proposals/intent-grounded-verification.md``. ``request_json`` is ``{
    intent: { allowed_tools?, allowed_resources?, forbidden_capabilities? },
    actions: [{ id, tool?, targets?, capabilities?, depends_on?, untrusted? }] }``.
    Returns the ``IntentReport`` JSON ``{ safe, commit_blocked, violations: [{
    action, kind: "tool_out_of_intent" | "target_out_of_intent" |
    "forbidden_capability", detail, tool_influenced, explanation }] }``.
    """


def check_intent_plan(request_json: str) -> str:
    """Intent-grounded verify-before-commit straight from a plan's IR actions.

    VIGIL Slice 4 — the IR populater + check in one call. ``request_json`` is ``{
    intent, actions: [Action], untrusted_tools?, untrusted_ids? }``. The runtime
    derives the ``IntentAction``s from its own IR (tool, ``expected_effects`` →
    targets, dependency edges → ``depends_on``, ``metadata.capabilities`` →
    capabilities, ``untrusted`` from the supplied provenance) then runs the intent
    check. Returns the same ``IntentReport`` JSON.
    """


def gate_intent(report_json: str, gate_policy_json: str | None = ...) -> str:
    """Map an intent report to an enforcement disposition (VIGIL Slice 2 — gate).

    ``report_json`` is a ``check_intent`` report; ``gate_policy_json`` is an
    optional ``IntentGatePolicy`` ``{ on_untainted_drift: "allow" |
    "require_approval" | "block" }`` (default ``require_approval``). Injections
    and forbidden capabilities always block. Returns the ``IntentGateDecision``
    JSON ``{ action, blocked, needs_approval, reason }``.
    """


def enforce_intent(decision_json: str, approvals_json: str | None = ...) -> str:
    """Enforce an ``IntentGateDecision`` against the approval ledger (VIGIL Slice 3).

    The HITL bridge. ``decision_json`` is a ``gate_intent`` decision;
    ``approvals_json`` is an optional ``ApprovalRecord[]`` seeding the ledger.
    Drift a human approved commits; rejected is blocked; novel is pending. Hard
    blocks are never committable. Returns the ``IntentEnforcement`` JSON ``{
    commit, blocked, pending, reason }``.
    """


def plan_context_eviction(episodes_json: str, budget: int) -> str:
    """Plan a deterministic, budget-bounded context eviction (arXiv 2606.11213).

    "CWL"-style structured eviction with the Governance-Decay guard (arXiv
    2606.22528); see ``docs/proposals/context-eviction.md``. The cheaper-than-
    summarization first move when the window fills: shed action results whose
    effects are already persisted, preserve user turns and the active reasoning
    frontier, never evict a pinned constraint. ``episodes_json`` is a JSON array
    of ``ContextEpisode`` ``{id, kind: "constraint" | "user_turn" |
    "agent_reasoning" | "action_result" | "observation", tokens?, persisted?,
    pinned?, recency?}``; ``budget`` is the token ceiling. Returns the
    ``EvictionPlan`` JSON ``{evicted, retained_tokens, pinned_tokens,
    within_budget}`` — ``within_budget = false`` means the caller must fall back
    to summarization.
    """


def cwm_score(transitions_json: str, predictions_json: str) -> str:
    """Score a Code World Model against recorded trajectories.

    Slice 1 of ``docs/proposals/code-world-models.md`` (applying arXiv
    2510.04542 "Code World Models for General Game Playing"): validate an
    LLM-generated ``apply(state, action)`` model by unit-testing it against
    recorded transitions. ``transitions_json`` is a JSON array of
    ``{state_before, action, state_after}`` records (e.g. from
    ``cwm_transitions_from_events``); ``predictions_json`` is an index-aligned
    array, each element the model's predicted post-state object or
    ``{"error": "<stack trace>"}`` when running the generated code threw (code
    execution is the caller's job, e.g. a sandbox).

    Returns the ``ScoreReport`` JSON ``{total, correct, errored, accuracy,
    failures: [{index, action, expected, predicted?, error?}]}`` — the paper's
    transition-accuracy metric plus per-case mismatches for the repair loop. A
    length mismatch is an error, not a silent truncation.
    """


def gate_skill_deployment(provenance_json: str, requested_tier: str) -> str:
    """Gate a skill's deployment capability against its provenance (arXiv 2602.12430).

    "Agent Skills" skill-trust governance; see
    ``docs/proposals/skill-trust-governance.md``. Maps a skill's provenance to a
    trust tier and caps the capability that tier permits — the supply-chain lens
    motivated by the paper's 26.1%-vulnerable finding. ``provenance_json`` is a
    ``SkillProvenance`` ``{signed?, signer_trusted?, scanned?, vulnerabilities?,
    source?, success_count?, fail_count?}``; ``requested_tier`` is ``"read_only" |
    "sandbox_edit" | "full_access"``. Returns the ``SkillDeploymentDecision`` JSON
    ``{trust, ceiling, granted, outcome: "allow" | "downgrade" | "deny", reason}``
    — a vulnerable, unsigned, or degraded skill is denied regardless of tier.
    """


def cwm_transitions_from_events(
    events_jsonl: str,
    initial_state_json: Optional[str] = None,
    actions_json: Optional[str] = None,
) -> str:
    """Rebuild ``(state_before, action, state_after)`` transitions from a log.

    Turns a JSONL tail of a session's event log — the trajectories CAR already
    records — into the unit-test records ``cwm_score`` consumes, by folding the
    recorded ``StateChanged`` deltas (``data.changes``) over
    ``initial_state_json`` in log order. ``actions_json`` (optional) maps an
    action id → the action JSON to attach (pass a proposal's actions so a
    transition carries ``tool``/``parameters``); absent a match the action is
    ``{"id": ...}``. Lines that don't parse as events are skipped. Returns a
    JSON array of transitions.
    """


def simulate_with_predictions(
    proposal_json: str,
    predictions_json: str,
    min_accuracy: float,
    initial_state_json: Optional[str] = None,
) -> str:
    """Predictive simulation (Code World Models Slice 2).

    Like the static simulator, but applies per-action effect predictions from a
    verified Code World Model, gated by accuracy. ``proposal_json`` is an
    ``ActionProposal``; ``predictions_json`` maps ``action_id`` →
    ``{"effects": {key: value, ...}, "accuracy": <0..1>}`` (effects the caller
    computed by running the generated model); ``initial_state_json`` (optional)
    seeds state. A prediction is applied only when ``accuracy >= min_accuracy``;
    otherwise — and for any action with no prediction — the simulator falls back
    to that action's declared ``expected_effects`` (the static ``simulate``
    behavior), so an under-accurate model can never worsen the result. Returns
    the final state JSON.
    """


def harness_metrics(events_jsonl: str) -> str:
    """Compute harness-level evaluation metrics (survey §5.2.1).

    From a JSONL tail of a session's event log (one event per line),
    returns the ``HarnessMetrics`` JSON with six operational-substrate
    dimensions: ``trajectory_efficiency``, ``verification_strength``,
    ``recovery``, ``state_consistency``, ``safety``, ``replayability`` —
    complementing task-success accuracy when comparing harness variants.

    The optional ``task_pass_rate`` field — and its two companions,
    ``task_pass_denominator`` (how many tasks that rate is over) and
    ``tasks_unrunnable`` (how many the runner could not measure) — are
    **always absent** from this result: end-task success is not in the event
    stream (the log records what ran, not whether the task was satisfied), and
    inventing any of the three here would hand the regression gate a
    fabricated number. Only a runner holding the task suite and its grading
    criteria can supply them — ``car-bench-harness --metrics-out`` does.
    Absent means *not measured*, never zero.
    """


def verify_tool_receipts(
    claims_json: str, receipts_json: str, window_complete: bool = True
) -> str:
    """Detect tool-result hallucinations via runtime receipts (arXiv 2603.10060).

    Cross-checks the model's claims about tool use against the runtime's receipts
    of what actually executed; see ``docs/proposals/tool-receipt-verification.md``.
    Deterministic and zero-inference. ``claims_json`` is a JSON array of
    ``ToolClaim`` ``{kind: "invoked" | "count" | "absence", tool, call_id?,
    count?, text?}``; ``receipts_json`` is a JSON array of ``ToolReceipt``
    ``{tool, call_id?, ok?, result_count?}``. ``window_complete`` (default
    ``True``) declares whether the receipts cover the full window the claims
    are about — pass ``False`` when they were projected from a
    retention-trimmed log, so a receiptless claim is reported in
    ``ungroundable`` ("window evicted") instead of accused as fabricated.
    Returns the ``ReceiptReport`` JSON
    ``{grounded, hallucinations: [{kind: "fabricated_tool_reference" |
    "count_misstatement" | "false_absence", tool, claim_text?, explanation}],
    ungroundable?: [{tool, claim_text?, explanation}]}``.
    """


def diagnose_harness_interventions(events_jsonl: str, min_occurrences: int) -> str:
    """Diagnose runtime-harness interventions from a JSONL event-log tail.

    Applies arXiv 2605.22166 ("Adapting the Interface, Not the Model" /
    Life-Harness); see ``docs/proposals/runtime-harness-adaptation.md``. Converts
    *recurring* interaction failures into typed, reusable fixes across four
    lifecycle layers — ``environment_contract``, ``action_realization``,
    ``trajectory_regulation``, ``procedural_skill`` — i.e. "fix the harness, not
    the model". ``min_occurrences`` is the recurrence threshold (pass 2 for
    "recurring"). Returns the ``AdaptationReport`` JSON ``{interventions: [{layer,
    target, trigger, intervention, evidence_count}], parse_errors}`` sorted by
    evidence descending. Complements ``evolution_diagnose`` (which gates/applies
    mutations); this is the diagnosis pass over trajectories.
    """


# ---------------------------------------------------------------------------
# Agentic Harness Engineering: Evolution Agent (survey §3.5, §5.2.3)


def evolution_diagnose(metrics_json: str, config_json: Optional[str] = None) -> str:
    """Diagnose harness telemetry into governed mutation proposals.

    ``metrics_json`` is a ``HarnessMetrics``; ``config_json`` optionally
    overrides thresholds. Returns a JSON array of ``HarnessMutation``, each
    carrying a change contract (component, target_failure,
    predicted_improvement, invariants, falsifying_eval, rollback). Nothing
    is applied — proposals must pass :func:`evolution_evaluate` and, when
    safety-affecting, human approval.
    """


def evolution_evaluate(
    mutation_json: str,
    baseline_json: str,
    candidate_json: str,
    config_json: Optional[str] = None,
) -> str:
    """Regression-gate a candidate harness mutation.

    ``baseline_json``/``candidate_json`` are ``HarnessMetrics`` before/after
    applying the mutation on held-out telemetry. Returns the
    ``PromotionDecision`` JSON (``promote`` / ``needs_approval`` / ``reject``
    / ``incomparable``); safety-affecting mutations route to
    ``needs_approval`` even when they pass the gate.

    Reliability is guarded twice, because the two available measures are
    different quantities. ``task_pass_rate`` is end-task success and is checked
    first, but only when BOTH documents carry it (absent on either side = not
    measured, so the guard does not fire rather than defaulting to 0.0 or 1.0).
    ``trajectory_efficiency.success_rate`` is tool-attempt success and is
    always checked. A candidate that cuts tokens by abandoning hard tasks
    earlier holds a perfect attempt-level rate while solving fewer tasks — only
    the first guard sees that.

    Before either guard, the two pass rates must be over the SAME task set.
    ``HarnessMetrics`` carries two optional companions to ``task_pass_rate``:
    ``task_pass_denominator`` (how many tasks the rate is over) and
    ``tasks_unrunnable`` (how many the runner could not measure). When both
    documents carry a denominator and they differ, the result is
    ``incomparable`` — no verdict, nothing applied. A harness that loses a
    capability also loses the ability to *measure* the tasks needing it, so
    those tasks leave the denominator and the surviving rate rises. Both
    fields are optional and absent from older documents, in which case the
    check is skipped rather than failing.
    """


def evolution_apply(
    config_json: str,
    mutation_json: str,
    decision_json: Optional[str] = None,
    human_approved: bool = False,
) -> str:
    """Apply a mutation's patch to a ``HarnessConfig`` under governance.

    Survey §3.5/§5.2.3. ``human_approved=True`` applies under the HITL path
    (the only path that may land a safety-affecting mutation); otherwise
    ``decision_json`` (a ``PromotionDecision``) must be ``promote`` and the
    mutation non-safety — which means both a non-safety-affecting component
    AND a patch that leaves model-facing text (``prompt_overlay``,
    ``tool_description_overlay``) alone. Returns ``{config, rollback}`` (the
    updated config and the inverse patch that restores it), or raises when
    refused. The patch is written as given; for a mutation computed against
    an earlier config, use ``evolution_apply_from``.
    """


def evolution_apply_from(
    config_json: str,
    mutation_json: str,
    base_json: str,
    decision_json: Optional[str] = None,
    human_approved: bool = False,
) -> str:
    """``evolution_apply`` for a patch computed against ``base_json``.

    ``base_json`` (a ``HarnessConfig``) is the config the mutation's patch
    was computed against. The patch is rebased onto ``config_json`` first, so
    two approvals computed from the same base both survive instead of the
    later one erasing the earlier. Authorization is ``evolution_apply``'s,
    unchanged. Returns ``{config, rollback}``, or raises when refused.
    """


# ---------------------------------------------------------------------------
# Permission-tier gate (survey "Code as Agent Harness" §3.4.3, §5.2.5)
#
# The harness as safety governor: classify each action's risk tier
# (read_only | sandbox_edit | full_access), gate it against the session's
# granted standing tier, and record human-in-the-loop approvals as durable,
# auditable state (a JSONL ledger keyed by a stable action fingerprint).
#
# Two axes, not one. The tier answers "who may authorize this?" and says
# nothing about whether the effect can be undone — a ``git push``, a
# production INSERT, and a charged card are all ``full_access`` with three
# different rollback contracts. Every row below therefore carries a
# ``reversibility`` alongside its ``required_tier``.
#
# The matching Action IR fields (any ``proposal_json`` this package accepts,
# and the full spec in docs/agent-ir-spec.md):
#
#   "reversibility": "reversible" | "compensable" | "irreversible"
#       Optional. The rollback contract for this action's effects.
#       ``reversible`` is undone by restoring the scope it ran in;
#       ``compensable`` needs a compensating action run against it;
#       ``irreversible`` cannot be undone once it reaches the world.
#       **Defaults to "irreversible"** when omitted — deliberately, because
#       the default decides what the runtime believes about an unclassified
#       action and the two directions fail asymmetrically. Guessing
#       "reversible" wrongly means silently believing a sent email can be
#       unsent; guessing "irreversible" wrongly means over-asking for an
#       approval on something recoverable, which is annoying, visible, and
#       fixed locally by annotating the action.
#
#   "compensation": {"type": "tool", "tool": str, "parameters"?: dict}
#                 | {"type": "action_ref", "action_id": str}
#       Optional. How to undo the action once it has run — the action-level
#       analogue of car-workflow's saga CompensationHandler. Meaningful only
#       with ``"reversibility": "compensable"``; omitted from the serialized
#       form when absent, so older consumers see the payload they saw before.
#       Declaring one is a *claim*: nothing checks that the named tool is a
#       true inverse, exactly as nothing checks ``expected_effects``.
#
# Nothing in the runtime enforces on either field yet — they are typed,
# classified, and audited. Do not read "reversible" as a promise that the
# runtime will undo anything for you: rollback restores the state map and
# leaves whatever a tool wrote to disk where it is. See
# docs/proposals/shepherd-substrate-adoption.md.


def permission_classify(proposal_json: str) -> str:
    """Classify each action on both authorization-adjacent axes.

    Returns a JSON array of ``{action_id, tool, required_tier,
    reversibility, missing_compensation}``.

    - ``required_tier`` — **who may authorize this**: ``"read_only" |
      "sandbox_edit" | "full_access"``.
    - ``reversibility`` — **can this be undone**: ``"reversible" |
      "compensable" | "irreversible"``. Independent of the tier and not
      derived from it: ``read_secret`` is ``full_access`` and perfectly
      reversible (a read leaves nothing to undo), while ``send_email`` and
      ``deploy_service`` are both ``full_access`` and differ completely.
      This is the classifier's answer from the tool name and flattened
      parameters — **not** an echo of the action's declared
      ``reversibility`` field, which defaults to ``"irreversible"`` and so
      would tell you only what you sent. It is a keyword heuristic: an
      unrecognized tool comes back ``"irreversible"``, deliberately.
    - ``missing_compensation`` — the action **declared** ``"compensable"``
      and supplied no ``compensation``, the one incoherent combination the
      IR cannot exclude by construction. Keyed off the declared field, so it
      stays ``False`` for proposals that never opted into the axis.

    Severity ascends ``"reversible" < "compensable" < "irreversible"``, so
    the rollback contract of a whole batch is the worst row — a plan is only
    as recoverable as its least recoverable step. (The daemon's
    ``permission.classify`` returns that roll-up precomputed as
    ``declared_rollback_contract``, over the *declared* fields; this
    function returns a bare array with nowhere to hang it, so compute it
    from the column you care about.)

    Nothing in the runtime gates on the second axis yet — it is typed,
    classified, and audited, not enforced.
    """


def permission_evaluate(
    proposal_json: str,
    granted_tier: str,
    ledger_path: Optional[str] = None,
) -> str:
    """Evaluate each action against a granted standing tier.

    Consults the durable approval ledger JSONL at ``ledger_path`` when
    given. Returns a JSON array of per-action decisions, each
    ``{decision, required, granted, action_id, fingerprint,
    reversibility, ...}`` where ``decision`` is ``"allow" |
    "needs_approval" | "deny"``. A ``needs_approval`` decision means
    autonomy is suspended pending a human decision; resolve it with
    :func:`permission_record_for_fingerprint`.

    ``reversibility`` is orthogonal to ``decision`` and rides on **every**
    row, the ``allow``\\ s included: the gate's verdict says whether the
    action may run, not whether it could be taken back afterwards, and a
    caller that only learns the rollback contract of the actions it was
    stopped on is missing exactly the rows an incident review reads first.
    Same field, labels, and classifier as the ``PermissionDecision`` event
    the engine writes to its audit log.
    """


def permission_record_decision(
    action_json: str,
    approve: bool,
    reviewer: str,
    reason: str,
    ledger_path: str,
    evidence: Optional[str] = None,
) -> str:
    """Record a durable human-in-the-loop decision for an action.

    ``approve=True`` approves, ``False`` rejects. Appends to the JSONL
    ledger at ``ledger_path``; the decision persists and overrides future
    evaluations of the same operation. Returns the stored record JSON.
    """


def permission_record_for_fingerprint(
    fingerprint: str,
    required_tier: str,
    approve: bool,
    reviewer: str,
    reason: str,
    ledger_path: str,
    evidence: Optional[str] = None,
) -> str:
    """Like :func:`permission_record_decision` but keyed by an explicit
    ``fingerprint`` (from a prior ``needs_approval`` decision) with an
    annotating ``required_tier``. Returns the stored record JSON."""


# ---------------------------------------------------------------------------
# Stateless execute (creates a fresh runtime per call)
# ---------------------------------------------------------------------------

def execute(
    proposal_json: str,
    tool_names: List[str],
    tool_fn: Callable[[str, str], str],
) -> str:
    """Execute a proposal against a fresh runtime. For long-lived use,
    prefer ``CarRuntime.execute_proposal``. A ``tool_fn`` may raise
    :class:`TerminalToolError` to opt into engine-level fail-stop handling.
    """


# ---------------------------------------------------------------------------
# Multi-agent coordination
#
# Two registration modes:
#
#   1. Pass ``agent_fn`` per call.
#   2. Call ``register_agent_runner(agent_fn)`` once, then call ``run_*``
#      with ``agent_fn=None``.
#
# ``agent_fn`` is invoked as ``agent_fn(spec_json, task)`` and must return
# an ``AgentOutput`` JSON string.
# ---------------------------------------------------------------------------

def register_agent_runner(agent_fn: Callable[[str, str], str]) -> None: ...


# Coordination budget — a runtime-enforced spend ceiling for one multi-agent
# run. Passed to the ``run_*`` functions as a JSON string of a ``BudgetLimits``
# object; every field is optional and an omitted field is unbounded:
#
#     {"max_input_tokens": int, "max_output_tokens": int, "max_total_tokens": int,
#      "max_cost_usd": float, "max_agents": int}
#
# The runtime sums the token/cost spend reported by the agent runner and refuses
# to START further agents once a limit is crossed; ``max_agents`` is a hard cap
# on agents started. Example:
#
#     run_swarm("parallel", agents, task,
#               budget_json='{"max_total_tokens": 200000, "max_agents": 12}')

def run_swarm(
    mode: str,
    agents_json: str,
    task: str,
    agent_fn: Optional[Callable[[str, str], str]] = None,
    synthesizer_json: Optional[str] = None,
    budget_json: Optional[str] = None,
) -> str:
    """``mode`` ∈ ``{"parallel", "sequential", "hybrid"}``.

    ``budget_json`` is an optional JSON-encoded ``BudgetLimits`` (see above).
    """


def run_pipeline(
    stages_json: str,
    task: str,
    agent_fn: Optional[Callable[[str, str], str]] = None,
    budget_json: Optional[str] = None,
) -> str: ...


def run_supervisor(
    workers_json: str,
    supervisor_json: str,
    task: str,
    max_rounds: int,
    agent_fn: Optional[Callable[[str, str], str]] = None,
    budget_json: Optional[str] = None,
) -> str: ...


def run_map_reduce(
    mapper_json: str,
    reducer_json: str,
    task: str,
    items_json: str,
    agent_fn: Optional[Callable[[str, str], str]] = None,
    budget_json: Optional[str] = None,
) -> str: ...


def run_vote(
    agents_json: str,
    task: str,
    agent_fn: Optional[Callable[[str, str], str]] = None,
    synthesizer_json: Optional[str] = None,
    budget_json: Optional[str] = None,
) -> str: ...


def run_tournament(
    competitors_json: str,
    judge_json: str,
    task: str,
    agent_fn: Optional[Callable[[str, str], str]] = None,
    budget_json: Optional[str] = None,
) -> str:
    """Rank ``competitors_json`` (AgentSpec[]) by single-elimination pairwise
    judging with a ``judge_json`` (AgentSpec). Returns TournamentResult JSON.
    ``budget_json`` is an optional ``BudgetLimits`` (see above).
    """


def run_subtask(
    main_json: str,
    task: str,
    agent_fn: Optional[Callable[[str, str], str]] = None,
    budget_json: Optional[str] = None,
) -> str:
    """Run an agent that can spawn isolated, tool-constrained sub-agents.

    The main agent (``main_json``) may call the ``spawn_subtask`` tool to hand a
    *subset* of its own tools to an ephemeral sub-agent. ``budget_json`` is an
    optional JSON-encoded ``BudgetLimits`` that also caps the sub-agents this
    agent may spawn. Returns SpawnSubtaskResult JSON.
    """


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------

def create_task(
    name: str,
    prompt: str,
    trigger: Optional[str] = None,
    schedule: Optional[str] = None,
    system_prompt: Optional[str] = None,
) -> str:
    """``trigger`` ∈ ``{"once", "cron", "interval", "file_watch"}``; default ``"manual"``."""


def render_os_schedule(task_json: str, program: str, args_json: str) -> str:
    """Preview the durable OS-level schedule (launchd plist + crontab line) a task
    would install, without installing it. ``program`` + ``args_json`` (a JSON
    string array) are the command the OS runs to execute the task once. Returns
    ``{ label, launchd_plist, launchd_error, crontab_line, crontab_error }``."""


def analyze_schedule(graph_json: str) -> str:
    """Analyze a static execution DAG as a scheduler (arXiv 2604.11378).

    "From Agent Loops to Structured Graphs"; see
    ``docs/proposals/scheduler-graph-analysis.md``. Makes a plan's schedule
    inspectable before running it. ``graph_json`` is a ``ScheduleGraph``
    ``{units: [{id, duration?, depends_on?}]}``. Returns the ``ScheduleAnalysis``
    JSON ``{has_cycle, critical_path, makespan, max_parallelism, levels,
    serial}`` — ``serial`` flags the single-ready-unit Agent-Loop pathology,
    ``has_cycle`` flags a never-terminating (cyclic) plan."""


def install_os_schedule(task_json: str, program: str, args_json: str) -> str:
    """Install a durable OS-level schedule (launchd on macOS, crontab on Linux) so
    the task fires even when the CAR daemon is down. Idempotent. Returns the
    installed-schedule JSON: ``{ label, backend, detail, conflict_preserved? }``.
    On macOS, ``conflict_preserved`` (present only when it happened) is the
    sibling path where the prior plist's bytes were preserved after a concurrent
    writer changed them through a pre-opened file descriptor during replacement
    — they are never deleted or overwritten. Reinstalling a stored task keeps
    its stored run history; if the install fails, its prior record is restored,
    and on macOS a plist that ``launchctl load`` refuses is replaced by the
    prior one, loaded again."""


def uninstall_os_schedule(label_or_id: str) -> str:
    """Remove a task's OS-level schedule (full label or bare task id). Returns
    ``{ label, removed }``."""


def list_os_schedules() -> str:
    """List labels of all CAR-managed OS-level schedules on this host (JSON string
    array)."""


def reconcile_os_schedules() -> str:
    """Reap orphaned OS-level schedules — uninstall every CAR-managed launchd/cron
    entry whose task is gone from ``~/.car/tasks/`` or whose trigger is no longer
    schedulable. Returns the reconcile report ``{ removed, kept, errors, reinstalled, refreshed, deferred }`` (``reinstalled``: durable command schedules moved onto the run recorder; ``refreshed``: recorded launchd jobs reinstalled for the ``car`` binary they now launch; ``deferred``: jobs due that refresh that were running, left for the next reconcile)."""


def suggest_schedule(phrase: str, timezone: Optional[str] = None) -> str:
    """Parse the supported cadence phrase grammar without inference. Unsupported
    input returns ``cadence: null`` plus a reason."""


def schedule_task(spec_json: str) -> str:
    """Schedule a deterministic command on a cadence, hiding the OS backend (#72).
    ``spec_json`` = ``{ name, program, args?, cadence: { interval_secs? | cron? },
    durable?, run_at_load?, working_dir?, env?, timeout_secs?, stdout_path?, stderr_path? }``.
    ``run_at_load`` (durable, launchd only) also fires the job once each time it is loaded.
    A durable task's OS job fires through ``car schedule run-recorded --digest``,
    which runs only the command the job was installed with, records every run (``last_run_at``, ``run_count``, ``executions``) and
    appends the command's output to ``stdout_path``/``stderr_path`` (absolute;
    default ``<CAR_HOME>/logs/tasks/<id>.log``). Returns
    ``{ id, durable, backend, stdout_path, stderr_path, task }``."""


def list_scheduled_tasks() -> str:
    """List every scheduled task record and what runs it. Each row is
    ``{ id, name, kind, program, args, trigger, schedule, durable, backend,
    enabled, status, last_run_at, run_count, last_exit_code, last_error,
    stdout_path, stderr_path }``; ``last_error`` says, in CAR's own
    words, why a command's latest run ended without an exit code (stopped, killed
    or never started); it never holds the command's output and is null when
    ``last_exit_code`` is set; ``kind`` is ``command``|``agent``|``dream``|``prompt``|``unreadable``
    and ``backend`` is ``os``|``daemon``|``orphaned``|``none`` (``orphaned``: a
    durable task whose OS job is gone, so nothing runs it). An ``unreadable``
    row is a task file that could not be parsed, with ``file`` and ``error``."""


def unschedule_task(id_or_label: str) -> str:
    """Unschedule a deterministic task — remove any OS schedule and delete it from
    the store. Returns ``{ id, os_removed, deleted, orphaned }`` (``orphaned``:
    the task was durable but its OS job was already gone)."""


def run_task(
    task_json: str,
    agent_fn: Optional[Callable[[str, str], str]] = None,
) -> str: ...


def run_task_loop(
    task_json: str,
    agent_fn: Optional[Callable[[str, str], str]] = None,
    max_iterations: Optional[int] = None,
) -> str: ...


def ensure_dream_task() -> bool:
    """Idempotently create the dream/consolidation task. Returns True if created."""


# ---------------------------------------------------------------------------
# Planner
# ---------------------------------------------------------------------------

def rank_proposals(
    candidates_json: str,
    tools: Optional[List[str]] = None,
    cost_weight: Optional[float] = None,
) -> str:
    """Score and rank candidate proposals. Returns JSON array of ScoredProposal."""


# ---------------------------------------------------------------------------
# Voice streaming + diarization
#
# Voice events flow through a single registered handler, called as
# ``handler(session_id: str, event_json: str)``.
# ---------------------------------------------------------------------------

def register_voice_event_handler(
    handler: Callable[[str, str], None],
) -> None:
    """Register the callable fired for each daemon ``voice.event``
    notification, as ``handler(session_id, event_json)``.

    Like every other registered callback in this module, it runs on a
    dedicated CAR-owned OS thread and **may call any**
    :class:`CarRuntime` **method** — see the *Callback threading
    contract* note on :func:`register_chat_handler`."""


def register_tool_handler(handler: Callable[[str], str]) -> None:
    """Register the Python callable that runs every daemon-initiated
    ``tools.execute`` request (Parslee-ai/car-releases#38).

    Symmetric to NAPI's ``registerToolHandler``. The process-wide
    slot is set here; the per-``CarRuntime`` bridge installed on
    the first :meth:`CarRuntime.submit_proposal` call reads the
    stored value on each daemon callback through a GIL-aware drain
    task. Re-calling overwrites the previous handler atomically —
    proposals already in flight pick up the new callable on their
    next ``tools.execute`` round-trip. The packaged
    ``car_runtime.agent_loop`` helpers pass their own handler to each
    ``execute_proposal`` call and leave a handler registered here in place.

    ``handler(call_json)`` receives ``{"tool": "name", "params":
    {...}, "action_id": "<id>", "request_id": "<id>", "timeout_ms":
    <ms|None>, "session_id": "<id>|None", "attempt": <n>}`` as a JSON
    string and MUST
    return a JSON-encoded result string. Raising an ordinary exception rejects
    only the current proposal. Raising :class:`TerminalToolError` additionally
    halts the daemon session after abort and rollback.

    ``request_id`` is the daemon's callback-routing id, repeated by
    the ``tools.cancel`` notification so the host can abort the right
    in-flight call. ``timeout_ms`` is the action's declared budget in
    milliseconds when the action declared one (``None`` otherwise);
    the host tool runner may use it to bound its own work.

    ``attempt`` is the engine's retry counter for this action, 1-based
    (``1`` on the first try, ``2`` on the first retry). Use it to tell
    which retry you are serving; use ``request_id`` to correlate a
    specific in-flight call. It was hardcoded to ``1`` on the wire and
    dropped by the binding before Parslee-ai/car#928, so a join built
    on it never varied.

    ``session_id`` is the daemon-stamped execution session
    (Parslee-ai/car#904) — the attribution key for *which mission this
    callback belongs to*. ``None`` when the caller has no session.
    Prefer it over reconstructing attribution yourself: ``action_id``
    is client-authored and not unique across concurrent or retried
    attempts, so a submit-time map keyed on it inherits that. Bracket
    a mission with :meth:`CarRuntime.runs_start` /
    :meth:`CarRuntime.runs_complete` and join on this — an agent that
    threads its own identity instead (a process-global run id being
    the naive choice) can let a later mission's artifact inherit an
    earlier mission's receipts.

    Stored-callback rationale: the daemon's recv loop dispatches
    ``tools.execute`` on a tokio task. Acquiring the GIL inline on
    that task would risk starving concurrent JSON-RPC responses on
    the same client (same hazard the voice-event handler avoids).
    A dedicated drain thread takes the GIL one request at a time.

    The handler **may call any** :class:`CarRuntime` **method** —
    ``state_set`` inside a tool callback used to panic the worker
    (Parslee-ai/car#905). See the *Callback threading contract* note
    on :func:`register_chat_handler`. Requests are served one at a
    time on that thread, so a slow callback delays the next
    ``tools.execute``; offload to your own thread if you need
    concurrency.
    """


def unregister_tool_handler() -> None:
    """Clear the registered ``tools.execute`` handler. Subsequent
    :meth:`CarRuntime.submit_proposal` calls fail fast with
    ``RuntimeError`` until a new handler is registered. Pairs with
    :func:`register_tool_handler`."""


def register_tool_cancel_handler(handler: Callable[[str], None]) -> None:
    """Register the callable fired when a tool callback is reaped
    (Parslee-ai/car#264).

    When a ``tools.execute`` callback exceeds its budget the daemon emits a
    ``tools.cancel`` notification; the bridge installed in
    :class:`CarRuntime`'s constructor routes the reaped call's ``request_id``
    to this callable (through a GIL-aware drain task) so the harness can abort
    the in-flight child it registered under that id.

    ``handler(request_id)`` receives the routing id (the same ``request_id``
    the host saw on the originating ``tools.execute`` call_json). Fire-and-
    forget — no return value is consumed. Re-calling overwrites; pair with
    :func:`unregister_tool_cancel_handler` to clear.

    Runs on a dedicated CAR-owned OS thread and **may call any**
    :class:`CarRuntime` **method** — see the *Callback threading contract*
    note on :func:`register_chat_handler`."""


def unregister_tool_cancel_handler() -> None:
    """Clear the registered ``tools.cancel`` handler. Subsequent reaps are no
    longer routed to the host (the daemon has already abandoned the call
    regardless). Pairs with :func:`register_tool_cancel_handler`."""


def register_chat_handler(handler: Callable[[str], None]) -> None:
    """Register the callable that serves daemon-initiated ``agent.chat``
    reverse-calls — the agent-chat surface.

    A supervised agent (in ``--serve`` mode, attached via ``session.auth`` with
    its ``agent_id``) calls this once. The daemon reverse-calls ``agent.chat``
    for every host ``agents.chat``; the bridge in :class:`CarRuntime`'s
    constructor acks ``{accepted: true, stops_by_turn_id: true}`` and routes the
    params to this callable through a GIL-aware drain thread. Named Stop
    ordering has the bounded-history contract documented on ``chat_turn_event``.

    ``handler(params_json)`` receives ``{"session_id","prompt","attachments"?,
    "context"?,"history"?,"history_omitted"?,"cwd"?}`` as a JSON string. Run
    one conversational turn — keep a per-``session_id`` thread, run the agent
    loop, and stream the reply via :meth:`CarRuntime.chat_event` — then
    return. Returning from the handler ends the turn. ``history`` is the chat's earlier turns (``{"role": "user" |
    "assistant", "content"}``, oldest first), sent when the host's chat moved
    to a new session: seed the thread of a session you have none for from it,
    and ignore it for one you already have. ``history_omitted`` counts older
    messages the host and daemon left out. ``cwd``, when present, is the
    absolute folder the host's conversation works in; resolve the turn's
    relative paths there. Fire-and-forget (the ack
    already went back). Re-calling overwrites; pair with
    :func:`unregister_chat_handler` to clear.

    **Callback threading contract.** Every callback registered through this
    module — chat, tools, tool-cancel, voice — is invoked on a dedicated
    CAR-owned OS thread, never on a tokio runtime worker. That means the
    handler **may call any** :class:`CarRuntime` **method**, including
    :meth:`CarRuntime.infer_tracked`, :meth:`CarRuntime.submit_proposal`,
    :meth:`CarRuntime.state_set`, and :meth:`CarRuntime.chat_event`. Run the
    turn inline; no ``threading.Thread`` offload is required.

    Before Parslee-ai/car#905 these ran on runtime workers, and every
    daemon-backed method (they all block on the shared runtime internally)
    raised ``PanicException: Cannot start a runtime from within a runtime`` —
    a ``BaseException`` that ``except Exception`` does not catch, and one that
    ``chat_event`` could not report because reporting hit the same wall. The
    turn was stranded with the host, already acked, receiving nothing. A
    thread-offload workaround written for that must go: the turn must run
    inline, because a turn handed to another thread can no longer be stopped
    once a newer turn of its session starts. The bridge acknowledges with
    ``stops_by_turn_id`` on the promise that a newer turn starting means the
    older one has finished (#2838).

    One turn is served at a time on that thread. If a handler raises, the
    bridge emits a terminal ``kind: "error"`` ``agent.chat.event`` on the
    turn's ``session_id`` so the host is not left waiting — the direct
    host-chat path has no post-ack deadline of its own."""


def unregister_chat_handler() -> None:
    """Clear the registered ``agent.chat`` handler. Subsequent reverse-calls are
    refused so the daemon learns this agent is no longer conversational. Pairs
    with :func:`register_chat_handler`."""


def transcribe_stream(
    session_id: str,
    audio_source_json: str,
    options_json: Optional[str] = None,
) -> str:
    """Open a streaming transcription session.

    ``options_json`` is a JSON object matching ``TranscribeStreamOptions``:
        ``{"model": str?, "language": str?, "prompt": str?,``
        `` "emit_audio_meta": bool?, "streaming": bool?,``
        `` "diarizer": bool?, "enrolled": bool?,``
        `` "voice_prompt_overlay": str?, "provider": "elevenlabs" | "local"?}``

    ``provider`` selects the streaming STT backend. Default is the
    in-process pipeline. ``"elevenlabs"`` routes pushed PCM through
    ElevenLabs' Realtime STT websocket — only meaningful with
    ``audio_source = {"kind": "pcm_push", "sample_rate": ..., "channels": 1}``;
    requires ``ELEVENLABS_API_KEY``.
    """


# --- Inference runner (delegated inference, closes car-releases#24) ---
#
# In-process registration is not exposed in the FFI bindings
# (car-releases#55). The v0.8+ daemon-only architecture moves delegated
# inference to the WebSocket protocol: a runner client connects to
# car-server and calls ``inference.register_runner``; the daemon then
# sends ``inference.runner.invoke`` notifications for every delegated
# call. See docs/websocket-protocol.md §"Inference runner" for the wire
# shape. ``car-server`` is shipped as a binary in the car-runtime
# distributions.


def transcribe_stream_stop(session_id: str) -> str:
    """Raises ``RuntimeError`` for an id that starts with ``meeting:``, which
    is reserved for a meeting's audio."""


def transcribe_stream_push(session_id: str, pcm_frame: bytes) -> str:
    """``pcm_frame`` is a 16-bit signed little-endian PCM byte buffer.
    Raises ``RuntimeError`` for an id that starts with ``meeting:``."""


def list_voice_sessions() -> str:
    """Ids of active voice sessions, without meetings' sessions."""


def tts_stream_start(
    stream_id: str,
    text: str,
    options_json: Optional[str] = None,
) -> str:
    """Start a streaming TTS synthesis.

    Stub: not exposed in the PyO3 bindings. Connect to the daemon's
    WebSocket and use ``voice.tts_stream.start``; chunks arrive as
    ``voice.event`` notifications with ``type = "tts_chunk"``.
    """


def tts_stream_cancel(stream_id: str) -> str:
    """Cancel an in-flight TTS stream. Idempotent."""


def list_tts_streams() -> str:
    """JSON: ``{"streams": [stream_id, ...]}``."""


def list_voice_providers() -> str:
    """Voice providers (STT + TTS) compiled into this build.

    Returns a JSON-encoded array of objects with keys
    ``id`` (str), ``kind`` (``"stt"`` or ``"tts"``), ``available`` (bool),
    and ``description`` (str).

    ``available`` reflects build-time presence (cfg-target, build features).
    Runtime readiness — API key set, permission granted, model downloaded —
    surfaces via per-provider error paths when actually used.

    Stateless; safe to call without a ``CarRuntime``.
    """


def enroll_speaker(label: str, audio_json: str) -> str: ...


def list_enrollments() -> str: ...


def remove_enrollment(label: str) -> str:
    """Delete a saved enrollment by label. Idempotent. Returns
    `{"label","removed"}`; `removed` is false when no enrollment has that label.
    """
    ...


# ---------------------------------------------------------------------------
# Workflow
# ---------------------------------------------------------------------------

def run_workflow(workflow_json: str, initial_state_json: Optional[str] = None) -> str:
    """Run a workflow definition. Reuses the agent runner from ``register_agent_runner``.

    ``initial_state_json``, when given, is a JSON object seeded into workflow
    state before the run starts — the inter-workflow chaining hook (hand a
    prior result's ``final_state`` to the next workflow). Omitted = prior
    behavior. The reserved ``goal`` drift anchor cannot be injected this way.
    """


def workflow_chain(workflows_json: str, initial_state_json: Optional[str] = None) -> str:
    """Run a JSON array of workflow definitions sequentially as a chain.

    Each next workflow's initial state is the previous result's
    ``final_state``, merged over ``initial_state_json`` (the previous result
    wins). Every workflow is statically pre-validated before any executes —
    structural garbage rejects the chain up front. Stops at the first
    non-``completed`` result. Returns ``{results: [WorkflowResult, ...],
    status, paused_at_index?, error?, failed_at_index?}`` JSON; a paused
    intermediate carries its ``paused`` checkpoint inside its result
    (checkpoint persistence stays caller-owned, like ``run_workflow``), and a
    mid-chain runtime engine error preserves the results so far (with
    top-level ``error`` + ``failed_at_index``) instead of raising. Reuses the
    agent runner from ``register_agent_runner``.
    """


def resume_workflow(paused_json: str, input_json: str) -> str:
    """Resume a workflow paused at an approval gate.

    ``paused_json`` is the ``paused`` checkpoint from a prior ``run_workflow``
    (or ``resume_workflow``) result; ``input_json`` is a JSON object of the
    human's response fields. Returns the next workflow result JSON.
    """


def list_paused_workflows(runs_dir: str) -> str:
    """List resumable workflow checkpoints under ``runs_dir`` (H1).

    Returns a JSON array of ``{run_id, paused_stage_id, prompt, created_at}`` —
    rediscover resumable runs after a restart.
    """


def set_memory_namespace(namespace: str | None = None) -> str | None:
    """Bind (or clear) the memory namespace for subsequent daemon connections.

    Returns the namespace now in effect, or ``None`` for the daemon's shared
    graph. Blank or ``None`` clears the override, falling back to
    ``CAR_MEMORY_NAMESPACE`` and then the shared graph.

    Prefer this over setting ``CAR_MEMORY_NAMESPACE`` when the namespace is
    per-project: a host learns which project it is *after* the process starts,
    and some runtimes do not propagate runtime environment writes to the C
    ``environ`` this library reads (car-releases#81).

    **Takes effect on the next connection** — the namespace is negotiated
    during ``session.auth``, so an already-established connection keeps the
    graph it bound. Call this before your first CAR call, or disconnect
    afterwards to force a rebind.
    """


def get_memory_namespace() -> str | None:
    """The memory namespace currently in effect.

    The explicit override if set, otherwise ``CAR_MEMORY_NAMESPACE``, otherwise
    ``None`` (the daemon's shared graph).
    """


def nlp_identify_language(text: str) -> str:
    """NLP (F4): identify the dominant language of ``text``.

    Returns ``{language, backend}`` JSON — Apple NaturalLanguage on macOS, a
    pure-Rust fallback elsewhere.
    """


def nlp_tokenize(text: str) -> str:
    """NLP (F4): word-tokenize ``text``. Returns ``{tokens, backend}`` JSON."""


def nlp_extract_entities(text: str) -> str:
    """NLP (F4): extract named entities from ``text``.

    Returns ``{entities, backend}`` JSON; entities are
    ``{text, kind, byte_range}``.
    """


def verify_workflow(workflow_json: str) -> str:
    """Static analysis of a workflow definition. Returns JSON ``{valid, issues}``."""


def build_automation_workflow(spec_json: str) -> str:
    """Build the external-item automation recipe (poll -> dedup -> per-item agent
    -> deliver) from an ``AutomationSpec`` JSON into a runnable workflow JSON.
    Hand the result to ``run_workflow``, typically on a schedule. Stateless."""


# ---------------------------------------------------------------------------
# Agent registry (file-based, no daemon) — issue #111.
#
# Each agent owns one JSON file under ``~/.car/registry/<name>.json``;
# tray UIs, monitors, or other agents read the directory to discover
# what's running. Pass ``registry_path`` to override the default
# ``~/.car/registry/`` location (mainly for tests).
# ---------------------------------------------------------------------------

def register_agent(entry_json: str, registry_path: Optional[str] = None) -> str:
    """Register or replace an agent's entry. ``entry_json`` is an
    ``AgentEntry`` serialised as JSON with fields ``name``,
    ``dashboard_url`` (required), and optional ``status``,
    ``display_name``, ``capability``, ``port``, ``pid``. ``capability`` is a
    natural-language description that lets ``discovery_resolve`` rank this
    service against a need (without it the service still resolves but ranks on
    its label alone). Returns ``"null"`` on success.
    """


def agent_heartbeat(name: str, registry_path: Optional[str] = None) -> str:
    """Bump ``last_heartbeat_at`` for the named agent. Returns
    ``'{"refreshed": true}'`` when the agent was registered, or
    ``'{"refreshed": false}'`` when the caller should re-register.
    """


def unregister_agent(name: str, registry_path: Optional[str] = None) -> str:
    """Remove an agent's entry. Idempotent."""


def list_agents(registry_path: Optional[str] = None) -> str:
    """All currently-registered agents as a JSON array of
    ``AgentEntry`` objects, sorted by ``name``.
    """


def reap_stale_agents(max_age_secs: int, registry_path: Optional[str] = None) -> str:
    """Delete entries whose last heartbeat is older than
    ``max_age_secs`` seconds. Returns a JSON array of reaped names.
    """


# ---------------------------------------------------------------------------
# car-a2a server lifecycle. Expose CAR as an Agent2Agent (A2A) v1.0
# peer programmatically — no need to shell out to
# ``car-server --a2a-bind``. Process-global state tracks the bound
# listener so ``stop_a2a_server`` and ``a2a_server_status`` reach the
# right server.
# ---------------------------------------------------------------------------


def start_a2a_server(rt: "CarRuntime", params_json: str) -> str:
    """Start an A2A listener. ``params_json`` is a JSON object with
    a required ``bind`` field (``"host:port"``) and optional
    ``public_url``, ``agent_name``, ``agent_description``,
    ``organization``, ``organization_url``, ``share_session_runtime``,
    ``allow_non_loopback_bind``.

    ``allow_non_loopback_bind`` (bool, default ``False``): required to bind
    anything but loopback. This listener serves **no authentication** —
    there is no auth parameter, and its router is ``NoAuth`` — so a
    reachable bind publishes whatever it serves (with
    ``share_session_runtime=True``, the session's tools) to anyone who
    can reach the port. A
    wildcard bind (``0.0.0.0:...``) is refused as well. If you want to be
    reachable by other CAR daemons, you do not want this: ``car-server``
    already runs a peer-authenticated, messaging-only listener for that.

    ``share_session_runtime`` (bool, default ``False``): when ``True``,
    the A2A dispatcher uses this ``CarRuntime``'s session runtime
    instead of spawning a fresh one. Tools registered on the session
    via :meth:`CarRuntime.register_tool_schema` then appear on the
    Agent Card's ``skills`` list, and A2A peer ``message/send`` calls
    for those tools route back to the handler installed via
    :func:`register_tool_handler`. This is the canonical path for
    host-language agents (e.g. a Python reasoning helper) to project
    themselves over A2A without bespoke wiring. Default ``False``
    serves a fresh runtime that registers no tools at all: the
    listener has no credential, so any local process can reach it, and
    a file tool there would write as CAR's user (car#3643).

    Returns ``'{"bound":"host:port"}'`` on success. Raises
    ``RuntimeError`` if a server is already running, the bind fails,
    ``share_session_runtime`` is set but no session runtime is
    available (e.g. invoked from a non-WS path), or ``params_json``
    is malformed.
    """


def stop_a2a_server(rt: "CarRuntime") -> str:
    """Stop the running A2A listener. Returns
    ``'{"stopped":true}'`` on success. Raises ``RuntimeError`` if
    no server is running.
    """


def a2a_server_status(rt: "CarRuntime") -> str:
    """Report whether the A2A listener is up. Always returns a JSON
    object — ``{"running":true,"bound":"...","uptime_secs":N}`` when
    running, ``{"running":false}`` otherwise.
    """


# ---------------------------------------------------------------------------
# macOS automation — AppleScript + Shortcuts (car-automation).
#
# Subprocess-backed bridges around `osascript(1)` and `shortcuts(1)`.
# On non-macOS hosts each call raises ``RuntimeError`` with a
# PlatformUnsupported message.
# ---------------------------------------------------------------------------


def run_applescript(args_json: str) -> str:
    """Run an AppleScript or JXA snippet.

    ``args_json`` is a JSON object: ``{"script": "...", "language":
    "applescript" | "javascript", "args": [...], "timeout_ms": 5000,
    "imessage_send": null | {"to": "...", "body": "..."}}``.
    All fields except ``script`` are optional (``imessage_send`` is
    required when ``CAR_APPLESCRIPT_IMESSAGE=required``). ``imessage_send``
    declares an iMessage the script sends: the script runs with ``argv =
    [to, tagged]`` and sends the tagged text once, never retyped, so its
    echo is marked ``own_echo``; it cannot be combined with ``args``.
    Returns JSON ``{"stdout", "stderr", "exit_code"}``, plus
    ``"imessage_send": {"declared": true}`` for a declared send. Raises
    ``RuntimeError`` when
    the subprocess exits non-zero — the stderr is included in the
    error message so the script's own diagnostic survives.
    """


def run_powershell(args_json: str) -> str:
    """Run a Windows PowerShell script via ``powershell.exe`` — the
    Windows analog of ``run_applescript``. Drives the host desktop and
    its apps (toast, clipboard, COM, UI Automation).

    ``args_json`` is a JSON object: ``{"script": "...", "timeout_ms":
    5000}``; ``timeout_ms`` is optional. Returns JSON ``{"stdout",
    "stderr", "exit_code"}``. Raises ``RuntimeError`` off Windows
    (PlatformUnsupported) or when the script exits non-zero.
    """


def list_shortcuts(args_json: str) -> str:
    """Enumerate macOS Shortcuts (user-authored + AppShortcuts donated
    by apps). Returns a JSON array of ``{"name", "identifier",
    "tool_slug", "tool_description", "parameters_schema"}``. The
    ``tool_*`` fields are pre-shaped for registering each shortcut as
    a runtime tool via ``CarRuntime.register_tool_schema``.

    ``args_json`` shape: ``{"folder": "...", "with_identifiers": bool}``.
    """


def run_shortcut(args_json: str) -> str:
    """Invoke a Shortcut by name or UUID.

    ``args_json`` shape: ``{"name_or_id": "...", "input": "...",
    "output_type": "public.plain-text", "timeout_ms": 30000}``. All
    fields except ``name_or_id`` are optional. Returns JSON
    ``{"stdout", "stderr", "exit_code"}``.
    """


def local_notification(args_json: str) -> str:
    """Deliver a user-visible local notification.

    ``args_json`` shape: ``{"title": "...", "body": "...",
    "subtitle": "...", "sound": "...", "open_url": "..."}``. ``title`` and
    ``body`` are required. Returns JSON ``{"delivered", "platform",
    "backend"}``, plus ``"reason"`` when it was not delivered.
    iOS delivery is owned by the signed host app via UserNotifications.

    ``open_url`` (an ``http`` link on 127.0.0.1 or localhost) needs CarHost,
    so this in-process call reports ``delivered: false`` for it. Use
    ``daemon_call("notifications.local", args_json)`` to have a click open
    the page.
    """


# ---------------------------------------------------------------------------
# Apple Vision OCR (car-vision)
# ---------------------------------------------------------------------------


def vision_ocr(args_json: str) -> str:
    """Run on-device text recognition via Apple's Vision framework.

    ``args_json`` shape::

        {
            "image_path": "/path/to/image.png",
            "fast_path": false,             # optional, .fast vs .accurate
            "languages": ["en-US"],         # optional BCP-47
            "language_correction": true,    # optional
            "minimum_text_height": 0.0      # optional, normalized
        }

    Returns JSON ``{"available", "observations"}``. ``available`` is
    ``false`` when the Vision shim isn't built into this binary
    (non-macOS host or skipped Swift compile); ``observations`` is
    then an empty list rather than an error.
    """


# ---------------------------------------------------------------------------
# In-process A2A dispatcher (car_a2a)
#
# See car_ffi_common::a2a_dispatch for design notes — singleton
# dispatcher distinct from car-server-core's; both are valid but
# carry separate task stores.
# ---------------------------------------------------------------------------


def a2a_dispatch(method: str, params_json: str) -> str:
    """Dispatch one A2A v1.0 method against the in-process singleton
    dispatcher.

    ``method`` is the spec method name (``"message/send"``,
    ``"tasks/get"``, etc., or PascalCase aliases like
    ``"SendMessage"``); ``params_json`` is the per-method ``params``
    payload. Returns the JSON-stringified result.

    Streaming methods (``message/stream``, ``tasks/resubscribe``)
    raise ``RuntimeError`` (``MethodNotFound``) from the dispatcher's
    transport-neutral surface. HTTP+SSE is the supported transport
    for streaming and lives outside this FFI wrapper.
    """


# ---------------------------------------------------------------------------
# Lifecycle-managed agents (car_registry::supervisor)
#
# Process-singleton supervisor backed by ``~/.car/agents/<id>/manifest.toml`` (legacy ``~/.car/agents.json`` only where it already exists).
# Wire shapes match the daemon's WS ``agents.*`` methods so a host
# can swap transports without reshaping payloads. Daemon-shared
# lifecycle (across processes) flows over WebSocket.
# ---------------------------------------------------------------------------


def agents_list() -> str:
    """List supervised agents with runtime status and daemon-compatible
    ``manifest_path``, ``log_path``, and ``stderr_log_path`` metadata.
    Returns JSON ``[ManagedAgent]``. Each row includes
    :class:`AgentListCollaborationFields`. The local fallback reports that the
    collaboration daemon is unavailable. Daemon-managed spend fields are
    typed as :class:`ManagedAgentSpendFields`."""


def agents_health() -> str:
    """Re-validate every managed agent's ``command`` against the
    supervisor's ``validate_command`` rules. Useful after a system
    upgrade (Node moved versions, Homebrew pruned a symlink) to
    surface broken specs before the next :func:`agents_start` does.
    Returns JSON ``[{id, command, ok, reason?}]``."""


def agents_upsert(spec_json: str) -> str:
    """Add or replace an agent's spec. Persists the manifest. The
    agent is NOT auto-started — call :func:`agents_start` (or rely
    on ``auto_start: true`` for the next boot).

    ``spec_json`` shape::

        {
            "id": "trader",                 # filename-safe
            "name": "Trader",
            "command": "/opt/homebrew/bin/node",  # absolute path required
            # OR: omit `command` and pass `interpreter: "node"|"python"|...`
            #     and the supervisor resolves the interpreter against $PATH
            #     once at upsert and stores the absolute path in `command`.
            "args": ["server.js"],
            "cwd": "/path/to/project",       # optional
            "env": {"K": "V"},               # applied on top of the reduced base env
            "restart": "on_failure",         # never|on_failure|always
            "max_restarts": 10,
            "backoff_secs": 5,
            "auto_start": True,
            "method_allowlist": ["mail.accounts", "mail.messages"],
            # optional; absent means unrestricted
            "secrets": ["ANTHROPIC_API_KEY"],
            # optional; names fetched from CAR's secret store into the
            # agent's environment at every start; absent means no keys
            "delegate_for": ["human:matt"],
            # optional; the people this agent may answer for on the
            # Lattice (a human delegate, car-releases#109). The
            # operator's grant: omit it to revoke
            "models": ["provider/model-a"],
            # optional; ordered registered model rows. With no models and
            # no choose_model, the owner's set default model serves the
            # agent; omitting either keeps the stored value
            "choose_model": False,
            # optional; True asks CAR to choose (refused beside models)
            "host": "this",
            # optional; the one machine the agent may run on: "this",
            # {"id": ..., "name": ...}, or None to unbind; omitting it
            # keeps the stored binding (car#10034)
        }

    Returns JSON ``ManagedAgent``.
    """


def agents_install(manifest_json: str) -> str:
    """Install a contributed-agent ``AgentManifest``
    (Parslee-ai/car#182 phase 3). Runs install-time validation
    against the daemon's default host capability advertisement:

    - ``runtime.car_min_version`` must be satisfied by the
      runtime's own semver.
    - Every ``capabilities.required[namespace][feature]`` must
      be advertised by the host. Fail-closed on any miss.
    - ``capabilities.optional`` is reported back as
      ``missingOptional`` when the host can't satisfy it —
      informational, not blocking.

    For ``external_process`` manifests with a ``command``, the
    supervisor adopts the agent and returns it. For ``pure_data``
    and ``health_url``-only manifests, the manifest is written
    to ``~/.car/agents/<id>/manifest.toml`` but no spec is
    adopted (the supervisor only spawns command-shaped externals
    in this phase).

    An agent already installed under the manifest's id is never
    replaced unasked: the install raises, changing nothing, naming
    the installed agent and version. The same version is always
    refused as "this version is already installed". To replace it
    with a different version, add ``"upgrade": true`` beside the
    manifest's own top-level keys in ``manifest_json`` (car#3264).

    Returns JSON
    ``{"report": {"missingOptional": [{"namespace", "feature"}]},
    "agent": ManagedAgent | None, "method_allowlist"?: [str]}``.
    ``method_allowlist`` is the daemon method scope bound to the
    agent's token, present whenever the manifest declares one (``[]``
    denies every method); absent means every agent-role method.
    ``shared_secrets`` (``[{"key", "declared_by"}]``) names each declared
    key another installed agent declares too: it is handed the same value.
    """


def agents_remove(id: str) -> str:
    """Remove an agent's spec. Stops the running child first if
    it's up. Idempotent. Returns JSON ``{"removed": bool}``, plus
    ``"log_scrub_error": str`` when the secrets delivered to the agent could
    not be removed from its log files. Raises, removing nothing, when that
    stop is declined (see ``agents_stop``)."""


def agents_start(id: str) -> str:
    """Spawn the agent's child if it isn't running. Resets
    ``restart_count``. Returns JSON ``ManagedAgent``.

    On Linux, when this process supervises agents itself (no daemon holds
    the registry), an agent that runs walled (every agent but CAR's own
    assistant) is not started: a walled agent needs a helper process of the
    CAR daemon's own binary, which a Python host cannot provide. Its status
    becomes ``errored`` with a reason saying so. Run it under ``car-server``
    instead."""


def agents_stop(id: str, signal: Optional[str] = None) -> str:
    """Stop the agent. ``signal`` is ``"term"`` (SIGTERM with grace,
    default) or ``"kill"`` (SIGKILL immediately). Returns JSON
    ``ManagedAgent``. Raises ``RuntimeError`` ("stop of agent <id>
    declined") when an adopted agent's pid could not be verified as its
    process (an unreadable start token): it stays running and supervised
    and keeps its pid file. The token read is transient: retry the stop. If
    the SIGKILL was withheld, the error says the SIGTERM may already have
    been sent, and the exit it causes leaves the agent stopped rather than
    restarted. Windows records no token, so it never declines. When a SIGKILL's exit is not observed in time,
    the returned agent is stopped but keeps its ``pid``."""


def agents_restart(id: str) -> str:
    """Stop then start. Returns JSON ``ManagedAgent``. Raises the
    declined error, restarting nothing, when the stop is declined."""


def agents_wait(
    id: str,
    targets_json: Optional[str] = None,
    timeout_secs: Optional[float] = None,
    poll_ms: Optional[float] = None,
) -> str:
    """Block until the agent reaches one of ``targets_json`` (a JSON string array
    like ``["running"]`` or ``["stopped","errored"]``, or ``["ended"]`` for
    stopped or errored; default ``["running"]``) or ``timeout_secs`` (default
    30) elapses, polling every ``poll_ms`` (default 200). Returns the matching
    JSON ``ManagedAgent``; raises on timeout or unknown id. A worker's row also
    carries how it ended: ``end_reason`` (``finished``, ``stopped_by``,
    ``orchestrator_stopped``, ``timed_out``, ``kept_crashing``,
    ``interrupted_by_restart``, ``restart_refused``, ``environment_failed``, or
    ``None``), CAR's ``end_message``,
    ``last_error`` (``{kind: "exit" | "signal" | "timed_out" | "kept_crashing" |
    "spawn_failed" | "environment_failed", exit_code?, signal?}`` or ``None``)
    and its last structured ``report`` (or ``None``), plus ``end_record_error``
    when the end could not be written to disk and is held in memory. None of
    them is text the worker wrote."""


def agents_tail_log(
    id: str,
    n: Optional[int] = None,
    stream: Optional[str] = None,
    offset: Optional[int] = None,
) -> str:
    """Read a window of an agent's logs under
    ``~/.car/logs/<id>.{stdout,stderr}.log``.

    - ``n`` caps lines per included stream (default 100; ``0`` => whole
      file, still bounded by the tail byte ceiling below).
    - ``stream`` selects ``"stdout"``, ``"stderr"``, or ``"combined"``
      (default). Each stream is tailed independently, so a long stale
      stderr can no longer bury live stdout (Parslee-ai/car#273).
    - ``offset`` pages back: skip this many lines from the end of each
      stream before taking the window (``offset == n`` => previous
      page). Combined-view paging is not order-preserving — page within
      a single stream to scroll back.

    Each stream is read via a bounded backward seek (at most an 8 MiB
    tail), not a whole-file slurp, since agent logs are append-only and
    never rotated. A log larger than the ceiling is truncated to its
    last 8 MiB and ``more`` is forced ``True``.

    Returns JSON ``{"lines": [str], "stdout": [str], "stderr": [str],
    "stdout_total": int, "stderr_total": int, "stdout_path": str,
    "stderr_path": str, "more": bool}``. ``lines`` keeps the legacy
    stdout-then-stderr combined view for back-compat. ``stdout_total`` /
    ``stderr_total`` count lines in the scanned tail (exact within the
    ceiling).

    Each start of the agent (a run) writes files of its own, and a stream
    reads as the kept runs one after another, oldest first; ``stdout_path``
    / ``stderr_path`` name the newest finished run's redacted file, never a
    running run's raw file. Secret values delivered to
    the agent are replaced with ``[redacted]``: in memory for the run still
    writing, and in the redacted file each finished run leaves. A stream's
    first page (``offset`` 0) can end with extra lines starting ``[car: ``
    naming what is not shown: a run's files withheld because no daemon could
    vouch that it held the values to redact them, a run an earlier daemon
    left that is not yet recovered, or an adopted run whose values this
    daemon does not hold. These lines are on top of ``n``, are not counted
    in ``stdout_total``/``stderr_total``, and in ``lines`` they end the
    stdout part, so they can sit in the middle of the combined list. Not
    redacted: a value in a form no text match finds (car#3637)."""


# ---------------------------------------------------------------------------
# External-agent detection (car-external-agents)
#
# Phase 1 of ``docs/proposals/external-agent-detection.md`` — discover
# installed agentic CLIs (Claude Code, Codex, Gemini) and report
# version + auth-kind heuristic. Per-task invocation lands in Phase 2
# alongside ``agents.invoke_external``. Wire shape::
#
#   {
#     "id": "claude-code" | "codex" | "gemini" | "grok" | "mini-swe-agent",
#     "display_name": "Claude Code" | ...,
#     "binary_path": "/usr/local/bin/claude",
#     "version": "1.0.51" | null,
#     "auth_kind": "subscription" | "api_key" | "unknown" | "unauthenticated",
#     "capabilities": {tool_use, mcp, hooks, sessions, streaming},
#     "detected_at": <unix-secs>
#   }
# ---------------------------------------------------------------------------


def agents_list_external(include_health: bool = False) -> str:
    """Cached snapshot of installed external agents. First call
    triggers a detection pass; subsequent calls return the cache.
    Pass ``include_health=True`` to also populate each spec's
    ``health`` field via the tool's auth-status command — slower
    (one subprocess spawn per detected adapter) but gives a
    one-stop "what's installed AND ready to use" answer. Returns
    JSON ``[ExternalAgentSpec]`` (empty list when nothing installed).

    ``ExternalAgentSpec.execution`` (car#746) is the authoritative answer to
    "can this binary run at all"::

        {"state": "runnable"}
        {"state": "unusable", "reason": str, "checked_at": int}

    Written by detection and never revised by a health refresh; ``health``
    answers a different question (is it authenticated) and is owned by
    refreshers that may rewrite it. Prefer ``execution`` over
    ``health.status == "not_executable"``, still emitted for one
    compatibility window. Absent ``execution`` reads as ``runnable``.

    ``ExternalAgentSpec.health`` shape (when populated)::

      {
        "id": str,
        "status": "ready" | "not_configured" | "expired" |
                  "network_error" | "not_executable" | "unknown",
        "details": dict,
        "reason": str | None,
        "checked_at": int
      }

    ``health`` is also populated **without** ``include_health`` in one
    case: when detection finds the binary but proves it cannot be
    executed, the spec comes back with ``status="not_executable"`` and
    a ``reason`` naming the path. Do not invoke a spec in that state —
    it will be killed at exec. Typical cause on macOS is Gatekeeper
    quarantine on a binary installed outside the App Store.

    The ``auth_kind`` field is **deprecated** (Phase 2 stage 1) —
    modern builds keep credentials in OS keystores so the heuristic
    falls through to ``"unknown"`` for the most common installs.
    Prefer ``health``."""


def agents_detect_external(include_health: bool = False) -> str:
    """Force re-detection of installed external agents. Updates the
    presence cache and returns the new snapshot. Pass
    ``include_health=True`` to also run ground-truth health checks
    (force-refreshing the per-tool 30s TTL cache). Returns JSON
    ``[ExternalAgentSpec]``."""


def agents_invoke_external(
    id: str,
    task: str,
    options_json: Optional[str] = None,
) -> str:
    """Per-task invocation of an external CLI agent (Phase 2 stage 3).

    ``id`` selects the adapter (``"claude-code"``, ``"codex"``,
    ``"gemini"``, ``"grok"``, ``"mini-swe-agent"``). ``"grok"`` runs Grok
    Build over the Agent Client Protocol through the daemon's
    ``car acp run``, so each command it asks to run goes to the person in
    CarHost and on the phone; it takes no ``model``, ``mcp_tools`` or
    ``isolate_network``, and is never chosen when no engine is named.
    ``"mini-swe-agent"`` is a
    measurement baseline for ``car coder-ab``, not a production engine: it
    must be named explicitly (unnamed coder engine resolution never selects
    it), it has no default backbone of its own so an invocation with no
    ``model`` is refused, and its model ids are litellm ids needing the
    provider prefix (``openai/gpt-5.5``). ``task`` is the prompt.
    ``options_json`` is a JSON-encoded ``InvokeOptions``; pass ``None``
    or ``"{}"`` to accept defaults.

    ``InvokeOptions`` shape::

      {
        "cwd": str | None,
        "allowed_tools": list[str] | None,  # [] denies all
        "max_turns": int | None,
        "isolate_network": bool | None,  # no web, browser, connectors, MCP; shell offline
        "isolate_config": bool | None,  # none of the user's CLI config; keeps the web. Codex only
        "api_key_credential": bool | None,  # API key, not the CLI's login; default strips provider keys
        "timeout_secs": int | None,  # default 300s
        "mcp_endpoint": str | None,  # MCP server URL passed via
                                     # --mcp-config; daemon callers
                                     # auto-fill from car-server's
                                     # bound /mcp URL. "" opts out.
        "mcp_bearer": str | None,    # your own bearer token for that
                                     # endpoint, sent as Authorization:
                                     # Bearer (never echoed back). The
                                     # daemon's own endpoint gets a
                                     # minted run credential instead.
        "mcp_tools": list[str] | None,  # daemon's agents.invoke_external
                                     # only: scope the minted run
                                     # credential to these MCP tools
                                     # (car#4113). Ignored in-process.
        "conversation_id": str | None,  # daemon's agents.invoke_external,
                                     # host + stream only: continue one
                                     # Claude Code session per chat.
                                     # Ignored in-process.
        "resume_task": str | None,   # daemon only: the request sent in
                                     # place of the task on a resume.
        "fresh_session": bool | None,  # daemon only (host + stream): clear
                                     # any saved Claude Code session for
                                     # this chat before starting; cannot be
                                     # combined with resume_task.
        "attachments": [             # images attached to the prompt
          {"path": str,             # abs path on the daemon's fs
           "media_type": str | None}  # advisory; runner derives from content
        ] | None,
      }

    ``attachments`` are image files the runner hands to the CLI in its
    native form: Claude Code reads + inlines a base64 image block on
    stdin, Codex passes each via ``--image``, Gemini references it with
    ``@path``. Paths must be readable by the daemon process. The runner
    caps reads at 32 MB and (on the read/stage paths) verifies the bytes
    are a real image by magic signature, deriving ``media_type`` from
    content — non-image / oversized / unreadable paths are skipped, so a
    file that isn't an image is never inlined. Adapters whose CLI lacks
    image input ignore them.

    Returns JSON ``InvokeResult``::

      {
        "answer": str,
        "session_id": str | None,
        "cli_version": str | None,  # version of the CLI that ran, when it said
        "api_key_source": str | None,  # credential Claude Code used: "none" = its login, else the key's name
        "credential": str | None,  # what CAR selected: "login", "api_key" or "cloud"
        "turns": int,
        "tool_calls": int,
        "duration_ms": int,
        "total_cost_usd": float | None,
        "dropped_attachments": int,  # images dropped (unreadable/oversized/not an image); omitted when 0
        "policy_gated": bool,  # CAR attached its policy hook to the run
        "policy_decisions": list[{  # each call the hook refused or asked about; omitted when none
            "verdict": "deny" | "ask",  # either way the call did not run
            "tool": str,  # the CLI's own tool name, such as "Bash"
            "reason": str,  # what the hook told the CLI, naming the rule
            "tool_use_id": str | None
        }],
        "policy_decisions_unreadable": int,  # record lines that could not be read; omitted when 0
        "is_error": bool,
        "error": str | None
      }

    When ``.car/policies/`` (or the operator's ``~/.car/policies/``) holds
    rules for the run's ``cwd``, a Claude Code or Codex run gets the first
    ``car`` on ``PATH`` as its ``PreToolUse`` hook (``car policy-check-hook``), which
    decides each of its tool calls; ``policy_gated: True`` says the hook was
    attached, not that that ``car`` is new enough to check anything. When
    such policies apply and no ``car`` CLI is on ``PATH``, the call raises
    instead of running unchecked. A mini-swe-agent run is checked the same
    way through an environment class CAR writes for the run, and an
    Antigravity run through CAR's Antigravity plugin when it is installed and
    enabled. On Unix, a Gemini CLI 0.72.0+ run gets a per-run ``BeforeTool``
    hook when the selected ``car`` executable passes CAR's policy-hook
    enforcement probe; older Gemini versions, unsupported ``car`` executables,
    Windows, and runs with no policies run unchecked (``policy_gated: False``).
    Every call that hook refuses or asks about is listed in
    ``policy_decisions``, in the order it decided them (car#8199, car#9980,
    car#10182).

    Each invocation burns subscription quota. Callers are responsible
    for rate limiting.
    """


def agents_health_external(id: Optional[str] = None, force: bool = False) -> str:
    """Ground-truth health check via each tool's own auth-status
    command (``claude auth status``, ``codex login status``). Replaces
    the Phase 1 credential-file shape heuristic as the primary signal
    for "is this tool ready to invoke."

    Pass ``id`` to check one adapter; omit it to check every detected
    adapter. ``force=True`` bypasses the 30s per-tool TTL cache.

    Returns JSON ``[ExternalAgentHealth]`` (when ``id`` omitted) or
    ``ExternalAgentHealth`` (when ``id`` supplied), with shape::

      {
        "id": "claude-code" | "codex" | "gemini" | "grok" | "mini-swe-agent",
        "status": "ready" | "not_configured" | "expired" |
                  "network_error" | "not_executable" | "unknown",
        "details": <tool-specific JSON object>,
        "reason": <human-readable string when not Ready>,
        "checked_at": <unix-secs>
      }

    ``not_executable`` is set by *detection*, not by an auth-status
    command — a binary the OS won't run can't report its own auth
    state. It means the install is broken, not that the user is signed
    out, so don't prompt for a login flow.
    """


# ---------------------------------------------------------------------------
# A2UI surface store (car-a2ui)
#
# Process-singleton in-process A2UI v0.9.1 store. Wire shapes match the
# daemon's WebSocket ``a2ui.*`` methods so a host can swap transports
# without reshaping payloads. Daemon-shared state across processes
# still flows over WebSocket — these helpers do NOT proxy to it.
# ---------------------------------------------------------------------------


def a2ui_capabilities() -> str:
    """Return JSON ``A2uiCapabilities`` ``{"version", "mimeType",
    "catalogs", "components", "limits"}`` for the in-process store."""


def a2ui_apply(envelope_json: str) -> str:
    """Apply a single A2UI envelope (``createSurface`` |
    ``updateComponents`` | ``updateDataModel`` | ``deleteSurface``).

    ``envelope_json`` is the direct envelope shape — exactly one
    message field set. Returns JSON ``A2uiApplyResult``
    ``{"surfaceId", "deleted", "surface"?}``.
    """


def a2ui_ingest(payload_json: str) -> str:
    """Extract A2UI envelopes from a carrier payload (``{"a2ui":
    {...}}``, A2A ``DataPart``, artifact ``parts``, etc.) and apply
    each in order. Owner is auto-extracted from A2A ``taskId`` /
    ``contextId`` shapes when present. Returns JSON ``{"applied":
    [A2uiApplyResult]}``.
    """


def a2ui_surfaces() -> str:
    """List all live A2UI surfaces in the in-process store. Returns
    JSON ``[A2uiSurface]``."""


def a2ui_get(surface_id: str) -> str:
    """Fetch a surface by id. Returns JSON ``A2uiSurface`` or
    ``null`` if the surface doesn't exist."""


def a2ui_reap() -> str:
    """Reap surfaces older than ``limits.maxSurfaceAgeSecs``.
    Returns JSON ``{"removed": [surfaceId]}`` — empty array when
    nothing was due."""


def a2ui_validate_payload(value_json: str) -> str:
    """Validate a JSON payload against the store's size limits.
    Returns JSON ``null`` on success; raises ``RuntimeError`` with
    a limit-exceeded message otherwise."""

def agents_session_brief(id: str) -> str:
    """Return only the daemon-compiled session brief; absent or stale output is refused."""
    ...


def observed_elements(source: BrowserObserveSource) -> List[BrowserElementRecord]:
    """Extract strictly validated, freshly projected
    :class:`BrowserElementRecord` entries from a ``browser_run`` trace JSON
    string, parsed :class:`BrowserRunTrace`, single ``observe``
    :class:`BrowserRunStep`, :class:`BrowserObserveData`,
    :class:`BrowserObserveToolResult`, or element sequence.

    For a trace, inspects only the latest ``observe`` step: if that latest
    observation failed or omitted ``elements``, returns ``[]`` instead of
    falling back to stale element IDs from an earlier observation.
    """
    ...


def find_browser_elements(
    source: BrowserObserveSource,
    *,
    role: Optional[str] = None,
    name: Optional[Union[str, Pattern[str]]] = None,
    exact: bool = False,
    interactable: Optional[bool] = None,
) -> List[BrowserElementRecord]:
    """Find every observed element matching ``role``, ``name``, and
    ``interactable`` without parsing summary text."""
    ...


def find_browser_element(
    source: BrowserObserveSource,
    *,
    role: Optional[str] = None,
    name: Optional[Union[str, Pattern[str]]] = None,
    exact: bool = False,
    interactable: Optional[bool] = None,
) -> Optional[BrowserElementRecord]:
    """Find the first observed element matching ``role``, ``name``, and
    ``interactable`` without parsing summary text."""
    ...
