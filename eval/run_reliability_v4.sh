#!/bin/bash
# 可靠性实验 v4：P1+P2+R16 全部修复后，5 case × 5 runs
PYTHON="D:/anaconda3/envs/quanlai/python.exe"
RESULTS_DIR="eval/results/reliability_v4"
mkdir -p "$RESULTS_DIR"

cases=("case_001" "case_002" "case_003" "case_004" "case_005")

for case in "${cases[@]}"; do
    for run in {1..5}; do
        echo "=== $(date '+%H:%M:%S') $case run $run/5 ==="
        "$PYTHON" eval/runner.py --case "$case" --output-dir "$RESULTS_DIR/$case"
    done
done

echo "=== $(date '+%H:%M:%S') Done. 25 runs completed. ==="
