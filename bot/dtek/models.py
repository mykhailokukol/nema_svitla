from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from zoneinfo import ZoneInfo

KYIV = ZoneInfo("Europe/Kyiv")

# DTEK outage groups ("черги"): 1.1, 1.2, 2.1 ... 6.2
GROUPS = tuple(f"{queue}.{subqueue}" for queue in range(1, 7) for subqueue in (1, 2))

SLOTS_PER_DAY = 48  # half-hour slots


class Slot(StrEnum):
    ON = "on"
    OFF = "off"
    MAYBE = "maybe"


DaySlots = tuple[Slot, ...]  # SLOTS_PER_DAY items, index 0 = 00:00-00:30 Kyiv time
GroupSchedule = dict[date, DaySlots]
Schedules = dict[str, GroupSchedule]  # group -> its days


@dataclass(frozen=True)
class Snapshot:
    """Everything read from DTEK at once."""

    schedules: Schedules = field(default_factory=dict)
    # DTEK's banner above the schedules: emergency outages, planned works; "" when there is none.
    announcement: str = ""


class ScheduleUnavailable(Exception):
    """Schedules could not be fetched or parsed."""


def kyiv_now() -> datetime:
    return datetime.now(KYIV)


def normalize_group(text: str | None) -> str | None:
    """'3.1', ' 3,1 ' -> '3.1'; anything that is not a known group -> None."""
    if text is None:
        return None
    group = text.strip().replace(",", ".")
    return group if group in GROUPS else None
