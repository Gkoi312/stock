# Nodes — Agent 执行节点

本目录包含 LangGraph Agent 的所有**功能节点**，每个节点是一个纯函数，接收 `state` 字典，返回更新后的 `state` 片段。

---

## 快速一览

| 文件 | 节点函数 | 一句话说明 |
|------|----------|------------|
| `news_collector.py` | `news_collector_node` / `news_collector_node_stock` | 获取市场热点或个股新闻 |
| `get_stock_data.py` | `stock_data_node` / `get_stock_detail_data` | 从 MySQL 拉取股票行情与历史指标 |
| `technical.py` | `technical_analyst_node` | 基于 K 线与技术指标做技术面研判 |
| `battle.py` | `bull_analyst_node` / `bear_analyst_node` / `judge_analyst_node` | 多空辩论 + 裁判定论 |
| `analyst.py` | `analyst_node` | 汇总所有信号，输出结构化投资报告 |

---

## 两条主要工作流

### 全市场扫描流（`AgentState`）

```
news_collector_node
      ↓  hot_topics / bad_topics / news
stock_data_node
      ↓  stock_data (历史分析记录)
analyst_node
      ↓  final_report (Markdown 表格)
```

### 单股深度分析流（`Agent_Stock_State`）

```
news_collector_node_stock
      ↓  news
get_stock_detail_data
      ↓  stock_data / history_records / target_code
technical_analyst_node          ← 新增：技术面研判
      ↓  technical_view
bull_analyst_node  ──┐
bear_analyst_node  ──┤→ judge_analyst_node
                      ↓  judge_report
analyst_node
      ↓  final_report (JSON → 买入/观望/卖出 + 止盈止损)
```

---

## 节点详情

### `news_collector.py` — 新闻采集节点

<details>
<summary>news_collector_node（全市场）</summary>

- **输入 state 字段**：`llm`（可选，默认用 `agent_config.llm`）
- **输出 state 字段**：`hot_topics`（5 个机会板块）、`bad_topics`（5 个风险板块）、`news`（72h 重大新闻）
- **逻辑**：调用 LLM，以资深宏观策略师角色从近 72 小时新闻中提炼热点与风险，返回 JSON 并解析。
- **依赖**：`parse_gemini_response()` 负责清洗 LLM 返回的 Markdown 并解析 JSON。

</details>

<details>
<summary>news_collector_node_stock（个股）</summary>

- **输入 state 字段**：`stock_code`、`target_code`（所属行业）、`llm`（可选）
- **输出 state 字段**：`news`（3 条核心新闻摘要 + 涨跌影响程度）
- **逻辑**：先调用 `get_realtime_stock_news()` 拉取实时新闻，再交给 LLM 精炼为 200 字以内的 JSON 摘要。实时新闻拉取失败时降级为 LLM 自行推断。

</details>

---

### `get_stock_data.py` — 数据获取节点

<details>
<summary>stock_data_node（全市场）</summary>

- **输入 state 字段**：`hot_topics`、`bad_topics`
- **输出 state 字段**：`stock_data`（历史分析记录列表）
- **逻辑**：
  1. 从 MySQL 获取全量板块 + 股票映射。
  2. 用 LLM 根据热点板块推断出相关股票代码（返回 JSON 数组）。
  3. 按代码列表从 MySQL 查询历史分析数据。

</details>

<details>
<summary>get_stock_detail_data（单股）</summary>

- **输入 state 字段**：`stock_code`
- **输出 state 字段**：`stock_data`（最近 1 次分析）、`history_records`（近 30 条技术指标）、`target_code`（所属板块）
- **逻辑**：直接查 MySQL，无 LLM 调用，纯数据拉取。

</details>

---

### `technical.py` — 技术面分析节点

<details>
<summary>technical_analyst_node（单股）</summary>

- **输入 state 字段**：`stock_data`（最近量化信号）、`history_records`（近 30 日技术指标）、`llm`（可选）
- **输出 state 字段**：`technical_view`（技术面研判文本，供 bull/bear/judge/analyst 节点消费）
- **分析维度**：
  - 均线排列（MA5/10/20/60）判断趋势方向
  - RSI 超买超卖 + MACD 金叉/死叉
  - 布林通道位置（突破 / 收敛）
  - 量价配合验证趋势有效性
  - ATR 波动率 → 止损参考幅度
- **输出格式**：纯文本，结尾给出"看多 / 中性 / 看空"明确倾向（≤150 字结论）

</details>

---

### `battle.py` — 多空辩论节点

三个节点构成一轮"多空辩论 + 裁判定论"，用于单股分析。

<details>
<summary>bull_analyst_node — 多头分析师</summary>

- **输入**：`stock_data`、`history_records`、`target_code`、`news`、`llm`
- **输出**：`bull_view`（字符串，CoT 风格看多论据）
- **提示词策略**：链式思考（CoT）— 先识别利好因子，再推导上涨动力。

</details>

<details>
<summary>bear_analyst_node — 空头分析师</summary>

- **输入**：同上，额外读取 `bull_view` 进行反驳
- **输出**：`bear_view`（字符串，强调风险与竞争劣势）
- **提示词策略**：对话辩论风格，直接批驳多头论点的弱点。

</details>

<details>
<summary>judge_analyst_node — 裁判 / 投资组合经理</summary>

- **输入**：`bull_view`、`bear_view`，以及全部市场数据
- **输出**：`judge_report`（最终结论：买入/卖出/持有 + 目标价区间 + 操作计划）
- **提示词要求**：必须给出具体目标价格，禁止回复"无法确定"。

</details>

---

### `analyst.py` — 分析报告节点

<details>
<summary>analyst_node（全市场版）</summary>

- **输入**：`hot_topics`、`bad_topics`、`stock_data`、`news`、`llm`
- **输出**：`final_report`（Markdown 表格，含市场分析 + 个股买入/观望/卖出 + 止盈止损）
- **格式**：LLM 返回 JSON → 转换为 Markdown 表格展示。

</details>

<details>
<summary>analyst_node（单股版）</summary>

- **输入**：`stock_data`、`history_records`、`news`、`judge_report`、`llm`
- **输出**：`final_report`（JSON 字符串，含 `recommendation` / `tp` / `sl` / `reason`）
- **区别**：引入 `judge_report`（多空裁判结论）作为核心依据，不再自行做多空判断。

</details>

---

## State 字段速查

| 字段 | 类型 | 由谁写入 | 由谁读取 |
|------|------|----------|----------|
| `hot_topics` | `list[str]` | `news_collector_node` | `stock_data_node` / `analyst_node` |
| `bad_topics` | `list[str]` | `news_collector_node` | `stock_data_node` / `analyst_node` |
| `news` | `str \| list` | `news_collector_node*` | `bull/bear/judge/analyst_node` |
| `stock_data` | `list` | `stock_data_node` / `get_stock_detail_data` | `analyst_node` / `bull/bear/judge` |
| `history_records` | `list` | `get_stock_detail_data` | `bull/bear/judge/analyst_node` |
| `target_code` | `str \| list` | `get_stock_detail_data` | `bull/bear/judge/analyst_node` |
| `technical_view` | `str` | `technical_analyst_node` | `bull/bear/judge/analyst_node` |
| `bull_view` | `str` | `bull_analyst_node` | `bear_analyst_node` / `judge_analyst_node` |
| `bear_view` | `str` | `bear_analyst_node` | `judge_analyst_node` |
| `judge_report` | `str` | `judge_analyst_node` | `analyst_node` |
| `final_report` | `str` | `analyst_node` | 下游 / 前端展示 |
| `llm` | LLM 对象 | 外部注入（可选） | 所有节点 |
