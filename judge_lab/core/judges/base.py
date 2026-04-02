"""Abstract base class for all LLM judge backends.

All judges expose the same two methods:
  - score_answer()  → Stage A
  - rank_answers()  → Stage B

Retry / rate-limit logic lives here so every subclass gets it for free.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any

from judge_lab.core.protocol.schema import (
    CompiledProtocol,
    AnonymizedAnswer,
)
from judge_lab.core.judges.results import JudgeScoreResult, JudgeRankResult
from judge_lab.core.protocol.prompt_builder import (
    build_scoring_prompt,
    build_ranking_prompt,
    build_grouped_scoring_prompt,
)


MAX_RETRIES = 3
BASE_DELAY = 2.0  # seconds; doubles on each retry


class BaseJudge(ABC):
    """All judge backends must subclass this."""

    def __init__(self, model_id: str, judge_id: str | None = None):
        self.model_id = model_id
        self.judge_id = judge_id or model_id

    # ------------------------------------------------------------------
    # Public API — called by the runner
    # ------------------------------------------------------------------

    def score_answer(
        self,
        protocol: CompiledProtocol,
        question: str,
        answer: AnonymizedAnswer,
    ) -> JudgeScoreResult:
        """Stage A: score one answer independently. Retries on transient errors."""
        prompt = build_scoring_prompt(protocol, question, answer)
        return self._with_retry(self._call_score, prompt, answer.anon_id)

    def rank_answers(
        self,
        protocol: CompiledProtocol,
        question: str,
        answers: list[AnonymizedAnswer],
    ) -> JudgeRankResult:
        """Stage B: rank all answers as a group. Separate call to avoid anchoring."""
        prompt = build_ranking_prompt(protocol, question, answers)
        return self._with_retry(self._call_rank, prompt)

    # ------------------------------------------------------------------
    # Subclass responsibilities
    # ------------------------------------------------------------------

    def score_answers_grouped(
        self,
        protocol: CompiledProtocol,
        question: str,
        answers: list[AnonymizedAnswer],
    ) -> list[JudgeScoreResult]:
        """Stage A: score multiple answers in ONE call. More efficient for call-limited APIs."""
        prompt = build_grouped_scoring_prompt(protocol, question, answers)
        return self._with_retry(self._call_score_grouped, prompt, answers)

    @abstractmethod
    def _call_score_grouped(self, prompt: str, answers: list[AnonymizedAnswer]) -> list[JudgeScoreResult]:
        """Subclass must implement grouped scoring API call."""
        ...

    @abstractmethod
    def _call_rank(self, prompt: str) -> JudgeRankResult:
        """Make the actual API call for Stage B. Must not retry internally."""
        ...

    @abstractmethod
    def is_transient_error(self, exc: Exception) -> bool:
        """Return True if *exc* is a rate-limit or 5xx error worth retrying."""
        ...

    # ------------------------------------------------------------------
    # Retry logic
    # ------------------------------------------------------------------

    def _with_retry(self, fn, *args, **kwargs) -> Any:
        delay = BASE_DELAY
        last_exc: Exception | None = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                return fn(*args, **kwargs)
            except Exception as exc:
                if not self.is_transient_error(exc):
                    raise
                last_exc = exc
                if attempt < MAX_RETRIES:
                    time.sleep(delay)
                    delay *= 2
        raise RuntimeError(
            f"[{self.judge_id}] Failed after {MAX_RETRIES} retries: {last_exc}"
        ) from last_exc
