from datetime import datetime, timedelta
from io import BytesIO

from PIL import Image

from bot.dial import BACKGROUND, COLORS, DIAL, R_INNER, R_OUTER, render_schedule
from bot.dtek.models import KYIV, SLOTS_PER_DAY, Slot

NOW = datetime(2026, 12, 15, 14, 20, tzinfo=KYIV)


def ring_color(image: Image.Image, column: int, hour: float) -> tuple[int, ...]:
    """The color in the middle of the ring at `hour` (0 at the top, clockwise)."""
    from math import cos, radians, sin

    angle = radians(-90 + hour * 15)
    radius = (R_INNER + R_OUTER) / 2
    x = DIAL * column + DIAL / 2 + radius * cos(angle)
    y = DIAL / 2 + radius * sin(angle)
    return image.getpixel((round(x), round(y)))


def test_one_dial_per_day_with_outages_colored() -> None:
    today = [Slot.ON] * SLOTS_PER_DAY
    today[32:36] = [Slot.OFF] * 4  # 16:00-18:00, still ahead
    tomorrow = [Slot.MAYBE] * SLOTS_PER_DAY
    schedule = {NOW.date() + timedelta(days=1): tuple(tomorrow), NOW.date(): tuple(today)}

    image = Image.open(BytesIO(render_schedule(schedule, NOW)))

    assert image.size == (2 * DIAL, DIAL)
    assert ring_color(image, 0, 17.25) == COLORS[Slot.OFF]
    assert ring_color(image, 0, 20.25) == COLORS[Slot.ON]
    assert ring_color(image, 1, 3.25) == COLORS[Slot.MAYBE]  # days sorted left to right


def test_slots_that_are_over_are_faded() -> None:
    image = Image.open(BytesIO(render_schedule({NOW.date(): (Slot.OFF,) * SLOTS_PER_DAY}, NOW)))
    past, upcoming = ring_color(image, 0, 9.25), ring_color(image, 0, 20.25)
    assert upcoming == COLORS[Slot.OFF]
    assert past != upcoming and past != BACKGROUND
