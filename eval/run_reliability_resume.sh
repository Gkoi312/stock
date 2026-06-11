#!/bin/bash
# 可靠性实验 v2 续跑 — 仅补跑中断后缺失的 runs
PYTHON="D:/anaconda3/envs/quanlai/python.exe"
RESULTS_DIR="eval/results/reliability_v2"

echo "=== Step 1: Rescore case_001 run 1 (fix scoring_error) ==="
"$PYTHON" eval/runner.py \
    --case case_001 \
    --score-only \
    --from-result "$RESULTS_DIR/case_001/eval_20260609_163325.jsonl" \
    --output-dir "$RESULTS_DIR/case_001"

echo "=== Step 2: case_002 remaining runs ==="
for run in 4 5; do
    echo "--- $(date '+%H:%M:%S') case_002 run $run/5 ---"
    "$PYTHON" eval/runner.py --case case_002 --output-dir "$RESULTS_DIR/case_002"
done

echo "=== Step 3: case_003 5 runs ==="
for run in {1..5}; do
    echo "--- $(date '+%H:%M:%S') case_003 run $run/5 ---"
    "$PYTHON" eval/runner.py --case case_003 --output-dir "$RESULTS_DIR/case_003"
done

echo "=== Step 4: case_004 5 runs ==="
for run in {1..5}; do
    echo "--- $(date '+%H:%M:%S') case_004 run $run/5 ---"
    "$PYTHON" eval/runner.py --case case_004 --output-dir "$RESULTS_DIR/case_004"
done

echo "=== Step 5: case_005 5 runs ==="
for run in {1..5}; do
    echo "--- $(date '+%H:%M:%S') case_005 run $run/5 ---"
    "$PYTHON" eval/runner.py --case case_005 --output-dir "$RESULTS_DIR/case_005"
done

echo "=== $(date '+%H:%M:%S') All done. ==="
