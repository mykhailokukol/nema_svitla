"""Turns outage data into localized HTML message text."""

from datetime import date
from html import escape

from bot.dtek.models import DaySlots, GroupSchedule, Slot
from bot.i18n import Translator
from bot.services.outages import GroupUpdate, runs
from bot.storage.settings import ScheduleStyle
from bot.storage.subscriptions import Subscription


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


def schedule_body(t: Translator, schedule: GroupSchedule, style: ScheduleStyle) -> list[str]:
    """The days as text or, when they are drawn as dials (bot.dial), the dials' legend."""
    return format_days(t, schedule) if style == ScheduleStyle.TEXT else [t("dial_legend")]


def format_schedule(
    t: Translator, group: str, schedule: GroupSchedule, style: ScheduleStyle = ScheduleStyle.TEXT
) -> str:
    return "\n\n".join([t("group_header", group=group), *schedule_body(t, schedule, style)])


def format_update(
    t: Translator, group: str, update: GroupUpdate, style: ScheduleStyle = ScheduleStyle.TEXT
) -> str:
    header = "\n".join([t("group_header", group=group), *(t(f"event_{e}") for e in update.events)])
    sections = [header]
    if update.changed:
        sections += [t("schedule_changed"), *schedule_body(t, update.changed, style)]
    return "\n\n".join(sections)


ANNOUNCEMENT_LIMIT = 600  # chars; keeps a message with it under a photo's 1024-char caption


def announcement_section(t: Translator, announcement: str) -> list[str]:
    """DTEK's announcement as a message section; none when there is no announcement."""
    if not announcement:
        return []
    if len(announcement) > ANNOUNCEMENT_LIMIT:
        announcement = announcement[: ANNOUNCEMENT_LIMIT - 1].rstrip() + "…"
    return [t("announcement", text=announcement)]


def mention(subscription: Subscription) -> str:
    if subscription.username:
        return f"@{subscription.username}"
    # Users without a username can only be mentioned with a link to their id.
    return f'<a href="tg://user?id={subscription.user_id}">{escape(subscription.full_name)}</a>'
