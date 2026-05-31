# 单股产品能力评测框架

对 `src/agents/run_stock_agent.py` 中的个股深度分析流水线进行系统化评测。

## 快速开始

```bash
# 1. 空跑验证（不调用 LLM，只检查框架是否正常）
python eval/runner.py --dry-run

# 2. 跑全部 5 个 starter case（调用真实 LLM）
python eval/runner.py

# 3. 只跑一个 case（支持 ID 前缀匹配）
python eval/runner.py --case case_001_maotai

# 4. 指定结果输出目录
python eval/runner.py --output-dir results/my_experiment
```

## 目录结构

```
eval/
├── DESIGN.md              # 设计文档（评测目标、维度、用例设计）
├── README.md              # 本文件
├── config.yaml            # 全局配置（LLM provider、阈值等）
├── runner.py              # 主 Runner：逐 case 跑 → 评分 → 写 JSONL
├── run_agent.py           # 🔧 Agent 适配层（调用真实 run_agent_logic）
├── env/
│   └── adapter.py         # 仿真环境：用 fixture 替代 MySQL + 新闻 API
├── scorers/
│   ├── json_validity.py           # 静态评分：JSON 格式 + 字段校验
│   ├── factual_consistency.py     # 混合评分：事实一致性（静态 + LLM 幻觉检测）
│   ├── debate_quality.py          # LLM-Judge：多空辩论质量 Rubric
│   ├── reasoning_coherence.py     # LLM-Judge：推理连贯性 Rubric
│   └── conclusion_plausibility.py # LLM-Judge：结论合理性 Rubric
├── fixtures/              # 每条 case 的 mock 数据（价格、新闻、技术指标）
├── tasks/
│   └── cases.jsonl        # 用例定义
└── results/               # 评测输出（JSONL）
```

## 5 个评分维度

| 维度 | 类型 | 分值 | 评分逻辑 |
|------|------|:---:|---------|
| `json_validity` | 静态 | 0/1 | 输出是否可解析为合法 JSON、必填字段齐全、类型正确 |
| `factual_consistency` | 混合 | 0/1/2 | 静态交叉比对 + LLM 幻觉检测，判断是否有捏造数据 |
| `debate_quality` | LLM-Judge | 0/1/2 | 多空论点实质性 + 回应针对性 + 裁判合理性 |
| `reasoning_coherence` | LLM-Judge | 0/1/2 | 数据支撑度 + 逻辑链完整性 + 风险覆盖度 |
| `conclusion_plausibility` | LLM-Judge | 0/1/2 | 推荐方向合理性 + 止盈止损合理性 + 理由充分性 |

每个 LLM-Judge 维度使用 **0/1/2 三级 Rubric**，评分时要求引用 agent 输出的原文作为证据。

## 如何添加新用例

1. **创建 fixture 文件** `eval/fixtures/case_006_xxx.json`：
```json
{
  "case_id": "case_006_xxx",
  "stock_code": "600xxx",
  "expected_stock_name": "某某股票",
  "target_code": "板块名称",
  "recent_analysis": [{...}],
  "history_records": [{...}, ...],
  "realtime_news": "...",
  "scored_news": [{...}]
}
```

2. **在用例文件中注册** `eval/tasks/cases.jsonl`：
```json
{"id": "case_006_xxx", "stock_code": "600xxx", "fixture_file": "case_006_xxx.json", "primary_failure_mode": "debate_quality", "description": "你瞄准的失败模式"}
```

3. **跑一次验证**：
```bash
python eval/runner.py --case case_006
```

## 如何添加新评分维度

1. 在 `eval/scorers/` 中新建文件（参考已有的 scorer）
2. 在 `eval/scorers/__init__.py` 中导出
3. 在 `eval/runner.py` 的 `run_single_case()` 中调用

## 如何更换 LLM Provider

编辑 `eval/config.yaml`：

```yaml
llm:
  provider: "deepseek-v4-pro"   # 可选: deepseek | gemini | doubao

judge:
  provider: "deepseek-v4-pro"   # 评分模型（可以与被评 agent 不同）
```

## 结果解读

每个 case 生成一条 JSONL 记录，关键字段：

- `scores.<dimension>.passed` — 该维度是否通过
- `scores.<dimension>.value` — 得分（0/1/2）
- `scores.<dimension>.details` — 评分细节和证据引用
- `trace` — 每个节点的执行记录
- `result_json` — Agent 的最终输出

Runner 会在 stdout 输出汇总表，退出码 0 = 全部通过，1 = 存在未通过维度（CI 友好）。

## 改进路径

评测框架是活的——随着 Agent 迭代，它也需要持续更新：

- **校准期（前几周）**：如果你觉得某个 LLM-Judge 分数「不对劲」，优先修 scorer 的 prompt 而非 agent
- **淘汰期**：当某个 case 不再代表真实失败模式时，果断替换
- **增长期**：从生产日志中 replay 真实用户请求，逐步替换手写 fixture
