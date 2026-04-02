import sys
from pathlib import Path
import random
from datetime import datetime

# 确保项目根目录在 path 中
sys.path.append(str(Path(__file__).parent.parent))

from judge_lab.core.protocol.compiler import compile_protocol
from judge_lab.core.protocol.anonymizer import anonymize
from judge_lab.core.protocol.schema import (
    Answer, SingleJudgment, GroupRanking, DimensionScore, QuestionResult, GroupedEvalResult
)
from judge_lab.core.statistics.analysis import compute_run_stats
from judge_lab.core.reporting.report_writer import ReportWriter

def run_mock():
    print("🚀 Starting Mock Run...")

    # 1. Compile Protocol
    with open("protocols/sft_chinese_longform.md", "r") as f:
        protocol = compile_protocol(f.read())

    # 2. Mock Data Setup
    models = ["v3_rlhf", "v2_sft", "v1_base", "competitor_A"]
    questions = [{"id": "q1", "text": "如何评价大模型？"}, {"id": "q2", "text": "写一首春天的诗。"}]

    all_grouped_results = []

    for q in questions:
        answer_objs = [Answer(original_id=m, text=f"Result from {m}") for m in models]
        anon_answers, anon_map = anonymize(answer_objs)

        results_per_judge = []
        for j_id in ["gpt-4o", "claude-3-5"]:
            judgments = []
            for aa in anon_answers:
                real_m = anon_map.reveal(aa.anon_id)
                perf = {"v3_rlhf": 0.9, "v2_sft": 0.8}.get(real_m, 0.6)

                dim_scores = []
                comp = 0
                for d in protocol.dimensions:
                    s = min(d.max_score, max(d.min_score, int(random.gauss(d.max_score * perf, 0.5))))
                    dim_scores.append(DimensionScore(dimension_name=d.name, raw_score=s, justification="Good."))
                    comp += s * d.weight

                judgments.append(SingleJudgment(
                    run_id="mock",
                    question_id=q["id"],
                    anon_id=aa.anon_id,
                    original_id=real_m,
                    judge_id=j_id,
                    dimension_scores=dim_scores,
                    composite_score=comp,
                    raw_response="{}"
                ))

            ranked_ids = [j.anon_id for j in sorted(judgments, key=lambda x: x.composite_score, reverse=True)]
            results_per_judge.append(QuestionResult(
                question_id=q["id"], judge_id=j_id, judgments=judgments,
                ranking=GroupRanking("mock", q["id"], j_id, ranked_ids, [anon_map.reveal(r) for r in ranked_ids]),
                anon_map=anon_map.anon_to_original, position_map=anon_map.anon_to_position
            ))

        all_grouped_results.append(GroupedEvalResult(q["id"], q["text"], results_per_judge))

    # 3. Stats & Report
    print("📊 Computing stats...")
    stats = compute_run_stats(all_grouped_results)

    out = Path("runs/mock_test_run")
    out.mkdir(parents=True, exist_ok=True)

    writer = ReportWriter(stats, all_grouped_results, protocol, out)
    writer.write_all()
    print(f"✅ Done! Report at: {out}/report.md")

if __name__ == "__main__":
    run_mock()
