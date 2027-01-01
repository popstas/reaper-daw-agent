Remove-Item "$HOME\zz-dlg.txt" -ErrorAction SilentlyContinue
$a=New-ScheduledTaskAction -Execute powershell.exe -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File $HOME\loaddialog.ps1"
Register-ScheduledTask -TaskName zz-reaper-dlg -Action $a -Principal (New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive) -Force | Out-Null
Start-ScheduledTask -TaskName zz-reaper-dlg; $i=0
while(-not (Test-Path "$HOME\zz-dlg.txt") -and $i -lt 95){ Start-Sleep 1; $i++ }
if(Test-Path "$HOME\zz-dlg.txt"){ Get-Content "$HOME\zz-dlg.txt"; Unregister-ScheduledTask -TaskName zz-reaper-dlg -Confirm:$false } else { "still waiting for idle" }
Start-Sleep 3; "alive " + (Get-Item "$env:APPDATA\REAPER\bridge\alive.txt").LastWriteTime.ToString('HH:mm:ss') + " now " + (Get-Date).ToString('HH:mm:ss')
