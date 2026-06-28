#!/usr/bin/env python
"""Batch parallel runner for reliability experiments. Cross-platform replacement for run_parallel.sh."""
import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path


def load_case_ids(cases_file: str) -> list:
    """Load all case IDs from cases.jsonl."""
    ids = []
    with open(cases_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                ids.append(json.loads(line)["id"])
    return ids


def run_one(case_id: str, run_idx: int, config: str, output_dir: str, python: str) -> dict:
    """Run a single case evaluation. Returns result dict."""
    log_file = Path(output_dir) / f"{case_id}_run{run_idx}.log"
    start = time.time()

    cmd = [
        python, "eval/runner.py",
        "--case", case_id,
        "--config", config,
        "--output-dir", str(Path(output_dir) / case_id),
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            timeout=1200,  # 20 min timeout per case
            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        elapsed = time.time() - start
        stdout = result.stdout.decode("utf-8", errors="replace") if result.stdout else ""
        stderr = result.stderr.decode("utf-8", errors="replace") if result.stderr else ""

        # Parse result from stdout (runner outputs emoji + status markers)
        status = "FAIL"
        if "✅" in stdout or "PASS" in stdout:
            status = "PASS"
        elif "⚠️" in stdout or "INVALID" in stdout:
            status = "INVALID"
        elif "❌" in stdout or "FAIL" in stdout:
            status = "FAIL"
        elif "agent_error" in stdout:
            status = "INVALID"

        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(stdout)
            if stderr:
                f.write("\n\n=== STDERR ===\n")
                f.write(stderr)

        return {
            "case_id": case_id,
            "run": run_idx,
            "status": status,
            "elapsed": elapsed,
            "log_file": str(log_file),
            "error": None,
        }
    except subprocess.TimeoutExpired:
        elapsed = time.time() - start
        return {
            "case_id": case_id,
            "run": run_idx,
            "status": "TIMEOUT",
            "elapsed": elapsed,
            "log_file": str(log_file),
            "error": "timeout after 1200s",
        }
    except Exception as e:
        elapsed = time.time() - start
        return {
            "case_id": case_id,
            "run": run_idx,
            "status": "ERROR",
            "elapsed": elapsed,
            "log_file": str(log_file),
            "error": str(e),
        }


def main():
    project_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Batch parallel reliability runner")
    parser.add_argument("--cases", "-c", nargs="+", default=None, help="Case IDs (default: all from cases.jsonl)")
    parser.add_argument("--repeats", "-r", type=int, default=3, help="Runs per case (default: 3)")
    parser.add_argument("--jobs", "-j", type=int, default=8, help="Concurrency (default: 8)")
    parser.add_argument("--config", "-C", default="eval/config.yaml", help="Config file path")
    parser.add_argument("--output-dir", "-o", default=None, help="Output directory")
    parser.add_argument("--python", default=sys.executable, help="Python interpreter path")
    parser.add_argument("--case-file", default="eval/tasks/cases.jsonl", help="Path to cases.jsonl")
    args = parser.parse_args()

    # Resolve cases
    if args.cases:
        case_ids = args.cases
    else:
        case_file = project_root / args.case_file
        case_ids = load_case_ids(str(case_file))

    if not case_ids:
        print("No cases found.")
        sys.exit(1)

    # Output dir
    if args.output_dir:
        output_dir = args.output_dir
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = str(project_root / "eval" / "results" / f"batch_{ts}")

    total_tasks = len(case_ids) * args.repeats

    print("=" * 60, flush=True)
    print("Batch Parallel Runner", flush=True)
    print(f"  Cases:     {len(case_ids)}", flush=True)
    print(f"  Repeats:   {args.repeats}", flush=True)
    print(f"  Total:     {total_tasks} tasks", flush=True)
    print(f"  Concurrency: {args.jobs}", flush=True)
    print(f"  Config:    {args.config}", flush=True)
    print(f"  Output:    {output_dir}", flush=True)
    print(f"  Start:     {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    print("=" * 60, flush=True)

    # Build task list
    tasks = [(case_id, run_idx) for case_id in case_ids for run_idx in range(1, args.repeats + 1)]

    os.makedirs(output_dir, exist_ok=True)

    results = []
    completed = 0
    start_time = time.time()

    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        futures = {
            executor.submit(run_one, case_id, run_idx, args.config, output_dir, args.python): (case_id, run_idx)
            for case_id, run_idx in tasks
        }

        for future in as_completed(futures):
            case_id, run_idx = futures[future]
            try:
                r = future.result()
                results.append(r)
                completed += 1
                icon = {"PASS": "OK", "FAIL": "!!", "INVALID": "??", "TIMEOUT": "TO", "ERROR": "ERR"}.get(r["status"], "??")
                eta = (time.time() - start_time) / completed * (total_tasks - completed) if completed > 0 else 0
                print(f"[{completed}/{total_tasks}] {case_id} #{run_idx} {icon} ({r['elapsed']:.0f}s) ETA={eta:.0f}s" + (f" err={r['error']}" if r.get('error') else ""), flush=True)
            except Exception as e:
                results.append({"case_id": case_id, "run": run_idx, "status": "EXCEPTION", "error": str(e)})
                completed += 1

    # Summary
    elapsed_total = time.time() - start_time
    status_counts = {}
    for r in results:
        status_counts[r["status"]] = status_counts.get(r["status"], 0) + 1

    print(flush=True)
    print("=" * 60, flush=True)
    print(f"Complete -- {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ({elapsed_total:.0f}s)", flush=True)
    for status, count in sorted(status_counts.items()):
        print(f"  {status}: {count}", flush=True)
    print(f"  Results: {output_dir}/", flush=True)
    print("=" * 60, flush=True)

    # Write summary
    summary_file = Path(output_dir) / "batch_summary.json"
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "config": args.config,
            "cases": case_ids,
            "repeats": args.repeats,
            "concurrency": args.jobs,
            "total_tasks": total_tasks,
            "elapsed_total_s": elapsed_total,
            "status_counts": status_counts,
            "results": results,
        }, f, ensure_ascii=False, indent=2)

    # Exit code
    fail_count = status_counts.get("FAIL", 0) + status_counts.get("ERROR", 0) + status_counts.get("TIMEOUT", 0)
    sys.exit(0 if fail_count == 0 else 1)


if __name__ == "__main__":
    main()
