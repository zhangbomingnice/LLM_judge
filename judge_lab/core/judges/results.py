"""Intermediate result structures returned by Judge backends.

These are **not** the final structures stored in GroupedEvalResult.
Runner (grouped_eval.py) will add metadata (run_id, question_id, original_id)
and convert them to SingleJudgment / GroupRanking.
"""

from __future__ import annotations

from dataclasses import dataclass

from judge_lab.core.protocol.schema import DimensionScore


@dataclass
class JudgeScoreResult:
    """Intermediate result from Stage A (scoring)."""
    judge_id: str
    anon_id: str
    dimension_scores: list[DimensionScore]
    composite_score: float
    raw_response: str


@dataclass
class JudgeRankResult:
    """Intermediate result from Stage B (ranking)."""
    judge_id: str
    ranked_anon_ids: list[str]  # best → worst
    rationale: str
    raw_response: str
