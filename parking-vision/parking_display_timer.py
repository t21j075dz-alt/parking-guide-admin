"""Read-only parking timer display. All clocks are source-time seconds."""
import math

def format_parking_time(seconds, observed_only=False):
    if seconds is None or not math.isfinite(seconds) or seconds < 0:
        return None
    hours, rem = divmod(int(seconds), 3600)
    minutes, seconds = divmod(rem, 60)
    return ("~" if observed_only else "") + f"{hours:02d}:{minutes:02d}:{seconds:02d}"

def live_timers(records, now):
    result = {}
    for tid, record in records.items():
        if record.phase != "parked" or record.parked_clock is None:
            continue
        value = format_parking_time(now-record.parked_clock, record.parked_at is None)
        if value is not None:
            result[int(tid)] = value
    return result

def recorded_timers(stalls, now):
    # The recorded state machine can retain an uncertain old occupant.
    # Do not attach one ID to multiple stalls or show a timer for exiting.
    entries = {}
    for uid, stall in stalls.items():
        if stall.track_id is not None and stall.phase == "stopped":
            entries.setdefault(int(stall.track_id), []).append(stall)
    result = {}
    for tid, matches in entries.items():
        if len(matches) != 1 or matches[0].parking_display_since is None:
            continue
        value = format_parking_time(now-matches[0].parking_display_since, True)
        if value is not None:
            result[tid] = value
    return result
