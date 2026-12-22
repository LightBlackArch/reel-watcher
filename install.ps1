# Reel Watcher for Windows. Run it again to update.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$ref = if ($env:REEL_WATCHER_REF) { $env:REEL_WATCHER_REF } else { 'main' }
$url = "https://raw.githubusercontent.com/LightBlackArch/reel-watcher/$ref"
$app = "$HOME\.local\share\reel-watcher\app"

Write-Host "`n1/3 Downloading Reel Watcher"
New-Item -ItemType Directory -Force $app | Out-Null
foreach ($f in 'watch.py', 'ig.js', 'player.html') {
    Invoke-WebRequest -UseBasicParsing "$url/$f" -OutFile "$app\$f"
}

Write-Host "`n2/3 Getting what it needs"
$env:Path = "$HOME\.local\bin;$env:Path"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    powershell -NoProfile -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
}
$uv = (Get-Command uv).Source
& $uv sync --script "$app\watch.py"
if ($LASTEXITCODE) { throw 'Could not set up Python for Reel Watcher.' }

Write-Host "`n3/3 Adding it to your apps"
$uvw = Join-Path (Split-Path $uv) 'uvw.exe'   # uv without the black window
if (-not (Test-Path $uvw)) { $uvw = $uv }
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in 'Desktop', 'Programs') {
    $link = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath($folder)) 'Reel Watcher.lnk'))
    $link.TargetPath = $uvw
    $link.Arguments = "run --script `"$app\watch.py`""
    $link.WorkingDirectory = $app
    $link.IconLocation = 'imageres.dll,18'
    $link.Save()
}
Write-Host "`nDone. `"Reel Watcher`" is on your desktop and in the start menu."
if (-not $env:CI) {
    Write-Host 'Starting it now. Log in to Instagram once.'
    Start-Process $uvw "run --script `"$app\watch.py`""
}
