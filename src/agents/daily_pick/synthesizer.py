"""
主 Agent - 综合裁决
汇总三路候选股，LLM 选出最多5只，每只附≤15字推荐理由。
"""
import json
import logging
from typing import List

from .schemas import DailyPickState, FinalPick

logger = logging.getLogger(__name__)


def _extract_json_array(text: str) -> str:
    """从 LLM 输出中提取第一个完整的 JSON 数组"""
    # 去掉 ```json ... ``` 包裹
    if "```" in text:
        parts = text.split("```")
        for part in parts:
            part = part.strip()
            if part.startswith("json"):
                part = part[4:].strip()
            if part.startswith("["):
                text = part
                break

    # 找到第一个 [ 到匹配的 ]
    start = text.find("[")
    if start == -1:
        return text

    depth = 0
    for i, ch in enumerate(text[start:], start):
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]

    return text[start:]  # 未找到匹配的 ]，返回从 [ 开始的内容


def synthesizer_node(state: DailyPickState) -> dict:
    candidates = state.get("candidates", [])
    logger.info(f"🧠 [synthesizer] 收到候选股 {len(candidates)} 只，开始综合裁决...")

    if not candidates:
        logger.warning("🧠 [synthesizer] 三路均无候选股，输出空列表")
        return {"final_picks": []}

    # 格式化候选列表给 LLM
    candidates_text = "\n".join(
        f"- [{c['source']}] {c['name']}（{c['code']}）：{c['signal']}"
        for c in candidates
    )

    # 统计多路共振（同一股票出现在多个 source）
    from collections import Counter
    code_count = Counter(c["code"] for c in candidates)
    resonance_info = "、".join(
        f"{code}（{cnt}路共振）"
        for code, cnt in code_count.most_common()
        if cnt >= 2
    ) or "无"

    try:
        from src.agents.agent_config import get_deepseek_v4_llm_no_thinking
        llm = get_deepseek_v4_llm_no_thinking()

        prompt = f"""
你是A股投资组合经理，综合以下三路信号（新闻板块/技术面/博主荐股），选出今日最值得关注的股票。

【候选股列表】
{candidates_text}

【多路共振股票】{resonance_info}

选股原则：
1. 优先选多路共振的股票（同时被2路以上信号覆盖）
2. 最多选5只，同一板块不超过2只
3. 每只股票推荐理由不超过15字（如：光伏政策催化+量能放大、底部放量突破+博主推荐）

输出严格JSON数组，不要任何其他文字：
[{{"code":"000001","name":"平安银行","reason":"银行板块轮动+MACD金叉"}}]
"""
        response = llm.invoke(prompt)
        raw = response.content.strip()
        logger.info(f"[synthesizer] LLM 原始返回: {raw[:400]}")

        # 提取第一个 JSON 数组
        raw = _extract_json_array(raw)
        picks_data = json.loads(raw)
        final_picks: List[FinalPick] = [
            FinalPick(
                code=p["code"],
                name=p["name"],
                reason=p["reason"][:15],
            )
            for p in picks_data[:5]
        ]

        logger.info(f"🧠 [synthesizer] 最终荐股 {len(final_picks)} 只: {[p['name'] for p in final_picks]}")

        # 入库
        try:
            from datetime import date
            from src.db.engine import get_db_session
            from src.db.mappers.daily_pick_mapper import DailyPickMapper
            mapper = DailyPickMapper()
            with get_db_session() as session:
                mapper.save_picks(session, date.today(), [
                    {"stock_code": p["code"], "stock_name": p["name"], "reason": p["reason"], "sources": ""}
                    for p in final_picks
                ])
            logger.info("✅ 荐股结果已写入数据库")
        except Exception as e:
            logger.error(f"❌ 荐股入库失败: {e}")

        return {"final_picks": final_picks}

    except Exception as e:
        logger.error(f"❌ [synthesizer] 失败: {e}")
        return {"final_picks": []}
