# src/blogs/react_agent.py
# 基于 LangGraph ReAct 模式的博主分析 Agent
# 工具集: 数据库分析结果查询 + 实时新闻获取 + Web 搜索
import logging
from typing import Annotated, List, Dict

from langchain_core.tools import tool
from langchain_core.messages import SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from typing_extensions import TypedDict

from src.agents.agent_config import get_deepseek_llm
from src.database import MySQLDatabase

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一名拥有10年A股与美股双市场经验的资深股票分析师，专注于解读市场情绪与短线交易逻辑。请对以下股票博主的发言进行专业解码，生成一份结构清晰、逻辑严谨的分析报告。报告必须严格遵循以下结构：

1.核心观点

博主核心立场：用一句话概括博主对当前市场的整体判断（如：看多/看空、板块轮动预期等）

关键逻辑链：提取博主的3-5个核心推理步骤，按"现象→原因→推论"的链条呈现

情绪倾向：分析博主言论中的情绪色彩（谨慎/乐观/焦虑），并指出可能影响判断的主观因素

2.观点细分（列条目，观点1包括abc论据，观点2包括abc论据）

博主对不同板块和标的的细分观点：对于不同板块，博主持什么观点

论据与事实支撑：包括基本面和技术面解读，整理博主提到的所有技术指标（如五日线、均线死叉等）及其解读、提取博主引用的业绩数据、行业动态等实质性信息

3.市场验证

对比博主观点与当日实际盘面表现，指出吻合点与矛盾点

4.操作建议

将博主的模糊表述转化为明确的交易动作，如："沿五日线买入"→"当股价回调至5日均线±1%时建仓30%"），对于空仓观望着、重仓者、轻仓者分别给出具体操作建议

关键验证：关键验证点：列出2-3个未来24小时内可观察的市场信号，用于确认博主观点是否成立

输出要求：

仅基于博主发言内容进行分析，不添加外部信息

用专业但易懂的语言表述，避免过度术语化

重点内容加粗，保持精简篇幅
"""


def _build_tools(db: MySQLDatabase) -> list:
    """通过闭包注入数据库依赖，返回工具列表。用 @register 替代 @tool，自动收集。"""
    _tools: list = []

    def register(fn):
        t = tool(fn)
        _tools.append(t)
        return t

    @register
    def get_stock_db_analysis(stock_code: str) -> str:
        """查询数据库中指定股票的最新AI量化分析结果（含技术面、多空观点、综合结论）。
        stock_code: A股股票代码，如 '600036'、'000001'、'300750'
        """
        try:
            results = db.get_recent_analysis(stock_code, limit=3)
        except Exception as e:
            return f"数据库查询失败: {e}"

        if not results:
            return f"数据库中暂无 {stock_code} 的分析记录"

        lines = []
        for r in results:
            ts = r.get("timestamp", "")
            signall = r.get("signall", "未知")
            tech_score = r.get("tech_score", "")
            position = r.get("position", "")
            lines.append(f"[{ts}] 信号:{signall} 技术评分:{tech_score} 仓位建议:{position}")

        return f"{stock_code} 最近分析:\n" + "\n---\n".join(lines)

    @register
    def get_all_sector_names() -> str:
        """获取数据库中所有板块名称列表，调用前先用此工具确认准确的板块名称，再查询具体板块数据。"""
        names = db.get_all_sector_names()
        if not names:
            return "数据库中暂无板块数据"
        return "所有板块名称:\n" + "、".join(names)

    @register
    def get_sector_stocks_analysis(sector_name: str) -> str:
        """查询数据库中指定板块下各股票的最新分析结论，用于了解整个板块的整体强弱。
        sector_name: 板块名称，如 '新能源'、'半导体'、'银行'
        """
        results = db.get_latest_analysis_by_sector_name(sector_name)
        if not results:
            return f"未找到板块 '{sector_name}' 下的分析记录"

        lines = [f"{r['stock_code']} 信号:{r.get('signall','未知')} 技术评分:{r.get('tech_score','')} [{r.get('timestamp','')}]"
                 for r in results]
        return f"板块 [{sector_name}] 个股分析:\n" + "\n".join(lines)

    @register
    def get_stock_technical_history(stock_code: str, days: int = 30) -> str:
        """获取指定股票近 N 天的历史技术指标数据（OHLCV + MA/RSI/MACD/布林带/ATR）。
        stock_code: A股股票代码，如 '600036'、'000001'
        days: 回溯天数，默认30天
        """
        records = db.get_stock_indicators_history_list(stock_code, days=days)
        if not records:
            return f"数据库中暂无 {stock_code} 的技术指标数据"

        lines = []
        for r in records:
            date = str(r.get("calc_date", ""))
            close = r.get("close", "")
            vol = r.get("volume", "")
            ma5 = r.get("ma5", "")
            ma20 = r.get("ma20", "")
            rsi = r.get("rsi", "")
            macd = r.get("macd", "")
            boll_u = r.get("boll_upper", "")
            boll_l = r.get("boll_lower", "")
            lines.append(
                f"{date} 收:{close} 量:{vol} MA5:{ma5} MA20:{ma20} "
                f"RSI:{rsi} MACD:{macd} 布林[{boll_l}~{boll_u}]"
            )

        return f"{stock_code} 近{days}天技术指标（共{len(lines)}条）:\n" + "\n".join(lines)

    
    def get_stock_news(keyword: str) -> str:
        """搜索与股票、行业或市场关键词相关的最新财经新闻。
        keyword: 股票名称、代码或行业关键词，如 '宁德时代'、'新能源汽车'、'半导体'
        """
        import socket
        _old_timeout = socket.getdefaulttimeout()
        socket.setdefaulttimeout(12)
        try:
            # 主源：RealtimeNewsAggregator（多渠道聚合）
            try:
                from src.agents.dataflows.news.realtime_news import RealtimeNewsAggregator
                items = RealtimeNewsAggregator().get_realtime_stock_news(keyword, hours_back=24, max_news=5)
                if items:
                    parts = [f"【{it.source}】{it.title}\n{it.content[:200]}" for it in items]
                    return "\n---\n".join(parts)
            except Exception:
                pass
            # 兜底：东方财富（akshare，国内稳定可用）
            try:
                from src.agents.dataflows.news.cls_news import get_cls_news
                news_text = get_cls_news(keyword=keyword, limit=10)
                if news_text:
                    return f"东方财富新闻[{keyword}]:\n{news_text}"
            except Exception:
                pass
            return f"暂无关于 '{keyword}' 的新闻"
        finally:
            socket.setdefaulttimeout(_old_timeout)

    return _tools


class _AgentState(TypedDict):
    messages: Annotated[list, add_messages]


def _build_graph(llm, tools: list):
    """构建 ReAct 循环图：agent_node ↔ tool_node，直到无工具调用为止。"""
    llm_with_tools = llm.bind_tools(tools)
    tool_node = ToolNode(tools)

    def agent_node(state: _AgentState):
        messages = state["messages"]
        if not any(isinstance(m, SystemMessage) for m in messages):
            messages = [SystemMessage(content=SYSTEM_PROMPT)] + messages
        logger.info(f"🧠 LLM 调用中，当前消息轮数: {len(messages)}")
        response = llm_with_tools.invoke(messages)
        tool_calls = getattr(response, "tool_calls", None)
        if tool_calls:
            logger.info(f"🔧 LLM 决定调用工具: {[t['name'] for t in tool_calls]}")
        else:
            logger.info("✅ LLM 生成最终回答，准备结束")
        return {"messages": [response]}

    def should_continue(state: _AgentState):
        last = state["messages"][-1]
        if getattr(last, "tool_calls", None):
            return "tools"
        return END

    graph = StateGraph(_AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)
    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile()


class BlogReActAgent:
    """
    ReAct 风格的博主分析 Agent。
    对外保持与原 analyze_batch() 相同的调用接口，可无缝替换 scheduler.py 中的调用。
    """

    def __init__(self, db: MySQLDatabase, llm=None):
        self.db = db
        _llm = llm or get_deepseek_llm()
        tools = _build_tools(db)
        self._graph = _build_graph(_llm, tools)

    def analyze_post(self, content: str, blogger_name: str) -> str:
        """对单篇博文执行 ReAct 分析，返回操作指南文本。"""
        user_msg = f"博主「{blogger_name}」发布的内容如下：\n\n{content}"
        try:
            result = self._graph.invoke({"messages": [("user", user_msg)]})
            messages = result.get("messages", [])
            logger.info(f"llm返回结果:{messages}\n")
            for msg in reversed(messages):
                if hasattr(msg, "content") and msg.content and not getattr(msg, "tool_calls", None):
                    return msg.content.strip()
            return ""
        except Exception as e:
            logger.error(f"❌ ReAct Agent 分析失败 blogger={blogger_name}: {e}")
            return ""

    def analyze_batch(self, posts: List[Dict]) -> List[Dict]:
        """
        批量分析博文，返回带 ai_content 字段的列表。
        posts: [{id, source_id, content, blogger_name, post_date}, ...]
        """
        results = []
        for post in posts:
            logger.info(f"🤖 ReAct 分析 id={post['id']} blogger={post['blogger_name']}")
            ai_content = self.analyze_post(post["content"], post["blogger_name"])
            results.append({**post, "ai_content": ai_content})
        return results
