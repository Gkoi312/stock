# 全来量化分析系统

基于 AI 的量化分析平台，支持 A股、美股、港股多市场数据，集成多 Agent 协作分析、博主监控与实时推送。

## 系统架构

```
quanlai/
├── app.py                      # Flask 后端主服务入口
├── main.py                     # 备用入口
├── config/                     # 全局配置
│   ├── mysql_config.py         # 数据库连接
│   ├── email_config.py         # 邮件服务
│   ├── scheduler_config.py     # 任务调度
│   └── register_config.py      # 注册配置
├── frontend/                   # React 前端
├── src/                        # 后端核心
│   ├── agents/                 # AI Agent 系统
│   └── blogs/                  # 博主分析系统
└── *.sql                       # 数据库建表脚本
```

---

## 模块说明

### 前端 (`frontend/`)

基于 **React 18 + Vite** 构建，UI 库使用 Ant Design，通过 Socket.io 接收实时推送。

```
frontend/src/
├── components/
│   ├── LoginForm.jsx           # 登录组件
│   └── RegisterForm.jsx        # 注册组件
├── pages/
│   ├── Dashboard.jsx           # 主仪表盘
│   ├── AiAnalysisDashboard.jsx # AI 分析面板
│   ├── StockManagement.jsx     # 股票管理
│   └── BlogSources.jsx         # 博主来源管理
└── services/
    └── api.js                  # 前端 API 请求层
```

---

### 后端 (`src/`)

Flask + Flask-SocketIO 提供 REST API 与 WebSocket 服务。

```
src/
├── database.py                 # 数据库交互封装（MySQL）
├── data_fetcher.py             # 多源数据抓取
├── scheduler.py                # APScheduler 定时任务
├── technical_analysis.py       # 技术指标分析
├── email_sender.py             # 自动化邮件通知
└── visualizer.py               # 数据可视化处理
```

---

### 量化分析器 (`src/agents/dataflows/`)

多数据源适配层，支持中国、美国、香港三大市场，带缓存与故障切换。

```
src/agents/dataflows/
├── stock_api.py                # 统一行情接口
├── stock_data_service.py       # 行情数据服务
├── data_source_manager.py      # 数据源管理与切换
├── optimized_china_data.py     # A股优化数据获取
├── providers/
│   ├── china/                  # A股: akshare / tushare / baostock
│   ├── us/                     # 美股: yfinance / finnhub / alpha_vantage
│   └── hk/                     # 港股数据源
├── cache/
│   ├── adaptive.py             # 自适应缓存
│   ├── db_cache.py             # 数据库缓存
│   ├── file_cache.py           # 文件缓存
│   ├── integrated.py           # 集成缓存层
│   └── mongodb_cache_adapter.py
├── news/
│   ├── realtime_news.py        # 实时新闻
│   ├── chinese_finance.py      # 财经新闻（东方财富等）
│   ├── google_news.py          # Google News
│   ├── reddit.py               # Reddit 社区情绪
│   ├── blog_insights.py        # 博主观点汇总
│   └── sector_flows.py         # 板块资金流向
└── technical/
    └── stockstats.py           # 技术指标计算
```

---

### Agent 分析器 (`src/agents/`)

基于 **LangGraph** 的多节点工作流，支持多模型（OpenAI / DeepSeek / Gemini）协作分析。

```
src/agents/
├── graph.py                    # LangGraph 工作流图定义
├── schemas.py                  # 数据模型与状态定义
├── agent_config.py             # 模型与 API 配置
├── run_stock_agent.py          # Agent 运行入口
└── nodes/
    ├── get_stock_data.py       # 节点: 获取行情数据
    ├── news_collector.py       # 节点: 新闻采集
    ├── technical.py            # 节点: 技术分析
    ├── analyst.py              # 节点: AI 综合分析
    └── battle.py               # 节点: 多代理辩论/博弈
```

**分析流程：** 获取行情 → 采集新闻 → 技术分析 → AI 分析 → 多代理辩论 → 输出结论

---

### 博主分析器 (`src/blogs/`)

监控财经博主动态，自动抓取、解析并推送关键观点。

```
src/blogs/
├── fetcher.py                  # 博主内容抓取
├── agent.py                    # AI 观点提取与分析
└── scheduler.py                # 定时监控调度
```

---

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | React 18, Vite, Ant Design, Socket.io, Axios |
| 后端 | Flask, Flask-SocketIO, APScheduler |
| AI | LangGraph, LangChain, OpenAI, DeepSeek, Gemini |
| 数据 | akshare, tushare, baostock, yfinance, finnhub |
| 存储 | MySQL, MongoDB（缓存） |

## 快速启动

```bash
# 后端
pip install -r requirments.txt
python app.py

# 前端
cd frontend
npm install
npm run dev
```
