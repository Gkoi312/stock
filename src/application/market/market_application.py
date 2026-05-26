import logging
from datetime import datetime
from typing import List, Dict, Optional

from src.infrastructure.market.mysql_repository import MarketIndexRepository

logger = logging.getLogger(__name__)

# (baostock代码, 展示代码, 展示名称)
WATCH_INDICES = [
    ("sh.000001", "sh000001", "上证指数"),
    ("sz.399001", "sz399001", "深证成指"),
    ("sz.399006", "sz399006", "创业板指"),
    ("sh.000688", "sh000688", "科创 50"),
]

_repo = MarketIndexRepository()


def _fetch_via_mcp() -> Optional[List[Dict]]:
    """用 MCP stock_zh_index_spot_em 工具拉指数，失败返回 None"""
    try:
        from src.infrastructure.mcp.client import get_mcp_tools
        tools = {t.name: t for t in get_mcp_tools()}
        tool = tools.get("stock_zh_index_spot_em")
        if not tool:
            return None
        result = tool.invoke({})
        import pandas as pd, json as _json
        if isinstance(result, str):
            df = pd.DataFrame(_json.loads(result))
        elif isinstance(result, list):
            df = pd.DataFrame(result)
        else:
            df = result
        # MCP 返回的列名和 akshare 一致，复用同一套解析
        watch_names = {"上证指数", "深证成指", "创业板指", "科创50"}
        name_map = {
            "上证指数": ("sh000001", "上证指数"),
            "深证成指": ("sz399001", "深证成指"),
            "创业板指": ("sz399006", "创业板指"),
            "科创50":   ("sh000688", "科创 50"),
        }
        name_col = "名称" if "名称" in df.columns else df.columns[1]
        rows = []
        for _, row in df.iterrows():
            name = str(row.get(name_col, "")).strip()
            if name not in watch_names:
                continue
            code, display_name = name_map[name]
            try:
                rows.append({
                    "index_code": code,
                    "index_name": display_name,
                    "current":    float(row.get("最新价", 0) or 0),
                    "change_val": float(row.get("涨跌额", 0) or 0),
                    "pct_change": float(row.get("涨跌幅", 0) or 0),
                    "volume":     int(float(row.get("成交量", 0) or 0)),
                    "amount":     float(row.get("成交额", 0) or 0),
                })
            except (ValueError, TypeError):
                continue
        return rows or None
    except Exception as e:
        logger.warning(f"MCP 指数数据获取失败，降级到 baostock: {e}")
        return None


def _fetch_via_tencent() -> Optional[List[Dict]]:
    """用腾讯实时行情 API 拉指数，失败返回 None"""
    import requests
    # sh000001=上证, sz399001=深证, sz399006=创业板, sh000688=科创50
    codes = "sh000001,sz399001,sz399006,sh000688"
    name_map = {
        "sh000001": "上证指数",
        "sz399001": "深证成指",
        "sz399006": "创业板指",
        "sh000688": "科创 50",
    }
    try:
        resp = requests.get(
            f"http://qt.gtimg.cn/q={codes}",
            headers={"Referer": "https://finance.qq.com/"},
            timeout=5,
        )
        resp.encoding = "gbk"
        rows = []
        for line in resp.text.strip().splitlines():
            # v_sh000001="1~上证指数~000001~3356.06~3340.68~..."
            if "~" not in line:
                continue
            parts = line.split('"')
            if len(parts) < 2:
                continue
            # 提取代码
            key_part = parts[0].split("_")[-1].rstrip("=")  # sh000001
            fields = parts[1].split("~")
            if len(fields) < 10:
                continue
            try:
                current    = float(fields[3])
                prev_close = float(fields[4])
                change_val = round(current - prev_close, 2)
                pct_change = round((current - prev_close) / prev_close * 100, 3) if prev_close else 0.0
                volume     = int(float(fields[6])) * 100 if fields[6] else 0   # 手 → 股
                amount     = float(fields[37]) * 10000 if len(fields) > 37 and fields[37] else 0.0
                rows.append({
                    "index_code": key_part,
                    "index_name": name_map.get(key_part, fields[2]),
                    "current":    current,
                    "change_val": change_val,
                    "pct_change": pct_change,
                    "volume":     volume,
                    "amount":     amount,
                })
            except (ValueError, TypeError, IndexError):
                continue
        return rows or None
    except Exception as e:
        logger.warning(f"腾讯实时指数获取失败，降级到 baostock: {e}")
        return None


def _fetch_via_baostock() -> Optional[List[Dict]]:
    """用 baostock 拉今日指数日线数据，失败返回 None"""
    import baostock as bs
    today = datetime.now().strftime("%Y-%m-%d")
    try:
        lg = bs.login()
        if lg.error_code != '0':
            logger.warning(f"baostock 登录失败: {lg.error_msg}")
            return None

        rows = []
        for bs_code, display_code, display_name in WATCH_INDICES:
            rs = bs.query_history_k_data_plus(
                bs_code,
                "date,close,preclose,volume,amount,pctChg",
                start_date=today,
                end_date=today,
                frequency="d",
            )
            data_list = []
            while rs.error_code == '0' and rs.next():
                data_list.append(rs.get_row_data())

            if not data_list:
                continue
            d = data_list[-1]
            try:
                close      = float(d[1]) if d[1] else 0.0
                preclose   = float(d[2]) if d[2] else 0.0
                volume     = int(float(d[3])) if d[3] else 0
                amount     = float(d[4]) if d[4] else 0.0
                pct_change = float(d[5]) if d[5] else 0.0
                rows.append({
                    "index_code": display_code,
                    "index_name": display_name,
                    "current":    close,
                    "change_val": round(close - preclose, 2),
                    "pct_change": round(pct_change, 3),
                    "volume":     volume,
                    "amount":     amount,
                })
            except (ValueError, TypeError):
                continue

        return rows or None
    except Exception as e:
        logger.error(f"baostock 指数数据获取失败: {e}")
        return None
    finally:
        try:
            bs.logout()
        except Exception:
            pass


def fetch_and_save_indices() -> int:
    """优先 MCP → 腾讯实时 → baostock，写库并返回条数"""
    rows = _fetch_via_mcp() or _fetch_via_tencent() or _fetch_via_baostock()
    if not rows:
        return 0
    return _repo.save_snapshot(rows)


def get_latest_indices() -> List[Dict]:
    """查库中最新快照，无数据时实时拉取"""
    rows = _repo.get_latest()
    if rows:
        return rows
    fetch_and_save_indices()
    return _repo.get_latest()
