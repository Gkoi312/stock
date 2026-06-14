#!/bin/bash
# 可靠性实验 V7：P2 修复后（judge 反观望偏见 + analyst 传入置信度），5 case × 5 runs
# v7 = v6 + fix(judge prompt 允许观望) + fix(analyst 传入 debate_confidence)

set -e

PYTHON="/home/airan/miniconda3/envs/quanlai/bin/python"
RESULTS_DIR="results/reliability_v7"
BASE_DIR="$(cd "$(dirname "$0")/.." && pwd)"

cd "$BASE_DIR"
mkdir -p "eval/$RESULTS_DIR"

cases=("case_001" "case_002" "case_003" "case_004" "case_005")
total_runs=$(( ${#cases[@]} * 5 ))
current=0

echo "================================================"
echo "V7 可靠性实验：5 case × 5 runs = 25 runs total"
echo "开始时间: $(date '+%Y-%m-%d %H:%M:%S')"
echo "================================================"

for case in "${cases[@]}"; do
    for run in {1..5}; do
        current=$((current + 1))
        echo ""
        echo "=== [$(date '+%H:%M:%S')] $case run $run/5 ($current/$total_runs) ==="
        "$PYTHON" eval/runner.py \
            --case "$case" \
            --output-dir "$RESULTS_DIR/$case"
        echo "  ✅ $case run $run done"
    done
done

echo ""
echo "================================================"
echo "V7 实验完成！结束时间: $(date '+%Y-%m-%d %H:%M:%S')"
echo "结果目录: eval/$RESULTS_DIR/"
echo "================================================"
