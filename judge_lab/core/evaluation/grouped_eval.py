"""Grouped evaluation runner.

For each question, runs:
  Stage A: each judge scores every answer independently
  Stage B: each judge ranks all answers as a group (separate API call)

Writes results to JSONL incrementally (checkpoint-safe).
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from judge_lab.core.judges.base import BaseJudge
from judge_lab.core.judges.results import JudgeRankResult, JudgeScoreResult
from judge_lab.core.protocol.anonymizer import anonymize
from judge_lab.core.protocol.schema import (
    CompiledProtocol,
    GroupedEvalResult,
    GroupRanking,
    QuestionBundle,
    QuestionResult,
    SingleJudgment,
)


class GroupedEvaluator:
    """Runs grouped eval for a list of QuestionBundle across multiple judges."""

    def __init__(
        self,
        protocol: CompiledProtocol,
        judges: list[BaseJudge],
        output_path: Path,
        shuffle_answers: bool = True,
    ):
        self.protocol = protocol
        self.judges = judges
        self.output_path = output_path
        self.shuffle_answers = shuffle_answers

    def run(self, items: list[QuestionBundle]) -> list[GroupedEvalResult]:
        """Evaluate all items. Results are streamed to output_path as JSONL."""
        results: list[GroupedEvalResult] = []
        already_done = self._load_checkpoint()

        with self.output_path.open("a", encoding="utf-8") as fh:
            for item in items:
                if item.question_id in already_done:
                    print(f"  [skip] {item.question_id} (already in checkpoint)")
                    continue

                result = self._evaluate_item(item)
                results.append(result)

                # Write JSONL checkpoint
                fh.write(_result_to_json(result) + "\n")
                fh.flush()
                print(f"  [done] {item.question_id}")

        return results

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _evaluate_item(self, item: QuestionBundle) -> GroupedEvalResult:
        # 1. Anonymize answers
        anon_answers, anon_map = anonymize(
            item.answers,
            swap_positions=self.shuffle_answers,
            seed=None
        )

        judge_results: list[QuestionResult] = []

        for judge in self.judges:
            # Stage A: score all answers in ONE call (optimized for call-limited APIs)
            scores: list[JudgeScoreResult] = judge.score_answers_grouped(
                protocol=self.protocol,
                question=item.question_text,
                answers=anon_answers
            )

            judgments: list[SingleJudgment] = []
            for score_result in scores:
                judgments.append(
                    SingleJudgment(
                        run_id="run",
                        question_id=item.question_id,
                        anon_id=score_result.anon_id,
                        original_id=anon_map.reveal(score_result.anon_id),
                        judge_id=score_result.judge_id,
                        dimension_scores=score_result.dimension_scores,
                        composite_score=score_result.composite_score,
                        raw_response=score_result.raw_response,
                    )
                )

            # Stage B: rank all answers (fresh call, no scores shown)
            rank_result: JudgeRankResult = judge.rank_answers(
                protocol=self.protocol,
                question=item.question_text,
                answers=anon_answers
            )
            ranking = GroupRanking(
                run_id="run",
                question_id=item.question_id,
                judge_id=rank_result.judge_id,
                ranked_anon_ids=rank_result.ranked_anon_ids,
                ranked_original_ids=[anon_map.reveal(aid) for aid in rank_result.ranked_anon_ids],
                rationale=rank_result.rationale,
                raw_response=rank_result.raw_response,
            )

            judge_results.append(
                QuestionResult(
                    question_id=item.question_id,
                    judge_id=judge.judge_id,
                    judgments=judgments,
                    ranking=ranking,
                    anon_map=anon_map.anon_to_original,
                    position_map=anon_map.anon_to_position,
                )
            )

        return GroupedEvalResult(
            question_id=item.question_id,
            question_text=item.question_text,
            judge_results=judge_results,
        )

    def _load_checkpoint(self) -> set[str]:
        done: set[str] = set()
        if not self.output_path.exists():
            return done
        with self.output_path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        obj = json.loads(line)
                        done.add(obj["question_id"])
                    except (json.JSONDecodeError, KeyError):
                        pass
        return done


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------

def _result_to_json(result: GroupedEvalResult) -> str:
    """Convert GroupedEvalResult to JSON string for JSONL checkpoint."""
    import dataclasses

    def dataclass_to_dict(obj):
        if dataclasses.is_dataclass(obj):
            return {k: dataclass_to_dict(v) for k, v in dataclasses.asdict(obj).items()}
        elif isinstance(obj, list):
            return [dataclass_to_dict(v) for v in obj]
        elif isinstance(obj, dict):
            return {k: dataclass_to_dict(v) for k, v in obj.items()}
        else:
            return obj

    return json.dumps(dataclass_to_dict(result), ensure_ascii=False)
