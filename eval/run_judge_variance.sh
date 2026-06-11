#!/bin/bash
# P1: judge variance isolation — 固定 agent 输出，同一 judge 打分 5 遍
PYTHON="D:/anaconda3/envs/quanlai/python.exe"
BASE="eval/eval/results/reliability_v3"
TMP="eval/eval/results/judge_variance_test"
mkdir -p "$TMP"

# 4 个测试目标：static 全过，分数完全取决于 judge
# case_001 165329: old factual=0 (static=pass, judge=0)
# case_001 170615: old factual=2 (static=pass, judge=2)
# case_002 205513: old factual=0 (static=pass, judge=0)
# case_002 172629: old factual=2 (static=pass, judge=2)

declare -A tests=(
    ["case_001_165329"]="$BASE/case_001/eval_20260609_165329.jsonl|case_001"
    ["case_001_170615"]="$BASE/case_001/eval_20260609_170615.jsonl|case_001"
    ["case_002_205513"]="$BASE/case_002/eval_20260609_205513.jsonl|case_002"
    ["case_002_172629"]="$BASE/case_002/eval_20260609_172629.jsonl|case_002"
)

for key in case_001_165329 case_001_170615 case_002_205513 case_002_172629; do
    IFS='|' read -r jsonl case_id <<< "${tests[$key]}"
    echo "=== $(date '+%H:%M:%S') Judge variance test: $key (5 runs) ==="
    for run in {1..5}; do
        echo "--- run $run/5 ---"
        "$PYTHON" eval/runner.py \
            --case "$case_id" \
            --score-only \
            --from-result "$jsonl" \
            --factual-consistency \
            --output-dir "$TMP/$key"
    done
done

echo "=== $(date '+%H:%M:%S') Judge variance tests done. ==="
