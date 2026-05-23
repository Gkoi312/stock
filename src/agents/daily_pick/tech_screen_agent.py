"""
Agent 2 - 技术面筛选 Agent
1. AnalysisMapper.get_top_by_score 筛出近期高评分买入信号股票
2. 对每只股票调用 technical_analyst_node 生成 AI 技术面结论
"""
import logging
from typing import List

from .schemas import DailyPickState, StockCandidate

logger = logging.getLogger(__name__)

_BUY_SIGNALS = ["BUY", "STRONG_BUY", "buy", "strong_buy"]


def _fetch_technical_view(stock_code: str, db) -> str:
    """拉取指标数据，调用 technical_analyst_node，返回 AI 技术面结论"""
    try:
        from src.agents.nodes.technical import technical_analyst_node

        stock_data = db.get_recent_analysis(stock_code, limit=3)
        history_records = db.get_stock_indicators_history_list(stock_code, days=30)

        mock_state = {
            "stock_data": stock_data,
            "history_records": history_records,
            "llm": None,
        }
        result = technical_analyst_node(mock_state)
        return result.get("technical_view", "")
    except Exception as e:
        logger.warning(f"[tech_agent] {stock_code} 技术面分析失败: {e}")
        return ""


def tech_screen_agent(state: DailyPickState) -> dict:
    logger.info("📈 [tech_agent] 开始筛选技术面信号...")
    try:
        from config.mysql_config import MYSQL_CONFIG
        from src.database import MySQLDatabase
        from src.db.engine import get_db_session
        from src.db.mappers.analysis_mapper import AnalysisMapper

        mapper = AnalysisMapper()
        db = MySQLDatabase(MYSQL_CONFIG)
        rows = []

        with get_db_session() as session:
            for sig in _BUY_SIGNALS:
                rows = mapper.get_top_by_score(session, limit=8, signal_filter=sig)
                if rows:
                    break

        if not rows:
            logger.info("📈 [tech_agent] 暂无买入信号数据")
            return {"candidates": []}

        # 去重，每只股票保留 tech_score 最高一条
        seen: dict = {}
        for r in rows:
            code = r.stock_code
            if code not in seen or (r.tech_score or 0) > (seen[code].tech_score or 0):
                seen[code] = r

        top5 = sorted(seen.values(), key=lambda x: float(x.tech_score or 0), reverse=True)[:5]

        candidates: List[StockCandidate] = []
        for r in top5:
            logger.info(f"📈 [tech_agent] 正在分析 {r.stock_name}（{r.stock_code}）...")
            technical_view = _fetch_technical_view(r.stock_code, db)
            signal = technical_view if technical_view else f"信号:{r.signal} 评分:{r.tech_score}"
            candidates.append(StockCandidate(
                code=r.stock_code,
                name=r.stock_name,
                source="tech",
                signal=signal[:200],
            ))

        logger.info(f"📈 [tech_agent] 输出候选股 {len(candidates)} 只")
        return {"candidates": candidates}

    except Exception as e:
        logger.error(f"❌ [tech_agent] 失败: {e}")
        return {"candidates": []}
