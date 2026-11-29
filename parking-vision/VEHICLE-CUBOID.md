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
