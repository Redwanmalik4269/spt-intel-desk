<#
  Registers a Windows Task Scheduler job that runs run_desktop.ps1 at 13:45 and 19:15,
  Sunday to Thursday (Bangladesh working days), while you are logged in. If the PC was
  asleep at that time, the task runs as soon as it wakes (StartWhenAvailable).

  Run once in PowerShell:   powershell -ExecutionPolicy Bypass -File desktop\register_task.ps1
  Remove later:             Unregister-ScheduledTask -TaskName "SPT Intel Desk data" -Confirm:$false
#>
$script = (Resolve-Path "$PSScriptRoot\run_desktop.ps1").Path
$days = @("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday")
$triggers = @(
  (New-ScheduledTaskTrigger -Weekly -DaysOfWeek $days -At "13:45"),
  (New-ScheduledTaskTrigger -Weekly -DaysOfWeek $days -At "19:15")
)
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
  -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`""
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries `
  -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName "SPT Intel Desk data" -Trigger $triggers -Action $action -Settings $settings `
  -Description "Collects public economic data and pushes it to GitHub (desktop fallback)" -Force
Write-Output "Registered. Test it now with:  Start-ScheduledTask -TaskName 'SPT Intel Desk data'"
