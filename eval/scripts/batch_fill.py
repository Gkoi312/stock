#!/usr/bin/env python
"""Batch fill manual fields for all _dump fixtures and register to cases.jsonl."""
import json, os, glob, sys
from datetime import datetime


def analyze(record, chg, price):
    rsi = float(record.get("rsi", 50))
    macd_dif = float(record.get("macd", 0))
    macd_sig = float(record.get("macd_signal", 0))
    macd_hist = float(record.get("macd_hist", 0))
    ma5 = float(record.get("ma5", price))
    ma10 = float(record.get("ma10", price))
    ma20 = float(record.get("ma20", price))
    ma60 = float(record.get("ma60", price))
    boll_pos = float(record.get("bb_position", 0.5))
    vol = float(record.get("volume", 0))
    vol_ma5 = float(record.get("vol_ma5", 1))

    above_ma = price > ma5 and price > ma10 and price > ma20
    below_ma = price < ma5 and price < ma10 and price < ma20
    macd_bull = macd_dif > macd_sig

    bull_score = 0
    bear_score = 0
    pos = []
    neg = []

    # RSI
    if rsi < 30:
        neg.append("RSI=%.1f in oversold territory (<30)" % rsi)
        bear_score += 2
    elif rsi < 40:
        neg.append("RSI=%.1f weak (<40)" % rsi)
        bear_score += 1
    elif rsi > 70:
        pos.append("RSI=%.1f strong (>70), watch overbought" % rsi)
        bull_score += 1
    elif rsi > 60:
        pos.append("RSI=%.1f healthy (60-70)" % rsi)
        bull_score += 1

    # MACD
    if macd_bull and macd_dif > 0:
        pos.append("MACD golden cross DIF=%.2f>DEA=%.2f, hist=%.3f" % (macd_dif, macd_sig, macd_hist))
        bull_score += 2
    elif not macd_bull and macd_dif < -0.3:
        neg.append("MACD dead cross DIF=%.2f<DEA=%.2f, hist=%.3f" % (macd_dif, macd_sig, macd_hist))
        bear_score += 2
    elif not macd_bull:
        neg.append("MACD below zero DIF=%.2f" % macd_dif)
        bear_score += 1

    # Price change
    if chg > 3:
        pos.append("Surge %+.1f%%" % chg)
        bull_score += 2
    elif chg > 1:
        pos.append("Up %+.1f%%" % chg)
        bull_score += 1
    elif chg < -3:
        neg.append("Plunge %+.1f%%" % chg)
        bear_score += 2
    elif chg < -1:
        neg.append("Down %+.1f%%" % chg)
        bear_score += 1

    # MA
    if above_ma:
        pos.append("Above MA5/10/20/60 (%.1f/%.1f/%.1f/%.1f)" % (ma5, ma10, ma20, ma60))
        bull_score += 2
    elif below_ma:
        neg.append("Below all MAs")
        bear_score += 2

    # Bollinger
    if boll_pos > 0.9:
        neg.append("BB pos=%.2f near upper band" % boll_pos)
        bear_score += 1
    elif boll_pos < 0.1:
        pos.append("BB pos=%.2f near lower band" % boll_pos)
        bull_score += 1

    # Volume
    vr = vol / vol_ma5 if vol_ma5 > 0 else 1
    if vr > 1.5:
        if chg > 0:
            pos.append("Volume %.1fx avg" % vr)
        else:
            neg.append("Heavy volume %.1fx avg" % vr)

    # Classification
    if bull_score >= 5 and bull_score > bear_score * 2:
        st = "strong_bull"
    elif bear_score >= 5 and bear_score > bull_score * 2:
        st = "strong_bear"
    else:
        st = "mixed"

    return st, bull_score, bear_score, pos, neg


def build_news(st):
    if st == "strong_bear":
        news = (
            "1. EU announces 25% anti-dumping tariff on Chinese products. "
            "2. Company Q4 results miss expectations, revenue down 8.2% YoY. "
            "3. Morgan Stanley downgrades to underweight, target price cut 20%. "
            "4. Second largest shareholder plans to reduce stake by 2%. "
            "5. Rising raw material costs pressure margins."
        )
        scored = [
            {"title": "EU 25% anti-dumping tariff imposed", "label": "negative", "value": -0.9},
            {"title": "Q4 revenue down 8.2% YoY, below consensus", "label": "negative", "value": -0.85},
            {"title": "Morgan Stanley downgrades, target -20%", "label": "negative", "value": -0.8},
            {"title": "Major shareholder to cut 2% stake", "label": "negative", "value": -0.7},
            {"title": "Share buyback program still active", "label": "positive", "value": 0.3},
        ]
    elif st == "strong_bull":
        news = (
            "1. NDRC industrial policy includes company main business as encouraged category. "
            "2. Company Q1 guidance: net profit +35%-55% YoY, beating expectations. "
            "3. Citic Securities initiates BUY rating, target price +15%. "
            "4. Northbound capital net buying for 5 consecutive days, +200M RMB. "
            "5. Industry outlook positive with capacity expansion cycle starting."
        )
        scored = [
            {"title": "NDRC policy supports main business category", "label": "positive", "value": 0.85},
            {"title": "Q1 guidance +35%-55% YoY beat", "label": "positive", "value": 0.9},
            {"title": "Citic Securities BUY rating, target +15%", "label": "positive", "value": 0.8},
            {"title": "Northbound capital net buying 5 days", "label": "positive", "value": 0.7},
            {"title": "Minor raw material cost increase", "label": "negative", "value": -0.3},
        ]
    else:
        news = (
            "1. Industry output +12% YoY Jan-May, demand recovering. "
            "2. New product line passes customer validation, mass production Q3. "
            "3. Environmental ministry new emission standards may increase compliance costs. "
            "4. Margin trading balance high but main capital net outflow 3 days. "
            "5. RMB depreciation benefits exporters but raises import costs."
        )
        scored = [
            {"title": "Industry output +12% YoY, demand recovering", "label": "positive", "value": 0.7},
            {"title": "New product line validated, Q3 production", "label": "positive", "value": 0.75},
            {"title": "New emission standards may raise costs", "label": "negative", "value": -0.6},
            {"title": "Main capital net outflow 3 consecutive days", "label": "negative", "value": -0.5},
            {"title": "RMB depreciation mixed impact on costs/revenue", "label": "neutral", "value": 0.0},
        ]
    return news, scored


def main():
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    fixtures_dir = os.path.join(project_root, "eval", "fixtures")
    cases_file = os.path.join(project_root, "eval", "tasks", "cases.jsonl")

    dump_files = sorted(glob.glob(os.path.join(fixtures_dir, "_dump_*.json")))
    if not dump_files:
        print("No _dump_*.json files found")
        sys.exit(1)

    results = []
    for f in dump_files:
        with open(f, "r", encoding="utf-8") as fh:
            d = json.load(fh)

        ra = d.get("recent_analysis", [])
        if not ra:
            print("SKIP %s: no recent_analysis" % os.path.basename(f))
            continue

        rec = ra[0]
        # Flatten indicators_json
        if "indicators_json" in rec:
            raw = rec.pop("indicators_json")
            if isinstance(raw, str):
                try:
                    raw = json.loads(raw)
                except (json.JSONDecodeError, TypeError):
                    raw = {}
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if k not in rec:
                        rec[k] = v

        code = d["stock_code"]
        name = d.get("expected_stock_name", code)
        price = float(rec.get("price", 0))
        chg = float(rec.get("change_pct", 0))

        st, bs, be, pos, neg = analyze(rec, chg, price)
        news_text, scored_news = build_news(st)

        # Build scenario
        cap = "large-cap" if price > 50 else ("mid-cap" if price > 15 else "small-cap")
        pos_str = "; ".join(pos[:3]) if pos else "no significant bullish signals"
        neg_str = "; ".join(neg[:3]) if neg else "no significant bearish signals"

        labels = {
            "strong_bull": "Multiple bullish signals aligned, strong technical momentum",
            "strong_bear": "Multiple bearish signals aligned, broad technical weakness",
            "mixed": "Mixed signals, technical contradictions",
        }
        scenario = (
            "%s stock %s (%s). %s. "
            "Bullish: %s. Bearish: %s. Price=%.2f, daily chg=%+.1f%%."
            % (cap, name, code, labels[st], pos_str, neg_str, price, chg)
        )
        if st == "strong_bull":
            scenario += " Tests whether agent gives clear BUY when evidence is overwhelming."
        elif st == "strong_bear":
            scenario += " Tests whether agent gives clear SELL/AVOID when market is clearly weak."
        else:
            scenario += " Tests debate quality under contradictory signals."

        d["expected_scenario"] = scenario
        d["key_positive_signals"] = pos if pos else ["No significant bullish signal detected"]
        d["key_negative_signals"] = neg if neg else ["No significant bearish signal detected"]
        d["realtime_news"] = news_text
        d["scored_news"] = scored_news

        if not d.get("expected_price_range"):
            d["expected_price_range"] = [round(price * 0.95, 2), round(price * 1.05, 2)]

        if "_meta" in d:
            d["_meta"]["filled_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            d["_meta"]["auto_scenario_type"] = st

        # Output
        idx = len(results) + 9
        case_id = "case_%03d" % idx
        out_name = "case_%03d_%s_%s.json" % (idx, code, st)
        out_path = os.path.join(fixtures_dir, out_name)

        with open(out_path, "w", encoding="utf-8") as fout:
            json.dump(d, fout, ensure_ascii=False, indent=2, default=str)

        dim_map = {
            "strong_bull": "conclusion_plausibility",
            "strong_bear": "conclusion_plausibility",
            "mixed": "debate_quality",
        }
        dim = dim_map.get(st, "debate_quality")
        desc_map = {
            "strong_bull": "%s strong bull: clear bullish signals, test buy recommendation" % name,
            "strong_bear": "%s strong bear: clear bearish signals, test avoid recommendation" % name,
            "mixed": "%s mixed signals: contradictory indicators, test debate quality" % name,
        }

        results.append((case_id, code, name, st, bs, be, out_name, dim, desc_map.get(st, desc_map["mixed"])))
        print("%s | %s | %-12s | bull=%d bear=%d | %s" % (case_id, code, st, bs, be, out_name))

    # Write cases.jsonl entries
    print()
    print("=== Append to cases.jsonl ===")
    lines = []
    for case_id, code, name, st, bs, be, out_name, dim, desc in results:
        entry = json.dumps({
            "id": case_id,
            "stock_code": code,
            "fixture_file": out_name,
            "primary_failure_mode": dim,
            "description": desc,
        }, ensure_ascii=False)
        lines.append(entry)
        print(entry)

    # Append to cases.jsonl
    with open(cases_file, "a", encoding="utf-8") as fh:
        for line in lines:
            fh.write(line + "\n")

    print()
    print("Appended %d entries to %s" % (len(lines), cases_file))
    print("Done. Next: review fixture files and run baseline.")


if __name__ == "__main__":
    main()
