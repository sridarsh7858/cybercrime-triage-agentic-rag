# Chain, unattended: (1) wait until training run 1 (models/hing-roberta) has its test report,
# (2) generate the remaining augmented rows with local Ollama (needs the GPU, so not during training),
# (3) free the GPU, (4) training run 2 = data v2 (14 categories incl. synthetic cyber_attack) + augmentation.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/after_run1.ps1   (log: models/after_run1.log)
$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONUTF8 = "1"
function Say($m) { $line = "[$(Get-Date -Format HH:mm:ss)] $m"; Write-Host $line; Add-Content models/after_run1.log $line }

Say "waiting for run 1 to finish (models/hing-roberta/test_report.txt)"
while (-not (Test-Path "models/hing-roberta/test_report.txt")) { Start-Sleep -Seconds 60 }
Start-Sleep -Seconds 30
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*scripts/finetune.py*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Say "run 1 done. Starting augmentation (Ollama llama3.2)"

$env:PYTHONPATH = "scripts"
for ($i = 1; $i -le 5; $i++) {          # augment_rare.py resumes from aug_rows.csv after any error
    uv run python scripts/augment_rare.py *>> data/i4c_cyberguard/augmented/run2.log
    if ($LASTEXITCODE -eq 0) { break }
    Say "augmentation attempt $i failed, retrying"
    Start-Sleep -Seconds 20
}
Remove-Item Env:PYTHONPATH
Say "augmentation finished: $((Import-Csv data/i4c_cyberguard/augmented/aug_rows.csv).Count) augmented rows"

ollama stop llama3.2 | Out-Null
Start-Sleep -Seconds 10
Say "starting training run 2: data v2 + augmentation"
& "$PSScriptRoot/train_until_done.ps1" -Aug -Data v2 *>&1 | Tee-Object -FilePath models/after_run1_train.log
Say "run 2 finished (see models/hing-roberta_v2_aug/test_report.txt)"
