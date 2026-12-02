<#
  Desktop fallback runner (Windows). Runs the same pipeline on your PC and pushes the data.

  Use it when Bangladeshi sites block or time out for GitHub's servers. See README section
  "Desktop fallback". One-time setup: install Git for Windows and Python 3.12, clone the repo,
  sign in to GitHub once (git push works), then run desktop\register_task.ps1.

  Run by hand:   powershell -ExecutionPolicy Bypass -File desktop\run_desktop.ps1
#>
param(
  [string]$RepoPath = (Resolve-Path "$PSScriptRoot\.."),
  [string[]]$Only = @()
)
$ErrorActionPreference = "Stop"
Set-Location $RepoPath
$log = Join-Path $PSScriptRoot "last_run.log"
Start-Transcript -Path $log -Force | Out-Null
try {
  git pull --rebase
  if (-not (Test-Path ".venv")) { py -3 -m venv .venv }
  & .\.venv\Scripts\python.exe -m pip install -q -r requirements.txt

  $env:SPT_RUNNER = "desktop"
  $runArgs = @("-m", "pipeline.run", "--runner", "desktop", "--no-export")
  if ($Only.Count -gt 0) { $runArgs += "--only"; $runArgs += $Only }
  & .\.venv\Scripts\python.exe @runArgs

  # The desktop commits only data/ (not site/data). The "Rebuild site data" workflow on GitHub
  # rebuilds the site JSON when this push arrives, which avoids merge conflicts in site files.
  git add data/master data/state data/probe data/refresh_log.csv
  git diff --cached --quiet
  if ($LASTEXITCODE -ne 0) {
    git commit -m ("data: desktop run " + (Get-Date -Format "yyyy-MM-ddTHH:mm"))
    for ($i = 1; $i -le 3; $i++) {
      git pull --rebase
      git push
      if ($LASTEXITCODE -eq 0) { break }
      Start-Sleep -Seconds 10
    }
  } else {
    Write-Output "No data changes."
  }

  # Optional: open/close GitHub Issues for sources that failed on this PC.
  # Set two user environment variables once: SPT_GITHUB_TOKEN (fine-grained token with
  # Issues: read/write on this repo only) and SPT_GITHUB_REPOSITORY (e.g. yourname/spt-intel-desk).
  if ($env:SPT_GITHUB_TOKEN -and $env:SPT_GITHUB_REPOSITORY) {
    $env:GITHUB_TOKEN = $env:SPT_GITHUB_TOKEN
    $env:GITHUB_REPOSITORY = $env:SPT_GITHUB_REPOSITORY
    & .\.venv\Scripts\python.exe -m pipeline.issues --runner desktop
  }
}
finally {
  Stop-Transcript | Out-Null
}
