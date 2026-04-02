# Judge Lab 使用指南

## 快速开始

### 1. 配置 API Key

编辑 `.env` 文件，填入你的 API Key：

```bash
OPENAI_API_KEY=sk-75gm3iJy5m4BDElSkA9Zzy0xCkb8BEZbuY4RrtEowb4YhVmO
OPENAI_BASE_URL=https://api.openai.com/v1  # 如果是自定义接口，改成对应的 URL
```

### 2. 运行评审

```bash
python cli/run_grouped_eval.py \
  --protocol protocols/sft_chinese_longform.md \
  --input data/demo_input.jsonl \
  --judges glm:glm-5.0 kimi:kimi-k2.5 minimax:minimax-m2.5 \
  --runs-dir runs/
```

支持的模型：
- `glm:glm-5.0`
- `kimi:kimi-k2.5`
- `minimax:minimax-m2.5`
- `minimax:minimax-m2.7`

### 3. 查看结果

```bash
cat runs/run_*/report.md
```

## 输入数据格式

JSONL 文件，每行一个 JSON 对象：

```json
{"item_id": "q1", "question": "问题内容", "answers": {"model_A": "回答1", "model_B": "回答2", "model_C": "回答3"}}
```

## 协议文件

在 `protocols/` 目录下创建 Markdown 文件，定义评审标准。

示例：[protocols/sft_chinese_longform.md](protocols/sft_chinese_longform.md)

## 目录结构

```
LLM_judge/
├── cli/                    # 命令行入口
├── judge_lab/              # 核心代码
│   ├── core/
│   │   ├── protocol/       # 协议编译
│   │   ├── judges/         # Judge backends
│   │   ├── evaluation/     # 评审流程
│   │   ├── statistics/     # 统计分析
│   │   └── reporting/      # 报告生成
├── protocols/              # 评审协议文件
├── data/                   # 输入数据
├── runs/                   # 运行结果
└── scripts/                # 辅助脚本
```

## 常见问题

### API 调用失败

检查：
1. `.env` 文件中的 API Key 是否正确
2. `OPENAI_BASE_URL` 是否配置正确
3. 网络连接是否正常

### 统计结果全是 0

这是正常的，因为样本量太少（< 20）。增加输入数据量即可。

### 如何添加新的评审维度

编辑协议文件的 `## Dimensions` 部分，添加新的维度定义。
