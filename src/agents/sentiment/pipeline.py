"""
新闻情感分析 Pipeline

流程：
  hot_news 记录
    → FinBERT-tone-chinese 情感分析（positive/negative/neutral + score）
    → LLM 事件抽取（event_type + entities + 概念关键词）
    → LLM 语义匹配板块（复用 SectorMapper + DeepSeek）
    → 写入 news_sentiment_analysis + news_sentiment_sector
"""
import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ---------- 懒加载 FinBERT，避免未安装时影响整体启动 ----------

_finbert = None


def _finbert_model():
    global _finbert
    if _finbert is None:
        try:
            from transformers import pipeline
            _finbert = pipeline(
                "text-classification",
                model="yiyanghkust/finbert-tone-chinese",
                top_k=None,
            )
            logger.info("FinBERT-tone-chinese 加载完成")
        except Exception as e:
            logger.error(f"FinBERT 加载失败: {e}")
            raise
    return _finbert


# ---------- 情感分析 ----------

def _run_sentiment(text: str) -> dict:
    """返回 {label, score, value}，使用 FinBERT-tone-chinese softmax 概率分数"""
    model = _finbert_model()
    results = model(text[:512])  # BERT 最大 512 token
    scores = {item["label"].lower(): item["score"] for item in results[0]}  # results 是 [[{...}]]

    positive = scores.get("positive", 0.0)
    negative = scores.get("negative", 0.0)
    neutral  = scores.get("neutral",  0.0)

    label = max(scores, key=scores.get)
    score = scores[label]
    value = round(positive - negative, 4)

    return {
        "label": label,
        "score": round(score, 4),
        "value": value,
        "positive_prob": round(positive, 4),
        "negative_prob": round(negative, 4),
        "neutral_prob":  round(neutral,  4),
    }


# ---------- LLM 事件抽取（替换 UIE）----------

def _run_uie(title: str, content: str) -> dict:
    """用 DeepSeek 抽取事件类型、相关实体、概念关键词"""
    from src.agents.agent_config import get_deepseek_v4_flash_1m_llm_no_thinking

    llm = get_deepseek_v4_flash_1m_llm_no_thinking()
    prompt = f"""从以下A股金融新闻中抽取结构化信息，只返回JSON，不要其他文字：

标题：{title}
内容：{(content or '')[:300]}

{{
  "event_type": "事件类型（如政策收紧/业绩爆雷/涨停/并购/融资等，无则null）",
  "companies": ["相关公司列表"],
  "industries": ["相关行业列表"],
  "price_change": ["涨跌情况描述"]
}}"""

    try:
        resp = llm.invoke(prompt)
        text = resp.content.strip().strip("```json").strip("```").strip()
        raw = json.loads(text)
    except Exception as e:
        logger.warning(f"LLM 事件抽取失败: {e}")
        return {"event_type": None, "entities": {}, "concepts": []}

    entities = {}
    if raw.get("companies"):
        entities["相关公司"] = raw["companies"]
    if raw.get("industries"):
        entities["相关行业"] = raw["industries"]
    if raw.get("price_change"):
        entities["涨跌情况"] = raw["price_change"]

    concepts = raw.get("industries", [])
    if raw.get("event_type"):
        concepts.append(raw["event_type"])

    return {
        "event_type": raw.get("event_type"),
        "entities": entities,
        "concepts": concepts,
    }


# ---------- 板块匹配 ----------

def _match_sectors(concepts: list, session) -> list:
    if not concepts:
        return []

    from src.db.mappers.sector_mapper import SectorMapper
    from src.agents.agent_config import get_deepseek_v4_llm_no_thinking

    mapper = SectorMapper()
    all_sector_names = mapper.get_all_sector_names(session)
    if not all_sector_names:
        return []

    concepts_str = "、".join(concepts)
    llm = get_deepseek_v4_llm_no_thinking()
    prompt = f"""你是A股板块分类专家。根据用户输入的概念关键词，从下列板块名称中找出语义相关的板块。

用户输入概念：{concepts_str}

全量板块列表（共{len(all_sector_names)}个）：
{chr(10).join(all_sector_names)}

要求：
- 只返回板块名称，每行一个，不要编号和解释
- 语义相关即可，不要求完全匹配，如"煤矿"匹配"煤炭"、"焦煤"
- 最多返回5个最相关的板块
- 若无相关板块，返回空"""

    resp = llm.invoke(prompt)
    sector_name_set = set(all_sector_names)
    matched_names = [
        line.strip()
        for line in resp.content.strip().splitlines()
        if line.strip() and line.strip() in sector_name_set
    ]

    if not matched_names:
        return []

    from src.db.models.sector import Sector
    rows = (
        session.query(Sector.sector_num, Sector.sector_name)
        .filter(Sector.sector_name.in_(matched_names))
        .all()
    )
    return [{"sector_num": r.sector_num, "sector_name": r.sector_name} for r in rows]


# ---------- 影响等级估算 ----------

def _estimate_impact(sentiment_score: float, concepts: list, event_type: Optional[str]) -> int:
    level = 1
    if sentiment_score >= 0.9:
        level += 1
    if len(concepts) >= 2:
        level += 1
    high_impact_events = {"事故", "停产", "跌停", "涨停", "政策", "业绩"}
    if event_type and any(kw in event_type for kw in high_impact_events):
        level += 1
    if len(concepts) >= 3:
        level += 1
    return min(level, 5)


# ---------- 纯分析（不入库）----------

def analyze_text(title: str, content: Optional[str] = None) -> dict:
    """
    对单条新闻做情感分析 + 事件抽取，不写入数据库。
    返回：{label, score, value, positive_prob, negative_prob, neutral_prob,
           event_type, entities, concepts}
    """
    text = f"{title} {content or ''}".strip()
    senti = _run_sentiment(text)
    uie = _run_uie(title, content)
    return {**senti, **uie}


# ---------- 主入口 ----------

def analyze_and_save(news_id: int, title: str, content: Optional[str], session) -> bool:
    from src.db.mappers.sentiment_mapper import SentimentMapper
    from src.db.models.market import NewsSentimentAnalysis, NewsSentimentSector

    mapper = SentimentMapper()

    if mapper.get_by_news_id(session, news_id):
        return False

    text = f"{title} {content or ''}".strip()

    try:
        senti = _run_sentiment(text)
        uie_result = _run_uie(title, content)
        sectors = _match_sectors(uie_result["concepts"], session)
        impact = _estimate_impact(senti["score"], uie_result["concepts"], uie_result["event_type"])

        analysis = NewsSentimentAnalysis(
            news_id=news_id,
            sentiment_label=senti["label"],
            sentiment_score=senti["score"],
            sentiment_value=senti["value"],
            event_type=uie_result["event_type"],
            event_entities=uie_result["entities"] or None,
            impact_level=impact,
            model_version="finbert-tone-chinese+deepseek-v4-flash",
        )
        mapper.insert_analysis(session, analysis)

        if sectors:
            links = [
                NewsSentimentSector(
                    sentiment_id=analysis.id,
                    sector_num=s["sector_num"],
                    sector_name=s["sector_name"],
                    relevance=None,
                )
                for s in sectors
            ]
            mapper.insert_sector_links(session, links)

        return True

    except Exception as e:
        logger.error(f"analyze_and_save 失败 news_id={news_id}: {e}")
        return False


def run_batch(limit: int = 50) -> dict:
    from src.db.engine import get_db_session
    from src.db.mappers.sentiment_mapper import SentimentMapper

    mapper = SentimentMapper()
    stats = {"total": 0, "success": 0, "skipped": 0}

    with get_db_session() as session:
        news_list = mapper.get_unprocessed_news(session, limit=limit)
        stats["total"] = len(news_list)

        for news in news_list:
            ok = analyze_and_save(news.id, news.title, news.content, session)
            if ok:
                stats["success"] += 1
            else:
                stats["skipped"] += 1

    logger.info(f"情感分析批次完成: {stats}")
    return stats
