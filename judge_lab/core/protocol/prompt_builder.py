"""Builds the final prompts sent to LLM judges.

Supports grouped scoring (Stage A) to minimize API calls for models with
call-count limits.
"""

from __future__ import annotations

from judge_lab.core.protocol.schema import (
    AnonymizedAnswer,
    CompiledProtocol,
    ScoringDimension,
)


def build_grouped_scoring_prompt(
    protocol: CompiledProtocol,
    question: str,
    answers: list[AnonymizedAnswer],
) -> str:
    """Stage A: prompt for scoring MULTIPLE answers in one call.

    Recommended when API costs are per-call (not per-token).
    """
    dim_block = _format_dimensions(protocol.dimensions)
    answers_block = _format_answers(answers)

    return (
        f"{protocol.system_prompt_template}\n\n"
        f"## Question\n{question}\n\n"
        f"## Candidate Answers to Evaluate\n{answers_block}\n\n"
        f"## Scoring Dimensions\n{dim_block}\n\n"
        f"## Instructions\n{protocol.scoring_instructions}\n\n"
        f"For EACH candidate answer (C1, C2, etc.), provide scores in the following format:\n"
        f"{{'C1': {_scoring_json_schema(protocol.dimensions)}, 'C2': ...}}"
    )


def build_scoring_prompt(
    protocol: CompiledProtocol,
    question: str,
    answer: AnonymizedAnswer,
) -> str:
    """Stage A: prompt for scoring a single answer independently."""
    dim_block = _format_dimensions(protocol.dimensions)
    return (
        f"{protocol.system_prompt_template}\n\n"
        f"## Question\n{question}\n\n"
        f"## Answer to Evaluate ({answer.anon_id})\n{answer.text}\n\n"
        f"## Scoring Dimensions\n{dim_block}\n\n"
        f"## Instructions\n{protocol.scoring_instructions}\n\n"
        f"Respond in the following JSON format only:\n"
        f"{_scoring_json_schema(protocol.dimensions)}"
    )


def build_ranking_prompt(
    protocol: CompiledProtocol,
    question: str,
    answers: list[AnonymizedAnswer],
) -> str:
    """Stage B: prompt for ranking all answers as a group."""
    answers_block = _format_answers(answers)
    return (
        f"{protocol.system_prompt_template}\n\n"
        f"## Question\n{question}\n\n"
        f"## Candidate Answers\n{answers_block}\n\n"
        f"## Instructions\n{protocol.ranking_instructions}\n\n"
        f"Respond in the following JSON format only:\n"
        f'{{"ranking": ["C1", "C2", ...], "rationale": "..."}}\n'
        f"List answers from BEST to WORST. Use only the labels shown above."
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _format_dimensions(dimensions: tuple[ScoringDimension, ...]) -> str:
    lines = []
    for d in dimensions:
        lines.append(
            f"- **{d.name}** (weight {d.weight:.0%}, {d.min_score}–{d.max_score}): "
            f"{d.description}"
        )
    return "\n".join(lines)


def _format_answers(answers: list[AnonymizedAnswer]) -> str:
    blocks = []
    for a in sorted(answers, key=lambda x: x.position):
        blocks.append(f"### {a.anon_id}\n{a.text}")
    return "\n\n".join(blocks)


def _scoring_json_schema(dimensions: tuple[ScoringDimension, ...]) -> str:
    dim_entries = ", ".join(
        f'"{d.name}": {{"score": <{d.min_score}-{d.max_score}>, "justification": "..."}}'
        for d in dimensions
    )
    return '{"scores": {' + dim_entries + '}}'
