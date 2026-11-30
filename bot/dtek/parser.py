"""Parses the schedule JSON that the shutdowns page assigns to `DisconSchedule.fact`.

Shape: {"data": {"<day unix ts>": {"GPV1.1": {"1": "yes", ..., "24": "no"}, ...}}, ...}
Hour "1" is 00:00-01:00. Values may split an hour into halves ("first"/"second").
"""

import json
from datetime import datetime

from bot.dtek.models import GROUPS, KYIV, DaySlots, Schedules, ScheduleUnavailable, Slot

MARKER = "DisconSchedule.fact"
GROUP_PREFIX = "GPV"

ON, OFF, MAYBE = Slot.ON, Slot.OFF, Slot.MAYBE
HOUR_SLOTS: dict[str, tuple[Slot, Slot]] = {
    "yes": (ON, ON),
    "no": (OFF, OFF),
    "first": (OFF, ON),
    "second": (ON, OFF),
    "maybe": (MAYBE, MAYBE),
    "mfirst": (MAYBE, ON),
    "msecond": (ON, MAYBE),
}


class ParseError(ScheduleUnavailable):
    pass


def parse_schedules(html: str) -> Schedules:
    start = html.find(MARKER)
    brace = html.find("{", start) if start != -1 else -1
    if brace == -1:
        raise ParseError("schedule data not found (page layout changed or bot protection page)")
    try:
        fact, _ = json.JSONDecoder().raw_decode(html, brace)
    except ValueError as error:
        raise ParseError("schedule data is not valid JSON") from error

    schedules: Schedules = {group: {} for group in GROUPS}
    for timestamp, groups in (fact.get("data") or {}).items():
        day = datetime.fromtimestamp(int(timestamp), KYIV).date()
        for key, hours in groups.items():
            group = key.removeprefix(GROUP_PREFIX)
            if group in schedules:
                schedules[group][day] = _day_slots(hours)
    return schedules


def _day_slots(hours: dict[str, str]) -> DaySlots:
    slots: list[Slot] = []
    for hour in range(1, 25):
        value = hours.get(str(hour))
        if value not in HOUR_SLOTS:
            raise ParseError(f"unknown value {value!r} for hour {hour}")
        slots.extend(HOUR_SLOTS[value])
    return tuple(slots)
