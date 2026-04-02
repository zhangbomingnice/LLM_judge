---
name: longform_v1
version: "1.0"
description: Protocol for evaluating long-form text generation quality.
eval_mode: grouped
swap_positions: true
require_ranking: true
---

# Evaluation Protocol: Long-form Response Quality

## Overview

You are a strict, impartial evaluator. Your task is to assess multiple AI-generated
responses to the same question, score each one independently, and then rank them.

Critical rules:
- Evaluate each response **independently** before forming a ranking.
- Do NOT let the order of responses bias your scores.
- Do NOT reveal or guess the identity of any model.
- Score each dimension separately and justify each score briefly.

## Dimensions

```yaml
- name: accuracy
  description: Factual correctness and precision of claims.
  weight: 0.35
  min_score: 1
  max_score: 5

- name: completeness
  description: Does the response fully address all parts of the question?
  weight: 0.25
  min_score: 1
  max_score: 5

- name: clarity
  description: Readability, logical structure, and absence of waffle.
  weight: 0.20
  min_score: 1
  max_score: 5

- name: depth
  description: Insight, nuance, and non-obvious analysis beyond surface-level answers.
  weight: 0.20
  min_score: 1
  max_score: 5
```

## Scoring Instructions

For each response, output a JSON block (and nothing else) with this structure:

```json
{
  "scores": {
    "<anon_id>": {
      "accuracy": <1-5>,
      "completeness": <1-5>,
      "clarity": <1-5>,
      "depth": <1-5>,
      "reasoning": "<one short sentence per dimension>"
    }
  },
  "ranking": ["<best anon_id>", "<second>", ...],
  "ranking_rationale": "<one or two sentences explaining the ranking>"
}
```

Do not include any text outside the JSON block.
