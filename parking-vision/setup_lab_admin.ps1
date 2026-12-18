# Research PC: prepare a local, isolated Windows environment and launch.
param([switch]$PrepareOnly)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$venv = Join-Path $PSScriptRoot ".venv-lab"
$python = Join-Path $venv "Scripts\python.exe"

Write-Host "===== 研究室PC / 管理者アプリの初期準備 ====="
Write-Host "このフォルダ専用のPython環境を準備します。既存のGPU環境・設定・録画は変更しません。"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    if (Test-Path -LiteralPath $venv) {
        throw ".venv-lab が存在しますがPythonがありません。既存フォルダを確認してから再実行してください。"
    }
    $created = $false
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($version in @("3.11", "3.12")) {
            try {
                & py "-$version" -c "import sys; assert sys.version_info[:2] in ((3,11),(3,12))" *> $null
                if ($LASTEXITCODE -ne 0) { continue }
            } catch { continue }
            & py "-$version" -m venv $venv
            if ($LASTEXITCODE -ne 0) { throw "仮想環境の作成に失敗しました。" }
            $created = $true
            break
        }
    }
    if (-not $created -and (Get-Command python -ErrorAction SilentlyContinue)) {
        try {
            & python -c "import sys; assert sys.version_info[:2] in ((3,11),(3,12))" *> $null
            if ($LASTEXITCODE -eq 0) { $created = $true }
        } catch { $created = $false }
        if ($created) {
            & python -m venv $venv
            if ($LASTEXITCODE -ne 0) { throw "仮想環境の作成に失敗しました。" }
        }
    }
    if (-not $created) { throw "Python 3.11または3.12が必要です。大学のPCへの導入許可を確認してください。" }
}
if (-not (Test-Path -LiteralPath (Join-Path $venv "pyvenv.cfg") -PathType Leaf)) {
    throw ".venv-lab がPython仮想環境ではありません。既存環境を変更せず停止します。"
}
& $python -c "import sys; assert sys.prefix != sys.base_prefix and sys.version_info[:2] in ((3,11),(3,12))"
if ($LASTEXITCODE -ne 0) { throw "Python 3.11/3.12の独立した仮想環境が必要です。" }

Write-Host "[準備] YOLO、OpenCV、Google Drive連携"
& $python -m pip install -r requirements.txt -r requirements-drive.txt
if ($LASTEXITCODE -ne 0) {
    throw "依存ライブラリを導入できません。大学のネットワーク、空き容量、インストール権限を確認してください。"
}
& $python -c "import sys,cv2,ultralytics,torch,tkinter; from tracker_selection import select_tracker; from drive_recordings import libraries; select_tracker('tracktrack',''); libraries(); print('Python:',sys.version.split()[0]); print('YOLO:',ultralytics.__version__); print('OpenCV:',cv2.__version__); print('CUDA:',torch.cuda.is_available())"
if ($LASTEXITCODE -ne 0) { throw "YOLO、TrackTrack、OpenCV、ファイル選択またはDriveの依存関係を確認できません。" }

Write-Host "[OK] 研究室PC用の判定環境を準備しました。"
$manifest = Join-Path (Split-Path -Parent $PSScriptRoot) "TRANSFER-MANIFEST.json"
if (Test-Path -LiteralPath $manifest -PathType Leaf) {
    $transfer = Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($entry in $transfer.missing_models) {
        Write-Warning ("移行時に未収録だったモデル: {0} / {1} / {2}" -f $entry.profile, $entry.type, $entry.filename)
    }
    foreach ($entry in $transfer.missing_source) {
        Write-Warning ("移行時に未収録だったプログラム: {0}。最新版ZIPを取得してください。" -f $entry)
    }
} else {
    Write-Host "GitHub版だけの場合、以前の個別モデル・日光校正はPC移行ZIPから別途用意してください。"
}

Write-Host "管理者とGoogle Driveには各PCでログインし、最初はローカル判定で映像と区画の一致を確認してください。"
Write-Host "クラウド送信・カメラ共有は自動では開始しません。"
if ($PrepareOnly) { exit 0 }
& $python admin_vision_server.py
exit $LASTEXITCODE
