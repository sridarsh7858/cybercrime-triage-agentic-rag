# Run scripts/finetune.py unattended until it finishes (test_report.txt written).
# On a crash (e.g. CUDA out of memory on the 4 GB laptop GPU) it restarts with --resume,
# which continues from the last saved point (at most --ckpt-every batches are redone).
# A watchdog kills the process if train.log has not changed for 5 minutes (a hung CUDA process).
#
# Usage (from the project root):
#   powershell -ExecutionPolicy Bypass -File scripts/train_until_done.ps1          # run without augmentation
#   powershell -ExecutionPolicy Bypass -File scripts/train_until_done.ps1 -Aug     # run with --aug
#   powershell -ExecutionPolicy Bypass -File scripts/train_until_done.ps1 -Aug -Data v2   # + cyber_attack (14 cats)
param(
    [switch]$Aug,
    [ValidateSet("v1", "v2", "iitk")] [string]$Data = "v1",
    [string]$AugFile = "",
    [int]$MaxAttempts = 15,
    [int]$StaleMinutes = 5
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$name = "hing-roberta" + $(if ($Data -ne "v1") { "_$Data" } else { "" }) + $(if ($Aug) { "_aug" } else { "" })
$out = Join-Path "models" $name
New-Item -ItemType Directory -Force $out | Out-Null
$log = Join-Path $out "train.log"
$report = Join-Path $out "test_report.txt"
$extra = @("--resume")
if ($Aug) { $extra += "--aug" }
if ($Data -ne "v1") { $extra += @("--data", $Data) }
if ($AugFile) { $extra += @("--aug-file", $AugFile) }

for ($i = 1; $i -le $MaxAttempts; $i++) {
    if (Test-Path $report) { break }
    Write-Host "[$(Get-Date -Format HH:mm:ss)] attempt $i of $MaxAttempts : uv run python scripts/finetune.py $extra"
    $p = Start-Process -FilePath "uv" -ArgumentList (@("run", "python", "scripts/finetune.py") + $extra) `
        -NoNewWindow -PassThru -RedirectStandardError (Join-Path $out "stderr_$i.log")
    $started = Get-Date
    while (-not $p.HasExited) {
        Start-Sleep -Seconds 30
        # count from this attempt's start too, so an old train.log does not kill a fresh resume
        $lastSeen = $started
        if ((Test-Path $log) -and (Get-Item $log).LastWriteTime -gt $started) { $lastSeen = (Get-Item $log).LastWriteTime }
        if (((Get-Date) - $lastSeen).TotalMinutes -gt $StaleMinutes) {
            Write-Host "[$(Get-Date -Format HH:mm:ss)] no progress for $StaleMinutes min: killing the hung process"
            Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*scripts/finetune.py*" } |
                ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
            break
        }
    }
    # make sure nothing from this attempt still holds the GPU
    Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*scripts/finetune.py*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    if (Test-Path $report) { break }
    Write-Host "[$(Get-Date -Format HH:mm:ss)] attempt $i ended without a test report; restarting in 20 s"
    Start-Sleep -Seconds 20
}

if (Test-Path $report) {
    Write-Host "DONE. Results:"
    Get-Content $report
} else {
    Write-Host "Stopped after $MaxAttempts attempts without finishing. See $log and $out\stderr_*.log"
    exit 1
}
