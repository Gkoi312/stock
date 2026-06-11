#!/usr/bin/env python
"""
可靠性分析：从多次重复实验的 JSON 结果中计算每个维度的稳定性指标。
用法: python eval/analyze_reliability.py eval/eval/results/reliability/
"""
import json, os, sys, re, io
from collections import defaultdict

# Windows GBK 兼容
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

RESULT_DIR = sys.argv[1] if len(sys.argv) > 1 else "eval/eval/results/reliability"

DIMS = ["json_validity", "factual_consistency", "debate_quality", "reasoning_coherence", "conclusion_plausibility"]
MAX_SCORES = {"json_validity": 1, "factual_consistency": 2, "debate_quality": 2, "reasoning_coherence": 2, "conclusion_plausibility": 2}

# 收集数据: dict[case_id][dim] = list of (value, passed, status)
data = defaultdict(lambda: defaultdict(list))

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
        # results is a list, one item per case run
        if isinstance(results, list):
            result = results[0]
        else:
            result = results

        case_id = result.get("case_id", case_dir)
        scores = result.get("scores", {})
        for dim in DIMS:
            s = scores.get(dim, {})
            value = s.get("value")
            passed = s.get("passed")
            status = s.get("status", "scored")
            data[case_id][dim].append({
                "value": value,
                "passed": passed,
                "status": status,
                "file": fname,
            })

        # 额外收集：total_score, recommendation, debate_rounds, tokens, cost, duration
        extra = data[case_id].setdefault("_extra", [])
        extra.append({
            "file": fname,
            "total_score": result.get("total_score"),
            "recommendation": result.get("result_json", {}).get("stock_details", [{}])[0].get("recommendation", "?") if result.get("result_json") else "?",
            "debate_rounds": result.get("metrics", {}).get("debate_rounds"),
            "total_tokens": result.get("metrics", {}).get("total_tokens"),
            "est_cost_cny": result.get("metrics", {}).get("est_cost_cny"),
            "duration_s": result.get("duration_s"),
            "case_status": result.get("case_status"),
            "passed": result.get("passed"),
        })


# ===== 报告输出 =====
print("=" * 100)
print("评测可靠性分析报告")
print("=" * 100)
print(f"数据来源: {RESULT_DIR}")
print(f"用例数: {len(data)} | 每用例重复次数: 5 | 总运行次数: {sum(len(v['_extra']) for v in data.values())}")
print()

# ---- 汇总表：每个 case 每个维度的稳定性 ----
print("=" * 100)
print("一、维度得分稳定性（每 case × 维度，5 次重复）")
print("=" * 100)
print(f"{'Case':<28} {'Dimension':<24} {'Mean':>5} {'σ':>6} {'Min':>3} {'Max':>3} {'Range':>5} {'CV':>7} {'Stable?':>8}")
print("-" * 100)

unstable_dims = []
for case_id in sorted(data.keys()):
    for dim in DIMS:
        vals = [r["value"] for r in data[case_id][dim] if r["value"] is not None]
        if not vals:
            continue
        mean = sum(vals) / len(vals)
        variance = sum((v - mean) ** 2 for v in vals) / len(vals)
        std = variance ** 0.5
        cv = std / mean if mean > 0 else float("inf")
        min_v, max_v = min(vals), max(vals)
        rng = max_v - min_v
        # 稳定性判定: CV=0 完美；CV<0.3 高；CV<0.6 中等；CV>=0.6 低
        if cv == 0:
            stable = "完美"
        elif cv < 0.3:
            stable = "高"
        elif cv < 0.6:
            stable = "中"
        else:
            stable = "⚠️ 低"
            unstable_dims.append((case_id, dim, cv, std))
        print(f"{case_id:<28} {dim:<24} {mean:>5.2f} {std:>6.2f} {min_v:>3} {max_v:>3} {rng:>5} {cv:>7.3f} {stable:>8}")

print()
if unstable_dims:
    print("⚠️ 不稳定维度（CV >= 0.6）：")
    for cid, dim, cv, std in unstable_dims:
        print(f"   {cid} / {dim} — CV={cv:.3f}, σ={std:.2f}")
else:
    print("✅ 所有维度在 5 次重复中表现稳定。")

# ---- 各维度全用例汇总 ----
print()
print("=" * 100)
print("二、维度跨用例汇总")
print("=" * 100)
print(f"{'Dimension':<24} {'全局均值':>8} {'全局σ':>8} {'平均CV':>8} {'分数跨度':>8} {'稳定性':>10}")
print("-" * 100)
for dim in DIMS:
    all_vals = []
    cvs = []
    for case_id in sorted(data.keys()):
        vals = [r["value"] for r in data[case_id][dim] if r["value"] is not None]
        all_vals.extend(vals)
        if vals:
            mean = sum(vals) / len(vals)
            cv = (sum((v - mean)**2 for v in vals)/len(vals))**0.5 / mean if mean > 0 else 0
            cvs.append(cv)
    if all_vals:
        gmean = sum(all_vals) / len(all_vals)
        gvar = sum((v - gmean)**2 for v in all_vals) / len(all_vals)
        gstd = gvar ** 0.5
        avg_cv = sum(cvs) / len(cvs)
        span = f"{min(all_vals)}~{max(all_vals)}"
        if avg_cv < 0.1:
            st = "✅ 非常稳定"
        elif avg_cv < 0.3:
            st = "✅ 稳定"
        elif avg_cv < 0.6:
            st = "⚠️ 中等波动"
        else:
            st = "❌ 不稳定"
        print(f"{dim:<24} {gmean:>8.2f} {gstd:>8.2f} {avg_cv:>8.3f} {span:>8} {st:>10}")

# ---- 推荐方向一致性 ----
print()
print("=" * 100)
print("三、推荐方向一致性")
print("=" * 100)
for case_id in sorted(data.keys()):
    recs = [e["recommendation"] for e in data[case_id]["_extra"]]
    from collections import Counter
    cnt = Counter(recs)
    most = cnt.most_common(1)[0]
    stable = "✅ 一致" if len(cnt) == 1 else f"⚠️ 不一致 ({dict(cnt)})"
    print(f"  {case_id:<30} {stable}")

# ---- 判定(PASS/FAIL)一致性 ----
print()
print("=" * 100)
print("四、PASS/FAIL 判定一致性")
print("=" * 100)
for case_id in sorted(data.keys()):
    verdicts = [e["passed"] for e in data[case_id]["_extra"]]
    cnt = Counter(verdicts)
    if len(cnt) == 1:
        v = list(cnt.keys())[0]
        emoji = "✅" if v else "❌"
        print(f"  {case_id:<30} {emoji} 一致: 5/5 {'PASS' if v else 'FAIL'}")
    else:
        print(f"  {case_id:<30} ⚠️ 不一致: {dict(cnt)}")

# ---- 资源消耗稳定性 ----
print()
print("=" * 100)
print("五、资源消耗稳定性（Token / 成本 / 耗时）")
print("=" * 100)
print(f"{'Case':<28} {'Tokens (均值±σ)':>28} {'CV':>7} {'Cost ¥ (均值)':>14} {'耗时 (均值±σ)':>22} {'CV':>7}")
print("-" * 100)
for case_id in sorted(data.keys()):
    tokens = [e["total_tokens"] for e in data[case_id]["_extra"] if e["total_tokens"] is not None]
    costs = [e["est_cost_cny"] for e in data[case_id]["_extra"] if e["est_cost_cny"] is not None]
    durs = [e["duration_s"] for e in data[case_id]["_extra"] if e["duration_s"] is not None]

    if tokens:
        tmean, tstd = sum(tokens)/len(tokens), (sum((t-sum(tokens)/len(tokens))**2 for t in tokens)/len(tokens))**0.5
        tcv = tstd / tmean if tmean > 0 else 0
        tok_str = f"{tmean:,.0f} ± {tstd:,.0f}"
    else:
        tok_str, tcv = "N/A", 0
    if costs:
        cmean = sum(costs) / len(costs)
        cost_str = f"¥{cmean:.4f}"
    else:
        cost_str = "N/A"
    if durs:
        dmean, dstd = sum(durs)/len(durs), (sum((d-sum(durs)/len(durs))**2 for d in durs)/len(durs))**0.5
        dcov = dstd / dmean if dmean > 0 else 0
        dur_str = f"{dmean:.0f}s ± {dstd:.0f}s"
    else:
        dur_str, dcov = "N/A", 0
    print(f"{case_id:<28} {tok_str:>28} {tcv:>7.3f} {cost_str:>14} {dur_str:>22} {dcov:>7.3f}")

# ---- 辩论轮数分布 ----
print()
print("=" * 100)
print("六、辩论轮数分布")
print("=" * 100)
for case_id in sorted(data.keys()):
    rounds = [e["debate_rounds"] for e in data[case_id]["_extra"] if e["debate_rounds"] is not None]
    cnt = Counter(rounds)
    print(f"  {case_id:<30} {dict(sorted(cnt.items()))}")

# ---- 关键发现 ----
print()
print("=" * 100)
print("七、关键发现")
print("=" * 100)

# 1. 最稳定和最不稳定的维度
dim_cvs = {}
for dim in DIMS:
    all_cvs = []
    for case_id in sorted(data.keys()):
        vals = [r["value"] for r in data[case_id][dim] if r["value"] is not None]
        if vals:
            m = sum(vals) / len(vals)
            cv = (sum((v-m)**2 for v in vals)/len(vals))**0.5 / m if m > 0 else 0
            all_cvs.append(cv)
    dim_cvs[dim] = sum(all_cvs)/len(all_cvs) if all_cvs else 0

sorted_dims = sorted(dim_cvs.items(), key=lambda x: x[1])
print(f"\n  最稳定维度: {sorted_dims[0][0]} (avg CV={sorted_dims[0][1]:.3f})")
print(f"  最不稳定维度: {sorted_dims[-1][0]} (avg CV={sorted_dims[-1][1]:.3f})")

# 2. 统计哪种失败模式最常见
factual_fail_count = 0
reasoning_fail_count = 0
for case_id in sorted(data.keys()):
    for dim in DIMS:
        passes = [r["passed"] for r in data[case_id][dim] if r["passed"] is not None]
        if dim == "factual_consistency":
            factual_fail_count += passes.count(False)
        elif dim == "reasoning_coherence":
            reasoning_fail_count += passes.count(False)
print(f"\n  factual_consistency 失败次数: {factual_fail_count}/25 (通过率 {100*(25-factual_fail_count)/25:.0f}%)")
print(f"  reasoning_coherence 失败次数: {reasoning_fail_count}/25 (通过率 {100*(25-reasoning_fail_count)/25:.0f}%)")

# 3. 评分完全相同的 case（满分稳定性）
for case_id in sorted(data.keys()):
    totals = [e["total_score"] for e in data[case_id]["_extra"] if e["total_score"] is not None]
    if len(set(totals)) == 1:
        print(f"\n  {case_id}: 5 次总分完全一致 ({totals[0]})")
    else:
        print(f"\n  {case_id}: 总分波动 {min(totals)}~{max(totals)}, σ={((sum((t-sum(totals)/len(totals))**2 for t in totals)/len(totals))**0.5):.2f}")

print()
print("=" * 100)
print("分析完成")
print("=" * 100)
