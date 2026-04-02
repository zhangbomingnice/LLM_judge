"""Run artifact storage — manages run directories and serialisation."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from judge_lab.core.protocol.schema import CompiledProtocol, GroupedEvalResult
from judge_lab.core.statistics.analysis import RunStats


class RunStorage:
    """Manages a single run's output directory.

    Layout::

        runs/<run_id>/
            meta.json            ← run metadata + protocol hash
            protocol_spec.json   ← frozen compiled protocol
            raw_results.jsonl    ← one GroupedEvalResult per line
            stats.json           ← RunStats
            report.md            ← human-readable report
            report.csv           ← machine-readable scores
    """

    def __init__(self, runs_dir: Path, run_id: str | None = None):
        self.run_id = run_id or f"run_{int(time.time())}"
        self.run_dir = runs_dir / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Paths
    # ------------------------------------------------------------------

    @property
    def raw_results_path(self) -> Path:
        return self.run_dir / "raw_results.jsonl"

    @property
    def stats_path(self) -> Path:
        return self.run_dir / "stats.json"

    @property
    def report_md_path(self) -> Path:
        return self.run_dir / "report.md"

    @property
    def report_csv_path(self) -> Path:
        return self.run_dir / "report.csv"

    @property
    def protocol_spec_path(self) -> Path:
        return self.run_dir / "protocol_spec.json"

    # ------------------------------------------------------------------
    # Write helpers
    # ------------------------------------------------------------------

    def save_meta(self, protocol: CompiledProtocol, extra: dict | None = None) -> None:
        meta = {
            "run_id": self.run_id,
            "started_at": time.time(),
            "protocol_hash": protocol.protocol_hash,
            "protocol_name": protocol.name,
            "protocol_version": protocol.version,
        }
        if extra:
            meta.update(extra)
        (self.run_dir / "meta.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8"
        )
        self.protocol_spec_path.write_text(
            protocol.model_dump_json(indent=2), encoding="utf-8"
        )

    def save_stats(self, stats: RunStats) -> None:
        data = {
            "n_items": stats.n_items,
            "n_judges": stats.n_judges,
            "global_ranking": stats.global_ranking,
            "bootstrap_ci": {
                k: list(v) for k, v in stats.bootstrap_ci.items()
            },
            "wilcoxon_p": stats.wilcoxon_p,
            "insufficient_data_warning": stats.insufficient_data_warning,
            "item_stats": [
                {
                    "item_id": ist.item_id,
                    "aggregate_scores": ist.aggregate_scores,
                    "borda_counts": ist.borda_counts,
                    "top1_consistency": ist.top1_consistency,
                    "rank_agreement": ist.rank_agreement,
                    "outlier_judges": ist.outlier_judges,
                }
                for ist in stats.item_stats
            ],
        }
        self.stats_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def load_results(self) -> list[GroupedEvalResult]:
        """Load all GroupedEvalResult records from the JSONL checkpoint."""
        results: list[GroupedEvalResult] = []
        if not self.raw_results_path.exists():
            return results
        with self.raw_results_path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    results.append(GroupedEvalResult.model_validate_json(line))
        return results

    def archive(self) -> Path:
        """Create a .tar.gz archive of the run directory."""
        archive_path = self.run_dir.parent / f"{self.run_id}.tar.gz"
        shutil.make_archive(
            str(self.run_dir.parent / self.run_id),
            "gztar",
            root_dir=self.run_dir.parent,
            base_dir=self.run_id,
        )
        return archive_path
