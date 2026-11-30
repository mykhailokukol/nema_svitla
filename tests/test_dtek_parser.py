from datetime import date
from pathlib import Path

import pytest

from bot.dtek.models import GROUPS, SLOTS_PER_DAY, Slot, normalize_group
from bot.dtek.parser import ParseError, parse_schedules

FIXTURE = Path(__file__).parent / "fixtures" / "dtek_shutdowns.html"
DAY = date(2026, 11, 30)
ON, OFF = Slot.ON, Slot.OFF


def page(fact: str) -> str:
    return f"<script>DisconSchedule.fact = {fact}\nDisconSchedule.x = 1;</script>"


def test_parses_real_page() -> None:
    schedules = parse_schedules(FIXTURE.read_text(encoding="utf-8"))
    assert set(schedules) == set(GROUPS)
    slots = schedules["1.1"][DAY]
    assert len(slots) == SLOTS_PER_DAY
    # 1.1 on 30.11: 09-10 "second", 10-12 "no", 12-13 "first", 20-24 "no"
    assert slots[18:26] == (ON, OFF, OFF, OFF, OFF, OFF, OFF, ON)
    assert slots[40:] == (OFF,) * 8
    assert slots[:18] == (ON,) * 18


def test_half_hour_and_maybe_values() -> None:
    hours = {str(h): "yes" for h in range(1, 25)} | {"1": "mfirst", "2": "msecond", "3": "maybe"}
    fact = '{"data": {"1795989600": {"GPV2.1": %s}}}' % str(hours).replace("'", '"')
    slots = parse_schedules(page(fact))["2.1"][DAY]
    assert slots[:6] == (Slot.MAYBE, ON, ON, Slot.MAYBE, Slot.MAYBE, Slot.MAYBE)


def test_empty_data_means_no_days() -> None:
    assert parse_schedules(page('{"data": [], "update": ""}')) == {g: {} for g in GROUPS}


@pytest.mark.parametrize(
    "html",
    [
        "<html>Incapsula challenge</html>",
        page("{not json"),
        page('{"data": {"1795989600": {"GPV1.1": {"1": "weird"}}}}'),
    ],
)
def test_bad_pages_raise(html: str) -> None:
    with pytest.raises(ParseError):
        parse_schedules(html)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("3.1", "3.1"), (" 6,2 ", "6.2"), ("7.1", None), ("3", None), ("", None), (None, None)],
)
def test_normalize_group(text: str | None, expected: str | None) -> None:
    assert normalize_group(text) == expected
