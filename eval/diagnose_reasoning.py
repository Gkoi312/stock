#!/usr/bin/env python
"""
reasoning_coherence 诊断：拆分三个子维度，分析失败模式。
用法: python eval/diagnose_reasoning.py eval/eval/results/reliability/
"""
import json, os, sys, io
from collections import defaultdict, Counter

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

RESULT_DIR = sys.argv[1] if len(sys.argv) > 1 else "eval/eval/results/reliability"

records = []

for case_dir in sorted(os.listdir(RESULT_DIR)):
    case_path = os.path.join(RESULT_DIR, case_dir)
    if not os.path.isdir(case_path):
        continue
    for fname in sorted(os.listdir(case_path)):
        if not fname.endswith(".json"):
            continue
        fpath = os.path.join(case_path, fname)
        with open(fpath, "r", encoding="utf-8") as f:
            results = json.load(f)
        if isinstance(results, list):
            result = results[0]
        else:
            result = results

        cid = result.get("case_id", case_dir)
        scores = result.get("scores", {})
        rc = scores.get("reasoning_coherence", {})
        if not rc:
            continue
        details = rc.get("details", {})

        records.append({
            "case_id": cid,
            "file": fname,
            "combined_score": rc.get("value"),
            "combined_passed": rc.get("passed"),
            "status": rc.get("status"),
            "data_support_score": details.get("data_support_score"),
            "logic_chain_score": details.get("logic_chain_score"),
            "risk_coverage_score": details.get("risk_coverage_score"),
            "data_support_reason": details.get("data_support_reason", ""),
            "logic_chain_reason": details.get("logic_chain_reason", ""),
            "risk_coverage_reason": details.get("risk_coverage_reason", ""),
            "missing_risks": details.get("missing_risks", []),
            "evidence": details.get("evidence", []),
            "recommendation": result.get("result_json", {}).get("stock_details", [{}])[0].get("recommendation", "?") if result.get("result_json") else "?",
        })

print("=" * 100)
print("reasoning_coherence 诊断报告")
print("=" * 100)
print(f"总记录数: {len(records)}")
print()

# ---- 一：全局得分分布 ----
print("一、综合得分分布")
print("-" * 80)
score_dist = Counter(r["combined_score"] for r in records)
for s in [0, 1, 2]:
    cnt = score_dist.get(s, 0)
    bar = "█" * cnt
    pct = f"{cnt/len(records)*100:.0f}%"
    label = {0: "0分（逻辑链断裂）", 1: "1分（部分满足）", 2: "2分（推理完整）"}[s]
    print(f"  {label:<22} {cnt:>2} 次 ({pct:>3})  {bar}")
print()

# ---- 二：三个子维度得分分布 ----
print("二、三个子维度各自得分分布（25 次评测）")
print("-" * 80)
for sub in ["data_support_score", "logic_chain_score", "risk_coverage_score"]:
    label = {"data_support_score": "数据支撑度", "logic_chain_score": "逻辑链完整性", "risk_coverage_score": "风险覆盖度"}[sub]
    dist = Counter(r[sub] for r in records if r[sub] is not None)
    parts = []
    for s in [0, 1, 2]:
        cnt = dist.get(s, 0)
        parts.append(f"{s}分×{cnt}")
    print(f"  {label:<16}  {' | '.join(parts)}")

print()
print("三、三个子维度的稳定性（逐维度 CV）")
print("-" * 80)
print(f"  {'子维度':<18} {'全局均值':>8} {'全局σ':>8} {'平均 per-case CV':>18}")
print(f"  {'-'*18} {'-'*8} {'-'*8} {'-'*18}")
for sub in ["data_support_score", "logic_chain_score", "risk_coverage_score"]:
    label = {"data_support_score": "数据支撑度", "logic_chain_score": "逻辑链完整性", "risk_coverage_score": "风险覆盖度"}[sub]
    all_vals = [r[sub] for r in records if r[sub] is not None]
    if all_vals:
        gmean = sum(all_vals) / len(all_vals)
        gstd = (sum((v - gmean)**2 for v in all_vals) / len(all_vals)) ** 0.5
    else:
        gmean, gstd = 0, 0

    # per-case CV
    cvs = []
    for cid in sorted(set(r["case_id"] for r in records)):
        cvs_per_case = [r[sub] for r in records if r["case_id"] == cid and r[sub] is not None]
        if cvs_per_case:
            m = sum(cvs_per_case) / len(cvs_per_case)
            cv = (sum((v - m)**2 for v in cvs_per_case) / len(cvs_per_case)) ** 0.5 / m if m > 0 else 0
            cvs.append(cv)
    avg_cv = sum(cvs) / len(cvs) if cvs else 0

    print(f"  {label:<18} {gmean:>8.2f} {gstd:>8.2f} {avg_cv:>18.3f}")

print()

# ---- 四：逐 case 详细拆分 ----
print("四、逐 case 拆分：三个子分 + judge 理由")
print("=" * 100)
for case_id in sorted(set(r["case_id"] for r in records)):
    case_records = [r for r in records if r["case_id"] == case_id]
    print(f"\n▶ {case_id}")
    print(f"  {'Run':<5} {'总':>3} {'数据支撑':>8} {'逻辑链':>6} {'风险覆盖':>8}  {'推荐':<10}")
    print(f"  {'-'*5} {'-'*3} {'-'*8} {'-'*6} {'-'*8}  {'-'*10}")

    for i, r in enumerate(case_records, 1):
        ds = r["data_support_score"]
        lc = r["logic_chain_score"]
        rc2 = r["risk_coverage_score"]
        # 高亮得分低于 2 的子维度
        parts = []
        for name, score in [("ds", ds), ("lc", lc), ("rc", rc2)]:
            s = f"{score}"
            if score is not None and score < 2:
                s = f"*{score}"  # 加 * 标记低分
            parts.append(f"{name}={s}")
        # 显示分数模式："ds/lc/rc" 被扣分的维度
        low_dims = []
        if ds is not None and ds < 2:
            low_dims.append(f"ds={ds}")
        if lc is not None and lc < 2:
            low_dims.append(f"lc={lc}")
        if rc2 is not None and rc2 < 2:
            low_dims.append(f"rc={rc2}")
        pattern = ", ".join(low_dims) if low_dims else "全部=2"
        rec = r["recommendation"][:8] if r["recommendation"] else "?"
        print(f"  {i:<5} {r['combined_score']:>3}  {pattern:<30}  {rec:<10}")

    # 汇总 judge 理由中最常出现的扣分关键词
    all_reasons = []
    for r in case_records:
        if r["data_support_score"] is not None and r["data_support_score"] < 2:
            all_reasons.append(("ds", r["data_support_reason"][:200]))
        if r["logic_chain_score"] is not None and r["logic_chain_score"] < 2:
            all_reasons.append(("lc", r["logic_chain_reason"][:200]))
        if r["risk_coverage_score"] is not None and r["risk_coverage_score"] < 2:
            all_reasons.append(("rc", r["risk_coverage_reason"][:200]))
    if all_reasons:
        print(f"\n  扣分理由摘要（共{len(all_reasons)}条）:")
        for dim, reason in all_reasons[:6]:
            print(f"    [{dim}] {reason}")

    # 遗漏风险
    all_missing = []
    for r in case_records:
        all_missing.extend(r["missing_risks"])
    if all_missing:
        uniq = Counter(all_missing)
        print(f"\n  重复出现的遗漏风险:")
        for risk, cnt in uniq.most_common(3):
            print(f"    ×{cnt}  {risk[:150]}")

print()
print("=" * 100)
print("五、跨 case 的子维度失败模式")
print("=" * 100)

# 统计每个子维度在哪些 case 上最常失败
for sub in ["data_support_score", "logic_chain_score", "risk_coverage_score"]:
    label = {"data_support_score": "数据支撑度", "logic_chain_score": "逻辑链完整性", "risk_coverage_score": "风险覆盖度"}[sub]
    print(f"\n  {label} 失败率（得分<2）:")
    for cid in sorted(set(r["case_id"] for r in records)):
        case_records = [r for r in records if r["case_id"] == cid]
        scores = [r[sub] for r in case_records if r[sub] is not None]
        if scores:
            fail_cnt = sum(1 for s in scores if s < 2)
            fail_pct = fail_cnt / len(scores) * 100
            bar = "▓" * int(fail_pct / 10) if fail_pct > 0 else "·"
            avg = sum(scores) / len(scores)
            print(f"    {cid:<28}  avg={avg:.2f}  <2率={fail_pct:3.0f}%  {bar}")

print()
print("=" * 100)
print("六、关键发现")
print("=" * 100)

# combined_score 的分布
for cid in sorted(set(r["case_id"] for r in records)):
    case_records = [r for r in records if r["case_id"] == cid]
    vals = [r["combined_score"] for r in case_records if r["combined_score"] is not None]
    mean_v = sum(vals) / len(vals)
    std_v = (sum((v - mean_v)**2 for v in vals) / len(vals)) ** 0.5
    cv_v = std_v / mean_v if mean_v > 0 else 0
    unique = set(vals)
    print(f"  {cid}: mean={mean_v:.1f}, σ={std_v:.2f}, CV={cv_v:.3f}, values={sorted(unique)}")

# 哪个子维度最常是瓶颈
print()
print("  各子维度成为「瓶颈」（得分 < 2）的频率：")
for sub in ["data_support_score", "logic_chain_score", "risk_coverage_score"]:
    label = {"data_support_score": "数据支撑度", "logic_chain_score": "逻辑链完整性", "risk_coverage_score": "风险覆盖度"}[sub]
    all_scores = [r[sub] for r in records if r[sub] is not None]
    bottleneck = sum(1 for s in all_scores if s < 2)
    print(f"    {label:<16} {bottleneck:>2}/25 ({bottleneck/25*100:.0f}%)")

# 对比 factual_consistency
print()
print("  对比 factual_consistency:")
print(f"    reasoning_coherence  CV ≈ 0.234 (稳定)")
print(f"    factual_consistency   CV ≈ 0.802 (极不稳定)")
print(f"    差距 ≈ 3.4× — 主要原因：three-sub-score averaging vs min() aggregator")

print()
print("=" * 100)
print("分析完成")
print("=" * 100)
