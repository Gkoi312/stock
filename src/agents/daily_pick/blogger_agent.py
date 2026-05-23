"""
Agent 3 - 博主荐股 Agent
从 blog_bullish_stocks 表取近3天记录，按出现频次排序，输出候选股列表。
"""
import logging
from collections import Counter
from datetime import date, timedelta
from typing import List

from .schemas import DailyPickState, StockCandidate

logger = logging.getLogger(__name__)


def blogger_pick_agent(state: DailyPickState) -> dict:
    logger.info("📝 [blogger_agent] 开始读取博主荐股...")
    try:
        from src.db.engine import get_db_session
        from src.db.mappers.bullish_mapper import BullishStockMapper

        mapper = BullishStockMapper()
        today = date.today()
        records = []

        with get_db_session() as session:
            for delta in range(3):
                target = today - timedelta(days=delta)
                records.extend(mapper.get_by_date(session, target))

        if not records:
            logger.info("📝 [blogger_agent] 近3天无博主荐股记录")
            return {"candidates": []}

        # 按 stock_code 统计出现次数，取频次最高的前8只
        counter: Counter = Counter()
        meta = {}
        for r in records:
            counter[r.stock_code] += 1
            if r.stock_code not in meta:
                meta[r.stock_code] = {
                    "name": r.stock_name,
                    "reasons": [],
                    "bloggers": set(),
                }
            if r.reason:
                meta[r.stock_code]["reasons"].append(r.reason)
            meta[r.stock_code]["bloggers"].add(r.blogger_name)

        candidates: List[StockCandidate] = []
        for code, cnt in counter.most_common(8):
            info = meta[code]
            bloggers_str = "、".join(list(info["bloggers"])[:3])
            reasons_str = "；".join(info["reasons"][:2]) if info["reasons"] else "无"
            signal = f"共{cnt}位博主推荐（{bloggers_str}），理由：{reasons_str}"
            candidates.append(StockCandidate(
                code=code,
                name=info["name"],
                source="blogger",
                signal=signal,
            ))

        logger.info(f"📝 [blogger_agent] 输出候选股 {len(candidates)} 只")
        return {"candidates": candidates}

    except Exception as e:
        logger.error(f"❌ [blogger_agent] 失败: {e}")
        return {"candidates": []}
