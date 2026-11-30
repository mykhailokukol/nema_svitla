from datetime import datetime

import pytest

from bot.dtek.models import KYIV
from bot.scheduler import next_tick


def kyiv(month: int, day: int, hour: int, minute: int, second: int = 0) -> datetime:
    return datetime(2026, month, day, hour, minute, second, tzinfo=KYIV)


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (kyiv(11, 30, 9, 0), kyiv(11, 30, 9, 30)),
        (kyiv(11, 30, 9, 29, 59), kyiv(11, 30, 9, 30)),
        (kyiv(11, 30, 9, 30), kyiv(11, 30, 10, 0)),
        (kyiv(11, 30, 23, 45), kyiv(12, 1, 0, 0)),
    ],
)
def test_next_tick(moment: datetime, expected: datetime) -> None:
    assert next_tick(moment) == expected
