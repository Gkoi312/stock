"""
每日荐股 LangGraph 主图
dispatcher → [news_agent, tech_agent, blogger_agent] 并行 → synthesizer
"""
import logging
from datetime import date

from langgraph.graph import StateGraph, END

from .schemas import DailyPickState
from .news_sector_agent import news_sector_agent
from .tech_screen_agent import tech_screen_agent
from .blogger_agent import blogger_pick_agent
from .synthesizer import synthesizer_node

logger = logging.getLogger(__name__)


def dispatcher_node(state: DailyPickState) -> dict:
    logger.info(f"🚀 [dispatcher] 启动每日荐股，日期：{state.get('date')}")
    return {}


def create_daily_pick_graph():
    wf = StateGraph(DailyPickState)

    wf.add_node("dispatcher",     dispatcher_node)
    wf.add_node("news_agent",     news_sector_agent)
    wf.add_node("tech_agent",     tech_screen_agent)
    wf.add_node("blogger_agent",  blogger_pick_agent)
    wf.add_node("synthesizer",    synthesizer_node)

    wf.set_entry_point("dispatcher")

    # fan-out：三路并行
    wf.add_edge("dispatcher",    "news_agent")
    wf.add_edge("dispatcher",    "tech_agent")
    wf.add_edge("dispatcher",    "blogger_agent")

    # fan-in：全部汇入 synthesizer
    wf.add_edge("news_agent",    "synthesizer")
    wf.add_edge("tech_agent",    "synthesizer")
    wf.add_edge("blogger_agent", "synthesizer")

    wf.add_edge("synthesizer", END)
    return wf.compile()


def run_daily_pick() -> list:
    """入口函数，返回 FinalPick 列表"""
    from config.mysql_config import MYSQL_CONFIG
    from src.db import init_engine
    init_engine(MYSQL_CONFIG)

    graph = create_daily_pick_graph()
    result = graph.invoke({
        "date": date.today().isoformat(),
        "candidates": [],
        "final_picks": [],
    })
    return result.get("final_picks", [])


if __name__ == "__main__":
    import os
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    picks = run_daily_pick()
    if picks:
        print("\n🎯 今日 AI 荐股：")
        for i, p in enumerate(picks, 1):
            print(f"  {i}. {p['name']}（{p['code']}）—— {p['reason']}")
    else:
        print("今日暂无推荐")
    os._exit(0)  # 强制退出，跳过 ThreadPoolExecutor 的 join 等待
