"""Six-segment trajectory schema: task - context - actions - feedback - corrections - outcome.

Every online session and every harness episode serializes to this contract
(docs/harness-sandbox.md). The flywheel restores trajectories from logs into
the same shape, so failure attribution and credit assignment read one schema.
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

    def to_dict(self) -> dict:
        return asdict(self)
