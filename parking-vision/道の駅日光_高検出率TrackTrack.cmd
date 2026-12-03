@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo 日光：高検出率TrackTrack・監視範囲設定・MP4とCSV保存
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_nikko_segmentation.ps1" -Video "%~1" -SegmentationModel "%~2" -Tracker TrackTrack -Quality Maximum -HighRecall -AllFrames -SaveVideo
if errorlevel 1 echo エラー：モデル・GPUメモリ・追跡設定を確認してください。
pause
