"""Parses DTEK's schedule object ("fact"), as published by the outage-data-ua mirror.

Shape: {"data": {"<day unix ts>": {"GPV1.1": {"1": "yes", ..., "24": "no"}, ...}}, ...}
Hour "1" is 00:00-01:00. Values may split an hour into halves ("first"/"second").
"""

from datetime import datetime
from typing import Any

from bot.dtek.models import GROUPS, KYIV, DaySlots, Schedules, ScheduleUnavailable, Slot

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


def parse_fact(fact: Any) -> Schedules:
    if not isinstance(fact, dict):
        raise ParseError("schedule data is missing")
    schedules: Schedules = {group: {} for group in GROUPS}
    try:
        for timestamp, groups in (fact.get("data") or {}).items():
            day = datetime.fromtimestamp(int(timestamp), KYIV).date()
            for key, hours in groups.items():
                group = key.removeprefix(GROUP_PREFIX)
                if group in schedules:
                    schedules[group][day] = _day_slots(hours)
    except (AttributeError, TypeError, ValueError) as error:
        raise ParseError("unexpected schedule data shape") from error
    return schedules


def parse_attention(attention: Any) -> str:
    """DTEK's announcement banner ({"text": "..."}); "" if there is none. Never fails."""
    text = attention.get("text") if isinstance(attention, dict) else None
    return text.strip() if isinstance(text, str) else ""


def _day_slots(hours: dict[str, str]) -> DaySlots:
    slots: list[Slot] = []
    for hour in range(1, 25):
        value = hours.get(str(hour))
        if value not in HOUR_SLOTS:
            raise ParseError(f"unknown value {value!r} for hour {hour}")
        slots.extend(HOUR_SLOTS[value])
    return tuple(slots)
