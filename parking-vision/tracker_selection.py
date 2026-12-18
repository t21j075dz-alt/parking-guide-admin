"""Choose an explicit tracking backend without changing saved settings.

TrackTrack uses the YAML shipped with the installed Ultralytics release.
No custom parameters, model download, or automatic fallback are introduced.
"""
from pathlib import Path


def select_tracker(choice, configured, *, package_dir=None):
    if choice in (None, "", "config"):
        return configured
    if choice == "botsort":
        return str(Path(__file__).resolve().with_name("botsort-parking.yaml"))
    if choice == "bytetrack":
        return "bytetrack.yaml"
    if choice != "tracktrack":
        raise ValueError("未対応の追跡方式です。" + str(choice))
    if package_dir is None:
        import ultralytics
        package_dir = Path(ultralytics.__file__).resolve().parent
    yaml = Path(package_dir) / "cfg" / "trackers" / "tracktrack.yaml"
    if not yaml.is_file():
        raise ValueError("この環境にはTrackTrackがありません。"
                         "研究用の仮想環境とrequirements.txt（8.4.178）を確認してください。"
                         "他の追跡方式には自動で切り替わりません。")
    return str(yaml.resolve())
