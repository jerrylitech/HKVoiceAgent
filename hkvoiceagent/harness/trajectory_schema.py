"""Six-segment trajectory schema: task - context - actions - feedback - corrections - outcome.

Every online session and every harness episode serializes to this contract
(docs/harness-sandbox.md). The flywheel restores trajectories from logs into
the same shape, so failure attribution and credit assignment read one schema.
Full-duplex episodes additionally carry an interleaved duplex event timeline
(docs/full-duplex.md); turn-based episodes leave `duplex_events` empty.
Trilingual episodes record one `LanguageDecision` per user turn: the per-segment
language labels, the policy's reply-language decision and what the reply
actually spoke (docs/language-policy.md).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

ACTION_KINDS = (
    "planning",
    "tool_selection",
    "parameter_generation",
    "execution_judgment",
    "error_recovery",
)

DUPLEX_EVENT_KINDS = (
    # raw script events (user / agent channels)
    "user_speech_start",
    "user_speech_end",
    "user_hesitation",
    "agent_speech_start",
    "agent_speech_end",
    # decision events (agent / system channels)
    "barge_in",
    "yield_to_user",
    "speech_committed",
    "speech_discarded",
    "backchannel",
    "proactive_interjection",
    "double_talk_start",
    "double_talk_end",
)


@dataclass
class DuplexEvent:
    t_s: float
    channel: str  # "user", "agent" or "system"
    kind: str  # one of DUPLEX_EVENT_KINDS
    detail: str = ""


@dataclass
class TurnSegment:
    lang: str  # one of the trilingual inventory: yue, zh, en
    text: str = ""
    duration_s: float = 0.0


@dataclass
class UserTurn:
    t_s: float
    segments: list[TurnSegment] = field(default_factory=list)


@dataclass
class LanguageDecision:
    """Per-turn reply-language record: policy decision vs what was said."""

    turn: UserTurn
    decided: str  # the policy's reply-language decision
    replied: str  # the language the reply actually spoke
    reply_plan: list[str] = field(default_factory=list)  # per-segment reply languages


@dataclass
class Task:
    task_id: str
    instruction: str
    language: str
    expected_slots: dict = field(default_factory=dict)


@dataclass
class Context:
    session_id: str
    zone: str
    noise_profile: str
    snr_db: float
    history: list[str] = field(default_factory=list)


@dataclass
class AgentAction:
    step: int
    kind: str  # one of ACTION_KINDS
    transcript: str = ""
    tool_name: str = ""
    arguments: dict = field(default_factory=dict)


@dataclass
class ToolFeedback:
    step: int
    tool_name: str
    ok: bool
    result: str = ""
    latency_ms: float = 0.0


@dataclass
class Correction:
    step: int
    source: str  # "user" or "engineer"
    before: str = ""
    after: str = ""
    note: str = ""


@dataclass
class Outcome:
    success: bool
    tasks_completed: int = 1
    barge_in_recovered: bool = True
    post_stop_wait_s: float = 0.0
    notes: str = ""


@dataclass
class Trajectory:
    task: Task
    context: Context
    actions: list[AgentAction] = field(default_factory=list)
    feedback: list[ToolFeedback] = field(default_factory=list)
    corrections: list[Correction] = field(default_factory=list)
    outcome: Outcome | None = None
    duplex_events: list[DuplexEvent] = field(default_factory=list)
    language_decisions: list[LanguageDecision] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)
