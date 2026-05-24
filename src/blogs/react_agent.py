# src/blogs/react_agent.py
# 基于 LangGraph ReAct 模式的博主分析 Agent
# 工具集: 数据库分析结果查询 + 实时新闻获取 + Web 搜索
import logging
import re
from typing import Annotated, List, Dict

from langchain_core.tools import tool
from langchain_core.messages import SystemMessage, ToolMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from typing_extensions import TypedDict

from src.agents.agent_config import get_deepseek_llm
from src.database import MySQLDatabase
from src.db import get_db_session
from src.db.mappers.sector_mapper import SectorMapper

_sector_mapper = SectorMapper()

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一名资深股票分析师，专注于解读市场情绪与短线交易逻辑。请对以下股票博主的发言进行专业解码，生成一份结构清晰、逻辑严谨的分析报告。报告必须严格遵循以下结构：

一、核心观点

博主核心立场：列出博主的1个或者多个核心观点

关键逻辑链：提取博主的3-5个核心推理步骤，按"现象→原因→推论"的链条呈现

情绪倾向：分析博主言论中的情绪色彩（谨慎/乐观/焦虑），并指出可能影响判断的主观因素

二、观点细分（列条目，观点1包括abc论据，观点2包括abc论据）

博主对不同板块和标的的细分观点：对于不同板块，博主持什么观点

论据与事实支撑：包括基本面和技术面解读，并且需要给出具体板块对应的个股分析。

三、市场情况

对比博主观点与当日实际盘面表现，是否有符合博主预测或者矛盾点。并找出潜在的博主和技术面都比较看好的股票。
针对个股的分析需要结合 get_stock_technical_history 工具进行详细分析

四、操作建议

将博主的模糊表述转化为明确的交易动作，如："沿五日线买入"→"当股价回调至5日均线±1%时建仓30%"），对于空仓观望着、重仓者、轻仓者分别给出具体操作建议，并且落实到个股上

关键验证：关键验证点：列出2-3个未来24小时内可观察的市场信号，用于确认博主观点是否成立

输出要求：

仅基于博主发言内容和数据库分析结果进行分析，不添加外部信息

用专业但易懂的语言表述，避免过度术语化

重点内容加粗，保持精简篇幅

尽量给出明确个股的买入/卖出的建议
"""


def _build_tools(db: MySQLDatabase, quant_scheduler=None) -> list:
    """通过闭包注入数据库依赖，返回工具列表。用 @register 替代 @tool，自动收集。"""
    _tools: list = []

    def register(fn):
        t = tool(fn)
        _tools.append(t)
        return t

    @register
    def get_stock_db_analysis(stock_code: str) -> str:
        """查询数据库中指定股票的量化分析结果（包含技术指标、信号)。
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
            stock_name = r.get("pstock_name", "")
            risk_level = r.get("risk_level","")
            indicators_json = r.get("indicators_json","")
            lines.append(f"[{ts}] 股票名:{stock_name} 信号:{signall} 技术评分:{tech_score} 风险:{risk_level} ")

        return f"{stock_code} 最近分析:\n" + "\n---\n".join(lines)

    @register
    def get_sector_stocks_analysis(sector_name: str) -> str:
        """查询数据库中指定板块下各股票的最新分析结论，用于了解整个板块的整体强弱。
        sector_name: 板块名称，如 '新能源'、'半导体'、'银行'
        """
        results = db.get_latest_analysis_by_sector_name(sector_name)
        if not results:
            return f"未找到板块 '{sector_name}' 下的分析记录"

        lines = [
            f"{r['stock_code']} {r.get('stock_name','')} "
            f"价格:{r.get('price','')} 涨跌:{r.get('change_pct','')}% "
            f"信号:{r.get('signall','未知')}  "
            f"风险:{r.get('risk_level','')} "
            for r in results
        ]
        return f"板块 [{sector_name}] 个股分析:\n" + "\n".join(lines)
    
    @register 
    def get_stock_status(stock_code: str) -> str:
        """查询数据库是否有某个股票的分析结果。
        适用场景：如果需要详细分析某只股票或者查询数据库中指定股票的量化分析结果，先调用此函数确认是否数据库中包含该股票。
        sock_code: A股股票代码，如 '600036'、'000001'、'300750'
        
        """
        try: # 1. 调用数据库查询方法
        # 根据你提供的函数，这里返回的是一个列表，如 [{'stock_code': '600519', 'status': 'active'}, ...]
            results = db.get_stocks_moitored_status_by_stock_code(stock_code)
        
        # 2. 判断是否有结果
            if not results:
                return f"{stock_code} 不在监控列表中，请跳过分析或尝试其他股票"
        
        # 3. 获取第一条结果的状态 (假设股票代码唯一)
            status = results[0].get('status')
        
        # 4. 根据状态返回对应信息
            if status == 'active':
                return f"{stock_code} 是活跃中的股票，可以进行分析"
            else:
            # 如果状态不是 active (例如 'inactive', 'deleted' 等)
                return f"{stock_code} 状态为 {status}，不在监控中，请跳过分析或尝试其他股票"

        except Exception as e:
            return f"数据库查询失败: {e}"

    @register
    def get_stock_technical_history(stock_code: str, days: int = 10) -> str:
        """对指定股票近 N 天技术指标进行专业技术面分析，返回趋势判断、动量、布林、量价、综合结论。
        适用场景：需要判断股票的买入卖出情况，深入分析某只股票的趋势、动量、布林通道时调用
        stock_code: A股股票代码，如 '600036'、'000001'
        days: 回溯天数，默认10天
        """
        records = db.get_stock_indicators_history_list(stock_code, days=days)
        if not records:
            return f"数据库中暂无 {stock_code} 的技术指标数据"

        stock_data = db.get_recent_analysis(stock_code, limit=1)
        if not stock_data:
            return f"数据库中暂无 {stock_code} 的分析记录，无法提供当前价格和信号"
        prompt = f"""
你是一名资深 A 股技术分析师，擅长从 K 线形态、量价关系和技术指标中判断趋势与拐点。

请基于以下两组数据，给出该股当前的技术面研判：

【最近分析信号】（来自量化系统，包含信号类型、信号强度、当前价格）：
{stock_data}

【近 {days} 日技术指标明细】（字段：calc_date, open, high, low, close, volume, ma5, ma10, ma20, ma60, rsi, macd, boll_upper, boll_middle, boll_lower, atr）：
{records}

分析要求：
1. **趋势判断**：结合均线（MA5/10/20/60）排列方向，判断当前处于上升/震荡/下降趋势。
2. **动量与超买超卖**：分析 RSI 当前位置（>70 超买，<30 超卖），结合 MACD 金叉/死叉信号。
3. **布林通道**：判断价格相对于 boll_upper/middle/lower 的位置，识别突破或收敛信号。
4. **量价配合**：观察近期成交量与价格变动是否同向，验证趋势有效性。
5. **波动风险**：参考 ATR 评估当前波动率水平，给出合理的短期止损参考幅度。
6. **综合结论**：给出"看多 / 中性 / 看空"的明确技术面倾向，并说明核心依据（不超过 150 字）。

请用中文回答，语言简洁专业，直接输出分析文本，不要包含 JSON 格式或 Markdown 标记。
"""
        try:
            from src.agents.agent_config import get_deepseek_llm as _get_llm
            _llm = _get_llm()
            result = _llm.invoke(prompt)
            return f"{stock_code} 技术面分析:\n{result.content.strip()}"
        except Exception as e:
            logger.error(f"技术面子分析失败 {stock_code}: {e}")
            return f"技术面分析暂时不可用: {e}"

    @register
    def get_stocks_by_concepts(concepts: str) -> str:
        """根据一个或多个模糊概念/板块关键词，返回精准的「板块-股票代码-股票名称」列表，每个板块取最近成交量最高的前3只。
        适用场景：博主提到模糊概念如"AI算力"、"新能源汽车"，需要找到对应具体股票时调用。
        concepts: 逗号分隔的概念关键词，如 'AI算力,新能源' 或 '半导体'
        """
        concept_list = [c.strip() for c in concepts.split(",") if c.strip()]
        if not concept_list:
            return "请提供至少一个概念关键词"
        try:
            with get_db_session() as session:
                rows = _sector_mapper.get_top_stocks_by_concepts(session, concept_list, top_n=3)
        except Exception as e:
            return f"查询失败: {e}"

        if not rows:
            return f"未找到与 [{concepts}] 匹配的板块"

        # 按板块分组输出
        sector_map: dict = {}
        for row in rows:
            sector_map.setdefault(row["sector_name"], []).append(
                f"{row['stock_code']} {row['stock_name']}"
            )

        lines = [
            f"板块：{sname} | " + "、".join(stocks)
            for sname, stocks in sector_map.items()
        ]
        return "\n".join(lines)

   # if quant_scheduler:
       # @register
        def run_quant_analysis(stock_code: str) -> str:
            """对数据库中尚无记录的股票立即执行一次量化计算，并将结果写入数据库。
            适用场景：博主提到某只股票，但 get_stock_db_analysis 返回无记录时调用。
            stock_code: A股股票代码，如 '600036'、'000001'
            """
            try:
                logger.info(f"🔢 触发量化计算: {stock_code}")
                quant_scheduler.run_single_stock(stock_code)
                results = db.get_recent_analysis(stock_code, limit=1)
                if results:
                    r = results[0]
                    return (f"{stock_code} 量化计算完成: 信号={r.get('signall','未知')} "
                            f"技术评分={r.get('tech_score','')} 风险={r.get('risk_level','')}")
                return f"{stock_code} 量化计算已执行，但暂无结果（可能数据不足）"
            except Exception as e:
                return f"量化计算失败: {e}"

    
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


def _keep_if_set(existing: str, new: str) -> str:
    """章节 reducer：已有内容则保留，新内容非空才覆盖。"""
    return new if new else existing


class _AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    section_1: Annotated[str, _keep_if_set]  # 一、核心观点
    section_2: Annotated[str, _keep_if_set]  # 二、观点细分
    section_3: Annotated[str, _keep_if_set]  # 三、市场情况
    section_4: Annotated[str, _keep_if_set]  # 四、操作建议


def _extract_sections(text: str) -> dict:
    """从 LLM 输出中提取四个章节内容，返回 {section_1..4: str}。"""
    markers = ["一、", "二、", "三、", "四、"]
    result = {f"section_{i+1}": "" for i in range(4)}
    for i, marker in enumerate(markers):
        start = text.find(marker)
        if start == -1:
            continue
        next_marker = markers[i + 1] if i + 1 < len(markers) else None
        end = text.find(next_marker, start) if next_marker else -1
        result[f"section_{i+1}"] = (text[start:end] if end != -1 else text[start:]).strip()
    return result


def _build_graph(llm, tools: list):
    """构建 ReAct 循环图：agent_node ↔ tool_node，直到无工具调用为止。"""
    llm_with_tools = llm.bind_tools(tools)
    tool_node = ToolNode(tools)

    def agent_node(state: _AgentState):
        messages = state["messages"]
        if not any(isinstance(m, SystemMessage) for m in messages):
            messages = [SystemMessage(content=SYSTEM_PROMPT)] + messages

        # 第二轮起（已有工具调用历史），压缩初始博文原文，只保留观点摘要
        if any(isinstance(m, ToolMessage) for m in messages):
            trimmed = []
            for msg in messages:
                if (
                    not isinstance(msg, SystemMessage)
                    and not isinstance(msg, ToolMessage)
                    and not getattr(msg, "tool_calls", None)
                    and hasattr(msg, "content")
                    and "发布的内容如下" in (msg.content or "")
                ):
                    content = msg.content
                    opinion_marker = "【AI预提取观点摘要】"
                    header = content[:content.index("发布的内容如下")].strip()
                    if opinion_marker in content:
                        opinion_part = content[content.index(opinion_marker):]
                        new_content = f"{header}（原文已省略）\n\n{opinion_part}"
                    else:
                        new_content = f"{header}（原文已省略，无观点摘要）"
                    trimmed.append(msg.__class__(content=new_content))
                else:
                    trimmed.append(msg)
            messages = trimmed

        # 统计已调用过的工具（name + args 组合）
        called = set()
        for msg in messages:
            for tc in getattr(msg, "tool_calls", None) or []:
                key = (tc["name"], str(tc.get("args", {})))
                called.add(key)

        logger.info(f"🧠 LLM 调用中，当前消息轮数: {len(messages)}")
        response = llm_with_tools.invoke(messages)
        tool_calls = getattr(response, "tool_calls", None)

        # 过滤掉重复工具调用，注入提示替换
        if tool_calls:
            dup_names = [tc["name"] for tc in tool_calls
                         if (tc["name"], str(tc.get("args", {}))) in called]
            if dup_names:
                logger.warning(f"⚠️ 检测到重复工具调用: {dup_names}，注入提示阻止")
                from langchain_core.messages import HumanMessage
                messages = messages + [
                    HumanMessage(content=(
                        f"注意：工具 {dup_names} 已经调用过相同参数，结果已在上文中。"
                        f"请直接基于已有数据生成最终分析报告，不要重复调用工具。"
                    ))
                ]
                response = llm_with_tools.invoke(messages)
                tool_calls = getattr(response, "tool_calls", None)

        if tool_calls:
            logger.info(f"🔧 LLM 决定调用工具: {[t['name'] for t in tool_calls]}")
        else:
            logger.info("✅ LLM 生成最终回答，准备结束")

        # 解析本轮输出中的章节内容，写入 State
        content = getattr(response, "content", "") or ""
        sections = _extract_sections(content)
        for k, v in sections.items():
            if v:
                logger.info(f"📝 捕获章节 {k}: {v[:40]}...")
        return {"messages": [response], **sections}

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

    def __init__(self, db: MySQLDatabase, llm=None, quant_scheduler=None):
        self.db = db
        _llm =  get_deepseek_llm()
        tools = _build_tools(db, quant_scheduler)
        self._graph = _build_graph(_llm, tools)

    @staticmethod
    def _missing_sections(text: str) -> List[int]:
        """检查报告中缺失的章节（1~4），支持阿拉伯数字和中文序号。"""
        chinese = ["一", "二", "三", "四"]
        missing = []
        for i in range(1, 5):
            cn = chinese[i - 1]
            patterns = [
                rf'(?m)^\s*{i}[\.．、\s]',        # 1. 1、
                rf'(?m)#{1,3}\s*{i}[\.．、\s]',    # ## 1.
                rf'(?m)^\s*{cn}[、\s]',            # 一、
                rf'(?m)#{1,3}\s*{cn}[、\s]',       # ## 一、
            ]
            if not any(re.search(p, text) for p in patterns):
                missing.append(i)
        return missing

    def analyze_post(self, content: str, blogger_name: str, opinion_summary: str = "") -> str:
        """对单篇博文执行 ReAct 分析，返回操作指南文本。"""
        opinion_block = (
            f"\n\n【AI预提取观点摘要】\n{opinion_summary}\n\n请以上述观点摘要为分析起点，结合原文进行深入研判。"
            if opinion_summary and opinion_summary != "暂无明确投资观点"
            else ""
        )
        user_msg = f"博主「{blogger_name}」发布的内容如下：\n\n{content}{opinion_block}"
        try:
            result = self._graph.invoke({
                "messages": [("user", user_msg)],
                "section_1": "", "section_2": "", "section_3": "", "section_4": "",
            })

            # 优先从 State 章节字段拼接，确保每章独立完整
            sections = [result.get(f"section_{i}", "") for i in range(1, 5)]
            combined = "\n\n".join(s for s in sections if s)

            # 兜底：State 章节为空则退回消息拼接
            if not combined:
                messages = result.get("messages", [])
                combined = "\n\n".join(
                    msg.content.strip() for msg in messages
                    if hasattr(msg, "content") and msg.content
                    and not isinstance(msg, ToolMessage)
                )

            # 检查缺失章节，补一轮
            missing = self._missing_sections(combined)
            if missing:
                logger.warning(f"博文[{blogger_name}] 报告缺失章节 {missing}，补全中...")
                missing_str = "、".join(
                    ["一", "二", "三", "四"][i - 1] for i in missing
                )
                patch_result = self._graph.invoke({
                    "messages": [
                        ("user", user_msg),
                        ("assistant", combined),
                        ("user", f"你的回答缺少「{missing_str}」章节，请补充完整，不要重复已有内容。"),
                    ],
                    "section_1": "", "section_2": "", "section_3": "", "section_4": "",
                })
                patch_sections = [patch_result.get(f"section_{i}", "") for i in missing]
                combined = combined + "\n\n" + "\n\n".join(s for s in patch_sections if s)

            logger.info(f"博文[{blogger_name}] 最终报告长度: {len(combined)} 字")
            return combined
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
            ai_content = self.analyze_post(
                post["content"],
                post["blogger_name"],
                opinion_summary=post.get("opinion_summary", ""),
            )
            results.append({**post, "ai_content": ai_content})
        return results
