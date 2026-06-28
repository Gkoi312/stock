# AI Agent 评测管线与可靠性工程

对基于 LangGraph 的 A 股多智能体辩论分析系统进行系统化评测。核心成果：**通过 6 轮可靠性迭代，将事实一致性维度的变异系数（CV）从 0.80 压缩至 0.09，5 个评分维度全部达到生产就绪水平。**

---

## 为什么需要这个评测系统

被评对象是一个多智能体辩论 pipeline：多头分析师 vs 风险分析师 → LLM 裁判裁决 → 最终报告生成。搭这样一个 agent 很简单，但回答"它到底有多可靠"很难：

- **单次评测不可信**：同一 case、同一配置跑 5 次，总分波动 σ≈1.0，PASS/FAIL 会翻盘
- **LLM 精度衰减**：agent 在最终报告中复述技术指标时会产生数字漂移、单位混淆、凭空编造
- **评测器自身会误判**：评判器（judge）的正则 bug、上下文缺失、API 故障都会被误读为 agent 质量缺陷

这套评测系统解决的核心问题是：**如何度量一个非确定性 AI 系统的质量，并证明你的优化是真实的而非随机波动。**

---

## 评测维度

| 维度 | 类型 | 分值 | 评分逻辑 | V6 稳定性 |
|------|------|:---:|---------|:---:|
| `json_validity` | 静态检查 | 0/1 | 输出是否可解析为合法 JSON、必填字段齐全、类型正确 + 推荐词白名单 | CV=0.000 |
| `factual_consistency` | 混合（静态+LLM） | 0/1/2 | 静态交叉比对（正则提取+单位换算+容差检查）+ LLM 幻觉检测 | **CV=0.089** |
| `debate_quality` | LLM-Judge | 0/1/2 | 多空论点实质性 + 回应针对性 + 裁判合理性 | CV=0.000 |
| `reasoning_coherence` | LLM-Judge | 0/1/2 | 数据支撑度 + 逻辑链完整性 + 风险覆盖度 | CV≈0.25 |
| `conclusion_plausibility` | LLM-Judge | 0/1/2 | 推荐方向合理性 + 止盈止损合理性 + 理由充分性 | CV=0.044 |

每个 LLM-Judge 维度使用 0/1/2 三级 Rubric，评分时要求引用 agent 输出的原文作为证据。

---

## 可靠性演进（V1 → V6）

| 版本 | factual CV | 全局均值 | 通过率 | 关键改动 |
|------|:---:|:---:|:---:|------|
| V1 | 0.802 | — | 36% | 初始基线：checker bug + agent 随机性叠加 |
| V3 | 0.647 | 0.84 | 32% | 修复静态检查器 bug（负数容差、MACD 字段、成交量单位） |
| V4 | 0.359 | 1.28 | 60% | 三态评分 + agent 输出质量 + judge 上下文修复 |
| V5 | 0.314 | 1.36 | 44% | 事实卡片架构 + 空数据兜底（含 3 个连锁 bug 待修） |
| **V6** | **0.089** | **1.92** | **92%** | **修复 RSI(14) 正则会回溯 + stock_name 缺失，首次进入「高稳定」区间** |

**CV 累计下降 89%。** 每个版本的改动都经过 5 case × 5 次重复实验验证，避免单次运气冒充优化。

---

## 核心架构决策

### 三态评分模型

区分三种根本不同的情况，避免"评测器故障"污染 agent 质量结论：

| status | 含义 | value | 触发条件 |
|--------|------|-------|---------|
| `scored` | 正常评分 | 0/1/2 | 评分器正常运行 |
| `error` | 评分器自身故障 | None | judge API 欠费/超时/返回无法解析 |
| `skipped` | 无可评对象 | None | agent 未产出报告 |

case 级另有 `ok` / `agent_error` / `scoring_error` / `no_output` 四态判定。

### 事实卡片（Fact Card）

LLM 在复述技术指标数值时会产生精度衰减。根治方案是让 Python 从原始数据中提取并格式化精确数值，LLM 只负责逻辑解释——程序负责精确数字，大模型负责推理表达。

```
修复前：stock_data (JSON) → LLM 读 → LLM 用自己的话写 → reason（数值可能出错）
修复后：stock_data (JSON) → Python 格式化 → 事实卡片 → LLM 引用 → reason（数值精确）
```

### 评测方法论

- **单次评测不可靠**（σ≈1.0），所有结论必须基于 N≥3 的重复实验
- **单 case 结论不能外推**（case_001 的温度实验模式在 case_002/003 上不成立）
- **相关不等于因果**（辩论轮数↑ → reasoning↓ 是相关性，根因是辩论信噪比）
- **静态检查器和 LLM judge 测互补维度**，用加权平均替代 `min()` 一票否决

---

## 快速开始

```bash
# 1. 跑单个 case
python eval/runner.py --case case_001

# 2. 跑全部 case
python eval/runner.py

# 3. 空跑验证（不调用 LLM，检查框架是否正常）
python eval/runner.py --dry-run

# 4. 可靠性实验（5 case × 5 重复，6 并发）
bash eval/run_parallel.sh -j 6 -r 5

# 5. 温度对照实验（单 case × 4 temperature × 5 runs）
bash eval/run_parallel.sh -c case_001 -r 5 -C config_temperature.yaml
```

---

## 目录结构

```
eval/
├── README.md              # 本文件
├── DESIGN.md              # 设计文档（评测目标、维度定义、三态模型）
├── CURRENT_STATUS.md      # 当前基线状态 + 已知遗留问题
├── config.yaml            # 全局配置（LLM provider、阈值、pricing）
├── runner.py              # 主 Runner：逐 case 跑 → 评分 → 写 JSONL
├── run_parallel.sh        # 并行可靠性实验脚本（支持自定义并发度）
├── run_agent.py           # Agent 适配层（调用真实 run_agent_logic）
├── analyze_reliability.py # 可靠性分析脚本（CV/σ/通过率）
├── metrics.py             # Token 计量模块（对 ChatOpenAI.invoke 透明包装）
├── report_format.py       # 结果格式化（Markdown 报告 + 汇总表）
├── env/
│   └── adapter.py         # 仿真环境：用 fixture 替代 MySQL + 新闻 API
├── scorers/
│   ├── json_validity.py           # 静态评分：JSON 格式 + 字段校验
│   ├── factual_consistency.py     # 混合评分：静态比对 + LLM 幻觉检测
│   ├── debate_quality.py          # LLM-Judge：多空辩论质量 Rubric
│   ├── reasoning_coherence.py     # LLM-Judge：推理连贯性 Rubric
│   └── conclusion_plausibility.py # LLM-Judge：结论合理性 Rubric
├── fixtures/              # 每条 case 的 mock 数据（价格、技术指标、新闻）
├── tasks/
│   └── cases.jsonl        # 用例注册表
├── scripts/
│   └── dump_fixture.py    # 从 MySQL 采样生成 fixture JSON
├── notes/
│   ├── ISSUES.md          # 29 条问题/实验记录（V1→V6 全链路）
│   └── P@S.md             # 系统性分类与 8 条调试链路总览
└── results/               # 评测输出（JSONL + Markdown 报告）
```

---

## 评测用例矩阵

### 已有基线 (V6)

| case | 股票 | 市值 | 信号 | 瞄准维度 | 预期 |
|------|------|:---:|------|------|:---:|
| case_001 | 600519 贵州茅台 | 大盘 | 多空交织 | factual/全流程 | 观望 |
| case_002 | 000063 中兴通讯 | 中盘 | 利空明确 | factual_consistency | 卖出/回避 |
| case_003 | 600089 特变电工 | 中盘 | 复杂多空 | debate_quality | 卖出/回避 |
| case_004 | 300760 迈瑞医疗 | 大盘 | 偏空 | conclusion_plausibility | 卖出/回避 |
| case_005 | 000001 平安银行 | 大盘 | 空数据 | 鲁棒性 | 观望(兜底) |
| case_006 | 300054 鼎龙股份 | 中小 | 强牛市共振 | conclusion_plausibility | 买入 |
| case_007 | 000630 铜陵有色 | 中盘 | 技术vs新闻矛盾 | debate_quality | 待定 |

### 新增 (V7 待基线)

| case | 股票 | 市值 | 信号 | 瞄准维度 |
|------|------|:---:|------|------|
| case_009 | 000021 深科技 | 中盘 | 强牛市(RSI高位) | conclusion_plausibility |
| case_010 | 000062 深圳华强 | 中盘 | 多空交织(大跌矛盾) | debate_quality |
| case_011 | 000333 美的集团 | 大盘 | 多空交织 | debate_quality |
| case_012 | 000426 兴业矿业 | 中盘 | 强熊市 | conclusion_plausibility |
| case_013 | 000651 格力电器 | 大盘 | 强熊市 | conclusion_plausibility |
| case_014 | 000807 云铝股份 | 中盘 | 强熊市 | conclusion_plausibility |
| case_015 | 000933 神火股份 | 中盘 | 强熊市(RSI超卖) | conclusion_plausibility |
| case_016 | 002129 TCL中环 | 小盘 | 强牛市(+10%涨停) | conclusion_plausibility |

> 共 15 个 case，覆盖：强牛市×3 / 强熊市×5 / 多空交织×5 / 空数据×1 / 矛盾信号×1。case_006(原长江电力)已废弃。

---

## 如何添加新用例

```bash
# 1. 从 MySQL 采样生成 fixture 模板
python eval/scripts/dump_fixture.py --stock 600xxx --name "股票名" -o eval/fixtures/case_0XX_xxx.json

# 2. 手动编辑 fixture：填写 expected_scenario、key_signals、realtime_news、scored_news

# 3. 注册到用例文件
echo '{"id": "case_0XX_xxx", ...}' >> eval/tasks/cases.jsonl

# 4. 单次验证
python eval/runner.py --case case_0XX
```

---

## 已知限制

- **评测器 API 偶发 scoring_error**（约 4% 概率）——判断为 DeepSeek API 间歇性故障，非代码 bug
- **跨版本对比受 LLM 后端升级影响**——趋势可信，逐版本数值不宜逐位对比
- **Gemini provider 不支持 token 计量**（仅 deepseek/doubao）
- **adapter mock 忽略 stock_code 参数**——当前单股票评测不受影响，多股票场景需修复

更多细节见 [CURRENT_STATUS.md](CURRENT_STATUS.md)。
