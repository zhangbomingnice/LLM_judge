"""Anonymizes answers before they are sent to judges, and de-anonymizes results.

Two responsibilities:
  1. Assign anonymous labels (C1, C2, ...) to each answer, optionally shuffling order.
  2. Maintain a sealed AnonMap that can reveal identities only after judging completes.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from judge_lab.core.protocol.schema import Answer, AnonymizedAnswer


@dataclass
class AnonMap:
    """Maps anon_id <-> original_id and records position shown to judge."""
    anon_to_original: dict[str, str]   # "C1" -> "model_a"
    original_to_anon: dict[str, str]   # "model_a" -> "C1"
    anon_to_position: dict[str, int]   # "C1" -> 0  (position in displayed list)

    def reveal(self, anon_id: str) -> str:
        """Return original_id for a given anon_id."""
        return self.anon_to_original[anon_id]

    def all_anon_ids(self) -> list[str]:
        return list(self.anon_to_original.keys())


def anonymize(
    answers: list[Answer],
    swap_positions: bool = True,
    seed: int | None = None,
) -> tuple[list[AnonymizedAnswer], AnonMap]:
    """Assign C1/C2/... labels, optionally shuffle order.

    Args:
        answers:        Original answers with real identities.
        swap_positions: If True, shuffle display order randomly.
        seed:           Random seed for reproducibility (stored in run trace).

    Returns:
        (ordered list of AnonymizedAnswer for the prompt, AnonMap for later reveal)
    """
    rng = random.Random(seed)
    indices = list(range(len(answers)))
    if swap_positions:
        rng.shuffle(indices)

    anon_to_original: dict[str, str] = {}
    original_to_anon: dict[str, str] = {}
    anon_to_position: dict[str, int] = {}
    anonymized: list[AnonymizedAnswer] = []

    for position, original_idx in enumerate(indices):
        answer = answers[original_idx]
        anon_id = f"C{position + 1}"
        anon_to_original[anon_id] = answer.original_id
        original_to_anon[answer.original_id] = anon_id
        anon_to_position[anon_id] = position
        anonymized.append(
            AnonymizedAnswer(
                anon_id=anon_id,
                text=answer.text,
                position=position,
            )
        )

    return anonymized, AnonMap(
        anon_to_original=anon_to_original,
        original_to_anon=original_to_anon,
        anon_to_position=anon_to_position,
    )
