"""Outage business logic. Pure functions + a service; no aiogram imports."""

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import NamedTuple, Protocol

from bot.dtek.client import ScheduleSource
from bot.dtek.models import GROUPS, DaySlots, GroupSchedule, Schedules, ScheduleUnavailable, Slot

logger = logging.getLogger(__name__)

SLOT = timedelta(minutes=30)


class Event(StrEnum):
    OFF_NOW = "off_now"
    ON_NOW = "on_now"
    MAYBE_NOW = "maybe_now"
    OFF_SOON = "off_soon"
    MAYBE_SOON = "maybe_soon"


NOW_EVENTS = {Slot.OFF: Event.OFF_NOW, Slot.ON: Event.ON_NOW, Slot.MAYBE: Event.MAYBE_NOW}


class Notification(StrEnum):
    """Kinds of notifications a user can turn on or off for each group they follow."""

    NOW = "now"  # power goes off / comes back / a possible outage starts
    SOON = "soon"  # 30-minute warnings
    CHANGES = "changes"  # the schedule changed


ALL_NOTIFICATIONS = frozenset(Notification)

EVENT_NOTIFICATIONS = {
    Event.OFF_NOW: Notification.NOW,
    Event.ON_NOW: Notification.NOW,
    Event.MAYBE_NOW: Notification.NOW,
    Event.OFF_SOON: Notification.SOON,
    Event.MAYBE_SOON: Notification.SOON,
}


class Run(NamedTuple):
    slot: Slot
    start: int  # first slot index
    end: int  # slot index after the last one (48 = 24:00)


def slot_index(moment: datetime) -> int:
    return (moment.hour * 60 + moment.minute) // 30


def slot_at(schedule: GroupSchedule, moment: datetime) -> Slot | None:
    slots = schedule.get(moment.date())
    return slots[slot_index(moment)] if slots else None


def events_at(schedule: GroupSchedule, now: datetime) -> tuple[Event, ...]:
    """What to tell users at `now` (a slot start): changes now, and outages in 30 minutes."""
    previous, current, upcoming = (slot_at(schedule, now + k * SLOT) for k in (-1, 0, 1))
    if current is None:
        return ()
    events = []
    if previous is not None and current != previous:
        events.append(NOW_EVENTS[current])
    if upcoming == Slot.OFF and current != Slot.OFF:
        events.append(Event.OFF_SOON)
    elif upcoming == Slot.MAYBE and current == Slot.ON:
        events.append(Event.MAYBE_SOON)
    return tuple(events)


def changed_days(old: GroupSchedule, new: GroupSchedule, today: date) -> GroupSchedule:
    """Days from `today` on that are new or differ from what was seen before."""
    return {day: slots for day, slots in new.items() if day >= today and old.get(day) != slots}


def runs(slots: DaySlots) -> list[Run]:
    """Collapse slots into consecutive runs of the same state."""
    result: list[Run] = []
    for index, slot in enumerate(slots):
        if result and result[-1].slot == slot:
            result[-1] = result[-1]._replace(end=index + 1)
        else:
            result.append(Run(slot, index, index + 1))
    return result


@dataclass(frozen=True)
class GroupUpdate:
    events: tuple[Event, ...] = ()
    changed: GroupSchedule = field(default_factory=dict)

    def __bool__(self) -> bool:
        return bool(self.events or self.changed)


def filter_update(update: GroupUpdate, enabled: frozenset[Notification]) -> GroupUpdate:
    """Keep only the parts of an update that a subscriber wants to hear about."""
    return GroupUpdate(
        events=tuple(e for e in update.events if EVENT_NOTIFICATIONS[e] in enabled),
        changed=update.changed if Notification.CHANGES in enabled else {},
    )


class ScheduleStorage(Protocol):
    async def load_all(self) -> Schedules: ...

    async def save_all(self, schedules: Schedules) -> None: ...

    async def load_announcement(self) -> str: ...

    async def save_announcement(self, text: str) -> None: ...


class OutageService:
    def __init__(self, source: ScheduleSource, storage: ScheduleStorage) -> None:
        self._source = source
        self._storage = storage

    async def check(self, now: datetime, *, with_events: bool = True) -> dict[str, GroupUpdate]:
        """Fetch schedules and return per-group updates worth notifying about.

        If DTEK is unavailable, events are still computed from the last saved schedules.
        """
        stored = await self._storage.load_all()
        try:
            snapshot = await self._source.fetch()
        except ScheduleUnavailable:
            logger.warning("DTEK schedules unavailable, using saved ones", exc_info=True)
            snapshot = None
        fresh = snapshot.schedules if snapshot is not None else None

        updates: dict[str, GroupUpdate] = {}
        for group in GROUPS:
            old = stored.get(group, {})
            new = fresh.get(group, {}) if fresh is not None else old
            update = GroupUpdate(
                # Merge so that the previous day (dropped by DTEK at midnight) is still known.
                events=events_at(old | new, now) if with_events else (),
                changed=changed_days(old, new, now.date()) if fresh is not None else {},
            )
            if update:
                updates[group] = update

        if snapshot is not None:
            await self._storage.save_all(snapshot.schedules)
            # Not an update of its own: notifications and cards show the latest one.
            await self._storage.save_announcement(snapshot.announcement)
        return updates
