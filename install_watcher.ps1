$ErrorActionPreference = "Stop"
$watcher = Join-Path $PSScriptRoot "ym_watcher.py"

$pyw = (Get-Command pyw.exe -ErrorAction SilentlyContinue).Source
if ($pyw) {
    $args = '-3 "' + $watcher + '"'
} else {
    $pyw = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
    if (-not $pyw) {
        Write-Host "pythonw.exe / pyw.exe not found in PATH. Install Python 3 first."
        exit 1
    }
    $args = '"' + $watcher + '"'
}

$cmd = '"' + $pyw + '" ' + $args
Set-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "YMRPC Watcher" -Value $cmd
Write-Host "Autostart installed: YMRPC Watcher -> $cmd"
