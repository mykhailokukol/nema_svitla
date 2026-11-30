"""Turns outage data into localized HTML message text."""

from datetime import date

from bot.dtek.models import DaySlots, GroupSchedule, Slot
from bot.i18n import Translator
from bot.services.outages import runs


def hhmm(slot_index: int) -> str:
    minutes = slot_index * 30
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def format_day(t: Translator, day: date, slots: DaySlots) -> str:
    lines = [t("day_title", date=day.strftime("%d.%m"))]
    outages = [run for run in runs(slots) if run.slot != Slot.ON]
    lines += [
        t(f"slot_{run.slot}", start=hhmm(run.start), end=hhmm(run.end)) for run in outages
    ] or [t("no_outages")]
    return "\n".join(lines)


def format_days(t: Translator, schedule: GroupSchedule) -> list[str]:
    return [format_day(t, day, slots) for day, slots in sorted(schedule.items())]


def format_schedule(t: Translator, group: str, schedule: GroupSchedule) -> str:
    return "\n\n".join([t("group_header", group=group), *format_days(t, schedule)])
