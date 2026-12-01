@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo Nikko - TrackTrack / vehicle masks / stable IDs
echo No cloud publishing. Existing model and configuration remain unchanged.
echo.
echo Display: 1. Compact [default]  2. Detail  3. Clean
set "DISPLAYMODE=Compact"
set "DISPLAYCHOICE="
set /p DISPLAYCHOICE=Select display [1/2/3]: 
if "%DISPLAYCHOICE%"=="2" set "DISPLAYMODE=Detail"
if "%DISPLAYCHOICE%"=="3" set "DISPLAYMODE=Clean"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_nikko_segmentation.ps1" -DisplayMode "%DISPLAYMODE%" -Tracker TrackTrack -Video "%~1" -SegmentationModel "%~2" -AllFrames
if errorlevel 1 echo ERROR: Check the Python, video, model or tracker error above.
pause
