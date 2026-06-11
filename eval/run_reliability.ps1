# 可靠性实验：每个 case 跑 5 遍
$python = 'D:\anaconda3\envs\quanlai\python.exe'

New-Item -ItemType Directory -Force -Path "eval\results\reliability_v2" | Out-Null

$cases = @("case_001", "case_002", "case_003", "case_004", "case_005")

foreach ($case in $cases) {
    for ($run = 1; $run -le 5; $run++) {
        Write-Host "=== $(Get-Date -Format 'HH:mm:ss') $case run $run/5 ==="
        & "$python" eval/runner.py --case $case --output-dir "eval/results/reliability_v2/$case"
    }
}

Write-Host "=== $(Get-Date -Format 'HH:mm:ss') Done. 25 runs completed. ==="
