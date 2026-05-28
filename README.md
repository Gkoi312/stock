# 全来量化分析系统

基于多 Agent 协作的 A股智能分析平台。集成实时行情、技术指标、财经新闻、博主观点、AI 辩论与持仓管理，支持流式对话与 WebSocket 实时推送。

---

## 系统架构

```
quanlai/
├── app.py               # 主服务 (Flask + SocketIO, port 5000)
├── quant_server.py      # 量化调度服务 (Flask, port 5001)
├── blog_server.py       # 博主分析服务 (独立进程)
├── config/              # 全局配置
│   ├── mysql_config.py
│   ├── email_config.py
│   ├── scheduler_config.py
│   ├── redis_config.py
│   └── register_config.py
├── frontend/            # React 前端
├── src/                 # 后端核心
│   ├── agents/          # AI Agent 系统
│   ├── blogs/           # 博主分析系统
│   ├── quent/           # 量化计算核心
│   │   └── calculator.py  # TechnicalAnalyzer + QuantSignalEngine
│   ├── application/     # 应用层 (DDD)
│   ├── domain/          # 领域层 (DDD)
│   ├── infrastructure/  # 基础设施层 (DDD)
│   ├── db/              # 数据库模型与 Mapper
│   ├── cache/           # Redis 客户端
│   ├── guardrails/      # 内容安全
│   └── utils/           # 工具类
└── *.sql                # 数据库建表/迁移脚本
```

### 三个独立进程

| 进程 | 入口 | 端口 | 职责 |
|------|------|------|------|
| 主服务 | `app.py` | 5000 | REST API、WebSocket、用户认证 |
| 量化服务 | `quant_server.py` | 5001 | 定时技术指标计算、分析调度 |
| 博主服务 | `blog_server.py` | — | 博主内容抓取、AI 观点解析、邮件推送 |

---

## 模块说明

### 前端 (`frontend/`)

React 18 + Vite + Ant Design，WebSocket 实时接收分析推送。

```
frontend/src/
├── components/
│   ├── KlineChart.jsx          # K 线图组件 (ECharts)
│   ├── LoginForm.jsx
│   └── RegisterForm.jsx
├── pages/
│   ├── Dashboard.jsx           # 主仪表盘：监控股票 + 技术指标总览
│   ├── AiAnalysisDashboard.jsx # AI 深度分析面板
│   ├── StockManagement.jsx     # 股票池管理（增删改、板块绑定）
│   ├── PortfolioPage.jsx       # 持仓管理 + AI 操作建议
│   ├── BlogSources.jsx         # 博主来源管理
│   └── ChatPage.jsx            # 流式 AI 对话（含思考链折叠展示）
└── services/
    └── api.js                  # 统一 API 请求层
```

---

### 主服务 API (`app.py`)

Flask + Flask-SocketIO，JWT 鉴权，所有业务接口均挂载于 `/api/`。

**认证**
- `POST /api/register` — 用户注册（需注册码）
- `POST /api/login` — 登录，返回 JWT Token

**股票管理**
- `GET/POST /api/stocks` — 查询/添加监控股票（添加后异步获取板块并触发量化分析）
- `DELETE /api/stocks/<code>` — 软删除
- `GET /api/stocks/<code>/kline` — K 线历史数据
- `GET /api/sectors` — 所有板块列表
- `PUT /api/stocks/<code>/sector` — 修改股票板块归属

**AI 分析**
- `GET /api/analysis/latest` — 最新技术指标分析汇总
- `POST /api/analysis/ai/stock` — 触发单股 AI 深度分析（多 Agent 辩论，含 Socket.IO 进度推送）
- `GET /api/analysis/ai/stock/history` — AI 分析历史（分页）
- `GET /api/analysis/ai/stock/detail/<id>` — 分析过程详情
- `GET /api/stocks/<code>/daily-analysis` — 某股票每日分析记录

**对话**
- `POST /api/chat` — 流式 AI 对话（SSE，支持多模型）
- `GET /api/chat/sessions` — 会话列表
- `GET /api/chat/sessions/<id>/messages` — 会话历史消息
- `DELETE /api/chat/session` — 删除会话

**持仓管理**
- `GET/POST /api/portfolio` — 查询/创建账户
- `PUT /api/portfolio/<id>/funds` — 更新可用资金
- `POST /api/portfolio/<id>/holdings` — 新增/更新持仓
- `DELETE /api/portfolio/<id>/holdings/<code>` — 删除持仓
- `DELETE /api/portfolio/<id>` — 删除账户
- `GET /api/advisor/stream` — AI 操作建议（SSE 流式，Plan-Execute 模式）

**博主管理**
- `GET/POST /api/blog-sources` — 查询/新增博主来源
- `PUT/DELETE /api/blog-sources/<id>` — 编辑/删除博主来源
- `GET /api/blog-posts` — 最新博主文章列表

**内部回调**
- `POST /api/internal/notify-analysis-complete` — 量化分析完成，触发 Socket.IO 推送
- `POST /api/internal/alert` — 系统告警，发送邮件
- `POST /api/internal/blog-done` — 博主分析完成，发送邮件摘要

---

### 量化调度服务 (`quant_server.py` + `src/scheduler.py`)

`QuantScheduler` 定时运行技术指标计算，支持手动触发单股分析。

- 使用 baostock / akshare / 东方财富 获取历史与实时行情
- **历史数据两级缓存**：T-1 历史数据缓存至 Redis（TTL 至次日 6 点），当日实时 OHLCV 每次从行情接口拉取后直接拼入，不污染缓存
- 并发线程池（默认 5 线程）处理多只股票，结果写入 MySQL
- 仪表盘汇总数据（`/api/analysis/latest`）写入 Redis，5 分钟内前端请求无 DB 查询
- 分析完成后主动刷新 Redis 缓存并推送 Socket.IO 实时更新

### 量化计算核心 (`src/quent/calculator.py`)

所有量化计算逻辑集中在此模块，与调度、数据库解耦。

**`TechnicalAnalyzer`** — 技术指标计算
- MA5 / MA10 / MA20 / MA60
- MACD（EMA12 - EMA26）及信号线
- RSI（14 日）
- 布林带（20 日均线 ± 2σ）及 BB Position
- ATR（14 日真实波幅）
- 成交量 MA5

**`QuantSignalEngine`** — 信号与评分
- `generate_signals()` — 多头排列 / 空头排列 / RSI 超买超卖 / MACD 金叉死叉 / 布林上下轨
- `calculate_tech_score()` — 综合技术评分（0~100）
- `generate_trade_signal()` — STRONG_BUY / BUY / HOLD / SELL / STRONG_SELL
- `assess_risk()` — 基于 ATR/Price 波动率评估风险等级（高/中/低）

---

### AI Agent 系统 (`src/agents/`)

基于 **LangGraph** 构建，支持多模型（DeepSeek V4 / DeepSeek V4 Flash 1M / Gemini / Doubao）。

#### 1. 个股深度分析 (`run_stock_agent.py`)

```
AgentState 流水线:
 行情获取 → 新闻采集（五路并行）→ 技术分析 → 多轮 AI 辩论 → 最终报告
```

**辩论机制** (`nodes/battle.py`)：做多方与做空方各持观点，裁判综合置信度决定是否继续辩论（最多 `max_rounds` 轮），输出结构化 JSON 结论。

状态字段：`Agent_Stock_State`
```python
stock_code / target_code    # 股票代码与板块
stock_data / history_records / news
bull_view / bear_view       # 当轮多空观点
judge_report / technical_view
debate_round / max_rounds / debate_history / debate_continue / debate_confidence
final_report
```

#### 2. 新闻采集节点 (`nodes/news_collector.py`)

五路并发 IO：
1. `get_market_breadth_data()` — 大盘涨跌家数、成交量
2. `get_sector_fund_flows()` — 行业板块资金流向（AKShare）
3. `get_concept_movers()` — 概念板块涨跌（AKShare）
4. `get_cls_news()` — 财联社实时电报
5. `get_recent_blog_insights()` — 本地博主 AI 分析摘要

LLM 作为合成器，提取三方（资金 + 新闻 + 博主）共同印证的热点与风险。

#### 3. 对话 Agent (`src/agents/chat/`)

ReAct 模式，带工具调用（行情查询、技术指标、新闻检索等），流式 SSE 输出，支持多会话持久化。

#### 4. 操作建议 Agent (`src/agents/advisor/`)

Plan-Execute + Replanner 架构：
- `planner.py` — 生成分析步骤计划
- `executor.py` — 逐步执行（查询持仓、行情、新闻、技术指标）
- `replanner.py` — 根据执行结果动态调整计划
- `synthesizer.py` — 最终合成操作建议（分空仓/轻仓/重仓场景）
- 最大步骤上限：12 步

---

### 数据流层 (`src/agents/dataflows/`)

多数据源适配，三市场覆盖，多级缓存。

```
providers/
├── china/    akshare · tushare · baostock · 东方财富
├── us/       yfinance · finnhub · alpha_vantage
└── hk/       港股行情

cache/
├── file_cache.py          文件缓存
├── db_cache.py            MySQL 缓存
├── mongodb_cache_adapter  MongoDB 缓存
├── adaptive.py            自适应缓存策略
└── integrated.py          统一缓存入口

news/
├── cls_news.py            财联社电报
├── chinese_finance.py     大盘数据（东方财富）
├── realtime_news.py       实时个股新闻
├── google_news.py         Google News
├── reddit.py              Reddit 社区情绪
├── blog_insights.py       博主观点摘要
└── sector_flows.py        板块/概念资金流向

technical/
└── stockstats.py          基于 stockstats 的指标计算
```

---

### 博主分析系统 (`src/blogs/` + `blog_server.py`)

独立进程，定时抓取博主内容，AI 解码为结构化操作指南，邮件推送。

```
src/blogs/
├── fetcher.py             博主内容爬取（支持多平台）
├── opinion_extractor.py   观点提取
├── react_agent.py         LangGraph ReAct Agent
│                          工具集: 数据库技术分析 + 实时新闻 + Web 搜索
├── analysis_service.py    批量分析服务
├── agent.py               分析协调器
└── scheduler.py           定时调度
```

分析报告结构：核心观点 → 观点细分（含个股论据）→ 市场对比（实际盘面印证）→ 操作建议（空仓/轻仓/重仓分场景）→ 关键验证信号。

---

### 领域层架构 (`src/domain/`, `src/application/`, `src/infrastructure/`)

采用 DDD 分层：

| 层 | 路径 | 内容 |
|----|------|------|
| 领域层 | `src/domain/` | Chat / Portfolio / Sector 领域实体、值对象、仓储接口 |
| 应用层 | `src/application/` | ChatApplication、PortfolioApplication、StockApplication |
| 基础设施层 | `src/infrastructure/` | MySQL 仓储实现、MCP 客户端、搜索适配器 |
| 数据库 | `src/db/` | SQLAlchemy 模型 + Mapper（analysis / blog / chat / sector / stock）|

---

### 内容安全 (`src/guardrails/`)

`guard.py` 对用户输入和 AI 输出进行安全过滤，防止投资建议越界。

---

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | React 18, Vite, Ant Design, ECharts, Socket.io-client, Axios |
| 后端 | Flask, Flask-SocketIO, Flask-Bcrypt, APScheduler |
| AI 框架 | LangGraph, LangChain |
| LLM | DeepSeek V4, DeepSeek V4 Flash 1M, Gemini, Doubao |
| 数据源 | akshare, tushare, baostock, yfinance, finnhub, alpha_vantage |
| 存储 | MySQL (主库), Redis (会话/缓存) |
| 链路追踪 | Arize Phoenix (本地 UI: http://localhost:6006) |
| 认证 | JWT (x-access-token header) |

---

## 快速启动

### 环境准备

```bash
# 安装 Python 依赖
pip install -r requirments.txt

# 复制并配置 config/ 下各配置文件
cp config/mysql_config.example.py config/mysql_config.py

```

### 启动后端核心服务

```bash
# 进程 1: 主服务
python app.py

# 进程 2: 量化调度服务-非生产环境无需启动
python quant_server.py

# 进程 3: 博主分析服务-非生产环境无需启动 
python blog_server.py
```

### 启动前端

```bash
cd frontend
npm install
npm run dev
# 访问 http://localhost:5173
```

### 启动 MCP 服务

AI Agent 通过 MCP 调用 akshare 行情工具，默认连接 `http://localhost:8083/mcp`。

```bash
# 安装（仅首次）
uv tool install specify-cn-cli --from git+https://github.com/linfee/spec-kit-cn.git@v0.5.0

# 后台启动
nohup python -m akshare_mcp > akshare_mcp.log 2>&1 &
```

> MCP 服务未启动时 Agent 会静默降级，不影响其他功能正常运行。

### FinBERT 情感分析（可选）

新闻情感分析使用 `yiyanghkust/finbert-tone-chinese`，首次运行自动从 HuggingFace 下载，无需单独启动进程（懒加载于 `src/agents/sentiment/pipeline.py`）。

```bash
# 确保依赖已安装
pip install transformers torch

# 国内网络配置镜像
export HF_ENDPOINT=https://hf-mirror.com
```

### 单次测试运行

```bash
# 手动触发一次全量量化分析（不启动定时调度）
python quant_server.py test
```

---
```
