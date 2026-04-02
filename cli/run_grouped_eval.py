#!/usr/bin/env python3
"""CLI entry point for running a grouped evaluation.

Usage::

    python cli/run_grouped_eval.py \
        --protocol protocols/longform_v1.md \
        --input data/items.jsonl \
        --judges glm:glm-4 kimi:moonshot-v1-8k minimax:minimax-m2.5 \
        --runs-dir runs/
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

# Allow running from repo root without install
sys.path.insert(0, str(Path(__file__).parent.parent))

import click
from dotenv import load_dotenv

from judge_lab.core.evaluation.grouped_eval import GroupedEvaluator
from judge_lab.core.judges.openai_judge import OpenAIJudge
from judge_lab.core.protocol.compiler import compile_protocol
from judge_lab.core.reporting.report_writer import ReportWriter
from judge_lab.core.statistics.analysis import compute_run_stats
from judge_lab.core.protocol.schema import Answer, QuestionBundle


def _build_judge(spec: str):
    """Parse 'provider:model' strings into judge instances."""
    if ":" not in spec:
        raise click.BadParameter(f"Judge spec must be 'provider:model', got: {spec!r}")
    provider, model = spec.split(":", 1)

    api_key = os.environ.get("OPENAI_API_KEY")
    base_url = os.environ.get("OPENAI_BASE_URL")

    if provider in ["openai", "glm", "kimi", "minimax"]:
        if not api_key:
            raise click.UsageError("OPENAI_API_KEY not set in .env")
        return OpenAIJudge(model=model, api_key=api_key, base_url=base_url)
    else:
        raise click.BadParameter(f"Unknown provider: {provider!r}. Supported: openai, glm, kimi, minimax")


@click.command()
@click.option("--protocol", required=True, type=click.Path(exists=True), help="Path to Markdown protocol file")
@click.option("--input", "input_path", required=True, type=click.Path(exists=True), help="Path to input JSONL")
@click.option("--judges", "judge_specs", multiple=True, required=True, help="Judge specs in provider:model format")
@click.option("--runs-dir", default="runs/", type=click.Path(), help="Directory to store run results")
@click.option("--run-id", help="Optional custom ID for this run")
def main(protocol: str, input_path: str, judge_specs: list[str], runs_dir: str, run_id: str | None):
    load_dotenv()

    # 1. Compile protocol
    click.echo(f"[1/5] Compiling protocol: {protocol}")
    compiled = compile_protocol(Path(protocol).read_text(encoding="utf-8"))
    click.echo(f"      Protocol hash: {compiled.protocol_hash}")

    # 2. Build judges
    click.echo(f"[2/5] Building {len(judge_specs)} judges")
    judge_instances = [_build_judge(spec) for spec in judge_specs]

    # 3. Load input items
    click.echo(f"[3/5] Loading input: {input_path}")
    items: list[QuestionBundle] = []
    with open(input_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                raw = json.loads(line)
                answers = [Answer(original_id=k, text=v) for k, v in raw["answers"].items()]
                items.append(QuestionBundle(
                    question_id=raw["item_id"],
                    question_text=raw["question"],
                    answers=answers
                ))
    click.echo(f"      {len(items)} items loaded")

    # 4. Run evaluation
    output_path = Path(runs_dir) / (run_id or f"run_{int(time.time())}")
    output_path.mkdir(parents=True, exist_ok=True)
    raw_results_path = output_path / "raw_results.jsonl"

    click.echo(f"[4/5] Running evaluation → {output_path}")
    evaluator = GroupedEvaluator(
        protocol=compiled,
        judges=judge_instances,
        output_path=raw_results_path,
        shuffle_answers=True
    )
    results = evaluator.run(items)

    # 5. Statistics + reports
    click.echo("[5/5] Computing statistics and writing reports")
    stats = compute_run_stats(results)
    writer = ReportWriter(stats, results, compiled, output_path)
    writer.write_all()

    click.secho(f"\nDone. Run artifacts: {output_path}", fg="green")
    click.echo(f"  Report:  {output_path / 'report.md'}")


if __name__ == "__main__":
    main()
