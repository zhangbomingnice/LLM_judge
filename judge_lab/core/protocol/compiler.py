"""Compiles a Markdown protocol file into a frozen CompiledProtocol.

Markdown front-matter (YAML between --- delimiters) carries all metadata.
The rest of the document is parsed into sections by H2 headings (## Section).

Expected sections:
    ## System Prompt
    ## Scoring Instructions
    ## Ranking Instructions
    ## Dimensions          (YAML block inside a fenced code block)
    ## Anchor Answer       (optional)
"""

from __future__ import annotations

import re
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    raise ImportError("PyYAML is required: pip install pyyaml")

from judge_lab.core.protocol.schema import (
    AggregationMethod,
    CompiledProtocol,
    NormalizationStrategy,
    ScoringDimension,
)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def compile_protocol(markdown_text: str) -> CompiledProtocol:
    """Parse *markdown_text* and return a frozen CompiledProtocol.

    Raises ValueError on any structural or validation error.
    """
    front_matter, body = _split_front_matter(markdown_text)
    meta = _parse_yaml(front_matter)
    sections = _extract_sections(body)

    dimensions = _parse_dimensions(sections.get("dimensions", ""))
    _validate_dimension_weights(dimensions)

    protocol_hash = CompiledProtocol.compute_hash(markdown_text)

    return CompiledProtocol(
        name=_require(meta, "name"),
        version=str(_require(meta, "version")),
        task_type=_require(meta, "task_type"),
        dimensions=tuple(dimensions),
        system_prompt_template=sections.get("system prompt", "").strip(),
        scoring_instructions=sections.get("scoring instructions", "").strip(),
        ranking_instructions=sections.get("ranking instructions", "").strip(),
        anchor_answer=sections.get("anchor answer", None) or None,
        swap_positions=bool(meta.get("swap_positions", True)),
        score_normalization=NormalizationStrategy(
            meta.get("score_normalization", "none")
        ),
        aggregation_method=AggregationMethod(
            meta.get("aggregation_method", "mean")
        ),
        raw_markdown=markdown_text,
        protocol_hash=protocol_hash,
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _split_front_matter(text: str) -> tuple[str, str]:
    """Return (front_matter_yaml, body_markdown)."""
    text = text.lstrip()
    if not text.startswith("---"):
        raise ValueError("Protocol file must start with a YAML front-matter block (---).")
    parts = text.split("---", maxsplit=2)
    if len(parts) < 3:
        raise ValueError("Front-matter block not closed with ---.")
    return parts[1], parts[2]


def _parse_yaml(text: str) -> dict[str, Any]:
    result = yaml.safe_load(text)
    if not isinstance(result, dict):
        raise ValueError("Front-matter must be a YAML mapping.")
    return result


def _extract_sections(body: str) -> dict[str, str]:
    """Split body on H2 headings; return {heading_lower: content}."""
    sections: dict[str, str] = {}
    current_heading: str | None = None
    current_lines: list[str] = []

    for line in body.splitlines():
        h2 = re.match(r'^##\s+(.+)', line)
        if h2:
            if current_heading is not None:
                sections[current_heading] = "\n".join(current_lines)
            current_heading = h2.group(1).strip().lower()
            current_lines = []
        else:
            if current_heading is not None:
                current_lines.append(line)

    if current_heading is not None:
        sections[current_heading] = "\n".join(current_lines)

    return sections


def _parse_dimensions(text: str) -> list[ScoringDimension]:
    """Extract the YAML fenced block from the Dimensions section."""
    # Accept ```yaml ... ``` or ``` ... ```
    match = re.search(r'```(?:yaml)?\n(.+?)```', text, re.DOTALL)
    if not match:
        raise ValueError(
            "## Dimensions section must contain a YAML fenced code block."
        )
    raw = yaml.safe_load(match.group(1))
    if not isinstance(raw, list):
        raise ValueError("Dimensions YAML must be a list of dimension objects.")

    dims = []
    for item in raw:
        dims.append(
            ScoringDimension(
                name=_require(item, "name"),
                weight=float(_require(item, "weight")),
                min_score=int(_require(item, "min_score")),
                max_score=int(_require(item, "max_score")),
                description=item.get("description", ""),
            )
        )
    return dims


def _validate_dimension_weights(dims: list[ScoringDimension]) -> None:
    total = sum(d.weight for d in dims)
    if abs(total - 1.0) > 1e-6:
        raise ValueError(
            f"Dimension weights must sum to 1.0, got {total:.4f}."
        )


def _require(mapping: dict[str, Any], key: str) -> Any:
    if key not in mapping:
        raise ValueError(f"Missing required field: '{key}'")
    return mapping[key]
