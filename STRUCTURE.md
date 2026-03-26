# 项目目录结构说明 (Project Structure)

本项是一个全栈应用，包含前端 (React)、后端逻辑 (Python) 以及基于图结构的 AI Agent 系统。

## 1. 根目录 (Root)
- `app.py` / `main.py`: 后端服务入口文件。
- `requirements.txt`: Python 依赖库清单。
- `package-lock.json`: Node.js 依赖锁定文件。
- `*.sql`: 数据库初始化及各阶段数据表定义脚本。
- `*.md`: 项目文档（README, dev, newRD 等）。

## 2. 配置目录 (Config)
- `config/`: 存放系统全局配置。
    - `mysql_config.py`: 数据库连接配置。
    - `email_config.py`: 邮件服务配置。
    - `scheduler_config.py`: 任务调度配置。

## 3. 前端目录 (Frontend)
基于 React 框架。
- `frontend/src/`:
    - `components/`: 可复用 UI 组件（登录、注册等）。
    - `pages/`: 业务页面（仪表盘、股票管理、AI 分析面板）。
    - `services/`: 前端 API 请求层 (api.js)。
    - `App.jsx` / `main.jsx`: 前端应用核心逻辑与入口。

## 4. 核心源代码 (Source - Backend)
- `src/`: 后端核心业务逻辑。
    - `database.py`: 数据库交互封装。
    - `data_fetcher.py`: 数据抓取模块。
    - `scheduler.py`: 定时任务调度实现。
    - `technical_analysis.py`: 股票技术面分析算法。
    - `email_sender.py`: 自动化邮件发送。
    - `visualizer.py`: 数据可视化处理。

## 5. AI Agent 系统 (Agents)
包含基于 LangGraph 或类似框架的智能代理逻辑。
- `src/agents/`:
    - `run_stock_agent.py`: Agent 运行入口。
    - `graph.py`: 定义 Agent 的工作流图结构。
    - `schemas.py`: 数据模型与类型定义。
    - `agent_config.py`: Agent 专属配置（如模型密钥）。
    - `nodes/`: 工作流中的具体执行节点。
        - `get_stock_data.py`: 获取行情数据节点。
        - `news_collector.py`: 新闻搜集节点。
        - `analyst.py`: 智能分析节点。
        - `battle.py`: 多代理对抗/博弈逻辑节点。

## 6. 环境与工具
- `.venv/`: Python 虚拟环境。
- `.gitignore`: Git 忽略文件配置。
- `loongcollector.sh`: 可能用于数据采集或部署的 Shell 脚本。
