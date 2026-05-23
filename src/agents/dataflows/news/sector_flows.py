# src/agents/dataflows/news/sector_flows.py
# 行业/概念板块资金流向 —— 用真实资金数据代替 LLM 猜测热点
import logging
import akshare as ak

logger = logging.getLogger(__name__)


def get_sector_fund_flows(top_n: int = 8) -> str:
    """
    拉取今日行业板块资金流向排名。
    返回格式化文本，供 LLM 与新闻交叉比对。
    失败时返回空字符串，不阻断主流程。
    """
    try:
        df = ak.stock_sector_fund_flow_rank(indicator="今日", sector_type="行业资金流向")

        # 统一列名（不同版本 akshare 列名可能略有差异）
        col_map = {}
        for col in df.columns:
            if "净额" in col:
                col_map[col] = "净额(亿)"
            elif "涨跌幅" in col:
                col_map[col] = "涨跌幅(%)"
            elif "名称" in col or col == "行业":
                col_map[col] = "板块"
        df = df.rename(columns=col_map)

        needed = [c for c in ["板块", "净额(亿)", "涨跌幅(%)"] if c in df.columns]
        df = df[needed].copy()

        if "净额(亿)" in df.columns:
            df["净额(亿)"] = df["净额(亿)"].apply(
                lambda x: round(float(x) / 1e8, 2) if abs(float(x)) > 1e6 else round(float(x), 2)
            )
            df = df.sort_values("净额(亿)", ascending=False)

        inflow  = df.head(top_n).to_string(index=False)
        outflow = df.tail(top_n).to_string(index=False)

        return (
            f"【行业资金净流入 TOP{top_n}（今日）】\n{inflow}\n\n"
            f"【行业资金净流出 TOP{top_n}（今日）】\n{outflow}"
        )

    except Exception as e:
        logger.warning(f"行业资金流向获取失败: {e}")
        return ""


def get_concept_movers(top_n: int = 5) -> str:
    """
    获取概念板块今日涨跌幅排行，辅助识别事件驱动型热点（如锂电、CPO）。
    """
    try:
        df = ak.stock_board_concept_name_em()
        needed = [c for c in df.columns if any(k in c for k in ["名称", "涨跌幅", "成交额"])]
        df = df[needed].copy()

        # 找涨跌幅列
        pct_col = next((c for c in df.columns if "涨跌幅" in c), None)
        if not pct_col:
            return ""

        df[pct_col] = df[pct_col].astype(float)
        df = df.sort_values(pct_col, ascending=False)

        gainers = df.head(top_n).to_string(index=False)
        losers  = df.tail(top_n).to_string(index=False)

        return (
            f"【概念板块今日涨幅 TOP{top_n}】\n{gainers}\n\n"
            f"【概念板块今日跌幅 TOP{top_n}】\n{losers}"
        )

    except Exception as e:
        logger.warning(f"概念板块数据获取失败: {e}")
        return ""
