"""Anthropic Claude judge backend."""

from __future__ import annotations

import json
import os

try:
    import anthropic
except ImportError as e:
    raise ImportError("Install anthropic: pip install anthropic") from e

from judge_lab.core.judges.base import BaseJudge
from judge_lab.core.protocol.schema import (
    JudgeScoreResult,
    JudgeRankResult,
    DimensionScore,
)


class AnthropicJudge(BaseJudge):
    """Calls the Anthropic Messages API."""

    def __init__(
        self,
        model_id: str = "claude-opus-4-6",
        judge_id: str | None = None,
        api_key: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ):
        super().__init__(model_id=model_id, judge_id=judge_id)
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._client = anthropic.Anthropic(
            api_key=api_key or os.environ["ANTHROPIC_API_KEY"]
        )

    # ------------------------------------------------------------------
    # Stage A
    # ------------------------------------------------------------------

    def _call_score(self, prompt: str, anon_id: str) -> JudgeScoreResult:
        message = self._client.messages.create(
            model=self.model_id,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = message.content[0].text
        # Claude may wrap JSON in a code fence; extract it
        raw_json = _extract_json(raw)
        data = json.loads(raw_json)
        scores_raw = data.get("scores", {})

        dim_scores: dict[str, DimensionScore] = {}
        for dim_name, v in scores_raw.items():
            dim_scores[dim_name] = DimensionScore(
                dimension=dim_name,
                score=float(v["score"]),
                justification=v.get("justification", ""),
            )

        return JudgeScoreResult(
            judge_id=self.judge_id,
            anon_id=anon_id,
            dimension_scores=dim_scores,
            raw_response=raw,
        )

    # ------------------------------------------------------------------
    # Stage B
    # ------------------------------------------------------------------

    def _call_rank(self, prompt: str) -> JudgeRankResult:
        message = self._client.messages.create(
            model=self.model_id,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = message.content[0].text
        raw_json = _extract_json(raw)
        data = json.loads(raw_json)
        return JudgeRankResult(
            judge_id=self.judge_id,
            ranking=data.get("ranking", []),
            rationale=data.get("rationale", ""),
            raw_response=raw,
        )

    # ------------------------------------------------------------------
    # Retry
    # ------------------------------------------------------------------

    def is_transient_error(self, exc: Exception) -> bool:
        if isinstance(exc, anthropic.RateLimitError):
            return True
        if isinstance(exc, anthropic.APIStatusError) and exc.status_code >= 500:
            return True
        return False


def _extract_json(text: str) -> str:
    """Strip optional markdown code fences around JSON."""
    import re
    m = re.search(r'```(?:json)?\s*\n?({.*?})\s*```', text, re.DOTALL)
    if m:
        return m.group(1)
    # fallback: return as-is and let json.loads raise a clear error
    return text.strip()
