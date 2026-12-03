@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ========================================================
echo 日光：YOLO車両輪郭・安定IDの確認
echo ========================================================
echo 区画判定なし。Supabaseへの送信・更新はありません。
echo 追加学習済みの車両輪郭モデルを選択します。
echo.
echo 1. 高画質960px・1回再生（推奨）
echo 2. 高画質960px・繰り返し再生
echo 3. 最高画質1280px・1回再生
echo 4. 高画質960px・全フレーム解析とMP4保存
echo.
set /p MODE=実行方法を選択 [1/2/3/4]:
set "MODEARG="
if "%MODE%"=="2" set "MODEARG=-Loop"
if "%MODE%"=="3" set "MODEARG=-Quality Maximum"
if "%MODE%"=="4" set "MODEARG=-SaveVideo -AllFrames"
if not "%MODE%"=="1" if not "%MODE%"=="2" if not "%MODE%"=="3" if not "%MODE%"=="4" (
  echo 1から4を選んでください。
  pause
  exit /b 1
)
set "VIDEO=%~1"
set "SEGMODEL=%~2"
echo.
echo 表示：1. 簡潔（標準）  2. 詳細  3. 映像優先
set "DISPLAYMODE=Compact"
set "DISPLAYCHOICE="
set /p DISPLAYCHOICE=表示方法を選択 [1/2/3]: 
if "%DISPLAYCHOICE%"=="2" set "DISPLAYMODE=Detail"
if "%DISPLAYCHOICE%"=="3" set "DISPLAYMODE=Clean"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_nikko_segmentation.ps1" -DisplayMode "%DISPLAYMODE%" -Video "%VIDEO%" -SegmentationModel "%SEGMODEL%" %MODEARG%
if errorlevel 1 (
  echo.
  echo エラー：上のPython・動画・モデルを確認してください。
) else (
  echo.
  echo 完了：車両輪郭の確認を終了しました。
)
echo.
pause
