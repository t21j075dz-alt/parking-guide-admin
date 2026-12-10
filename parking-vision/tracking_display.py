"""Object outline colors (OpenCV BGR); independent of parking-space polygon colors."""
BLUE = (255, 90, 0)
RED = (0, 0, 255)
ORANGE = (0, 165, 255)
WHITE = (255, 255, 255)
GREEN = (0, 220, 0)
GRAY = (145, 145, 145)
TWO_WHEELS = {"bicycle", "motorcycle", "motor", "bike", "scooter"}

def display_state(item, phase="", recorded_phase=None):
    name = item.get("name")
    if name == "person":
        return WHITE, "PEDESTRIAN"
    if name in TWO_WHEELS:
        return GREEN, "TWO WHEEL"
    if item.get("static_image") or item.get("night_verified") is False:
        return GRAY, "UNVERIFIED"
    if recorded_phase in ("parking_in", "exiting"):
        return ORANGE, "PARKING IN" if recorded_phase == "parking_in" else "EXITING"
    if recorded_phase == "stopped":
        return RED, "PARKED"
    if phase == "parked":
        # Departure evidence takes precedence while the state machine debounces.
        if item.get("departing_space"):
            return ORANGE, "EXITING"
        return RED, "PARKED"
    if phase == "exiting":
        return ORANGE, "EXITING"
    if item.get("zone_candidate") and item.get("monitored", True):
        return ORANGE, "PARKING IN / CHECKING"
    return BLUE, "DRIVING"
