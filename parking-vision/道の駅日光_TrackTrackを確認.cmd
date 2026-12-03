@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo 日光：TrackTrack・車両輪郭・安定IDの確認
echo クラウド送信なし。既存モデルと設定は変更しません。
echo.
echo 表示：1. 簡潔（標準）  2. 詳細  3. 映像優先
set "DISPLAYMODE=Compact"
set "DISPLAYCHOICE="
set /p DISPLAYCHOICE=表示方法を選択 [1/2/3]: 
if "%DISPLAYCHOICE%"=="2" set "DISPLAYMODE=Detail"
if "%DISPLAYCHOICE%"=="3" set "DISPLAYMODE=Clean"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_nikko_segmentation.ps1" -DisplayMode "%DISPLAYMODE%" -Tracker TrackTrack -Video "%~1" -SegmentationModel "%~2" -AllFrames
if errorlevel 1 echo エラー：上のPython・動画・モデル・追跡設定を確認してください。
pause
