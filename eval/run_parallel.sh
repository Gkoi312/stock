#!/bin/bash
# 并行可靠性实验脚本
# 用法:
#   bash eval/run_parallel.sh                          # 全部 5 case × 5 runs，4 并发
#   bash eval/run_parallel.sh -c case_001              # 单 case × 5 runs
#   bash eval/run_parallel.sh -j 2 -r 3                # 2 并发，每个 case 跑 3 次
#   bash eval/run_parallel.sh -C config_temperature.yaml  # 使用其他配置文件

set -e

PYTHON="/home/airan/miniconda3/envs/quanlai/bin/python"
BASE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
RESULT_BASE="results"       # 相对于 eval/ 的输出目录
CONFIG_FILE="config.yaml"   # 默认配置
JOBS=6                      # 并发数
REPEATS=5                   # 每个 case 重复次数
CASES=("case_001" "case_002" "case_003" "case_004" "case_005")
LABEL=""                    # 实验标签，自动生成时间戳

usage() {
    echo "用法: bash eval/run_parallel.sh [选项]"
    echo "  -c CASE      只跑指定 case (默认全部)"
    echo "  -r N         每 case 重复 N 次 (默认 5)"
    echo "  -j N         并发数 (默认 4)"
    echo "  -C CONFIG    配置文件路径，相对于 eval/ (默认 config.yaml)"
    echo "  -L LABEL     实验标签 (默认自动生成时间戳)"
    echo "  -h           帮助"
    exit 0
}

while getopts "c:r:j:C:L:h" opt; do
    case $opt in
        c) CASES=("$OPTARG") ;;
        r) REPEATS=$OPTARG ;;
        j) JOBS=$OPTARG ;;
        C) CONFIG_FILE="$OPTARG" ;;
        L) LABEL="$OPTARG" ;;
        h) usage ;;
        *) usage ;;
    esac
done

[ -z "$LABEL" ] && LABEL="$(date +%Y%m%d_%H%M%S)"
TASK_DIR="$RESULT_BASE/parallel_$LABEL"
TMP_DIR="/tmp/eval_parallel_$LABEL"
mkdir -p "$TMP_DIR"

TOTAL=$(( ${#CASES[@]} * REPEATS ))
echo "================================================"
echo "并行可靠性实验"
echo "  Case:     ${CASES[*]}"
echo "  重复:     $REPEATS 次/case"
echo "  总任务:   $TOTAL"
echo "  并发:     $JOBS"
echo "  配置:     $CONFIG_FILE"
echo "  结果目录: eval/$TASK_DIR/"
echo "  标签:     $LABEL"
echo "  开始:     $(date '+%Y-%m-%d %H:%M:%S')"
echo "================================================"

cd "$BASE_DIR"

# 计数信号量: 用文件记录运行中的任务数
running=0
completed=0
failed=0

# 单次运行的函数
run_one() {
    local case="$1" run="$2" config="$3" task_dir="$4" tmp_dir="$5"
    local log="$tmp_dir/${case}_run${run}.log"
    local start=$(date +%s)
    echo "[$(date +%H:%M:%S)] $case #$run 开始" > "$log"

    if "$PYTHON" eval/runner.py \
        --case "$case" \
        --config "eval/$config" \
        --output-dir "$task_dir/$case" \
        >> "$log" 2>&1; then

        local dur=$(( $(date +%s) - start ))
        local total_line=$(grep -E "^[a-z].*PASS|^[a-z].*FAIL|^[a-z].*INVALID" "$log" | tail -1)
        echo "[$(date +%H:%M:%S)] $case #$run ✅ ${dur}s $total_line" | tee -a "$log"
        return 0
    else
        local dur=$(( $(date +%s) - start ))
        echo "[$(date +%H:%M:%S)] $case #$run ❌ FAIL ${dur}s" | tee -a "$log"
        return 1
    fi
}

# 生成所有任务列表
tasks=()
for case in "${CASES[@]}"; do
    for ((run=1; run<=REPEATS; run++)); do
        tasks+=("$case $run")
    done
done

# 主调度循环（阻塞式，不使用 wait -n）
declare -A pids=()

for task in "${tasks[@]}"; do
    read case run <<< "$task"

    # 等有空位
    while [ $(jobs -rp | wc -l) -ge "$JOBS" ]; do
        sleep 2
    done

    run_one "$case" "$run" "$CONFIG_FILE" "$TASK_DIR" "$TMP_DIR" &
    pids["$!"]="$case #$run"
    running=$((running + 1))
    echo "  启动 $case #$run ($running/$TOTAL 已启动, $(jobs -rp | wc -l) 运行中)"
done

# 等待全部完成
echo ""
echo "等待剩余 $(jobs -rp | wc -l) 个任务完成..."
wait

# 统计
echo ""
echo "================================================"
echo "全部完成 — $(date '+%Y-%m-%d %H:%M:%S')"
echo "================================================"

# 简要汇总
total_pass=0 total_fail=0 total_invalid=0
for f in "$TMP_DIR"/*.log; do
    if grep -q "PASS" "$f" 2>/dev/null; then
        total_pass=$((total_pass + 1))
    elif grep -q "FAIL" "$f" 2>/dev/null; then
        total_fail=$((total_fail + 1))
    else
        total_invalid=$((total_invalid + 1))
    fi
done

echo "PASS: $total_pass  FAIL: $total_fail  INVALID: $total_invalid"
echo "结果: eval/$TASK_DIR/"
echo "日志: $TMP_DIR/"
