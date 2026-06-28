#!/usr/bin/env python
"""Reliability experiment runner using multiprocessing for true parallelism."""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from multiprocessing import Pool
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_cases(cases_file):
    """Load case IDs from cases.jsonl, stripping \\r and whitespace."""
    ids = []
    with open(cases_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip().replace("\r", "")
            if line:
                ids.append(json.loads(line)["id"])
    return ids


def run_one(args_tuple):
    """Run one eval and return result. Top-level function for multiprocessing."""
    case_id, run_idx, config, output_dir, python_path = args_tuple

    log_dir = Path(output_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"{case_id}_run{run_idx}.log"

    start = time.time()
    cmd = [
        python_path,
        str(PROJECT_ROOT / "eval" / "runner.py"),
        "--case", case_id,
        "--config", config,
        "--output-dir", str(log_dir / case_id),
    ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            timeout=1200,
            cwd=str(PROJECT_ROOT),
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        elapsed = time.time() - start
        stdout = proc.stdout.decode("utf-8", errors="replace")
        stderr = proc.stderr.decode("utf-8", errors="replace")

        # Determine status from the verdict summary line
        # Format: "判定: ✅ X PASS  |  ❌ Y FAIL  |  ⚠️ Z INVALID"
        status = "FAIL"
        for line in stdout.split("\n"):
            stripped = line.strip()
            if stripped.startswith("判定:") or (
                "PASS" in stripped and "FAIL" in stripped and "INVALID" in stripped
            ):
                # Parse X/Y/Z from the line
                m_pass = re.search(r"(\d+)\s+PASS", stripped)
                m_fail = re.search(r"(\d+)\s+FAIL", stripped)
                m_invalid = re.search(r"(\d+)\s+INVALID", stripped)
                n_pass = int(m_pass.group(1)) if m_pass else 0
                n_fail = int(m_fail.group(1)) if m_fail else 0
                n_invalid = int(m_invalid.group(1)) if m_invalid else 0

                if n_pass > 0 and n_fail == 0 and n_invalid == 0:
                    status = "PASS"
                elif n_pass == 0 and n_fail == 0 and n_invalid > 0:
                    status = "INVALID"
                else:
                    # Any FAIL or mixed → FAIL
                    status = "FAIL"
                break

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
            "error": None,
        }

    except subprocess.TimeoutExpired:
        return {
            "case_id": case_id, "run": run_idx,
            "status": "TIMEOUT", "elapsed": time.time() - start,
            "error": "timeout 1200s",
        }
    except Exception as e:
        return {
            "case_id": case_id, "run": run_idx,
            "status": "ERROR", "elapsed": time.time() - start,
            "error": str(e),
        }


def main():
    parser = argparse.ArgumentParser(description="Parallel reliability experiment runner")
    parser.add_argument("--cases", "-c", nargs="+", default=None)
    parser.add_argument("--repeats", "-r", type=int, default=2)
    parser.add_argument("--jobs", "-j", type=int, default=6)
    parser.add_argument("--config", "-C", default="eval/config.yaml")
    parser.add_argument("--output-dir", "-o", default=None)
    parser.add_argument("--case-file", default="eval/tasks/cases.jsonl")
    args = parser.parse_args()

    case_file = PROJECT_ROOT / args.case_file
    if args.cases:
        case_ids = args.cases
    else:
        case_ids = load_cases(str(case_file))

    if not case_ids:
        print("No cases found.", flush=True)
        sys.exit(1)

    # Clean case IDs
    case_ids = [c.strip().replace("\r", "") for c in case_ids]

    if args.output_dir:
        output_dir = args.output_dir
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = str(PROJECT_ROOT / "eval" / "results" / f"parallel_{ts}")

    python_path = sys.executable

    total = len(case_ids) * args.repeats
    tasks = [(cid, run, args.config, output_dir, python_path) for cid in case_ids for run in range(1, args.repeats + 1)]

    print(f"=== Parallel Runner: {len(case_ids)} cases x {args.repeats} runs, {args.jobs} workers ===", flush=True)
    print(f"Output: {output_dir}", flush=True)
    print(f"Start: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", flush=True)

    start_time = time.time()
    statuses = {"PASS": 0, "FAIL": 0, "INVALID": 0, "TIMEOUT": 0, "ERROR": 0}

    with Pool(processes=args.jobs) as pool:
        for i, result in enumerate(pool.imap_unordered(run_one, tasks)):
            s = result["status"]
            statuses[s] = statuses.get(s, 0) + 1
            icon = {"PASS": "OK", "FAIL": "!!", "INVALID": "??", "TIMEOUT": "TO", "ERROR": "ERR"}.get(s, "??")
            eta = (time.time() - start_time) / (i + 1) * (total - i - 1) if i > 0 else 0
            err_msg = f" err={result['error']}" if result.get("error") else ""
            print(f"[{i+1}/{total}] {result['case_id']} #{result['run']} {icon} ({result['elapsed']:.0f}s) ETA={eta:.0f}s{err_msg}", flush=True)

    elapsed = time.time() - start_time
    print(f"\nDone: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ({elapsed:.0f}s)", flush=True)
    for s, c in sorted(statuses.items()):
        print(f"  {s}: {c}", flush=True)
    print(f"Results: {output_dir}/", flush=True)


if __name__ == "__main__":
    main()
