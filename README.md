你现在是一个顶级 LLM 评测系统架构师 + Python 工程师 + 研究型工具开发者。

我现在要你帮助我，把现有项目重构/升级成一个“多 LLM judge 评审平台（Judge Lab）”。

====================
一、项目目标
====================

目标不是做数据清洗，不是做通用 agent，不是做 SFT 语料流水线，也不是做 CoT 处理。

目标非常聚焦：

我要做一个强大、稳定、有统计说服力的 LLM judge 平台。

它的核心能力是：

1. 我给定一份固定的 markdown 评审标准（协议）
2. 系统读取这份 markdown
3. 用多个顶级 LLM 作为 judge
4. 对“同一个问题下的多个匿名回答”进行评审
5. 每个回答先独立打分，再做组内排序 / top-1 / margin 分析
6. 评审过程中不暴露回答身份，直到全部评完再解盲
7. 评审结束后输出：
   - 每个 judge 的原始分数
   - 每个 judge 的题内排序
   - 聚合排序
   - 分布、方差、排名一致性、极端值、相对变化
   - 统计结论：这批生成结果是否真的有进步
8. 过程中的原始数据、解析结果、统计结果、报告全部要保存和打包

系统重点不是“花哨 agent”，而是：
- 协议驱动
- 匿名评审
- 多 judge 聚合
- 稳定统计分析
- 全链路可追溯

====================
二、必须遵守的架构原则
====================

请严格遵守以下原则：

1. 不要再围绕 cleaner / processor / planner / cot 主流程设计
   - 这些不是主战场
   - 现有项目里这部分可以忽略或降级
   - 新系统应该是纯 judge platform

2. Layer 1 必须是“Markdown 协议层”
   - 人类通过 markdown 文件定义评审标准
   - markdown 文件是固定嵌入的，不会在 run 中途改变
   - 不能在同一个 run 中动态变更标准
   - 需要支持多套协议，针对不同数据调用不同协议

3. Markdown 不能直接裸喂给 LLM 当唯一运行真值
   - 正确方式是：
     Markdown -> Parser -> Compiled Protocol Spec
   - 每次 run 开始时，把 markdown 编译成冻结的 protocol spec
   - 整个 run 中所有 judge 都使用同一个 frozen spec
   - 必须生成 protocol_hash / version_id，确保实验可复现

4. Layer 2 是 Judge 层
   - 支持多个 LLM judge backend
   - 每个 backend 接收 compiled protocol + 匿名回答组
   - 每个 backend 输出结构化 JSON
   - judge 不知道回答真实身份
   - 回答只能看到匿名标签，如 C1, C2, C3...

5. 评审单元不是 pairwise-only
   - 主任务更接近：
     同一个 prompt 下，多个匿名回答 grouped evaluation
   - 不是必须只做 A/B pairwise
   - 系统要支持：
     a) grouped single-score + group ranking
     b) pairwise（可选）
   - 但 v1 主体应优先支持 grouped evaluation

6. 统计结论不能只看绝对分数
   - 最重要的是相对变化、题内排序、排名稳定性、一致性、margin
   - 例如：
     某回答被不同 judge 分别打 90 和 70，不一定有问题
     只要它在多个 judge 中都稳定地是题内最优，且整体分布稳定，就说明方向一致
   - 重点不是 raw score 完全一致，而是相对关系是否稳定

7. 必须支持匿名评审 + 评完后解盲
   - 在评审阶段，judge 只能看到匿名回答
   - 评审结束后，再通过映射表恢复谁是 baseline / candidate / 版本A / 版本B
   - 这一步必须在数据结构里明确支持

8. 必须支持即时保存
   - 每个样本组评完就 checkpoint
   - 中途挂掉不能丢全部结果
   - 要保存 raw outputs / parsed outputs / traces / partial stats

9. 必须支持 judge drift 监控
   - 重点不是“防止忘记标准”，而是防止：
     a) 评分尺度漂移
     b) 解释标准漂移
   - 系统应预留 anchor answers 机制：
     混入固定锚点回答，监控 judge 在长流程中的稳定性

====================
三、我希望的新系统长什么样
====================

请围绕以下产品形态来设计：

项目名可暂定：
- judge_lab
或
- longjudge

核心是一个多 LLM judge 评审实验平台。

推荐目录结构如下（可优化但不要偏离核心思想）：

judge_lab/
├── core/
│   ├── protocol/
│   │   ├── schema.py
│   │   ├── markdown_loader.py
│   │   ├── compiler.py
│   │   ├── validator.py
│   │   └── registry.py
│   ├── judges/
│   │   ├── base.py
│   │   ├── openai_backend.py
│   │   ├── anthropic_backend.py
│   │   ├── google_backend.py
│   │   ├── minimax_backend.py
│   │   └── ensemble.py
│   ├── evaluation/
│   │   ├── grouped_eval.py
│   │   ├── pairwise_eval.py
│   │   ├── prompt_builder.py
│   │   ├── parser.py
│   │   └── anonymizer.py
│   ├── statistics/
│   │   ├── descriptive.py
│   │   ├── ranking.py
│   │   ├── agreement.py
│   │   ├── significance.py
│   │   ├── drift.py
│   │   └── outliers.py
│   ├── storage/
│   │   ├── trace_store.py
│   │   ├── checkpoint.py
│   │   ├── artifact_packager.py
│   │   └── schemas.py
│   └── reporting/
│       ├── markdown_report.py
│       ├── csv_report.py
│       ├── json_report.py
│       └── plots.py
│
├── protocols/
│   ├── longform_general_v1.md
│   ├── longform_progression_v1.md
│   ├── rsft_format_v1.md
│   └── procedural_execution_v1.md
│
├── cli/
│   ├── run_grouped_eval.py
│   ├── run_pairwise_eval.py
│   ├── compile_protocol.py
│   └── summarize_run.py
│
├── runs/
│   └── ...
│
└── tests/
    ├── test_protocol_loader.py
    ├── test_grouped_eval.py
    ├── test_stats.py
    └── test_checkpoint.py

====================
四、Layer 1：Markdown 协议层要求
====================

Layer 1 必须做成“Markdown 协议接口”。

要求：

1. 协议文件由 markdown 编写
2. markdown 顶部必须包含 front matter
3. 系统自动解析 front matter + 正文
4. front matter 提供机器可读字段
5. 正文提供人类可读说明
6. 运行前编译成 ProtocolSpec

建议协议文件格式如下：

---
protocol_id: longform_progression_v1
display_name: 中文长回答推进评审协议
mode: grouped_single
task_types:
  - analysis
  - advice
dimensions:
  - relevance
  - structure
  - progression
  - repetition
  - usefulness
blind: true
allow_tie: true
swap_positions: false
repeat_n: 1
ignore_length_bias: true
output_schema:
  type: grouped_scores_and_ranking
aggregation:
  score_normalization: judgewise_zscore
report:
  include_variance: true
  include_rank_consistency: true
---

# 任务说明
（这里写给 LLM 的自然语言评审要求）

# 维度定义
（逐项解释）

# 特殊规则
（例如：不要因为更长就判更高）

# 输出要求
（明确 JSON 结构）

必须实现：

- ProtocolSpec 数据结构
- MarkdownProtocolLoader
- ProtocolValidator
- ProtocolCompiler
- protocol_hash 机制

编译输出建议包含：
- protocol_id
- protocol_version_hash
- mode
- dimensions
- scoring schema
- prompt_body_compiled
- metadata

====================
五、Judge 层要求
====================

Judge 层支持多个 backend。

每个 backend 应统一实现接口，例如：

class JudgeBackend(ABC):
    async def evaluate_group(self, compiled_protocol, prompt, anonymous_responses, metadata): ...
    async def evaluate_pair(self, compiled_protocol, prompt, response_a, response_b, metadata): ...

必须支持：
- OpenAI 兼容 backend
- 可扩展到 Anthropic / Gemini / MiniMax
- 统一返回结构化 JSON

Judge 输入必须是：
- frozen compiled protocol
- 同一题的匿名回答组
- 不含真实身份信息

Judge 输出应至少包含：
- per_response_scores
- overall_score
- ranking
- top_choice
- optional rationale
- optional uncertainty/confidence

====================
六、评审模式设计
====================

v1 请重点支持 grouped evaluation，不要只盯 pairwise。

主模式：
- 一个 prompt
- 多个匿名回答（C1, C2, C3...）
- judge 对每个回答独立打分
- judge 再给组内排序
- judge 给出 top choice / weakest choice / optional ties

建议采用“两阶段评审”：

Stage A: 独立评分
- 每个匿名回答分别给维度分和总分

Stage B: 组内复核
- 给出排序
- 给出 top-1
- 给出 top-1 与第二名差距的简短判断（margin / close-call）

请设计好输出 schema，确保能同时支持：
- 分数分析
- 排名分析
- 一致性分析

pairwise 模式可保留，但不是 v1 主体。

====================
七、匿名与解盲机制
====================

必须设计匿名评审与解盲流程。

要求：

1. 输入数据中，每个问题下的多个回答都先匿名化
   - 如 C1, C2, C3...
2. Judge 只能看到匿名标签
3. 系统内部保留 mapping
4. 全部评审完成后，再解盲恢复真实身份
5. 最终统计报告可以按真实版本/模型聚合

需要的数据结构：
- AnonymousGroup
- IdentityMap
- DecodedResult

====================
八、即时保存与追踪要求
====================

必须把“即时保存”做成系统级能力。

每次评一个 group，就立即落盘：

- raw_judge_outputs.jsonl
- parsed_results.jsonl
- traces.jsonl

每隔 N 个 group 再写：
- partial_summary.json
- partial_stats.csv

必须支持：
- run_id
- resume
- checkpoint recovery

每条 trace 至少包含：
- run_id
- protocol_id
- protocol_hash
- judge_name
- sample_group_id
- raw_input
- raw_output
- parsed_output
- token_usage
- latency
- timestamp

====================
九、统计分析要求（这是核心）
====================

系统不是“打分器”，而是“统计驱动的 judge 法庭”。

必须重点做以下统计，而不是只看均值：

--------------------------------
A. 描述统计
--------------------------------
对每个 judge、每个维度、每个版本输出：
- mean
- median
- std
- quartiles
- min / max
- count

--------------------------------
B. 题内相对排序统计（最重要）
--------------------------------
因为不同 judge 刻度不同，绝对分数不是主证据。

必须支持：
- 每题 top-1 选择
- 每题完整排名
- 多 judge 的 rank correlation
- Borda count / 平均名次聚合
- top-1 一致率

--------------------------------
C. 相对优势与 margin 分析
--------------------------------
必须分析：
- top-1 与 top-2 的 gap
- 各回答相对组均值的优势
- judge 间该优势是否稳定

--------------------------------
D. Judge 尺度归一化
--------------------------------
因为不同 judge 可能一个打90，一个打70，但方向一致。

必须支持：
- raw score
- judge-wise z-score
- percentile rank
- 题内中心化

--------------------------------
E. 一致性分析
--------------------------------
必须分析：
- inter-judge agreement
- intra-judge stability（如支持重复评审）
- rank consistency
- winner consistency

--------------------------------
F. 顺序/位置/偏置分析
--------------------------------
系统应预留：
- order sensitivity
- length bias correlation
- format bias
- identity-unaware fairness

--------------------------------
G. 极端值分析
--------------------------------
重点分析两类极端值：
1. 某回答被某个 judge 打得远高/远低于其他 judge
2. 某题 judge 之间的排序分歧极大

这些样本必须被标记出来，进入异常样本报告。

--------------------------------
H. 显著性与置信区间
--------------------------------
请实现适合配对比较的统计工具，例如：
- paired bootstrap CI
- Wilcoxon signed-rank
- effect size

目标不是形式主义统计，而是支持回答：
“这个版本是否真的比另一个版本更强？”

====================
十、锚点答案与漂移监控
====================

为了防止 judge 在长流程中出现尺度漂移 / 解释漂移，请预留 anchor answers 机制。

思路：
- 混入少量固定锚点回答组
- 这些锚点在不同时间点重复出现
- 检查 judge 对锚点的评分和排序是否发生显著漂移

请为此设计：
- anchor injection
- drift stats
- anchor performance report

====================
十一、最终报告与打包
====================

最终结果不能只有几个 CSV。

必须生成完整 run artifact bundle，包括：

1. 原始层
- protocol_original.md
- protocol_compiled.json
- aligned_dataset.jsonl
- identity_mapping.json

2. judge 输出层
- raw_judge_outputs.jsonl
- parsed_results.jsonl
- traces.jsonl

3. 分析层
- descriptive_stats.json
- ranking_stats.json
- agreement_stats.json
- significance_tests.json
- outlier_cases.json

4. 报告层
- report.md
- report.json
- csv/
- plots/

5. 元数据层
- run_meta.json
- judge_versions.json
- protocol_hash.txt

最终请提供 artifact_packager，能把整个 run 目录打包归档。

====================
十二、工程要求
====================

请按以下要求实现：

1. Python 项目，代码清晰、模块化
2. 优先可维护性，不追求一次性炫技
3. 先做 MVP，再做扩展
4. 必须带类型注解
5. 必须有基础测试
6. 输出结构必须稳定、可复现
7. 避免把业务逻辑硬编码在 prompt 文件里
8. 协议层、judge 层、统计层、存储层必须分开

====================
十三、第一阶段 MVP 范围（必须克制）
====================

请先只做 v1 MVP，不要一下子全做完。

MVP 只需要：

1. Markdown 协议加载 + 编译
2. grouped evaluation 主流程
3. 一个 OpenAI-compatible judge backend
4. 匿名回答组评审
5. 即时 checkpoint
6. 基础统计：
   - raw mean / median / std
   - rank aggregation
   - top-1 consistency
   - judge-wise z-score
   - outlier detection
7. Markdown / JSON / CSV 报告导出
8. run artifact 打包

暂时不要做：
- 复杂 UI
- 数据库
- 多协议自动路由
- 复杂可视化 dashboard
- RM 训练
- PPO / RL
- 全自动 agent routing
- 过度抽象的插件系统

====================
十四、你输出给我的内容要求
====================

请你分阶段输出，不要空谈。

第一步先输出：

1. 这个 Judge Lab 的最终技术架构图（文字版即可）
2. 目录结构
3. 核心数据结构设计
4. Markdown 协议文件标准模板
5. grouped evaluation 的输入输出 schema
6. run 目录结构
7. MVP 实现顺序（按文件粒度）
8. 第一批需要创建的 Python 文件清单
9. 每个文件的职责说明

第二步再输出：
- 具体代码骨架

第三步再输出：
- 可运行最小 demo

如果发现我这个设计里有明显的统计或工程错误，请直接纠正，不要顺着我说。