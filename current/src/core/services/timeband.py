"""Helpers for assigning time-band labels to timestamped meter readings.

This module determines which time band (e.g. peak/offpeak/shoulder) a
particular meter reading timestamp belongs to based on the canonical
tariff's ``time_bands`` definitions. It supports optional date ranges
on bands and the special ``"all"`` day to match any day of the week.

The assigner returns the ``id`` of the first matching band. If no bands
match, it returns ``"off_peak"`` by default.

Note: This function intentionally does not handle demand‐specific windows
(e.g. demand bands). Those should be accounted for in the calculation
logic where rolling windows are applied. Here we focus on mapping
timestamps to simple usage categories like ``peak``, ``offpeak`` and
``shoulder``.
"""
# robust assign_band replacement — paste into core/services/timeband.py

from datetime import datetime, time
import logging

logger = logging.getLogger("calc")

_DAY_ALIASES = {
    "mon": "mon", "monday": "mon",
    "tue": "tue", "tues": "tue", "tuesday": "tue",
    "wed": "wed", "wednesday": "wed",
    "thu": "thu", "thurs": "thu", "thursday": "thu",
    "fri": "fri", "friday": "fri",
    "sat": "sat", "saturday": "sat",
    "sun": "sun", "sunday": "sun",
    "all": "all"
}
_WEEKDAY_IDX_TO_ALIAS = {0: "mon", 1: "tue", 2: "wed", 3: "thu", 4: "fri", 5: "sat", 6: "sun"}

def _parse_hhmm(s: str) -> time:
    hh, mm = (s or "00:00").split(":")
    return time(int(hh), int(mm))

def _in_interval_half_open(sec: int, fsec: int, tsec: int) -> bool:
    """Check if sec is in [fsec, tsec) range. Handles wrap-around."""
    if fsec <= tsec:
        return (sec >= fsec) and (sec < tsec)
    # wrap-around (e.g. 22:00 -> 03:00)
    return (sec >= fsec) or (sec < tsec)

def assign_band(ts: datetime, canonical: dict) -> str | None:
    """
    Assign a band id for a local naive datetime `ts`. Returns band.id or None.
    Uses half-open intervals [from, to) so boundaries don't overlap.
    Preference: day-specific bands (not 'all') chosen over 'all'; then smallest total span.
    """
    if ts is None or canonical is None:
        return None
    bands = canonical.get("time_bands") or canonical.get("timeBands") or []
    if not bands:
        return None

    weekday = _WEEKDAY_IDX_TO_ALIAS[ts.weekday()]
    sec = ts.hour * 3600 + ts.minute * 60 + ts.second

    matches = []
    for idx, band in enumerate(bands):
        try:
            band_id = band.get("id")
            days = band.get("days", ["all"])
            # normalize days
            days_norm = []
            for d in days:
                dstr = str(d).strip().lower()
                days_norm.append(_DAY_ALIASES.get(dstr, dstr[:3]))
            # day applicable?
            if "all" not in days_norm and weekday not in days_norm:
                continue
            # collect times list (if absent => full day)
            times = band.get("times") or [{"from": "00:00", "to": "23:59"}]
            matched = False
            total_span = 0
            for tbuf in times:
                f = _parse_hhmm(tbuf.get("from", "00:00"))
                t = _parse_hhmm(tbuf.get("to", "23:59"))
                fsec = f.hour * 3600 + f.minute * 60 + f.second
                # treat "23:59" as 24:00 for exclusive end (so interval includes 23:59 minute)
                if t.hour == 23 and t.minute == 59 and t.second == 0:
                    # end exclusive value = 24*3600 (midnight next day)
                    tsec = 24 * 3600
                else:
                    tsec = t.hour * 3600 + t.minute * 60 + t.second
                span = (tsec - fsec) if fsec <= tsec else (24*3600 - (fsec - tsec))
                total_span += span
                if _in_interval_half_open(sec, fsec, tsec % (24*3600)):
                    matched = True
                    break
            if matched:
                specific = 0 if "all" in days_norm else 1
                matches.append({"id": band_id, "specific": specific, "span": total_span, "idx": idx})
        except Exception:
            logger.exception("timeband evaluation error for band: %s", band)
            continue

    if not matches:
        return None

    # Sort: prefer specific (1) over generic (0); then smaller span; then declared order
    matches.sort(key=lambda m: (-m["specific"], m["span"], m["idx"]))
    return matches[0]["id"]