#!/usr/bin/env python
"""
单股产品能力评测 — 主 Runner

用法:
    python eval/runner.py                          # 跑全部 case + 全部维度
    python eval/runner.py --case case_001_maotai   # 只跑指定 case
    python eval/runner.py --case case_001 --dry-run # 空跑（不调用 LLM）
    python eval/runner.py --dimension factual_consistency  # 只跑指定维度
    python eval/runner.py --score-only --from-result results/eval_xxx.jsonl \\
        --dimension factual_consistency              # 对已有结果重跑单维度评分
"""

import argparse
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from datetime import datetime
from typing import Any, Dict, List

import yaml

# 确保项目根目录在路径中（必须在 eval.* 导入之前）
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Windows 终端 GBK 编码兼容：强制 stdout 使用 UTF-8
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from eval.report_format import format_eval_report
from eval.run_agent import run_agent
from eval.scorers import (
    score_conclusion_plausibility,
    score_debate_quality,
    score_factual_consistency,
    score_json_validity,
    score_reasoning_coherence,
)


def _get_eval_env_adapter():
    from eval.env.adapter import EvalEnvAdapter
    return EvalEnvAdapter


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],  # 使用替换后的 UTF-8 stdout
)
logger = logging.getLogger("eval-runner")

ALL_DIMENSIONS = [
    "json_validity",
    "factual_consistency",
    "debate_quality",
    "reasoning_coherence",
    "conclusion_plausibility",
]

LLM_DIMENSIONS = {
    "factual_consistency",
    "debate_quality",
    "reasoning_coherence",
    "conclusion_plausibility",
}

DIMENSION_MAX_SCORE = {
    "json_validity": 1,
    "factual_consistency": 2,
    "debate_quality": 2,
    "reasoning_coherence": 2,
    "conclusion_plausibility": 2,
}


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


def _resolve_result_path(path: str) -> str:
    """解析结果文件路径，兼容 cwd / 项目根 / eval 目录下的写法"""
    if os.path.isabs(path):
        return path

    eval_dir = os.path.dirname(__file__)
    candidates = [
        os.path.abspath(path),
        os.path.join(project_root, path),
        os.path.join(eval_dir, path),
        os.path.join(eval_dir, "results", os.path.basename(path)),
    ]
    for candidate in candidates:
        if os.path.exists(candidate):
            return os.path.abspath(candidate)
    return os.path.abspath(candidates[0])


def load_saved_records(result_path: str) -> List[Dict]:
    """从 JSONL 结果文件加载已有评测记录"""
    records = []
    with open(result_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def _resolve_judge_report(analysis_context: Dict, trace: List[Dict]) -> str:
    judge_report = analysis_context.get("judge_report", "")
    if judge_report:
        return judge_report
    for t in reversed(trace):
        summary = t.get("payload_summary", "")
        if "终裁" in summary or "裁判点评" in summary:
            return summary
    return ""


def _compute_totals(scores: Dict[str, Dict]) -> Dict:
    total_score = sum(r["value"] for r in scores.values())
    max_score = sum(DIMENSION_MAX_SCORE[dim] for dim in scores)
    passed = all(r["passed"] for r in scores.values())
    return {
        "total_score": total_score,
        "max_score": max_score,
        "passed": passed,
    }


def _apply_thresholds(scores: Dict[str, Dict], config: Dict) -> Dict[str, Dict]:
    """用 config.yaml 中的 thresholds 覆盖各维度 passed 判定"""
    thresholds = config.get("thresholds", {})
    for dim, result in scores.items():
        min_key = f"{dim}_min"
        if min_key in thresholds:
            result["passed"] = result["value"] >= thresholds[min_key]
    return scores


def _scoring_config(config: Dict) -> Dict:
    return config.get("scoring", {}) if config else {}


def _run_agent_with_timeout(stock_code: str, provider: str, fixture: Dict, timeout_s: int):
    """在独立线程中运行 Agent，超时则抛出 TimeoutError"""
    def _target():
        EvalEnvAdapter = _get_eval_env_adapter()
        with EvalEnvAdapter(fixture):
            return run_agent(stock_code, provider=provider)

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_target)
        return future.result(timeout=timeout_s)


def run_scorers(
    result_json: Any,
    analysis_context: Dict,
    trace: List[Dict],
    fixture: Dict,
    judge_llm: Any,
    dimensions: List[str],
    config: Dict = None,
) -> Dict[str, Dict]:
    """按指定维度运行评分器，返回 scores 字典"""
    scores: Dict[str, Dict] = {}
    debate_history = analysis_context.get("debate_history", [])
    judge_report = _resolve_judge_report(analysis_context, trace)
    scoring = _scoring_config(config)

    for dim in dimensions:
        if dim == "json_validity":
            scores[dim] = score_json_validity(result_json)
        elif dim == "factual_consistency":
            scores[dim] = score_factual_consistency(result_json, fixture, llm=judge_llm)
        elif dim == "debate_quality":
            scores[dim] = score_debate_quality(
                debate_history=debate_history,
                judge_report=judge_report,
                report_json=result_json,
                fixture=fixture,
                llm=judge_llm,
                max_field_chars=scoring.get("debate_field_max_chars", 0),
                judge_report_max_chars=scoring.get("judge_report_max_chars", 0),
            )
        elif dim == "reasoning_coherence":
            scores[dim] = score_reasoning_coherence(
                report_json=result_json,
                analysis_context=analysis_context,
                fixture=fixture,
                llm=judge_llm,
            )
        elif dim == "conclusion_plausibility":
            scores[dim] = score_conclusion_plausibility(
                report_json=result_json,
                analysis_context=analysis_context,
                fixture=fixture,
                llm=judge_llm,
            )

        result = scores[dim]
        logger.info(
            f"   📝 {dim:<25} {'✅' if result['passed'] else '❌'} "
            f"(value={result['value']})"
        )

    if config:
        scores = _apply_thresholds(scores, config)

    return scores


def run_single_case(
    case: Dict,
    config: Dict,
    judge_llm: Any,
    dry_run: bool = False,
    dimensions: List[str] = None,
    skip_agent: bool = False,
    saved_record: Dict = None,
) -> Dict:
    """
    运行单个评测用例，返回完整评测记录。

    dimensions: 要运行的评分维度列表，默认全部
    skip_agent: 跳过 Agent 执行，使用 saved_record 中的已有输出
    saved_record: score-only 模式下传入的已有评测记录
    """
    if dimensions is None:
        dimensions = ALL_DIMENSIONS

    case_id = case["id"]
    stock_code = case["stock_code"]
    fixture = load_fixture(case_id)

    logger.info(f"{'='*60}")
    logger.info(f"📋 Case: {case_id} | 股票: {stock_code} | {case['description']}")
    logger.info(f"   瞄准失败模式: {case.get('primary_failure_mode', 'N/A')}")
    logger.info(f"   评分维度: {', '.join(dimensions)}")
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
        "dimensions_run": dimensions,
    }

    if dry_run:
        logger.info("🔧 DRY RUN — 跳过 Agent 执行和 LLM 评分")
        record["scores"] = {
            dim: {
                "passed": True,
                "value": DIMENSION_MAX_SCORE[dim],
                "details": {"dry_run": True},
            }
            for dim in dimensions
        }
        totals = _compute_totals(record["scores"])
        record.update(totals)
        return record

    result_json = None
    analysis_context: Dict = {}
    trace: List[Dict] = []

    if skip_agent:
        if not saved_record:
            record["errors"].append("score-only 模式缺少 saved_record")
            return record
        result_json = saved_record.get("result_json")
        analysis_context = saved_record.get("analysis_context", {})
        trace = saved_record.get("trace", [])
        record["result_json"] = result_json
        record["analysis_context"] = analysis_context
        record["trace"] = trace
        record["duration_s"] = saved_record.get("duration_s")
        record["rescore_from"] = saved_record.get("timestamp")
        logger.info("⏭️  跳过 Agent，使用已有结果重跑评分")
    else:
        # ── Step 1: 运行 Agent ──
        t_start = time.time()
        agent_provider = config.get("llm", {}).get("provider", None)
        timeout_s = config.get("run", {}).get("timeout_per_case_seconds")
        try:
            if timeout_s and timeout_s > 0:
                result_json, analysis_context, trace = _run_agent_with_timeout(
                    stock_code, agent_provider, fixture, timeout_s
                )
            else:
                EvalEnvAdapter = _get_eval_env_adapter()
                with EvalEnvAdapter(fixture):
                    result_json, analysis_context, trace = run_agent(
                        stock_code, provider=agent_provider
                    )
        except FuturesTimeoutError:
            msg = f"Agent 运行超时（>{timeout_s}s）"
            logger.error(f"❌ {msg}")
            record["errors"].append(msg)
            result_json = None
            analysis_context = {"error": msg}
            trace = []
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
    record["scores"] = run_scorers(
        result_json=result_json,
        analysis_context=analysis_context,
        trace=trace,
        fixture=fixture,
        judge_llm=judge_llm,
        dimensions=dimensions,
        config=config,
    )

    # ── Step 3: 汇总 ──
    totals = _compute_totals(record["scores"])
    record.update(totals)

    passed_count = sum(1 for r in record["scores"].values() if r["passed"])
    logger.info(
        f"🏁 总分: {record['total_score']}/{record['max_score']} | "
        f"通过维度: {passed_count}/{len(record['scores'])} | "
        f"{'✅ ALL PASSED' if record['passed'] else '❌ 存在未通过维度'}"
    )

    return record


def save_results(records: List[Dict], results_dir: str) -> Dict[str, str]:
    """将评测结果写入 JSONL / 格式化 JSON / Markdown 报告"""
    os.makedirs(results_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = f"eval_{timestamp}"

    jsonl_path = os.path.join(results_dir, f"{base_name}.jsonl")
    json_path = os.path.join(results_dir, f"{base_name}.json")
    md_path = os.path.join(results_dir, f"{base_name}_report.md")

    with open(jsonl_path, "w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    with open(md_path, "w", encoding="utf-8") as f:
        f.write(format_eval_report(records))

    logger.info(f"\n📁 结果已写入:")
    logger.info(f"   JSONL（CI）:  {jsonl_path}")
    logger.info(f"   JSON（可读）: {json_path}")
    logger.info(f"   Markdown:     {md_path}")

    return {"jsonl": jsonl_path, "json": json_path, "markdown": md_path}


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
    dimension_names = ALL_DIMENSIONS
    for dim in dimension_names:
        values = [
            r["scores"].get(dim, {}).get("value", 0)
            for r in records
            if dim in r.get("scores", {})
        ]
        if values:
            avg = sum(values) / len(values)
            passed_count = sum(
                1 for r in records
                if r.get("scores", {}).get(dim, {}).get("passed", False)
            )
            print(f"  {dim:<30} avg={avg:.2f}  passed={passed_count}/{len(values)}")
    print("=" * 70)


def _resolve_dimensions(args) -> List[str]:
    """根据 CLI 参数确定要运行的评分维度"""
    selected = []
    dim_flags = [
        ("json_validity", args.json_validity),
        ("factual_consistency", args.factual_consistency),
        ("debate_quality", args.debate_quality),
        ("reasoning_coherence", args.reasoning_coherence),
        ("conclusion_plausibility", args.conclusion_plausibility),
    ]
    for name, enabled in dim_flags:
        if enabled:
            selected.append(name)
    return selected or ALL_DIMENSIONS


def main():
    parser = argparse.ArgumentParser(
        description="单股产品能力评测 Runner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
评分维度（可组合使用，不指定则运行全部）:
  --json-validity           JSON 合法性（静态）
  --factual-consistency     事实一致性（静态 + LLM）
  --debate-quality          辩论质量（LLM）
  --reasoning-coherence     推理连贯性（LLM）
  --conclusion-plausibility 结论合理性（LLM）

示例:
  python eval/runner.py --factual-consistency
  python eval/runner.py --score-only --from-result eval/results/eval_xxx.jsonl \\
      --factual-consistency
        """,
    )
    parser.add_argument("--case", type=str, default=None, help="只运行指定 case（按 ID 前缀匹配）")
    parser.add_argument("--dry-run", action="store_true", help="空跑模式，跳过 Agent 执行和 LLM 评分")
    parser.add_argument("--config", type=str, default=None, help="配置文件路径，默认 eval/config.yaml")
    parser.add_argument("--output-dir", type=str, default=None, help="结果输出目录")
    parser.add_argument(
        "--score-only",
        action="store_true",
        help="跳过 Agent，对已有结果文件重跑评分（需配合 --from-result）",
    )
    parser.add_argument(
        "--from-result",
        type=str,
        default=None,
        help="已有评测结果 JSONL 路径（配合 --score-only 使用）",
    )

    dim_group = parser.add_argument_group("评分维度（不指定则运行全部）")
    dim_group.add_argument(
        "--json-validity",
        action="store_true",
        help="只运行 JSON 合法性评分",
    )
    dim_group.add_argument(
        "--factual-consistency",
        action="store_true",
        help="只运行事实一致性评分",
    )
    dim_group.add_argument(
        "--debate-quality",
        action="store_true",
        help="只运行辩论质量评分",
    )
    dim_group.add_argument(
        "--reasoning-coherence",
        action="store_true",
        help="只运行推理连贯性评分",
    )
    dim_group.add_argument(
        "--conclusion-plausibility",
        action="store_true",
        help="只运行结论合理性评分",
    )

    args = parser.parse_args()
    dimensions = _resolve_dimensions(args)

    if args.score_only and not args.from_result:
        parser.error("--score-only 需要配合 --from-result 指定已有结果文件")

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

    saved_by_case: Dict[str, Dict] = {}
    if args.score_only:
        result_path = _resolve_result_path(args.from_result)
        if not os.path.exists(result_path):
            logger.error(f"结果文件不存在: {result_path}")
            sys.exit(1)
        saved_records = load_saved_records(result_path)
        saved_by_case = {r["case_id"]: r for r in saved_records}
        logger.info(f"📂 已加载 {len(saved_records)} 条历史结果: {result_path}")

    logger.info(f"共 {len(cases)} 个评测用例")
    logger.info(f"配置: LLM provider={config.get('llm',{}).get('provider')}, "
                f"Judge provider={config.get('judge',{}).get('provider')}")
    logger.info(f"评分维度: {', '.join(dimensions)}")
    if args.dry_run:
        logger.info("🔧 DRY RUN 模式")
    if args.score_only:
        logger.info("⏭️  SCORE-ONLY 模式（跳过 Agent）")

    # 初始化 Judge LLM（仅当需要 LLM 维度且非 dry-run）
    judge_llm = None
    needs_llm = bool(set(dimensions) & LLM_DIMENSIONS)
    if not args.dry_run and needs_llm:
        try:
            judge_llm = get_judge_llm(config)
            logger.info("✅ Judge LLM 初始化成功")
        except Exception as e:
            logger.warning(f"⚠️ Judge LLM 初始化失败: {e}，LLM 评分维度将降级处理")

    # 逐 case 运行
    records = []
    for i, case in enumerate(cases, 1):
        logger.info(f"\n[{i}/{len(cases)}] 运行 {case['id']}...")
        try:
            saved_record = saved_by_case.get(case["id"]) if args.score_only else None
            if args.score_only and not saved_record:
                logger.error(f"❌ 结果文件中未找到 case: {case['id']}")
                records.append({
                    "case_id": case["id"],
                    "stock_code": case.get("stock_code", ""),
                    "timestamp": datetime.now().isoformat(),
                    "dry_run": False,
                    "result_json": None,
                    "analysis_context": {},
                    "trace": [],
                    "scores": {},
                    "total_score": 0,
                    "max_score": 0,
                    "passed": False,
                    "errors": [f"结果文件中未找到 case: {case['id']}"],
                    "dimensions_run": dimensions,
                })
                continue

            record = run_single_case(
                case,
                config,
                judge_llm,
                dry_run=args.dry_run,
                dimensions=dimensions,
                skip_agent=args.score_only,
                saved_record=saved_record,
            )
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
                "max_score": 0,
                "passed": False,
                "errors": [f"执行异常: {e}"],
                "dimensions_run": dimensions,
            })

    # 输出结果
    save_results(records, results_dir)
    print_summary(records)

    # 返回退出码（CI 友好）
    all_passed = all(r.get("passed", False) for r in records)
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
