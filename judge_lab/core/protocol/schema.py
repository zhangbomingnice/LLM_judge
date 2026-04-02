"""Core data structures for the Judge Lab protocol layer."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class NormalizationStrategy(str, Enum):
    NONE = "none"
    JUDGEWISE_ZSCORE = "judgewise_zscore"
    MINMAX = "minmax"


class AggregationMethod(str, Enum):
    MEAN = "mean"
    MEDIAN = "median"
    BORDA = "borda"
    CONDORCET = "condorcet"
    WEIGHTED_SUM = "weighted_sum"


@dataclass(frozen=True)
class ScoringDimension:
    name: str
    weight: float          # 0.0 – 1.0; all dimensions must sum to 1.0
    min_score: int
    max_score: int
    description: str


@dataclass(frozen=True)
class CompiledProtocol:
    """Frozen, hashable protocol spec produced by the compiler.

    Immutable for the entire duration of a run — never modify after creation.
    """
    name: str
    version: str
    task_type: str                          # e.g. "longform_qa", "summarization"
    dimensions: tuple[ScoringDimension, ...]
    system_prompt_template: str             # Jinja2-style, uses {{ question }}, {{ answers }}
    scoring_instructions: str
    ranking_instructions: str
    anchor_answer: str | None               # fixed reference answer for drift detection
    swap_positions: bool                    # whether to randomize answer order
    score_normalization: NormalizationStrategy
    aggregation_method: AggregationMethod
    raw_markdown: str                       # original markdown source, kept for audit
    protocol_hash: str = field(compare=True)

    @staticmethod
    def compute_hash(content: str) -> str:
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "task_type": self.task_type,
            "dimensions": [
                {
                    "name": d.name,
                    "weight": d.weight,
                    "min_score": d.min_score,
                    "max_score": d.max_score,
                    "description": d.description,
                }
                for d in self.dimensions
            ],
            "swap_positions": self.swap_positions,
            "score_normalization": self.score_normalization.value,
            "aggregation_method": self.aggregation_method.value,
            "protocol_hash": self.protocol_hash,
        }


@dataclass
class Answer:
    """One candidate answer to be judged."""
    original_id: str    # e.g. "model_a", "gpt4", "run_20240101"
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AnonymizedAnswer:
    """Answer with identity hidden from the judge."""
    anon_id: str        # e.g. "C1", "C2", "C3"
    text: str
    position: int       # 0-indexed position shown to judge


@dataclass
class QuestionBundle:
    """One question with all candidate answers, ready for grouped evaluation."""
    question_id: str
    question_text: str
    answers: list[Answer]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class DimensionScore:
    dimension_name: str
    raw_score: float
    justification: str = ""


@dataclass
class SingleJudgment:
    """Raw output from one judge for one answer on one question."""
    run_id: str
    question_id: str
    anon_id: str            # which anonymous answer was judged
    original_id: str        # revealed only after blinding is lifted
    judge_id: str           # e.g. "gpt-4o", "claude-opus-4-6"
    dimension_scores: list[DimensionScore]
    composite_score: float  # weighted sum of dimension scores
    raw_response: str       # full LLM response, kept for audit
    prompt_tokens: int = 0
    completion_tokens: int = 0


@dataclass
class GroupRanking:
    """Judge's ranking of all answers for a single question."""
    run_id: str
    question_id: str
    judge_id: str
    ranked_anon_ids: list[str]   # best → worst
    ranked_original_ids: list[str]
    rationale: str = ""
    raw_response: str = ""


@dataclass
class QuestionResult:
    """All judgments + rankings for one question, one judge."""
    question_id: str
    judge_id: str
    judgments: list[SingleJudgment]
    ranking: GroupRanking
    anon_map: dict[str, str]     # anon_id -> original_id (the "reveal")
    position_map: dict[str, int] # anon_id -> position shown to judge


@dataclass
class GroupedEvalResult:
    """The final container for one question's results across ALL judges."""
    question_id: str
    question_text: str
    judge_results: list[QuestionResult]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class RunManifest:
    """Written to runs/<run_id>/manifest.json at the start of every run."""
    run_id: str
    protocol_hash: str
    protocol_name: str
    judge_ids: list[str]
    question_ids: list[str]
    started_at: str             # ISO 8601
    completed_at: str | None = None
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    status: str = "running"     # "running" | "completed" | "failed"

    def to_json(self) -> str:
        return json.dumps(self.__dict__, indent=2)
