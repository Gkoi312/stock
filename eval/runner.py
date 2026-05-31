#!/usr/bin/env python
"""
单股产品能力评测 — 主 Runner

用法:
    python eval/runner.py                          # 跑全部 case
    python eval/runner.py --case case_001_maotai   # 只跑指定 case
    python eval/runner.py --case case_001 --dry-run # 空跑（不调用 LLM）
"""

import argparse
import json
import logging
import os
import sys

# Windows 终端 GBK 编码兼容：强制 stdout 使用 UTF-8
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
import time
from datetime import datetime
from typing import Any, Dict, List

import yaml

from eval.env.adapter import EvalEnvAdapter
from eval.run_agent import run_agent
from eval.scorers import (
    score_conclusion_plausibility,
    score_debate_quality,
    score_factual_consistency,
    score_json_validity,
    score_reasoning_coherence,
)

# 确保项目根目录在路径中
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)



logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],  # 使用替换后的 UTF-8 stdout
)
logger = logging.getLogger("eval-runner")


def load_config(config_path: str = None) -> Dict:
    """加载全局配置"""
    if config_path is None:
        config_path = os.path.join(os.path.dirname(__file__), "config.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_cases(tasks_path: str = None) -> List[Dict]:
    """加载用例定义"""
    if tasks_path is None:
        tasks_path = os.path.join(os.path.dirname(__file__), "tasks", "cases.jsonl")
    cases = []
    with open(tasks_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                cases.append(json.loads(line))
    return cases


def load_fixture(case_id: str) -> Dict:
    """加载用例对应的 fixture 数据"""
    fixtures_dir = os.path.join(os.path.dirname(__file__), "fixtures")
    fixture_path = os.path.join(fixtures_dir, f"{case_id}.json")

    # 兼容 cases.jsonl 中的 fixture_file 字段
    if not os.path.exists(fixture_path):
        # 查找匹配的 fixture 文件
        for fname in os.listdir(fixtures_dir):
            if fname.startswith(case_id) and fname.endswith(".json"):
                fixture_path = os.path.join(fixtures_dir, fname)
                break

    with open(fixture_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_judge_llm(config: Dict):
    """获取评分专用 LLM 实例"""
    from src.agents.agent_config import get_llm_by_provider
    provider = config.get("judge", {}).get("provider", "deepseek-v4-pro")
    return get_llm_by_provider(provider)


def run_single_case(
    case: Dict,
    config: Dict,
    judge_llm: Any,
    dry_run: bool = False,
) -> Dict:
    """
    运行单个评测用例，返回完整评测记录。
    """
    case_id = case["id"]
    stock_code = case["stock_code"]
    fixture = load_fixture(case_id)

    logger.info(f"{'='*60}")
    logger.info(f"📋 Case: {case_id} | 股票: {stock_code} | {case['description']}")
    logger.info(f"   瞄准失败模式: {case.get('primary_failure_mode', 'N/A')}")
    logger.info(f"{'='*60}")

    record = {
        "case_id": case_id,
        "stock_code": stock_code,
        "timestamp": datetime.now().isoformat(),
        "dry_run": dry_run,
        "result_json": None,
        "analysis_context": {},
        "trace": [],
        "scores": {},
        "total_score": None,
        "passed": False,
        "errors": [],
    }

    if dry_run:
        logger.info("🔧 DRY RUN — 跳过 Agent 执行和 LLM 评分")
        record["scores"] = {
            "json_validity": {"passed": True, "value": 1, "details": {"dry_run": True}},
            "factual_consistency": {"passed": True, "value": 2, "details": {"dry_run": True}},
            "debate_quality": {"passed": True, "value": 2, "details": {"dry_run": True}},
            "reasoning_coherence": {"passed": True, "value": 2, "details": {"dry_run": True}},
            "conclusion_plausibility": {"passed": True, "value": 2, "details": {"dry_run": True}},
        }
        record["passed"] = True
        record["total_score"] = 9
        record["max_score"] = 9
        return record

    # ── Step 1: 运行 Agent ──
    t_start = time.time()
    agent_provider = config.get("llm", {}).get("provider", None)
    try:
        with EvalEnvAdapter(fixture):
            result_json, analysis_context, trace = run_agent(stock_code, provider=agent_provider)
    except Exception as e:
        logger.error(f"❌ Agent 运行异常: {e}")
        record["errors"].append(f"Agent 运行异常: {e}")
        result_json = None
        analysis_context = {"error": str(e)}
        trace = []

    duration_s = time.time() - t_start
    record["duration_s"] = round(duration_s, 1)
    record["result_json"] = result_json
    record["analysis_context"] = analysis_context
    record["trace"] = trace

    logger.info(f"⏱️  Agent 运行耗时: {duration_s:.1f}s")

    # ── Step 2: 逐维度评分 ──
    logger.info("📊 开始评分...")

    # 维度 1: JSON 合法性（静态，不需要 LLM）
    json_result = score_json_validity(result_json)
    record["scores"]["json_validity"] = json_result
    logger.info(f"   📝 json_validity:        {'✅' if json_result['passed'] else '❌'} "
                f"(value={json_result['value']})")

    # 维度 2: 事实一致性（混合：静态 + LLM）
    factual_result = score_factual_consistency(result_json, fixture, llm=judge_llm)
    record["scores"]["factual_consistency"] = factual_result
    logger.info(f"   📝 factual_consistency:   {'✅' if factual_result['passed'] else '❌'} "
                f"(value={factual_result['value']})")

    # 维度 3-5 需要 debate_history 和完整的 analysis_context
    # debate_history 由 run_agent_logic 通过 analysis_context 返回
    debate_history = analysis_context.get("debate_history", [])
    judge_report = analysis_context.get("judge_report", "")
    if not judge_report:
        # fallback: 从 trace 中提取 judge 相关内容
        judge_traces = [t for t in trace if "judge" in t.get("event_type", "").lower()]
        if judge_traces:
            judge_report = "\n".join(t.get("payload_summary", "") for t in judge_traces)

    # 维度 3: 辩论质量（LLM-Judge）
    debate_result = score_debate_quality(
        debate_history=debate_history,
        judge_report=judge_report,
        report_json=result_json,
        fixture=fixture,
        llm=judge_llm,
    )
    record["scores"]["debate_quality"] = debate_result
    logger.info(f"   📝 debate_quality:        {'✅' if debate_result['passed'] else '❌'} "
                f"(value={debate_result['value']})")

    # 维度 4: 推理连贯性（LLM-Judge）
    reasoning_result = score_reasoning_coherence(
        report_json=result_json,
        analysis_context=analysis_context,
        fixture=fixture,
        llm=judge_llm,
    )
    record["scores"]["reasoning_coherence"] = reasoning_result
    logger.info(f"   📝 reasoning_coherence:   {'✅' if reasoning_result['passed'] else '❌'} "
                f"(value={reasoning_result['value']})")

    # 维度 5: 结论合理性（LLM-Judge）
    conclusion_result = score_conclusion_plausibility(
        report_json=result_json,
        analysis_context=analysis_context,
        fixture=fixture,
        llm=judge_llm,
    )
    record["scores"]["conclusion_plausibility"] = conclusion_result
    logger.info(f"   📝 conclusion_plausibility: {'✅' if conclusion_result['passed'] else '❌'} "
                f"(value={conclusion_result['value']})")

    # ── Step 3: 汇总 ──
    score_values = [
        r["value"] for r in record["scores"].values()
    ]
    record["total_score"] = sum(score_values)
    max_possible = len(score_values) * 2  # 每个维度最高 2 分（json_validity 为 1）
    record["max_score"] = max_possible - 1 if "json_validity" in record["scores"] else max_possible
    record["passed"] = all(r["passed"] for r in record["scores"].values())

    passed_count = sum(1 for r in record["scores"].values() if r["passed"])
    logger.info(f"🏁 总分: {record['total_score']}/{record['max_score']} | "
                f"通过维度: {passed_count}/{len(record['scores'])} | "
                f"{'✅ ALL PASSED' if record['passed'] else '❌ 存在未通过维度'}")

    return record


def save_results(records: List[Dict], results_dir: str):
    """将评测结果写入 JSONL 文件"""
    os.makedirs(results_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(results_dir, f"eval_{timestamp}.jsonl")

    with open(output_path, "w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    logger.info(f"\n📁 结果已写入: {output_path}")
    return output_path


def print_summary(records: List[Dict]):
    """打印评测汇总表"""
    print("\n" + "=" * 70)
    print("📊 评测汇总")
    print("=" * 70)
    print(f"{'Case':<35} {'总分':<8} {'通过':<8} {'耗时'}")
    print("-" * 70)
    for r in records:
        case_short = r["case_id"][:33]
        total = f"{r.get('total_score', 'N/A')}/{r.get('max_score', 'N/A')}"
        passed = "✅" if r.get("passed") else "❌"
        duration = f"{r.get('duration_s', 'N/A')}s"
        print(f"{case_short:<35} {total:<8} {passed:<8} {duration}")

    # 按维度汇总
    print("\n" + "-" * 70)
    print("按维度汇总:")
    dimension_names = [
        "json_validity",
        "factual_consistency",
        "debate_quality",
        "reasoning_coherence",
        "conclusion_plausibility",
    ]
    for dim in dimension_names:
        values = [r["scores"].get(dim, {}).get("value", 0) for r in records if dim in r.get("scores", {})]
        if values:
            avg = sum(values) / len(values)
            passed_count = sum(
                1 for r in records
                if r.get("scores", {}).get(dim, {}).get("passed", False)
            )
            print(f"  {dim:<30} avg={avg:.2f}  passed={passed_count}/{len(values)}")
    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description="单股产品能力评测 Runner")
    parser.add_argument("--case", type=str, default=None, help="只运行指定 case（按 ID 前缀匹配）")
    parser.add_argument("--dry-run", action="store_true", help="空跑模式，跳过 Agent 执行和 LLM 评分")
    parser.add_argument("--config", type=str, default=None, help="配置文件路径，默认 eval/config.yaml")
    parser.add_argument("--output-dir", type=str, default=None, help="结果输出目录")
    args = parser.parse_args()

    # 加载配置
    config = load_config(args.config)
    results_dir = args.output_dir or config.get("run", {}).get("results_dir", "results")
    results_dir = os.path.join(os.path.dirname(__file__), results_dir)

    # 加载用例
    all_cases = load_cases()
    if args.case:
        cases = [c for c in all_cases if c["id"].startswith(args.case)]
        if not cases:
            logger.error(f"未找到匹配的 case: {args.case}")
            sys.exit(1)
        logger.info(f"筛选出 {len(cases)} 个匹配的 case")
    else:
        cases = all_cases

    logger.info(f"共 {len(cases)} 个评测用例")
    logger.info(f"配置: LLM provider={config.get('llm',{}).get('provider')}, "
                f"Judge provider={config.get('judge',{}).get('provider')}")
    logger.info(f"{'🔧 DRY RUN 模式' if args.dry_run else ''}")

    # 初始化 Judge LLM
    judge_llm = None
    if not args.dry_run:
        try:
            judge_llm = get_judge_llm(config)
            logger.info("✅ Judge LLM 初始化成功")
        except Exception as e:
            logger.warning(f"⚠️ Judge LLM 初始化失败: {e}，事实一致性和辩论质量将跳过 LLM 部分")

    # 逐 case 运行
    records = []
    for i, case in enumerate(cases, 1):
        logger.info(f"\n[{i}/{len(cases)}] 运行 {case['id']}...")
        try:
            record = run_single_case(case, config, judge_llm, dry_run=args.dry_run)
            records.append(record)
        except Exception as e:
            logger.error(f"❌ Case {case['id']} 执行异常: {e}", exc_info=True)
            records.append({
                "case_id": case["id"],
                "stock_code": case.get("stock_code", ""),
                "timestamp": datetime.now().isoformat(),
                "dry_run": args.dry_run,
                "result_json": None,
                "analysis_context": {},
                "trace": [],
                "scores": {},
                "total_score": 0,
                "passed": False,
                "errors": [f"执行异常: {e}"],
            })

    # 输出结果
    save_results(records, results_dir)
    print_summary(records)

    # 返回退出码（CI 友好）
    all_passed = all(r.get("passed", False) for r in records)
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
