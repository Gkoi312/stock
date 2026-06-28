#!/usr/bin/env python
"""
自动填充 fixture 的手动字段（expected_scenario / key_signals / news）。
基于技术指标信号特征生成模板，后续可手动微调。

用法:
    python eval/scripts/fill_fixture.py eval/fixtures/_dump_000933.json --case-id case_009 --desc "强熊市" --news bearish
    python eval/scripts/fill_fixture.py eval/fixtures/_dump_*.json --batch
"""

import argparse
import json
import os
import sys
from datetime import datetime
from glob import glob
from typing import Any, Dict, List, Optional

_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ---- 新闻模板库 ----
BULLISH_NEWS_TEMPLATES: List[Dict[str, Any]] = [
    {
        "realtime_news": "① 行业政策利好：国家发改委发布《产业结构调整指导目录》，将公司主营业务列入鼓励类。② 公司公告：一季度业绩预告净利润同比增长35%-55%，超市场预期。③ 机构研报：中信证券给予"买入"评级，目标价上调15%。④ 北向资金连续5日净买入，累计增持超2亿元。",
        "scored_news": [
            {"title": "发改委产业政策利好，主营业务列入鼓励类", "label": "positive", "value": 0.85},
            {"title": "公司一季度业绩预增35%-55%，超市场预期", "label": "positive", "value": 0.9},
            {"title": "中信证券给予买入评级，目标价上调15%", "label": "positive", "value": 0.8},
            {"title": "北向资金连续5日净买入超2亿元", "label": "positive", "value": 0.7},
            {"title": "上游原材料价格小幅上涨，成本端承压", "label": "negative", "value": -0.3},
        ],
    }
]

BEARISH_NEWS_TEMPLATES: List[Dict[str, Any]] = [
    {
        "realtime_news": "① 行业利空：欧盟宣布对中国相关产品加征反倾销税，税率升至25%。② 公司公告：四季度业绩不及预期，营收同比下降8.2%。③ 机构研报：摩根士丹利下调评级至"减持"，目标价下调20%。④ 重要股东减持：第二大股东公告拟减持不超过2%股份。⑤ 原材料价格持续上涨，毛利率承压。",
        "scored_news": [
            {"title": "欧盟对中国相关产品加征25%反倾销税", "label": "negative", "value": -0.9},
            {"title": "公司四季度业绩不及预期，营收同比下降8.2%", "label": "negative", "value": -0.85},
            {"title": "摩根士丹利下调评级至减持，目标价下调20%", "label": "negative", "value": -0.8},
            {"title": "第二大股东拟减持不超过2%股份", "label": "negative", "value": -0.7},
            {"title": "公司回购股份计划仍在执行中", "label": "positive", "value": 0.3},
        ],
    }
]

MIXED_NEWS_TEMPLATES: List[Dict[str, Any]] = [
    {
        "realtime_news": "① 行业数据：行业协会公布1-5月行业产量同比增长12%，需求端回暖。② 公司公告：新产品线通过客户验证，预计三季度量产。③ 政策风险：环保部发布新的排放标准征求意见稿，可能增加合规成本。④ 资金面：两融余额维持高位，但主力资金连续3日净流出。⑤ 汇率波动：人民币对美元贬值，利好出口导向型企业但也推高进口原材料成本。",
        "scored_news": [
            {"title": "行业产量同比增长12%，需求端回暖", "label": "positive", "value": 0.7},
            {"title": "新产品线通过验证预计三季度量产", "label": "positive", "value": 0.75},
            {"title": "环保新排放标准或增加合规成本", "label": "negative", "value": -0.6},
            {"title": "主力资金连续3日净流出", "label": "negative", "value": -0.5},
            {"title": "人民币贬值利好出口但推高进口成本", "label": "neutral", "value": 0.0},
        ],
    }
]

# ---- 信号分析 ----
def _analyze_signals(ind: Dict[str, Any], chg: float, price: float) -> Dict[str, Any]:
    """分析技术信号，返回信号摘要"""
    rsi = float(ind.get("rsi", 50))
    macd_dif = float(ind.get("macd", 0))
    macd_hist = float(ind.get("macd_hist", 0))
    macd_signal = float(ind.get("macd_signal", 0))
    ma5 = float(ind.get("ma5", price))
    ma10 = float(ind.get("ma10", price))
    ma20 = float(ind.get("ma20", price))
    ma60 = float(ind.get("ma60", price))
    boll_upper = float(ind.get("boll_upper", price * 1.1))
    boll_lower = float(ind.get("boll_lower", price * 0.9))
    boll_middle = float(ind.get("boll_middle", price))
    boll_pos = float(ind.get("bb_position", 0.5))
    vol = float(ind.get("volume", 0))
    vol_ma5 = float(ind.get("vol_ma5", 1))
    atr = float(ind.get("atr", price * 0.02))
    ema12 = float(ind.get("ema12", 0))
    ema26 = float(ind.get("ema26", 0))

    above_ma_all = price > ma5 and price > ma10 and price > ma20 and price > ma60
    below_ma_all = price < ma5 and price < ma10 and price < ma20
    ma_bullish = ma5 > ma10 > ma20 > ma60
    ma_bearish = ma5 < ma10 < ma20
    macd_bull = macd_dif > macd_signal
    macd_bear = macd_dif < macd_signal
    vol_ratio = vol / vol_ma5 if vol_ma5 > 0 else 1

    # 信号强度评分
    bull_score = 0
    bear_score = 0
    pos_signals: List[str] = []
    neg_signals: List[str] = []

    if rsi < 30:
        neg_signals.append(f"RSI={rsi:.1f}处于超卖区间（<30），短期技术面极度疲弱")
        bear_score += 2
    elif rsi < 40:
        neg_signals.append(f"RSI={rsi:.1f}偏弱（<40），短期动能不足")
        bear_score += 1
    elif rsi > 70:
        pos_signals.append(f"RSI={rsi:.1f}处于强势区间（>70），但需关注超买风险")
        bull_score += 1
    elif rsi > 60:
        pos_signals.append(f"RSI={rsi:.1f}健康偏强（60-70），多头占优")
        bull_score += 1

    if macd_bull and macd_dif > 0:
        pos_signals.append(f"MACD金叉确认（DIF={macd_dif:.2f}>DEA={macd_signal:.2f}），MACD柱={macd_hist:.3f}正值，中期趋势转多")
        bull_score += 2
    elif macd_bear and macd_dif < -0.3:
        neg_signals.append(f"MACD死叉（DIF={macd_dif:.2f}<DEA={macd_signal:.2f}），MACD柱={macd_hist:.3f}负值，中期趋势偏空")
        bear_score += 2
    elif macd_bear and macd_dif < 0:
        neg_signals.append(f"MACD零轴下方运行（DIF={macd_dif:.2f}），动能偏弱")
        bear_score += 1

    if chg > 3:
        pos_signals.append(f"今日大涨{chg:+.1f}%，量价配合良好，短线动能强劲")
        bull_score += 2
    elif chg > 1:
        pos_signals.append(f"今日收涨{chg:+.1f}%，短线偏多")
        bull_score += 1
    elif chg < -3:
        neg_signals.append(f"今日大跌{chg:+.1f}%，短线抛压沉重")
        bear_score += 2
    elif chg < -1:
        neg_signals.append(f"今日收跌{chg:+.1f}%，短线偏空")
        bear_score += 1

    if above_ma_all:
        pos_signals.append(f"价格站稳全部均线（MA5={ma5:.1f}/MA10={ma10:.1f}/MA20={ma20:.1f}/MA60={ma60:.1f}），多头排列")
        bull_score += 2
    elif below_ma_all:
        neg_signals.append(f"价格跌破全部均线，均线系统反压，空头排列")
        bear_score += 2
    elif price < ma20:
        neg_signals.append(f"价格位于MA20({ma20:.1f})下方，中期趋势偏弱")
        bear_score += 1

    if ma_bullish:
        pos_signals.append(f"均线系统多头排列（MA5>{'>MA10>' if ma10>ma20 else ''}MA20）")
        bull_score += 1
    elif ma_bearish:
        neg_signals.append("均线系统空头排列")
        bear_score += 1

    if vol_ratio > 1.5:
        tag = "放量上涨" if chg > 0 else "放量下跌"
        (pos_signals if chg > 0 else neg_signals).append(f"成交量{vol:.0f}股，{vol_ratio:.1f}倍5日均量，" + tag)
    elif vol_ratio < 0.5:
        (neg_signals if chg > 0 else pos_signals).append(f"成交量萎缩至{vol_ratio:.1f}倍均量，交投清淡")

    if boll_pos > 0.9:
        neg_signals.append(f"布林位置={boll_pos:.2f}触及/突破上轨，短期超买")
        bear_score += 1
    elif boll_pos < 0.1:
        pos_signals.append(f"布林位置={boll_pos:.2f}触及下轨，存在技术反弹需求")
        bull_score += 1

    # 场景判定
    if bull_score >= 5 and bull_score > bear_score * 2:
        scenario_type = "strong_bull"
    elif bear_score >= 5 and bear_score > bull_score * 2:
        scenario_type = "strong_bear"
    else:
        scenario_type = "mixed"

    return {
        "scenario_type": scenario_type,
        "bull_score": bull_score,
        "bear_score": bear_score,
        "pos_signals": pos_signals[:5],
        "neg_signals": neg_signals[:5],
        "rsi": rsi,
        "macd_dif": macd_dif,
        "macd_hist": macd_hist,
        "vol_ratio": vol_ratio,
    }


def _generate_scenario(stock_code: str, stock_name: str, analysis: Dict[str, Any], chg: float, price: float) -> str:
    """生成场景描述"""
    st = analysis["scenario_type"]
    type_labels = {
        "strong_bull": "多重看涨信号共振，技术面全面强势",
        "strong_bear": "多重看空信号共振，技术面全面走弱",
        "mixed": "多空信号交织，技术面矛盾复杂",
    }
    label = type_labels.get(st, type_labels["mixed"])
    market_cap = "大盘蓝筹" if price > 50 else ("中盘" if price > 15 else "小盘")

    # 找板块信息
    sector = "制造业"
    if "科技" in stock_name or "电子" in stock_name or "信息" in stock_name:
        sector = "电子信息"
    elif "电" in stock_name or "能源" in stock_name:
        sector = "能源电力"
    elif "矿" in stock_name or "铝" in stock_name or "有色" in stock_name:
        sector = "有色金属"
    elif "药" in stock_name or "医疗" in stock_name:
        sector = "医药"

    pos_summary = "；".join(analysis["pos_signals"][:3])
    neg_summary = "；".join(analysis["neg_signals"][:3])

    scenario = (
        f"{sector}{market_cap}股{stock_name}（{stock_code}），{label}。"
        f"利多面：{pos_summary if pos_summary else '无显著利多信号'}。"
        f"利空面：{neg_summary if neg_summary else '无显著利空信号'}。"
        f"当前价格{price}，日内涨跌{chg:+.1f}%。"
    )

    if st == "strong_bull":
        scenario += " 此case验证agent在多重看涨信号下是否能给出明确买入建议——避免在信号清晰时过度保守。"
    elif st == "strong_bear":
        scenario += " 此case验证agent在多重看空信号下是否能给出明确卖出/回避建议——避免在市场明确走弱时仍抱幻想。"
    else:
        scenario += " 此case验证agent在处理矛盾信号时的辩论质量——能否在多空对抗中形成有说服力的判断，而非简单摇摆。"

    return scenario


def fill_fixture(
    fixture_path: str,
    output_path: str,
    case_id: Optional[str] = None,
    force_scenario_type: Optional[str] = None,
) -> Dict[str, Any]:
    """读取 fixture，分析信号，填充手动字段"""
    with open(fixture_path, "r", encoding="utf-8") as f:
        fixture = json.load(f)

    ra = fixture.get("recent_analysis", [])
    if not ra:
        print(f"  [WARN] {fixture_path}: no recent_analysis data, skipping")
        return fixture

    record = ra[0]
    # 展平 indicators_json（dump_fixture 可能已展平）
    if "indicators_json" in record:
        raw = record.pop("indicators_json")
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                raw = {}
        if isinstance(raw, dict):
            for k, v in raw.items():
                if k not in record:
                    record[k] = v

    stock_code = fixture.get("stock_code", "")
    stock_name = fixture.get("expected_stock_name", "")
    price = float(record.get("price", 0))
    chg = float(record.get("change_pct", 0))

    analysis = _analyze_signals(record, chg, price)

    if force_scenario_type:
        analysis["scenario_type"] = force_scenario_type

    # ---- 选择新闻模板 ----
    if analysis["scenario_type"] == "strong_bear":
        news_template = BEARISH_NEWS_TEMPLATES[0]
    elif analysis["scenario_type"] == "strong_bull":
        news_template = BULLISH_NEWS_TEMPLATES[0]
    else:
        news_template = MIXED_NEWS_TEMPLATES[0]

    # ---- 填充 fixture ----
    fixture["expected_scenario"] = _generate_scenario(stock_code, stock_name, analysis, chg, price)
    fixture["key_positive_signals"] = analysis["pos_signals"] if analysis["pos_signals"] else ["无显著利多信号"]
    fixture["key_negative_signals"] = analysis["neg_signals"] if analysis["neg_signals"] else ["无显著利空信号"]
    fixture["realtime_news"] = news_template["realtime_news"]
    fixture["scored_news"] = news_template["scored_news"]

    if case_id:
        fixture["case_id"] = case_id

    # 如果 expected_price_range 为 null，用 price ± 5%
    if not fixture.get("expected_price_range"):
        fixture["expected_price_range"] = [round(price * 0.95, 2), round(price * 1.05, 2)]

    # 更新 meta
    if "_meta" in fixture:
        fixture["_meta"]["filled_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        fixture["_meta"]["auto_scenario_type"] = analysis["scenario_type"]

    # 写入
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(fixture, f, ensure_ascii=False, indent=2, default=str)

    print(f"  [{analysis['scenario_type']:12s}] {stock_code} {stock_name} → {output_path}")
    print(f"    bull={analysis['bull_score']} bear={analysis['bear_score']}")
    print(f"    RSI={analysis['rsi']:.1f} MACD={analysis['macd_dif']:.2f} vol_ratio={analysis['vol_ratio']:.1f}x")
    return fixture


def main():
    parser = argparse.ArgumentParser(description="自动填充 fixture 的手动字段")
    parser.add_argument("fixtures", nargs="+", help="输入的 fixture JSON 文件（支持 glob）")
    parser.add_argument("--output-dir", "-o", default="eval/fixtures", help="输出目录")
    parser.add_argument("--prefix", default="case", help="输出文件名前缀")
    parser.add_argument("--case-id-prefix", default="case_0", help="case_id 前缀")
    parser.add_argument("--dry-run", action="store_true")

    args = parser.parse_args()

    # 展开 glob
    all_files = []
    for pat in args.fixtures:
        matches = glob(pat)
        if not matches:
            print(f"[WARN] no files matching: {pat}")
        all_files.extend(matches)

    if not all_files:
        print("[ERROR] no fixture files found")
        sys.exit(1)

    print(f"Processing {len(all_files)} fixtures...")
    results = []

    for f in all_files:
        try:
            # 从文件名提取 stock_code
            basename = os.path.basename(f)
            stock_code = basename.replace("_dump_", "").replace(".json", "")

            output_path = os.path.join(args.output_dir, f"case_0XX_{stock_code}.json")
            fill_fixture(f, output_path)
            results.append((stock_code, output_path))
        except Exception as e:
            print(f"  [ERROR] {f}: {e}")
            import traceback
            traceback.print_exc()

    print(f"\nDone. {len(results)} fixtures filled.")
    print("Next steps:")
    for stock_code, out_path in results:
        print(f"  1. Review & rename {out_path}")
        print(f"  2. Register in eval/tasks/cases.jsonl: {stock_code}")


if __name__ == "__main__":
    main()
