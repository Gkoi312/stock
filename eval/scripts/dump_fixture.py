#!/usr/bin/env python
"""
从 MySQL 数据库采样真实数据，生成 eval fixture JSON 模板。

用法:
    python eval/scripts/dump_fixture.py --stock 600519 --name "贵州茅台"
    python eval/scripts/dump_fixture.py --stock 000063 --name "中兴通讯" --dry-run
    python eval/scripts/dump_fixture.py --stock 300760 --name "迈瑞医疗" \
        --output eval/fixtures/case_006_medical.json

生成的文件是一个模板，你需要手动补充以下字段：
    - expected_scenario: 场景描述
    - key_positive_signals / key_negative_signals: 关键多空信号
    - expected_price_range: 预期价格区间 [low, high]
    - realtime_news / scored_news: 新闻数据（来自外部 API，MySQL 中无此数据）
    - case_id / description: 用例元信息
"""

import argparse
import json
import os
import sys
from datetime import date, datetime
from typing import Any, Dict, List, Optional

_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)


# analysis_results 表的列名 -> fixture recent_analysis 字段名
_ANALYSIS_FIELD_MAP: Dict[str, str] = {
    "timestamp": "calc_date",
    "signall": "signal_type",
    "signal_strength": "signal_strength",
    "price": "price",
    "tech_score": "tech_score",
    "risk_level": "risk_level",
    "trade_signal": "trade_signal",
    "ma5": "ma5",
    "ma10": "ma10",
    "ma20": "ma20",
    "ma60": "ma60",
    "rsi": "rsi",
    "macd": "macd",
    "boll_upper": "boll_upper",
    "boll_middle": "boll_middle",
    "boll_lower": "boll_lower",
    "atr": "atr",
    "volume_ma5": "volume_ma5",
    "volume": "volume_ma5",
}

# 历史指标字段（DB 列名与 fixture 一致，无需映射）
_HISTORY_FIELDS = [
    "calc_date", "open", "high", "low", "close", "volume",
    "ma5", "ma10", "ma20", "ma60", "rsi", "macd",
    "boll_upper", "boll_middle", "boll_lower", "atr",
]


def _serialize_val(val: Any) -> Any:
    """将 DB 返回值转为 JSON 可序列化的类型"""
    if isinstance(val, (datetime, date)):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    return val


def _map_row(row: Dict[str, Any], field_map: Dict[str, str]) -> Dict[str, Any]:
    """将 DB 行字段名映射为 fixture 格式，未映射的字段也保留"""
    mapped: Dict[str, Any] = {}
    for db_field, fixture_field in field_map.items():
        if db_field in row:
            mapped[fixture_field] = _serialize_val(row[db_field])
    for key, val in row.items():
        if key not in field_map and key not in mapped:
            mapped[key] = _serialize_val(val)
    return mapped


def _flatten_indicators_json(record: Dict[str, Any]) -> Dict[str, Any]:
    """解析 indicators_json 字段并展开到 record 顶层，然后移除原始 JSON 字符串"""
    raw = record.pop("indicators_json", None)
    if not raw:
        return record
    if isinstance(raw, dict):
        for k, v in raw.items():
            if k not in record:
                record[k] = v
        return record
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            for k, v in parsed.items():
                if k not in record:
                    record[k] = v
        except (json.JSONDecodeError, TypeError):
            pass
    return record


def dump_fixture(
    stock_code: str,
    stock_name: str,
    analysis_limit: int = 1,
    history_days: int = 30,
) -> Dict[str, Any]:
    """从 MySQL 导出单个股票的 fixture 数据"""
    from config.mysql_config import MYSQL_CONFIG
    from src.database import MySQLDatabase

    db = MySQLDatabase(MYSQL_CONFIG)

    # 1. 板块信息
    sectors = db.get_sectors_by_stock(stock_code)
    if sectors:
        target_code = sectors[0].get("sector_code", "") or sectors[0].get("sector_name", "")
    else:
        target_code = ""

    # 2. 最近分析结果
    try:
        raw_recent = db.get_recent_analysis(stock_code, limit=analysis_limit)
    except Exception as e:
        print(f"  [WARN] get_recent_analysis failed: {e}")
        raw_recent = []

    recent_analysis = [
        _flatten_indicators_json(_map_row(r, _ANALYSIS_FIELD_MAP))
        for r in (raw_recent or [])
    ]

    # 3. 历史技术指标
    try:
        raw_history = db.get_stock_indicators_history_list(stock_code, days=history_days)
    except Exception as e:
        print(f"  [WARN] get_stock_indicators_history_list failed: {e}")
        raw_history = []

    history_records = [
        _map_row(r, dict(zip(_HISTORY_FIELDS, _HISTORY_FIELDS)))
        for r in (raw_history or [])
    ]

    # 4. 推断价格区间
    prices = []
    for r in recent_analysis:
        p = r.get("price")
        if p is not None:
            try:
                prices.append(float(p))
            except (ValueError, TypeError):
                pass
    if not prices and history_records:
        for r in history_records:
            p = r.get("close")
            if p is not None:
                try:
                    prices.append(float(p))
                except (ValueError, TypeError):
                    pass

    expected_price_range = None
    if prices:
        avg = sum(prices) / len(prices)
        expected_price_range = [round(avg * 0.95, 2), round(avg * 1.05, 2)]

    # 5. 组装 fixture
    fixture: Dict[str, Any] = {
        "_meta": {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source": "MySQL dump",
            "stock_code": stock_code,
            "stock_name": stock_name,
            "analysis_limit": analysis_limit,
            "history_days": history_days,
            "note": "realtime_news / scored_news / expected_scenario / key_signals 需手动填写",
        },
        "stock_code": stock_code,
        "expected_stock_name": stock_name,
        "target_code": target_code,
        "expected_scenario": "TODO: 描述场景",
        "key_positive_signals": ["TODO: 关键利多信号1", "TODO: 关键利多信号2"],
        "key_negative_signals": ["TODO: 关键利空信号1", "TODO: 关键利空信号2"],
        "expected_price_range": expected_price_range,
        "recent_analysis": recent_analysis,
        "history_records": history_records,
        "realtime_news": "TODO: 从新闻 API 获取或手动填写",
        "scored_news": [
            {"title": "TODO: 新闻标题1", "label": "positive", "value": 0.8},
            {"title": "TODO: 新闻标题2", "label": "negative", "value": -0.7},
        ],
    }

    return fixture


def main():
    parser = argparse.ArgumentParser(
        description="从 MySQL 采样数据生成 eval fixture JSON",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python eval/scripts/dump_fixture.py --stock 600519 --name "贵州茅台"
  python eval/scripts/dump_fixture.py --stock 000063 --name "中兴通讯" --dry-run
  python eval/scripts/dump_fixture.py --stock 300760 --name "迈瑞医疗" \\
      --output eval/fixtures/case_006_medical.json
        """,
    )
    parser.add_argument("--stock", type=str, required=True, help="6 位 A 股代码")
    parser.add_argument("--name", type=str, required=True, help="股票名称")
    parser.add_argument("--days", type=int, default=1, help="analysis_results 取最近 N 条 (默认 1)")
    parser.add_argument("--history-days", type=int, default=30, help="技术指标历史天数 (默认 30)")
    parser.add_argument("--output", "-o", type=str, default=None, help="输出 JSON 路径")
    parser.add_argument("--dry-run", action="store_true", help="只打印到 stdout，不写文件")

    args = parser.parse_args()

    print(f"[dump_fixture] stock={args.stock}, name={args.name}")
    print(f"  analysis limit: {args.days}, history days: {args.history_days}")

    try:
        fixture = dump_fixture(
            stock_code=args.stock,
            stock_name=args.name,
            analysis_limit=args.days,
            history_days=args.history_days,
        )
    except Exception as e:
        print(f"[ERROR] dump failed: {e}")
        sys.exit(1)

    n_analysis = len(fixture["recent_analysis"])
    n_history = len(fixture["history_records"])
    print(f"[OK] recent_analysis: {n_analysis} rows, history_records: {n_history} rows")
    print(f"  target_code: {fixture['target_code'] or '(not found)'}")
    print(f"  price_range: {fixture['expected_price_range']}")

    if n_analysis == 0:
        print("[WARN] recent_analysis is empty -- check analysis_results table")
    if n_history == 0:
        print("[WARN] history_records is empty -- check technical_indicators table")

    json_str = json.dumps(fixture, ensure_ascii=False, indent=2, default=str)

    if args.dry_run:
        print("\n--- preview (first 80 lines) ---")
        lines = json_str.splitlines()
        for line in lines[:80]:
            print(line)
        if len(lines) > 80:
            print(f"... ({len(lines)} lines total, truncated)")
    elif args.output:
        out_path = os.path.abspath(args.output)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(json_str)
        print(f"[OK] written to: {out_path}")
    else:
        fixtures_dir = os.path.join(os.path.dirname(__file__), "..", "fixtures")
        os.makedirs(fixtures_dir, exist_ok=True)
        fname = f"_dump_{args.stock}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        out_path = os.path.join(fixtures_dir, fname)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(json_str)
        print(f"[OK] written to: {out_path}")

    print()
    print("Next steps (manual):")
    print("  1. Fill in expected_scenario")
    print("  2. Fill in key_positive_signals / key_negative_signals")
    print("  3. Fill in realtime_news and scored_news")
    print("  4. Adjust expected_price_range if needed")
    print("  5. Rename to case_<NN>_<desc>.json")
    print("  6. Register in eval/tasks/cases.jsonl")


if __name__ == "__main__":
    main()
