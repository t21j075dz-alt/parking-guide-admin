@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo Nikko high recall - TrackTrack / select parking ROI / save MP4 and CSV
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_nikko_segmentation.ps1" -Video "%~1" -SegmentationModel "%~2" -Tracker TrackTrack -Quality Maximum -HighRecall -AllFrames -SaveVideo
if errorlevel 1 echo ERROR: Check model, GPU memory or tracker settings above.
pause
