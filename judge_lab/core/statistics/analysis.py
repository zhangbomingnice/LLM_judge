"""Statistical analysis of grouped eval results.

Produces per-item and aggregate statistics:
  - judge-wise z-score normalisation
  - Borda count rank aggregation
  - top-1 consistency
  - paired bootstrap CI (primary significance test)
  - Wilcoxon signed-rank (supplementary, skipped if n < 15)
  - outlier detection
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import NamedTuple

import numpy as np

from judge_lab.core.protocol.schema import GroupedEvalResult, QuestionResult


# ---------------------------------------------------------------------------
# Public result types
# ---------------------------------------------------------------------------

class DimStats(NamedTuple):
    """Per-answer, per-dimension statistics."""
    anon_id: str
    dimension: str
    raw_scores: list[float]       # one per judge
    mean: float
    std: float
    z_scores: list[float]         # judge-normalised


class ItemStats(NamedTuple):
    """Aggregated statistics for one eval item."""
    item_id: str
    # anon_id -> weighted aggregate score (Borda + z-score blend)
    aggregate_scores: dict[str, float]
    borda_counts: dict[str, float]          # from rank aggregation
    top1_consistency: float                 # fraction of judges that agree on #1
    rank_agreement: float                   # Kendall W (0-1)
    dim_stats: list[DimStats]
    outlier_judges: list[str]               # judges whose scores diverge > 2σ


class RunStats(NamedTuple):
    """Aggregate statistics across the full run."""
    n_items: int
    n_judges: int
    item_stats: list[ItemStats]
    # answer label -> mean aggregate score across all items
    global_ranking: list[tuple[str, float]]
    bootstrap_ci: dict[str, tuple[float, float]]   # answer_id -> (lo, hi)
    wilcoxon_p: dict[str, float] | None            # None if n < 15
    insufficient_data_warning: str | None


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def compute_run_stats(
    results: list[GroupedEvalResult],
    n_bootstrap: int = 1000,
    random_seed: int = 42,
) -> RunStats:
    rng = random.Random(random_seed)
    np_rng = np.random.default_rng(random_seed)

    item_stats_list: list[ItemStats] = []
    for result in results:
        item_stats_list.append(_item_stats(result))

    judge_ids = {jr.judge_id for r in results for jr in r.judge_results}
    n_judges = len(judge_ids)
    n_items = len(results)

    # Global ranking: mean aggregate score per anon_id across all items
    score_accumulator: dict[str, list[float]] = defaultdict(list)
    for ist in item_stats_list:
        for anon_id, score in ist.aggregate_scores.items():
            score_accumulator[anon_id].append(score)
    global_ranking = sorted(
        [(aid, float(np.mean(scores))) for aid, scores in score_accumulator.items()],
        key=lambda x: x[1],
        reverse=True,
    )

    # Bootstrap CI on aggregate scores
    bootstrap_ci = _bootstrap_ci(score_accumulator, n_bootstrap, np_rng)

    # Wilcoxon (supplementary)
    wilcoxon_p: dict[str, float] | None = None
    warning: str | None = None
    if n_items < 15:
        warning = (
            f"Only {n_items} items — Wilcoxon signed-rank skipped (requires n≥15). "
            "Use bootstrap CI as primary significance measure."
        )
    else:
        wilcoxon_p = _wilcoxon(score_accumulator)

    if n_items < 20:
        z_warning = (
            f"Only {n_items} items — judge-wise z-scores may be unreliable (recommend n≥20)."
        )
        warning = (warning + "\n" + z_warning) if warning else z_warning

    return RunStats(
        n_items=n_items,
        n_judges=n_judges,
        item_stats=item_stats_list,
        global_ranking=global_ranking,
        bootstrap_ci=bootstrap_ci,
        wilcoxon_p=wilcoxon_p,
        insufficient_data_warning=warning,
    )


# ---------------------------------------------------------------------------
# Per-item statistics
# ---------------------------------------------------------------------------

def _item_stats(result: GroupedEvalResult) -> ItemStats:
    # Collect raw scores: anon_id -> dimension -> list[float] (one per judge)
    raw: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for jr in result.judge_results:
        for score_result in jr.judgments:
            for ds in score_result.dimension_scores:
                raw[score_result.anon_id][ds.dimension_name].append(ds.raw_score)

    # Build DimStats with z-scores normalised across all answers for each judge
    all_dim_stats: list[DimStats] = []
    for anon_id, dims in raw.items():
        for dim, judge_scores in dims.items():
            arr = np.array(judge_scores, dtype=float)
            mean = float(arr.mean())
            std = float(arr.std())
            z_scores = (
                list((arr - arr.mean()) / (arr.std() + 1e-9))
                if len(arr) > 1
                else [0.0] * len(arr)
            )
            all_dim_stats.append(
                DimStats(
                    anon_id=anon_id,
                    dimension=dim,
                    raw_scores=list(judge_scores),
                    mean=mean,
                    std=std,
                    z_scores=[float(z) for z in z_scores],
                )
            )

    # Aggregate score per answer = mean z-score across dimensions and judges
    aggregate_scores: dict[str, float] = {}
    for anon_id, dims in raw.items():
        all_z: list[float] = []
        for judge_scores in dims.values():
            arr = np.array(judge_scores, dtype=float)
            if arr.std() > 0:
                all_z.extend((arr - arr.mean()) / arr.std())
            else:
                all_z.extend([0.0] * len(arr))
        aggregate_scores[anon_id] = float(np.mean(all_z)) if all_z else 0.0

    # Borda counts from rank results
    borda_counts = _borda(result)

    # Top-1 consistency
    top1_votes: dict[str, int] = defaultdict(int)
    for jr in result.judge_results:
        if jr.ranking.ranked_anon_ids:
            top1_votes[jr.ranking.ranked_anon_ids[0]] += 1
    top1_consistency = (
        max(top1_votes.values()) / len(result.judge_results)
        if result.judge_results
        else 0.0
    )

    # Kendall W (rank agreement)
    rank_agreement = _kendall_w(result)

    # Outlier judges: those whose mean score deviates > 2σ from ensemble mean
    outlier_judges = _find_outlier_judges(result)

    return ItemStats(
        item_id=result.question_id,
        aggregate_scores=aggregate_scores,
        borda_counts=borda_counts,
        top1_consistency=top1_consistency,
        rank_agreement=rank_agreement,
        dim_stats=all_dim_stats,
        outlier_judges=outlier_judges,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _borda(result: GroupedEvalResult) -> dict[str, float]:
    counts: dict[str, float] = defaultdict(float)
    for jr in result.judge_results:
        n = len(jr.ranking.ranked_anon_ids)
        for pos, anon_id in enumerate(jr.ranking.ranked_anon_ids):
            counts[anon_id] += n - pos  # higher rank = more points
    return dict(counts)


def _kendall_w(result: GroupedEvalResult) -> float:
    """Kendall's W coefficient of concordance (0 = no agreement, 1 = perfect)."""
    rankings = [jr.ranking.ranked_anon_ids for jr in result.judge_results if jr.ranking.ranked_anon_ids]
    if len(rankings) < 2:
        return 0.0
    answers = rankings[0]
    n = len(answers)
    k = len(rankings)
    if n < 2:
        return 0.0
    rank_matrix = np.zeros((k, n))
    for i, ranking in enumerate(rankings):
        for j, aid in enumerate(answers):
            if aid in ranking:
                rank_matrix[i, j] = ranking.index(aid) + 1
            else:
                rank_matrix[i, j] = n  # missing = last
    col_sums = rank_matrix.sum(axis=0)
    mean_sum = col_sums.mean()
    S = float(np.sum((col_sums - mean_sum) ** 2))
    W = 12 * S / (k ** 2 * (n ** 3 - n))
    return float(np.clip(W, 0.0, 1.0))


def _find_outlier_judges(result: GroupedEvalResult) -> list[str]:
    """Judges whose overall mean score is > 2σ from the ensemble mean."""
    judge_means: dict[str, float] = {}
    for jr in result.judge_results:
        all_scores: list[float] = []
        for sr in jr.judgments:
            for ds in sr.dimension_scores:
                all_scores.append(ds.raw_score)
        if all_scores:
            judge_means[jr.judge_id] = float(np.mean(all_scores))

    if len(judge_means) < 3:
        return []
    vals = np.array(list(judge_means.values()))
    mean, std = vals.mean(), vals.std()
    if std == 0:
        return []
    return [
        jid
        for jid, m in judge_means.items()
        if abs(m - mean) > 2 * std
    ]


def _bootstrap_ci(
    score_accumulator: dict[str, list[float]],
    n_bootstrap: int,
    rng: np.random.Generator,
) -> dict[str, tuple[float, float]]:
    ci: dict[str, tuple[float, float]] = {}
    for anon_id, scores in score_accumulator.items():
        arr = np.array(scores)
        if len(arr) < 2:
            ci[anon_id] = (float(arr[0]), float(arr[0]))
            continue
        boot_means = np.array([
            rng.choice(arr, size=len(arr), replace=True).mean()
            for _ in range(n_bootstrap)
        ])
        lo, hi = np.percentile(boot_means, [2.5, 97.5])
        ci[anon_id] = (float(lo), float(hi))
    return ci


def _wilcoxon(score_accumulator: dict[str, list[float]]) -> dict[str, float]:
    """Wilcoxon signed-rank test comparing each answer to the mean baseline."""
    try:
        from scipy.stats import wilcoxon
    except ImportError:
        return {}

    answers = list(score_accumulator.items())
    if len(answers) < 2:
        return {}

    # Baseline: mean score per item across all answers
    n_items = len(answers[0][1])
    baseline = np.array([
        np.mean([scores[i] for _, scores in answers])
        for i in range(n_items)
    ])

    p_values: dict[str, float] = {}
    for anon_id, scores in answers:
        arr = np.array(scores)
        diff = arr - baseline
        if np.all(diff == 0):
            p_values[anon_id] = 1.0
        else:
            try:
                _, p = wilcoxon(diff)
                p_values[anon_id] = float(p)
            except Exception:
                p_values[anon_id] = float("nan")
    return p_values
