import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from bot.dtek.models import GROUPS, SLOTS_PER_DAY, Slot, normalize_group
from bot.dtek.parser import ParseError, parse_attention, parse_fact

FIXTURE = Path(__file__).parent / "fixtures" / "odesa.json"  # trimmed outage-data-ua file
DAY = date(2026, 11, 30)
TIMESTAMP = "1795989600"  # 2026-11-30 00:00 Kyiv
ON, OFF = Slot.ON, Slot.OFF


def all_yes(**overrides: str) -> dict[str, str]:
    return {str(h): "yes" for h in range(1, 25)} | overrides


def test_parses_real_data() -> None:
    fact = json.loads(FIXTURE.read_text(encoding="utf-8"))["fact"]
    schedules = parse_fact(fact)
    assert set(schedules) == set(GROUPS)
    slots = schedules["1.1"][DAY]
    assert len(slots) == SLOTS_PER_DAY
    # 1.1 on 30.11: 09-10 "second", 10-12 "no", 12-13 "first", 15-17 "no", 20-24 "no"
    assert slots[:18] == (ON,) * 18
    assert slots[18:26] == (ON, OFF, OFF, OFF, OFF, OFF, OFF, ON)
    assert slots[30:34] == (OFF,) * 4
    assert slots[40:] == (OFF,) * 8


def test_half_hour_and_maybe_values() -> None:
    hours = all_yes(**{"1": "mfirst", "2": "msecond", "3": "maybe"})
    slots = parse_fact({"data": {TIMESTAMP: {"GPV2.1": hours}}})["2.1"][DAY]
    assert slots[:6] == (Slot.MAYBE, ON, ON, Slot.MAYBE, Slot.MAYBE, Slot.MAYBE)


def test_unknown_groups_are_ignored() -> None:
    schedules = parse_fact({"data": {TIMESTAMP: {"GPV9.9": all_yes()}}})
    assert schedules == {group: {} for group in GROUPS}


def test_empty_data_means_no_days() -> None:
    assert parse_fact({"data": [], "update": ""}) == {group: {} for group in GROUPS}


@pytest.mark.parametrize(
    "fact",
    [
        None,
        "oops",
        {"data": {TIMESTAMP: {"GPV1.1": all_yes(**{"5": "weird"})}}},
        {"data": {TIMESTAMP: {"GPV1.1": {"1": "yes"}}}},  # missing hours
        {"data": {"not-a-timestamp": {}}},
        {"data": {TIMESTAMP: ["GPV1.1"]}},
    ],
)
def test_bad_data_raises(fact: Any) -> None:
    with pytest.raises(ParseError):
        parse_fact(fact)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("3.1", "3.1"), (" 6,2 ", "6.2"), ("7.1", None), ("3", None), ("", None), (None, None)],
)
def test_normalize_group(text: str | None, expected: str | None) -> None:
    assert normalize_group(text) == expected


@pytest.mark.parametrize(
    ("attention", "expected"),
    [
        ({"text": "  Аварійні роботи\n"}, "Аварійні роботи"),
        ({"text": ""}, ""),
        ({"text": None}, ""),
        ({}, ""),
        (None, ""),
        ("text", ""),
    ],
)
def test_parse_attention(attention: Any, expected: str) -> None:
    assert parse_attention(attention) == expected
