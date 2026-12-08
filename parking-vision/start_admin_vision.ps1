$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$candidates = @(
  (Join-Path $env:USERPROFILE "parking-yolo-home\.venv-gpu\Scripts\python.exe"),
  (Join-Path $env:USERPROFILE "parking-vision\.venv-cpu\Scripts\python.exe"),
  (Join-Path $PSScriptRoot ".venv\Scripts\python.exe"),
  (Join-Path $env:USERPROFILE "Desktop\parking-yolo-starter\.venv\Scripts\python.exe"),
  (Join-Path $env:USERPROFILE "OneDrive\Desktop\parking-yolo-starter\.venv\Scripts\python.exe"),
  (Join-Path $env:USERPROFILE "Downloads\parking-yolo-starter\.venv\Scripts\python.exe"),
  "python"
)
foreach ($candidate in $candidates) {
  if ($candidate -eq "python") {
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) { continue }
  } elseif (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
  try {
    & $candidate -c "import cv2, ultralytics" *> $null
    if ($LASTEXITCODE -ne 0) { continue }
  } catch { continue }
  Write-Host "使用する研究用Python: $candidate"
  & $candidate admin_vision_server.py
  exit $LASTEXITCODE
}
throw "YOLOとOpenCVを利用できるPythonが見つかりません。"
