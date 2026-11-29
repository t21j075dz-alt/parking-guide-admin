@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo Nikko - TrackTrack / vehicle masks / stable IDs
echo No cloud publishing. Existing model and configuration remain unchanged.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_nikko_segmentation.ps1" -Tracker TrackTrack -Video "%~1" -SegmentationModel "%~2" -AllFrames
if errorlevel 1 echo ERROR: Check the Python, video, model or tracker error above.
pause
