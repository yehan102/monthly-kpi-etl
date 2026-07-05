# Monthly KPI ETL - Windows Task Scheduler Setup
# Run this script ONCE in PowerShell as Administrator to register the task.
# After that, it runs automatically on the 5th of every month at 7:00 AM.
#
# To run:
#   Right-click PowerShell -> "Run as Administrator"
#   cd C:\Users\yehan\Claude\Projects\monthly_kpi_etl
#   .\setup_scheduler.ps1

$TaskName   = "Monthly KPI ETL Pipeline"
$ScriptPath = "/mnt/c/Users/yehan/Claude/Projects/monthly_kpi_etl/run_etl.sh"

$action  = New-ScheduledTaskAction `
    -Execute "wsl.exe" `
    -Argument "bash $ScriptPath"

$trigger = New-ScheduledTaskTrigger `
    -Monthly `
    -DaysOfMonth 5 `
    -At "07:00AM"

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 3) `
    -RestartCount 2 `
    -RestartInterval (New-TimeSpan -Minutes 30)

# Remove existing task if it exists
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed existing task."
}

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action   $action `
    -Trigger  $trigger `
    -Settings $settings `
    -RunLevel Highest `
    -Description "Downloads monthly KPI files from Bunnings Connect and loads them into Postgres."

Write-Host ""
Write-Host "Task registered successfully!" -ForegroundColor Green
Write-Host "Name    : $TaskName"
Write-Host "Runs on : 5th of every month at 7:00 AM"
Write-Host "Logs at : C:\Users\yehan\Claude\Projects\monthly_kpi_etl\logs\"
Write-Host ""
Write-Host "To run it manually right now:"
Write-Host "  Start-ScheduledTask -TaskName '$TaskName'"
