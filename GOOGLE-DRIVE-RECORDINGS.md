# Google Drive 録画データ管理（研究PC）
本機能はローカル管理者アプリ http://127.0.0.1:8765 専用です。GitHub Pagesだけでは録画の取得・YOLOは起動できません。

## 初回（各PC）
1. Google CloudでDrive API、外部OAuth同意画面、テストユーザー、drive.fileスコープ、デスクトップ用OAuthクライアントを設定し、JSONをダウンロードする。各PCで同じOAuthクライアントを使用する。
2. 管理者アプリのリポジトリを更新し、parking-vision/Google Drive連携を準備.cmd を起動する。通常の起動処理が選んだYOLO用PythonにDrive依存関係を導入してから起動する。以後は通常の管理者アプリ起動CMDでよい。
3. 既存のSupabase管理者IDでログイン。実験録画判定 → 車両判定 → 録画データ（Google Drive） → 接続設定・使い方を開く。OAuth認証JSONを選びGoogle Driveに接続し、ブラウザーで使用するGoogleアカウントを認証する。JSONをGitHubへ登録しない。
4. 対象施設を選択し、録画用入力設定（自宅／日光）とカメラを選ぶ。カメラIDは各PCで一致させる。PC内の動画を選択し、撮影日時（任意）を設定してクラウドに登録する。録画中の書き換わるファイルではなく、録画が終了したファイルを使う。
5. 別PCでも同じ管理者ID、Googleアカウント、OAuthクライアントで接続する。対象施設・カメラで一覧を更新し、録画を選び「選択した録画を判定に使用」。取得・照合後、既存の動画パスに設定される。送信OFFのまま校正・判定開始し、画角と区画の一致を確認する。

## データと権限
- Driveのマイドライブにアプリ専用フォルダを自動作成し、元動画を保存する。アプリから共有権限の追加や公開URLの作成はしない。フォルダを手動で他人に共有しない。
- Supabaseの parking_drive_recordings は録画情報だけ（Googleアカウント識別子、ファイルID、施設・カメラ、名称、サイズ、SHA-256、撮影・登録日時）。既存の管理者権限に加え同じAuthユーザー本人の行だけ読み書きできる。anonには権限を与えない。再構築SQLは supabase/sql/parking-drive-recordings.sql。
- Google OAuthは drive.file。Googleトークンと動画キャッシュはOSユーザーのローカルフォルダ（Windows: %LOCALAPPDATA%\\ParkingResearchDrive、その他: ~/ParkingResearchDrive）の管理者ID別領域に保存。POSIXではトークン0600・ディレクトリ0700で作成し、WindowsではユーザープロファイルのACLに従う。OSユーザーを共用しない。トークンは暗号化保管ではない。認証JSON・トークン・元映像・キャッシュはPC移行ZIPに含めない。
- 転送は8 MiB単位、アップロードは再開可能APIと再試行、ダウンロードは分割・再試行を使用する。アプリを終了した後に途中から必ず再開する仕組みではない。Drive側の登録完了後にSupabase登録が失敗した場合、同一ファイルを再登録するとDrive側のハッシュとサイズで照合して復旧する。
- ダウンロードはSHA-256とサイズを照合した後にキャッシュとして確定し、再利用時にも照合する。キャッシュ自動容量制限は未実装。空き容量不足の場合は取得を止める。キャッシュ削除はPC側だけに作用する。
- 録画削除は明示確認後にDriveのゴミ箱へ移し、一覧の登録を削除する。元のPC内の録画は削除しない。Google Driveのゴミ箱から復元した場合は、元動画を再登録して一覧を復旧する。
- OAuthがテスト公開の場合はリフレッシュトークンの7日間の制限がある。期限切れ時は再接続。必要に応じGoogle Auth Platformの公開状態を確認する。
- 録画の再生は既存のYOLO監視プレビューを利用する。独立した動画プレーヤーは追加していない。現時点では既存の自宅録画・日光録画用プロファイルに対応し、任意の新規施設用プロファイルの追加は別の変更になる。既存の録画公開確認・ライブ公開・ユーザーアプリは変更しない。

## 確認
Googleアカウントの実際のOAuth認証と研究用PCの動画転送・OpenCVデコードは各PCで実測する。最初は顔やナンバー等が写らない小さいテスト動画で2台間の登録・取得・判定を確認する。テスト後にゴミ箱へ移す。
Google公式: https://developers.google.com/workspace/drive/api/quickstart/python
転送: https://developers.google.com/workspace/drive/api/guides/manage-uploads / https://developers.google.com/workspace/drive/api/guides/manage-downloads
