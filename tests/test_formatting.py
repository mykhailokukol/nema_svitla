from datetime import date

from bot.dtek.models import SLOTS_PER_DAY, Slot
from bot.formatting import format_day, format_schedule, hhmm
from bot.i18n import TRANSLATORS, Locale

EN = TRANSLATORS[Locale.EN]
DAY = date(2026, 11, 30)


def test_hhmm() -> None:
    assert [hhmm(0), hhmm(19), hhmm(48)] == ["00:00", "09:30", "24:00"]


def test_format_day_lists_outages() -> None:
    slots = [Slot.ON] * SLOTS_PER_DAY
    slots[19:22] = [Slot.OFF] * 3
    slots[46:] = [Slot.MAYBE] * 2
    assert format_day(EN, DAY, tuple(slots)) == (
        "<b>30.11</b>\n🔴 09:30–11:00 — no power\n🟡 23:00–24:00 — possible outage"
    )


def test_format_day_without_outages() -> None:
    assert format_day(EN, DAY, (Slot.ON,) * SLOTS_PER_DAY) == "<b>30.11</b>\n✅ No outages planned"


def test_format_schedule_sorts_days() -> None:
    on = (Slot.ON,) * SLOTS_PER_DAY
    text = format_schedule(EN, "3.1", {date(2026, 12, 1): on, DAY: on})
    assert text.startswith("<b>Group 3.1</b>\n\n<b>30.11</b>")
    assert text.index("30.11") < text.index("01.12")
