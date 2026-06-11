#!/bin/bash
# P2+R16 验证：case_001 + case_002 各跑 3 次
PYTHON="D:/anaconda3/envs/quanlai/python.exe"
RESULTS_DIR="eval/results/p2r16_verify"
mkdir -p "$RESULTS_DIR"

for case in case_001 case_002; do
    for run in {1..3}; do
        echo "=== $(date '+%H:%M:%S') $case run $run/3 ==="
        "$PYTHON" eval/runner.py --case "$case" --output-dir "$RESULTS_DIR/$case"
    done
done

echo "=== $(date '+%H:%M:%S') P2+R16 verification done. ==="
