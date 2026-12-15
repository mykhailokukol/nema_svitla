from datetime import date, datetime, timedelta

import pytest

from bot.dtek.models import KYIV, SLOTS_PER_DAY, Schedules, ScheduleUnavailable, Slot, Snapshot
from bot.services.outages import (
    Event,
    GroupUpdate,
    Notification,
    OutageService,
    Run,
    changed_days,
    events_at,
    filter_update,
    runs,
)
from bot.storage.schedules import SqliteScheduleStorage

ON, OFF, MAYBE = Slot.ON, Slot.OFF, Slot.MAYBE
DAY = date(2026, 11, 30)


def day_slots(**overrides: Slot) -> tuple[Slot, ...]:
    """All ON except given slots, e.g. day_slots(s20=OFF) -> slot 20 (10:00) is OFF."""
    slots = [ON] * SLOTS_PER_DAY
    for key, value in overrides.items():
        slots[int(key[1:])] = value
    return tuple(slots)


def at(hour: int, minute: int = 0, day: date = DAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=KYIV)


# 10:00-11:00 off, 13:00-13:30 maybe
SCHEDULE = {DAY: day_slots(s20=OFF, s21=OFF, s26=MAYBE)}


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (at(9, 0), ()),
        (at(9, 30), (Event.OFF_SOON,)),
        (at(10, 0), (Event.OFF_NOW,)),
        (at(10, 30), ()),
        (at(11, 0), (Event.ON_NOW,)),
        (at(12, 30), (Event.MAYBE_SOON,)),
        (at(13, 0), (Event.MAYBE_NOW,)),
        (at(13, 30), (Event.ON_NOW,)),
    ],
)
def test_events_at(now: datetime, expected: tuple[Event, ...]) -> None:
    assert events_at(SCHEDULE, now) == expected


def test_events_across_midnight() -> None:
    next_day = DAY + timedelta(days=1)
    schedule = {DAY: day_slots(s47=OFF), next_day: day_slots()}
    assert events_at(schedule, at(0, 0, next_day)) == (Event.ON_NOW,)
    assert events_at(schedule, at(23, 0)) == (Event.OFF_SOON,)


def test_no_events_without_data() -> None:
    assert events_at({}, at(10)) == ()
    # previous day unknown: no "now" event, but warning still works
    assert events_at({DAY: day_slots(s1=OFF)}, at(0, 0)) == (Event.OFF_SOON,)


def test_changed_days_ignores_past_and_unchanged() -> None:
    yesterday, tomorrow = DAY - timedelta(days=1), DAY + timedelta(days=1)
    old = {yesterday: day_slots(), DAY: day_slots()}
    new = {yesterday: day_slots(s1=OFF), DAY: day_slots(), tomorrow: day_slots()}
    assert changed_days(old, new, DAY) == {tomorrow: day_slots()}
    assert changed_days(old, {DAY: day_slots(s3=OFF)}, DAY) == {DAY: day_slots(s3=OFF)}


def test_runs() -> None:
    assert runs(day_slots(s20=OFF, s21=OFF, s26=MAYBE)) == [
        Run(ON, 0, 20),
        Run(OFF, 20, 22),
        Run(ON, 22, 26),
        Run(MAYBE, 26, 27),
        Run(ON, 27, 48),
    ]


class FakeSource:
    def __init__(self, schedules: Schedules | None, announcement: str = "") -> None:
        self.schedules = schedules
        self.announcement = announcement

    async def fetch(self) -> Snapshot:
        if self.schedules is None:
            raise ScheduleUnavailable("down")
        return Snapshot(self.schedules, self.announcement)


async def test_service_reports_changes_then_only_events(
    schedule_storage: SqliteScheduleStorage,
) -> None:
    source = FakeSource({"1.1": SCHEDULE, "1.2": {DAY: day_slots()}})
    service = OutageService(source, schedule_storage)

    first = await service.check(at(9, 0), with_events=False)
    assert first == {
        "1.1": GroupUpdate(changed=SCHEDULE),
        "1.2": GroupUpdate(changed={DAY: day_slots()}),
    }
    assert await service.check(at(9, 30)) == {"1.1": GroupUpdate(events=(Event.OFF_SOON,))}

    source.schedules = {"1.1": {DAY: day_slots(s20=OFF)}, "1.2": {DAY: day_slots()}}
    assert await service.check(at(10, 0)) == {
        "1.1": GroupUpdate(events=(Event.OFF_NOW,), changed={DAY: day_slots(s20=OFF)})
    }


async def test_service_uses_saved_schedules_when_source_is_down(
    schedule_storage: SqliteScheduleStorage,
) -> None:
    await schedule_storage.save_all({"1.1": SCHEDULE})
    service = OutageService(FakeSource(None), schedule_storage)
    assert await service.check(at(10, 0)) == {"1.1": GroupUpdate(events=(Event.OFF_NOW,))}
    assert await schedule_storage.load_all() == {"1.1": SCHEDULE}


@pytest.mark.parametrize(
    ("enabled", "expected"),
    [
        (set(Notification), GroupUpdate((Event.ON_NOW, Event.OFF_SOON), SCHEDULE)),
        ({Notification.NOW}, GroupUpdate((Event.ON_NOW,))),
        ({Notification.SOON, Notification.CHANGES}, GroupUpdate((Event.OFF_SOON,), SCHEDULE)),
        (set(), GroupUpdate()),
    ],
)
def test_filter_update(enabled: set[Notification], expected: GroupUpdate) -> None:
    update = GroupUpdate(events=(Event.ON_NOW, Event.OFF_SOON), changed=SCHEDULE)
    assert filter_update(update, frozenset(enabled)) == expected


async def test_service_keeps_the_latest_announcement(
    schedule_storage: SqliteScheduleStorage,
) -> None:
    source = FakeSource({"1.1": SCHEDULE}, "Аварійні відключення")
    service = OutageService(source, schedule_storage)
    await service.check(at(9, 0), with_events=False)
    assert await schedule_storage.load_announcement() == "Аварійні відключення"

    source.schedules = None  # mirror down: the last announcement stays
    await service.check(at(9, 30))
    assert await schedule_storage.load_announcement() == "Аварійні відключення"

    source.schedules, source.announcement = {"1.1": SCHEDULE}, ""  # DTEK removed the banner
    await service.check(at(10, 0))
    assert await schedule_storage.load_announcement() == ""
