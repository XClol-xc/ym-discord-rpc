Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "YMRPC Watcher" -ErrorAction SilentlyContinue
Write-Host "Autostart removed: YMRPC Watcher"
