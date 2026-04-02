"""OpenAI-compatible judge backend (works with OpenAI and any OpenAI-API-compatible endpoint)."""

from __future__ import annotations

import json
import os

try:
    from openai import OpenAI, RateLimitError, APIStatusError
except ImportError as e:
    raise ImportError("Install openai>=1.0.0: pip install openai") from e

from judge_lab.core.judges.base import BaseJudge
from judge_lab.core.judges.results import JudgeScoreResult, JudgeRankResult
from judge_lab.core.protocol.schema import DimensionScore


class OpenAIJudge(BaseJudge):
    """Calls the OpenAI Chat Completions API (json_object mode)."""

    def __init__(
        self,
        model: str = "gpt-4o",
        judge_id: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        temperature: float = 0.0,
    ):
        super().__init__(model_id=model, judge_id=judge_id)
        self.temperature = temperature
        self._client = OpenAI(
            api_key=api_key or os.environ.get("OPENAI_API_KEY"),
            base_url=base_url or os.environ.get("OPENAI_BASE_URL"),
        )

    def _call_score_grouped(self, prompt: str, answers: list) -> list[JudgeScoreResult]:
        response = self._client.chat.completions.create(
            model=self.model_id,
            messages=[{"role": "user", "content": prompt}],
            temperature=self.temperature,
            response_format={"type": "json_object"},
        )
        raw = response.choices[0].message.content or "{}"

        # Strip markdown code fences and extract JSON
        raw = raw.strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1]) if len(lines) > 2 else raw

        # Extract JSON from mixed text (find first { to last })
        import re
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if json_match:
            raw = json_match.group(0)

        print(f"\n[DEBUG] Extracted JSON:\n{raw[:300]}...\n")

        data = json.loads(raw)

        results = []
        for anon in answers:
            answer_data = data.get(anon.anon_id, {})
            scores_raw = answer_data.get("scores", {})

            dim_scores: list[DimensionScore] = []
            composite = 0.0
            for dim_name, v in scores_raw.items():
                score = float(v["score"])
                dim_scores.append(
                    DimensionScore(
                        dimension_name=dim_name,
                        raw_score=score,
                        justification=v.get("justification", ""),
                    )
                )
                composite += score

            results.append(JudgeScoreResult(
                judge_id=self.judge_id,
                anon_id=anon.anon_id,
                dimension_scores=dim_scores,
                composite_score=composite,
                raw_response=raw,  # shared across all in the group
            ))
        return results

    def _call_rank(self, prompt: str) -> JudgeRankResult:
        response = self._client.chat.completions.create(
            model=self.model_id,
            messages=[{"role": "user", "content": prompt}],
            temperature=self.temperature,
            response_format={"type": "json_object"},
        )
        raw = response.choices[0].message.content or "{}"

        # Strip markdown and extract JSON
        raw = raw.strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1]) if len(lines) > 2 else raw

        import re
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if json_match:
            raw = json_match.group(0)

        data = json.loads(raw)
        return JudgeRankResult(
            judge_id=self.judge_id,
            ranked_anon_ids=data.get("ranking", []),
            rationale=data.get("rationale", ""),
            raw_response=raw,
        )

    def is_transient_error(self, exc: Exception) -> bool:
        if isinstance(exc, RateLimitError):
            return True
        if isinstance(exc, APIStatusError) and exc.status_code >= 500:
            return True
        return False
