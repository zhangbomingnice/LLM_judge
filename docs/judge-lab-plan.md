# Judge Lab：断点修复与统计层设计

本文档聚焦三个核心问题：
1. **主流程为什么跑不通**（缺函数、接口断裂）
2. **数据结构哪里不统一**（schema / judge / runner / stats 各用各的）
3. **统计层两遍分析的逻辑**（第一遍评什么，第二遍算什么）

---

## 1. 主流程断点清单

### 1.1 CLI 入口：`cli/run_grouped_eval.py`

| 问题 | 现状 | 修复方案 |
|------|------|----------|
| 导入 `run_grouped_eval` 函数不存在 | `grouped_eval.py` 只定义了 `GroupedEvaluator` 类 | 改 CLI 为 `evaluator = GroupedEvaluator(...); evaluator.run(items)` |
| `compile_protocol(Path(protocol))` 传参错误 | 函数签名是 `compile_protocol(markdown_text: str)` | 改为 `compile_protocol(Path(protocol).read_text())` |
| 报告函数不存在 | 导入 `write_markdown_report`，但文件里只有 `ReportWriter` 类 | 改为 `writer = ReportWriter(...); writer.write_all()` |

### 1.2 协议文件：`protocols/longform_v1.md`

| 问题 | 现状 | 修复方案 |
|------|------|----------|
| front matter 字段不匹配 | 使用 `eval_mode`，缺 `task_type` | 改用 `protocols/sft_chinese_longform.md` 的格式，或改写 longform_v1.md |
| 缺少必需章节 | 缺 `## System Prompt`、`## Scoring Instructions`、`## Ranking Instructions` | 补全章节，或改编译器逻辑 |

### 1.3 数据模型：`judge_lab/core/protocol/schema.py`

| 问题 | 现状 | 修复方案 |
|------|------|----------|
| Pydantic vs dataclass 混用 | `EvalItem`、`JudgeScoreResult`、`JudgeRankResult` 不存在；代码里用 `QuestionBundle` / `SingleJudgment` | 统一为 dataclass 全链路（与 mock_run 对齐） |
| `model_dump_json()` 不存在 | `CompiledProtocol` 是 dataclass，无此方法 | 改为 `json.dumps(protocol.to_dict())` 或在 dataclass 里加方法 |

---

## 2. 接口统一问题

### 2.1 匿名化层：`anonymizer.py`

**现状**：
- 文件提供模块级函数 `anonymize(answers, swap_positions, seed) -> (list[AnonymizedAnswer], AnonMap)`
- `GroupedEvaluator` 使用 `Anonymizer` 类（不存在）

**修复方案**：
```python
# 在 anonymizer.py 里补一个类（仅封装）
class Anonymizer:
    def __init__(self, swap: bool = True, seed: int | None = None):
        self.swap = swap
        self.seed = seed
        self.last_anon_map: AnonMap | None = None

    def anonymize(self, answers: list[Answer]) -> list[AnonymizedAnswer]:
        anon_answers, anon_map = anonymize(answers, self.swap, self.seed)
        self.last_anon_map = anon_map
        return anon_answers
```

### 2.2 Judge 层字段名

**现状**：
- Judge 代码里用 `dimension` / `score`
- schema 定义为 `dimension_name` / `raw_score`

**修复方案**：
在 Judge 解析 LLM JSON 输出时，直接映射到 `DimensionScore(dimension_name=..., raw_score=...)`。

### 2.3 统计层数据访问

**现状**（已部分修复）：
- `analysis.py` 现在使用 `jr.judgments`、`ds.dimension_name`、`ds.raw_score`
- 需确保 `GroupedEvaluator` 输出的结构与 `GroupedEvalResult` 对齐

---

## 3. 修复优先级（立即执行）

### 第一批（让 CLI 能跑起来）

1. **修复 CLI 入口**
   ```python
   # cli/run_grouped_eval.py 核心逻辑改为：
   protocol = compile_protocol(Path(args.protocol).read_text())
   evaluator = GroupedEvaluator(protocol, judges, output_path)
   items = load_items(Path(args.input))  # 需实现 loader
   evaluator.run(items)
   ```

2. **补齐 `GroupedEvaluator.run` 的输入格式**
   - 定义 `load_items(jsonl_path) -> list[QuestionBundle]`
   - 确保 `QuestionBundle` 包含 `question_id`、`question_text`、`answers: list[Answer]`

3. **修复存储层**
   - `run_storage.py` 的 `save_meta` 改用 `json.dumps(protocol.to_dict())`
   - 确保 `save_results` 能接收 `list[GroupedEvalResult]`

### 第二批（让 Judge 能调起来）

4. **实现 OpenAI Judge 的完整流程**
   - 解析 LLM JSON → `SingleJudgment` / `GroupRanking`
   - 错误处理：JSON 格式错误、字段缺失、分数越界

5. **统一 Prompt Builder**
   - 确保 `build_scoring_prompt` 和 `build_ranking_prompt` 能嵌入 `CompiledProtocol` 的指令

### 第三批（让统计能算起来）

6. **异常值检测**
   - 实现 `_find_outlier_judges` 的阈值可配置
   - 标记"某 judge 某题打分极端偏离"

7. **第二遍统计重算**
   - 输入：第一遍的 `GroupedEvalResult` + 异常 judge 列表
   - 操作：剔除异常 judge 后，重新计算 `aggregate_scores`、`global_ranking`
   - 输出：`report_sensitivity.md`（与 full 版并列）

---

## 4. 统计层两遍分析逻辑

### 4.1 第一遍：完整评审 + 异常检测

**输入**：所有 judge 对所有题的评审结果（`GroupedEvalResult`）

**输出**：
1. **每题统计**：
   - 每个回答的 aggregate_score（z-score 均值）
   - Borda count
   - Top-1 一致性
   - Kendall W（judge 间排序一致性）

2. **全局统计**：
   - `global_ranking`：所有题平均分排名
   - `bootstrap_ci`：每个回答的 95% 置信区间
   - `wilcoxon_p`：相对于 baseline 的显著性（n≥15 时）

3. **异常值标记**：
   - **异常 judge**：某 judge 的平均分偏离全体均值 > 2σ
   - **异常题**：某题 judge 间排序分歧极大（Kendall W < 0.3）

### 4.2 第二遍：剔除异常后的敏感性分析

**目的**：证明结果稳健性（不是重调 LLM，只是重算统计）

**输入**：
- 第一遍的 `GroupedEvalResult`（保留，不动）
- 异常 judge 列表（用户可审查）

**操作**：
```python
def rerun_stats_excluding_outliers(
    results: list[GroupedEvalResult],
    outlier_judge_ids: set[str]
) -> RunStats:
    # 1. 复制结果
    filtered = deepcopy(results)

    # 2. 剔除异常 judge 的评审
    for r in filtered:
        r.judge_results = [jr for jr in r.judge_results if jr.judge_id not in outlier_judge_ids]

    # 3. 重新计算统计（不调 LLM）
    return compute_run_stats(filtered)
```

**输出**：
- `RunStats` 对象，但字段含义变了：
  - `n_judges` = 剔除后的数量
  - `global_ranking` = 剔除后的排名
  - `wilcoxon_p` = 剔除后的显著性

### 4.3 报告并列展示

最终报告应有 **两张表**：

| 模型 | Full Set 排名 | Full Set 分数 | Sensitivity Set 排名 | Sensitivity 分数 |
|------|--------------|--------------|---------------------|----------------|
| v3_rlhf | 1 | 0.82 | 1 | 0.79 |
| v2_sft | 2 | 0.71 | 2 | 0.68 |
| ... | ... | ... | ... | ... |

**解读**：
- 如果两列排序高度一致 → 结论稳健
- 如果某模型排名剧烈变化 → 可能被某个异常 judge 拉高/压低

---

## 5. 待办清单（技术实现）

| ID | 内容 | 优先级 | 状态 |
|----|------|--------|------|
| `fix-cli-entry` | 修复 `run_grouped_eval.py` 入口（改用 `GroupedEvaluator`） | P0 | 待修 |
| `fix-cli-compile` | 修正 `compile_protocol` 传参（`.read_text()`） | P0 | 待修 |
| `fix-cli-report` | 改用 `ReportWriter` 类 | P0 | 待修 |
| `fix-protocol-md` | 对齐 `longform_v1.md` 或改用 `sft_chinese_longform.md` | P1 | 待定 |
| `unify-anonymizer` | 补 `Anonymizer` 类封装 | P1 | 待实现 |
| `unify-dimension-fields` | Judge 输出映射到 `dimension_name` / `raw_score` | P1 | 待实现 |
| `implement-loader` | 实现 `load_items(jsonl_path) -> list[QuestionBundle]` | P0 | 待实现 |
| `fix-storage-serialize` | 改 `save_meta` 为 `json.dumps(protocol.to_dict())` | P1 | 待修 |
| `outlier-rerun-stats` | 实现剔除异常 judge 后的统计重算 | P2 | 待实现 |
| `report-sensitivity` | 报告并列 Full vs Sensitivity 两张表 | P2 | 待实现 |
| `wilcoxon-none-check` | 报告生成时判空 `wilcoxon_p`（已修） | P0 | 已修复 |

---

## 6. 快速验证路径

**目标**：不调 API，先验证数据流。

1. 运行 `scripts/mock_run.py`：
   - 生成模拟评审数据
   - 计算统计
   - 生成报告

2. 检查 `runs/mock_test_run/`：
   - `report.md` 是否正常生成
   - 统计数字是否合理

3. 修复 CLI 后，对比：
   - Mock 路径的输出格式
   - 真实 API 路径的输出格式
   - 两者应完全一致

---

*文档随代码演进持续更新。下次修复后请同步修改"状态"列。*
