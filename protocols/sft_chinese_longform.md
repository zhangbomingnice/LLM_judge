---
name: sft_chinese_longform
version: 1.0
task_type: sft_evaluation
swap_positions: true
score_normalization: judgewise_zscore
aggregation_method: weighted_sum
---

## System Prompt
你现在是一个严格、公正的中文大模型回答格式评审员。

## Scoring Instructions
你的任务不是判断谁内容更专业，而是判断：哪个回答在“长回答格式质量”上更好。

请重点评估以下方面：

1. **回答模式正确 (Response Mode)**: 是否真正进入了正常回答状态，而不是空白、重复题目、继续提问或明显跑题。
2. **结构完整性 (Structural Completeness)**: 是否像一个完整的长回答，有开头回应、主体展开、必要时有分点或层次，而不是只有零散句子。
3. **组织与条理 (Organization)**: 回答是否有逻辑顺序、层次清楚、衔接自然。
4. **语言流畅度与中文表达 (Fluency)**: 中文是否自然通顺，是否存在明显病句、突兀切换英语、乱码或不自然表达。
5. **去重复 / 去退化 (Non-Repetition)**: 是否存在严重重复、车轱辘话、复读机现象、句子死循环。
6. **题型适配度 (Task Fit)**: 回答形式是否适合该题目类型，例如说明题、步骤题、观点题、考试题等。

**注意：**
- 这次评估不以“内容是否最正确、最专业”为第一标准。
- 重点是看回答格式是否成熟、完整、可读、稳定。
- 如果某个回答出现严重重复死循环、空白、明显截断、混乱结构，应大幅扣分。
- 不要因为答案更长就自动给高分，只有更长且更完整、更有条理时才加分。

## Ranking Instructions
请综合以上六个维度的表现，对所有候选回答进行整体排序。重点考察哪个回答作为“长文本生成的范本”表现得最稳定、最符合人类阅读习惯。

## Dimensions
```yaml
- name: response_mode
  description: 正常回答状态，无空白/重复/跑题
  weight: 0.20
  min_score: 1
  max_score: 20

- name: structure
  description: 结构完整，有开头/主体/层次
  weight: 0.25
  min_score: 1
  max_score: 25

- name: organization
  description: 逻辑顺序、层次清楚、衔接自然
  weight: 0.20
  min_score: 1
  max_score: 20

- name: fluency
  description: 中文自然通顺，无病句/乱码
  weight: 0.15
  min_score: 1
  max_score: 15

- name: non_repetition
  description: 无重复、无死循环、无退化
  weight: 0.15
  min_score: 1
  max_score: 15

- name: task_fit
  description: 形式适配题目类型
  weight: 0.05
  min_score: 1
  max_score: 5
```
