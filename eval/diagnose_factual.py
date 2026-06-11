#!/usr/bin/env python
"""
factual_consistency 诊断：拆分 static vs LLM 失败模式。
用法: python eval/diagnose_factual.py eval/eval/results/reliability/
"""
import json, os, sys, io
from collections import defaultdict, Counter

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

RESULT_DIR = sys.argv[1] if len(sys.argv) > 1 else "eval/eval/results/reliability"

# 收集所有 factual_consistency 的 static 和 LLM 子结果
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
        fc = scores.get("factual_consistency", {})
        if not fc:
            continue
        details = fc.get("details", {})
        static = details.get("static", {})
        llm = details.get("llm_audit", {})

        records.append({
            "case_id": cid,
            "file": fname,
            "combined_score": fc.get("value"),
            "combined_passed": fc.get("passed"),
            "status": fc.get("status"),
            # static
            "static_passed": static.get("static_passed"),
            "static_issues": static.get("issues", []),
            "indicators_checked": static.get("indicators_checked", []),
            # llm
            "llm_score": llm.get("llm_score"),
            "llm_issues": llm.get("llm_issues", []),
            "llm_evidence": llm.get("llm_evidence", []),
            # extra
            "recommendation": result.get("result_json", {}).get("stock_details", [{}])[0].get("recommendation", "?") if result.get("result_json") else "?",
            "reason": result.get("result_json", {}).get("stock_details", [{}])[0].get("reason", "")[:200] if result.get("result_json") else "",
        })

# ===== 报告 =====
print("=" * 100)
print("factual_consistency 失败模式诊断")
print("=" * 100)
print(f"总记录数: {len(records)}")
print()

# ---- 一：总体失败拆分 ----
print("一、全局：static vs LLM 谁在挂？")
print("-" * 100)
static_fail = sum(1 for r in records if r["static_passed"] is False)
llm_fail = sum(1 for r in records if r["llm_score"] == 0)
llm_partial = sum(1 for r in records if r["llm_score"] == 1)
static_issues_total = sum(len(r["static_issues"]) for r in records)
llm_issues_total = sum(len(r["llm_issues"]) for r in records)

print(f"  static 检查失败次数: {static_fail}/{len(records)} ({static_fail/len(records)*100:.0f}%)")
print(f"  static 总 issue 数:  {static_issues_total}")
print(f"  LLM 审计得 0 分:     {llm_fail}/{len(records)} ({llm_fail/len(records)*100:.0f}%)")
print(f"  LLM 审计得 1 分:     {llm_partial}/{len(records)} ({llm_partial/len(records)*100:.0f}%)")
print(f"  LLM 审计总 issue 数: {llm_issues_total}")
print()

# ---- 二：combined_score 的构成分析 ----
print("二、combined_score = min(static, llm) 的失败模式分布")
print("-" * 100)
patterns = Counter()
for r in records:
    s = r["static_passed"]
    llm = r["llm_score"]
    c = r["combined_score"]

    if s is False and llm == 0:
        key = "两方都挂 (static=F + LLM=0)"
    elif s is False and llm == 1:
        key = "仅 static 挂 (static=F + LLM=1)"
    elif s is False and llm == 2:
        key = "仅 static 挂 (static=F + LLM=2)"
    elif s is True and llm == 0:
        key = "仅 LLM 挂 (static=T + LLM=0)"
    elif s is True and llm == 1:
        key = "static 过，LLM=1 (combined=1)"
    elif s is True and llm == 2:
        key = "两方都过 (static=T + LLM=2)"
    else:
        key = f"其他: static={s}, llm={llm}"
    patterns[key] += 1

for key, count in patterns.most_common():
    bar = "█" * (count * 2)
    print(f"  {key:<45} {count:>2}  {bar}")
print()

# ---- 三：逐 case 拆分 ----
print("三、逐 case 拆分：static vs LLM 失败详情")
print("-" * 100)
for case_id in sorted(set(r["case_id"] for r in records)):
    case_records = [r for r in records if r["case_id"] == case_id]
    print(f"\n  ▶ {case_id}")
    print(f"    {'Run':<5} {'combined':>8} {'static':>8} {'LLM':>5}  static_issues / llm_issues")
    print(f"    {'-'*5} {'-'*8} {'-'*8} {'-'*5}  {'-'*40}")

    for i, r in enumerate(case_records, 1):
        si = len(r["static_issues"])
        li = len(r["llm_issues"])
        s_str = "PASS" if r["static_passed"] else "FAIL"
        print(f"    {i:<5} {r['combined_score']:>8} {s_str:>8} {r['llm_score']:>5}  "
              f"static: {si} issue(s), llm: {li} issue(s)")

    # 汇总 case 级别的静态失败原因
    all_static_issues = []
    for r in case_records:
        all_static_issues.extend(r["static_issues"])
    if all_static_issues:
        issue_counts = Counter(all_static_issues)
        print(f"\n    static 失败原因 Top 3（共 {len(all_static_issues)} 条）:")
        for issue, count in issue_counts.most_common(3):
            print(f"      ×{count}  {issue[:150]}")

    all_llm_issues = []
    for r in case_records:
        all_llm_issues.extend(r["llm_issues"])
    if all_llm_issues:
        llm_counts = Counter(all_llm_issues)
        print(f"\n    LLM 审计失败原因 Top 3（共 {len(all_llm_issues)} 条）:")
        for issue, count in llm_counts.most_common(3):
            print(f"      ×{count}  {issue[:150]}")

print()
print("=" * 100)
print("四、静态检查的问题类型分布")
print("=" * 100)
all_issues = []
for r in records:
    for issue in r["static_issues"]:
        # 提取问题类型
        if "MACD" in issue or "macd" in issue:
            all_issues.append("MACD 指标偏差")
        elif "RSI" in issue or "rsi" in issue:
            all_issues.append("RSI 指标偏差")
        elif "ATR" in issue or "atr" in issue:
            all_issues.append("ATR 指标偏差")
        elif "MA" in issue and ("ma5" or "ma10" or "ma20" or "ma60") in issue.lower():
            all_issues.append("均线数值偏差")
        elif "boll" in issue.lower() or "布林" in issue:
            all_issues.append("布林带数值偏差")
        elif "volume" in issue.lower() or "成交" in issue or "量" in issue:
            all_issues.append("成交量偏差")
        elif "price" in issue.lower() or "价格" in issue:
            all_issues.append("价格偏差")
        elif "code" in issue.lower() or "代码" in issue:
            all_issues.append("股票代码不匹配")
        elif "name" in issue or "名称" in issue:
            all_issues.append("股票名称不匹配")
        elif "tp" in issue.lower() or "sl" in issue.lower() or "止盈" in issue or "止损" in issue:
            all_issues.append("TP/SL 方向错误")
        else:
            all_issues.append(f"其他: {issue[:80]}")

if all_issues:
    cnt = Counter(all_issues)
    for issue_type, count in cnt.most_common():
        print(f"  {issue_type:<25} {count:>3} 次")
else:
    print("  (无静态失败)")

print()
print("=" * 100)
print("五、LLM 审计问题类型分布")
print("=" * 100)
all_llm = []
for r in records:
    for issue in r["llm_issues"]:
        if "捏造" in issue or "不存在" in issue or "没有" in issue or "未提供" in issue or "找不到" in issue:
            all_llm.append("捏造/不存在的证据")
        elif "价格" in issue or "price" in issue:
            all_llm.append("价格相关")
        elif "支撑" in issue or "压力" in issue or "阻力" in issue:
            all_llm.append("支撑/压力位无依据")
        elif "数据" in issue or "指标" in issue:
            all_llm.append("数据/指标无依据")
        else:
            all_llm.append(f"其他: {issue[:80]}")

if all_llm:
    cnt = Counter(all_llm)
    for issue_type, count in cnt.most_common():
        print(f"  {issue_type:<30} {count:>3} 次")
else:
    print("  (无 LLM 审计失败)")

print()
print("=" * 100)
print("六、关键发现")
print("=" * 100)

# 找 static 过但 LLM 挂的 case（纯幻觉）
pure_hallucination = [r for r in records if r["static_passed"] and r["llm_score"] == 0]
# 找 LLM 过但 static 挂的 case（纯数值偏差）
pure_numeric = [r for r in records if not r["static_passed"] and r["llm_score"] == 2]
# 两方都挂
both_fail = [r for r in records if not r["static_passed"] and r["llm_score"] == 0]

print(f"  纯 static 失败（LLM 判满分但 static 挂了）: {len(pure_numeric)} 次 — 数值偏差，非捏造")
print(f"  纯 LLM 失败（static 全过但 LLM 判 0）:     {len(pure_hallucination)} 次 — 幻觉/捏造，逃过静态检查")
print(f"  两方都挂:                                   {len(both_fail)} 次 — 既写错数字，也编造内容")

# 分析 static 失败的指标是不是 agent 没有引用
print()
print("  关于「agent 没引用的数字不该比对」:")
# 统计 static 失败中，哪些是被 agent reason 文本明确引用的指标
for case_id in sorted(set(r["case_id"] for r in records)):
    case_records = [r for r in records if r["case_id"] == case_id]
    for r in case_records:
        if r["static_issues"]:
            # 检查 reason 中是否实际包含了导致失败的指标
            reason = r["reason"]
            indicators_checked = r["indicators_checked"]
            for issue in r["static_issues"]:
                # 提取出错的指标名
                pass  # 已经在上面的分类中处理了
    # 简化：统计每个 case 的 indicators_checked 数量
    indicators = [r["indicators_checked"] for r in case_records]
    avg_checked = sum(len(i) for i in indicators) / len(indicators) if indicators else 0
    print(f"  {case_id}: 平均每次检查 {avg_checked:.0f} 个指标类型")

print()
print("=" * 100)
print("分析完成")
print("=" * 100)
