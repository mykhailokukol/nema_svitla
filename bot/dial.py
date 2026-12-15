"""Draws schedules as 24-hour clock faces: one dial per day, outages colored in. PNG out."""

from datetime import date, datetime
from io import BytesIO
from math import cos, radians, sin

from PIL import Image, ImageDraw, ImageFont

from bot.dtek.models import SLOTS_PER_DAY, DaySlots, GroupSchedule, Slot

SCALE = 3  # drawn this many times larger, then scaled down: Pillow doesn't antialias shapes
DIAL = 440  # final size of one dial's square, px
R_OUTER, R_INNER, R_LABELS = 172, 104, 196

BACKGROUND = (255, 255, 255)
INK = (38, 50, 56)
MUTED = (120, 132, 138)
# Match the 🔴 🟡 🟢 emoji used in texts and in the legend.
COLORS = {Slot.OFF: (229, 57, 53), Slot.MAYBE: (255, 179, 0), Slot.ON: (129, 199, 132)}
PAST_FADE = 0.6  # how far slots that are over are blended into the background

SLOT_DEGREES = 360 / SLOTS_PER_DAY


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size=size * SCALE)


def _fade(color: tuple[int, int, int]) -> tuple[int, int, int]:
    r, g, b = (round(c + (bg - c) * PAST_FADE) for c, bg in zip(color, BACKGROUND, strict=True))
    return r, g, b


def _angle(minutes: float) -> float:
    """Degrees as Pillow counts them (clockwise from 3 o'clock), midnight at the top."""
    return -90 + minutes / (24 * 60) * 360


class _Dial:
    def __init__(self, draw: ImageDraw.ImageDraw, cx: float, cy: float) -> None:
        self.draw, self.cx, self.cy = draw, cx * SCALE, cy * SCALE

    def box(self, radius: float) -> tuple[float, float, float, float]:
        r = radius * SCALE
        return self.cx - r, self.cy - r, self.cx + r, self.cy + r

    def point(self, radius: float, angle: float) -> tuple[float, float]:
        r, a = radius * SCALE, radians(angle)
        return self.cx + r * cos(a), self.cy + r * sin(a)

    def render(self, day: date, slots: DaySlots, now: datetime) -> None:
        draw = self.draw
        today = now.date()
        minutes = now.hour * 60 + now.minute if day == today else None
        past = 0 if day > today else SLOTS_PER_DAY if day < today else (minutes or 0) // 30

        for index, slot in enumerate(slots):
            color = COLORS[slot] if index >= past else _fade(COLORS[slot])
            start = _angle(index * 30)
            draw.pieslice(self.box(R_OUTER), start, start + SLOT_DEGREES, fill=color)
        for hour in range(24):  # white gaps between hours
            angle = _angle(hour * 60)
            width = (3 if hour % 6 == 0 else 1) * SCALE
            draw.line([self.point(R_INNER, angle), self.point(R_OUTER, angle)], BACKGROUND, width)
        draw.ellipse(self.box(R_INNER), fill=BACKGROUND)

        for hour in range(24):
            main = hour % 6 == 0
            draw.text(
                self.point(R_LABELS, _angle(hour * 60)),
                str(hour),
                fill=INK if main else MUTED,
                font=_font(20 if main else 15),
                anchor="mm",
            )

        label = day.strftime("%d.%m")
        if minutes is None:
            draw.text((self.cx, self.cy), label, fill=INK, font=_font(46), anchor="mm")
            return
        # Today: the date, the time, and a hand pointing at now.
        draw.text((self.cx, self.cy - 16 * SCALE), label, fill=INK, font=_font(46), anchor="mm")
        time = now.strftime("%H:%M")
        draw.text((self.cx, self.cy + 26 * SCALE), time, fill=MUTED, font=_font(24), anchor="mm")
        angle = _angle(minutes)
        x, y = self.point(R_OUTER + 8, angle)
        draw.line([self.point(R_INNER - 10, angle), (x, y)], fill=INK, width=5 * SCALE)
        r = 7 * SCALE
        draw.ellipse((x - r, y - r, x + r, y + r), fill=INK)


def render_schedule(schedule: GroupSchedule, now: datetime) -> bytes:
    """Dials for each day of `schedule`, left to right, as a PNG. `now` is Kyiv time."""
    days = sorted(schedule.items())
    size = (DIAL * max(len(days), 1), DIAL)
    image = Image.new("RGB", (size[0] * SCALE, size[1] * SCALE), BACKGROUND)
    draw = ImageDraw.Draw(image)
    for column, (day, slots) in enumerate(days):
        _Dial(draw, DIAL * column + DIAL / 2, DIAL / 2).render(day, slots, now)
    output = BytesIO()
    image.resize(size, Image.Resampling.LANCZOS).save(output, "PNG", optimize=True)
    return output.getvalue()
