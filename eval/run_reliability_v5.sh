#!/bin/bash
# 可靠性实验 v5：P1+P2+R16+P4+P5 全部修复后，5 case × 5 runs
# v5 = v4 + P4(case_005 兜底修复) + P5(事实卡片)
PYTHON="D:/anaconda3/envs/quanlai/python.exe"
RESULTS_DIR="eval/results/reliability_v5"
mkdir -p "$RESULTS_DIR"

cases=("case_001" "case_002" "case_003" "case_004" "case_005")

for case in "${cases[@]}"; do
    for run in {1..5}; do
        echo "=== $(date '+%H:%M:%S') $case run $run/5 ==="
        "$PYTHON" eval/runner.py --case "$case" --output-dir "$RESULTS_DIR/$case"
    done
done

echo "=== $(date '+%H:%M:%S') Done. 25 runs completed. ==="
