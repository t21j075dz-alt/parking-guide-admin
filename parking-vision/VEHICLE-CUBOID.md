# 3D車両ボックス（比較実験）

既存のStableIdMatcherとセグメンテーション追跡を使用する。車両IDごとに
8頂点、角度、前回の正常観測、移動速度を記録。重なり・急な縮小・画面端・低信頼度
では形状の再学習をせず、最長0.8秒の過去形状による補完を点線で表示する。
推定結果は車両IDの正しさを保証しない。完全遮蔽時の位置予測は短時間だけ。

## 実行
parking-vision フォルダで既存の仮想環境を使用する。

```powershell
python monitor.py --config config.json --video "C:\path\recording.mp4" --preview --dry-run --vehicle-cuboid --segmentation-model "C:\path\best.pt" --video-process-all-frames
```

--vehicle-cuboid はセグメンテーション追跡を有効化し、dry-runを必須とする。
既存の録画用の画角確認・区画設定も必要。カメラの場合は --video と
--video-process-all-frames を省く。録画ループの周回ごとに履歴を初期化する。

## 校正
未校正では画像空間の疑似立体表示のみ（illustrative）。区画候補は出さない。
物理的な底面推定にはカメラの内部・外部パラメータを求め、config.json に
cuboid_projection_matrix として 3×4 行列 P = K[R|t] を設定する。
Kの第1行を画像幅、第2行を画像高さで割り、正規化画像座標に対応させる。
世界座標はメートル、Z=0 が床、Z正が上、カメラ前方が正の深度。
レンズ歪みは別途補正し、校正時と同じ画像画角で使用する。
既存の区画4点だけではこの行列を求められない。架空の校正値は設定しない。
車種別の寸法は初期仮定であり実測ではない。前後方向は区別しない。
投影誤差の小さい候補でも実際の車両位置と一致する保証はない。

## 比較結果
録画フォルダの vehicle_cuboid_diagnostics.csv に、周回、時刻、ID、
推定方式、角度、参考区画候補、重なり率、保持時間、正規化8頂点を記録。
校正済みの観測フレームだけ区画候補を算出する。補完中は候補を出さない。
既存の車両セッション、満空判定、Supabase API、公開画像は変更しない。
推定結果だけで駐車・空車・出庫を確定しない。

## テスト
```powershell
python -m unittest discover -s tests -p test_vehicle_cuboid.py
```

実映像で、重なり時の誤空車、角度、底面誤差、ID切替、FPSを従来方式と比較してから
満空判定に採用する。しきい値や車体寸法は暫定値。

## TrackTrackとの比較
Ultralytics 8.4.63以降の公式TrackTrack設定を使用する。既存requirements.txtは8.4.178。
--tracker tracktrack を上のmonitor.pyコマンドに追加すると、同じ学習済みモデルで
TrackTrack + StableIdMatcher + 3Dボックスを比較できる。--tracker botsort で
既存の駐車場向けBoT-SORT、--tracker bytetrack でByteTrack。省略時はconfig.jsonの
従来設定のまま。monitorの明示切替はdry-run専用。

日光の区画なし実験は「道の駅日光_TrackTrackを確認.cmd」から開始できる。
この起動方法は全フレーム解析、輪郭と追跡IDの確認のみ（3Dと区画判定はmonitor.py側）。
PowerShellの場合は start_nikko_segmentation.ps1 -Tracker TrackTrack -AllFrames。
公式YAMLが現在のvenvにない場合は中止する。別方式に自動で切り替えない。
ReIDは公式デフォルト（無効）のままで、追加モデルの導入は行わない。
公式実装のセグメンテーション追跡ではdetect/OBB専用のraw-prediction hookと
同じ挙動を保証しない。性能は正解ラベル付き映像で比較する。
参照: https://docs.ultralytics.com/modes/track/

## カメラ表示UI
monitor.py と preview_nikko_no_zones.py で共通描画を使用する。
既定 compact、--display-mode detail で信頼度を映像内にも表示、
--display-mode clean で車両ラベル・枠・輪郭を省略（区画線・下部情報は残る）。
V=車両、B=二輪、P=人物。ラベルの衝突回避、収まらない場合は省略件数表示。
3D使用時は重複する通常矩形とマスクを描かない。HELD=補完、3D ILL=疑似表示、
3D EST=校正済み推定。下部176pxは固定で、満空集計、検出数、追跡方式、
先頭3件の明細と残件数を表示する。録画はNOT LIVEと動画時刻を常時表示。
OpenCV標準フォントのため英語ラベルを使用。検出・追跡・満空判定・Supabase送信は変更しない。

日光の2種類のcmd起動メニューでも Compact / Detail / Clean を選択できる。PowerShell では -DisplayMode Detail 等を指定する。

## 駐車時間表示
HH:MM:SS（24時間以上も累積時間）。ライブは既存の駐車確定処理と同じ候補開始時刻を単調時計で保持し、開始不明なら確認時点からの観測時間を ~ 付きで表示する。録画は停止確定からの映像内経過秒を ~ 付きで表示する。出庫中は表示しない。録画の一時停止・周回初期化は映像時計に従う。区画なしプレビューは駐車を判定しないため時間なし。
車両ラベルと時間を一体化し既存の衝突回避を適用。下部の PARK TIME 列は駐車中を優先し、3件ずつ4秒間隔でページを切り替える。収まらないラベルは省略する。~ は実際の駐車開始を特定できない観測時間。HELD は推定中。推論停止中は表示も停止する。
Supabase の parking_vehicle_sessions に parked_at / left_space_at / last_seen_at が既にあるため、新規列・毎秒送信・既存レコード更新は不要。表示処理のみ追加。

## 日光・高検出率実験（2026-12-03）
元動画を使用（nikko_yolo_segments等の処理済み動画は禁止）。専用cmd「道の駅日光_高検出率TrackTrack.cmd」または start_nikko_segmentation.ps1 -Tracker TrackTrack -Quality Maximum -HighRecall -AllFrames -SaveVideo。追加学習済みsegは1280px、補助の汎用YOLO11m検出モデルは1600pxのROI外接矩形で別のTrackTrackを実行し、重複候補をIoUで1対1統合する。初回は補助重みのダウンロードが必要な場合がある。補助モデルIDは負の名前空間を使用、最終表示はStableIdMatcher。補助モデルの変更は -SupplementModel、解像度は -SupplementImgsz。ROIは画面をクリックして外周を指定（Enter決定、R取消、Q中止）、全画面は -FullFrame。底辺中心で範囲判定。追跡一時欠落は最大1.2秒、直前低速なら最大4秒だけHELDとして最後の位置を表示し、検出数から除外する。ID交換・誤検出・全車追跡の保証なし。追加CSVにはフレームごとのID、検出ソース、観測/補完状態を記録。既存方式はオプションなしで維持。満空判定・Supabase送信なし。GPU負荷増加に注意。

## 精度優先モード（追加実験）
既存の高検出率に -Precision を追加。追加の独立YOLO検出器でROIを2×2、25%重複のタイルに分割し、初回と0.5秒間隔で960px推論する（SAHIの考え方を参考にした独自実装でありSAHIライブラリではない）。内部境界の切断候補を除外し、既存検出を優先して重複を抑える。高信頼の未割当候補は実験用安定IDを発行する。速度推定を高FPS対応にし、2秒間の位置安定後は最後の位置を最大12秒保持する（LOCK?、未観測、満空確定ではない）。通常のHELDは1.2秒。補助モデルから人物検出も表示するが人物ID維持は対象外。全フレーム処理、MP4とCSV保存、クラウド無送信。閾値は暫定、追加モデルのGPUメモリ・処理時間と誤検出を比較すること。3D/駐車時間の区画ありモードには未統合。実際のモデルの再学習は行わない。

## 屋根付き車いす用駐車区画の検証
-HighRecall -Precision -CoveredGarage で有効。全体ROIの次に屋根と露出車体を囲む別のROIをマウス指定（Enter確定、Rやり直し）。専用ROIの外接矩形と周囲6%の余白を0.2秒間隔で独立検出器に入力し、既存検出と統合する。追加モデルの学習は不要。屋根付きROIが全体ROI外でも観測対象になる。COVERED: VISIBLE（連続観測したIDあり）、POSSIBLE HIDDEN（そのIDの観測が途切れた）、UNKNOWN（観測による判断不可）。最後の観測から最大120秒間はIDを可能性として記録する。同じIDが範囲外で観測された場合は候補を解除する。実際の入庫・出庫・空車を確定しない。起動時から完全に隠れている車は推定不可。別角度カメラ等が必要。nikko_covered_*.csvに状態とIDを記録。既存の満空・Supabase送信には反映しない。実測精度・区画形状は現地映像で確認すること。

## 日本語のカメラ表示
Windowsのメイリオ・游ゴシック・MSゴシック、またはNoto CJK等をPillowで描画する。実際の文字幅を使用してラベルの衝突回避と列幅の省略を行い、映像と保存MP4の双方を日本語化する。フォントがない環境では英語表示にフォールバックする（警告あり）。PARKING_JAPANESE_FONT環境変数でフォントを指定可能。ROI画面下部と日光用起動メニューも日本語化。OpenCVのウィンドウタイトルは環境による文字化け防止のため英語のまま。V等の識別ID、TrackTrack等の技術名、CSV列名、設定キー、DB値は互換性を維持する。管理者Webアプリは既存の日本語既定と英語切替を維持する。

## 2026-12-03 精度優先の再改善
黄色い車体輪郭の描画をmonitor・日光プレビューから削除（内部のマスクは維持）。精度優先モードのタイル推論と屋根付き専用推論は既定で全フレーム実行。GPU負荷が高い場合は -TileEvery 3 等で間隔を変更できる。監視範囲を reports_nikko_detection_only/<元動画名>_roi.json に保存し、同じ動画で再利用する。-RedrawRoiで再指定、-RoiFileで明示指定可能。屋根付き区画の画像端に中立色余白を追加し、車体の一部が範囲内にある候補も調べる。弱い検出・IDなしの候補は車体候補・未確定（PARTIAL CANDIDATE）として区別し、満空を確定しない。全フレームで精度が向上する保証はない。比較の際はROI、入力映像、モデル、閾値を統一すること。

## 2026-12-03 追跡候補・屋根付き進入路・日本語視認性改善
精度優先モードは信頼度25%以上の補助候補が3回以上、0.12秒以上、位置とIoUが連続して一致した場合に限り低信頼候補の安定ID発行を許可する。曖昧な一致、既存IDとの重複は優先しない。閾値は実験値。-CoveredApproach を -CoveredGarage と併用すると屋根の外の進入路を別途設定・保存できる。2秒以内に同一IDが非重複の2領域を移動した場合だけ進入/退出候補をCSV記録する（実際の駐車・空車・入出庫の確定ではない）。既存ROIを誤って保存した場合は -RedrawRoi で全範囲を設定し直す。文字と下部パネルの高さは960pxを基準に最大2.4倍まで拡大し、ラベル衝突回避を維持する。区画なし検証専用、Supabaseに送信しない。深層ReID・3D・実駐車時間の統合は未実施。
