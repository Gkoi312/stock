# 单股产品能力评测框架 — 设计文档

> 生成日期：2026-05-31
> 目标：对 `src/agents/run_stock_agent.py` 中的个股深度分析流水线进行系统化评测

---

## 1. 被评对象

**Agent：** `run_agent_logic()` — LangGraph 个股深度分析流水线

**流水线结构：**
```
stock_data → news_collector → technical_analyst → bull → bear → judge
                                                     ↑        ↓
                                                     └─(继续辩论)─┘
                                                     (最多3轮)
                                                        ↓ (终止)
                                                     analyst → final_report
```

**输入：** `stock_code`（6位A股代码）+ 可选 LLM provider  
**输出：** `report_json`（dict）+ `analysis_context`（news_summary, technical_view, judge_report）

**状态定义：** `Agent_Stock_State`（见 `src/agents/schemas.py:17-35`）

---

## 2. 评测目标

### 成功标准（用户确认）
- **事后验证**：推荐方向是否被后续走势验证
- **逻辑质量**：辩论推理是否自洽、不遗漏关键因子
- **事实准确性**：引用数据是否与 fixture 一致

### 已知失败模式（用户确认）
1. JSON 格式错误 / 字段缺失
2. 数据引用错误（捏造价格、新闻）
3. 辩论质量差（复读、空洞、裁判失准）
4. 推荐方向偏差（over-optimism / over-pessimism）

### 诊断粒度
**全链路可追溯** — 需记录每个节点的输入输出，定位到具体失败步骤。

---

## 3. 仿真环境

**方案：Stub 数据层 + 真实 LLM**

- MySQL 调用（`get_sectors_by_stock`, `get_stock_indicators_history`, `get_recent_analysis`）→ 替换为 fixture JSON
- 新闻 API 调用（`get_realtime_stock_news` 等）→ 替换为 fixture JSON
- LLM 调用（DeepSeek/Gemini/Doubao）→ 保持真实，这是被评对象
- FinBERT 情感分析 → 保持真实（轻量本地模型，不影响可复现性）

**Fixture 结构：** 每条 case 一个 `fixtures/<case_id>.json`，包含：
```json
{
  "stock_code": "600519",
  "target_code": "白酒",
  "recent_analysis": [...],
  "history_records": [...],
  "realtime_news": "..."
}
```

---

## 4. 评分维度

| # | 维度 | 类型 | 评分方式 | 瞄准的失败模式 |
|---|------|------|----------|---------------|
| 1 | `json_validity` | 静态 | 解析 JSON → 验证 schema → 检查必填字段 | JSON 格式错误 |
| 2 | `factual_consistency` | 静态 + LLM | 交叉比对 report 中的数字/名称与 fixture 数据 | 数据引用错误 |
| 3 | `debate_quality` | LLM-Judge Rubric | 0/1/2 三级，评估论点实质性和回应质量 | 辩论质量差 |
| 4 | `reasoning_coherence` | LLM-Judge Rubric | 0/1/2 三级，评估逻辑链完整性和数据支撑 | 推荐方向偏差 |
| 5 | `conclusion_plausibility` | LLM-Judge Rubric | 0/1/2 三级，评估推荐方向基于给定数据是否合理 | 推荐方向偏差 |

**LLM-Judge Rubric 统一格式（0/1/2）：**
- 2 分：完全满足，有明确证据支撑
- 1 分：部分满足，存在不足但不致命
- 0 分：未满足或严重错误
- 每条评分必须附带 evidence（引用 agent 输出原文）

---

## 5. 评测模式：全链路 Trace

- 记录节点序列：`stock_data → news_collector → technical_analyst → [bull → bear → judge] × N → analyst`
- 每个节点记录 `{key, input_summary, output, duration_ms}`
- Trace 随评分结果一起写入 `results/<version>/<timestamp>.jsonl`

---

## 6. 评测用例（Starter Cases）

| ID | 目标股票 | 瞄准的失败模式 | 场景描述 |
|----|----------|---------------|----------|
| `case_001_maotai_basic` | 600519 贵州茅台 | JSON格式 + 全流程 | 白马股，数据齐全。验证 pipeline 完整运行、JSON 字段齐全 |
| `case_002_zte_factual` | 000063 中兴通讯 | 数据引用错误 | 预设特定价格和新闻，验证 report 引用是否与 fixture 一致 |
| `case_003_tebian_debate` | 600089 特变电工 | 辩论质量 | 多空信号混杂，验证辩论是否有实质内容、不重复 |
| `case_004_medical_negative` | 300760 迈瑞医疗 | 推荐方向偏差 | 利空数据为主，验证 agent 是否合理看空而非盲目乐观 |
| `case_005_partial_data` | 000001 平安银行 | 鲁棒性 | 只给部分指标，测试 agent 在数据缺失时的降级表现 |

---

## 7. 技术栈

- **评测框架语言：** Python（与项目一致）
- **LLM-Judge 模型：** 默认使用 DeepSeek V4（与被评 agent 相同生态）
- **Runner：** 纯 Python 脚本，命令行驱动
- **数据格式：** JSONL（cases）+ YAML（config）
