param([switch]$InstallDrive)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
# A dedicated lab environment is selected consistently after explicit setup.
$labPython = Join-Path $PSScriptRoot ".venv-lab\Scripts\python.exe"
$candidates = @(
  $labPython,
  (Join-Path $env:USERPROFILE "parking-yolo-home\.venv-gpu\Scripts\python.exe"),
  (Join-Path $env:USERPROFILE "parking-vision\.venv-cpu\Scripts\python.exe"),
  (Join-Path $PSScriptRoot ".venv\Scripts\python.exe"),
  (Join-Path $env:USERPROFILE "Desktop\parking-yolo-starter\.venv\Scripts\python.exe"),
  (Join-Path $env:USERPROFILE "OneDrive\Desktop\parking-yolo-starter\.venv\Scripts\python.exe"),
  (Join-Path $env:USERPROFILE "Downloads\parking-yolo-starter\.venv\Scripts\python.exe"),
  "python"
)
# Do not silently switch to another Python after explicit lab setup.
if (Test-Path -LiteralPath (Join-Path $PSScriptRoot ".venv-lab")) {
  if (-not (Test-Path -LiteralPath $labPython -PathType Leaf)) {
    throw "研究室PC環境が不完全です。研究室PC_初回セットアップ.cmd で確認してください。"
  }
  $candidates = @($labPython)
}
foreach ($candidate in $candidates) {
  if ($candidate -eq "python") {
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) { continue }
  } elseif (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
  try {
    & $candidate -c "import cv2, ultralytics; from tracker_selection import select_tracker; select_tracker('tracktrack','')" *> $null
    if ($LASTEXITCODE -ne 0) { continue }
  } catch { continue }
  Write-Host "使用する研究用Python: $candidate"
  if ($InstallDrive) {
    & $candidate -m pip install -r requirements-drive.txt
    if ($LASTEXITCODE -ne 0) { throw "Google Drive用ライブラリのインストールに失敗しました。" }
  }
  & $candidate admin_vision_server.py
  exit $LASTEXITCODE
}
throw "TrackTrack対応のYOLOとOpenCVを利用できるPythonが見つかりません。既存の研究用環境で requirements.txt を確認してください。"
