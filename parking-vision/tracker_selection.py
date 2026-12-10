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
        raise ValueError("Unknown tracker: " + str(choice))
    if package_dir is None:
        import ultralytics
        package_dir = Path(ultralytics.__file__).resolve().parent
    yaml = Path(package_dir) / "cfg" / "trackers" / "tracktrack.yaml"
    if not yaml.is_file():
        raise ValueError("TrackTrack is not installed in this Ultralytics environment. "
                         "Check the research venv and requirements.txt (8.4.178). "
                         "No automatic fallback to another tracker.")
    return str(yaml.resolve())
