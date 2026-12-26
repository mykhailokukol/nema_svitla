"""Draws schedules as watch faces, outages colored in on the bezel. PNG out.

A 24-hour watch is one dial per day, days left to right. A 12-hour watch is two dials per day,
00-12 and 12-24 side by side, one row per day. Today's dial that holds "now" gets watch hands.
"""

from datetime import date, datetime
from io import BytesIO
from math import cos, radians, sin

from PIL import Image, ImageDraw, ImageFont

from bot.dtek.models import SLOTS_PER_DAY, DaySlots, GroupSchedule, Slot

SCALE = 3  # drawn this many times larger, then scaled down: Pillow doesn't antialias shapes
DIAL = 440  # final size of one dial's square, px
R_BEZEL, R_OUTER, R_INNER, R_FACE = 214, 206, 172, 166  # R_OUTER..R_INNER: the colored ring
R_TICK, R_LABELS, R_HOUR_HAND, R_MINUTE_HAND = 158, 130, 84, 124

BACKGROUND = (255, 255, 255)
BEZEL = (38, 50, 56)
FACE = (250, 250, 247)
INK = (38, 50, 56)
MUTED = (95, 107, 112)
FAINT = (154, 165, 170)
# Match the 🔴 🟡 🟢 emoji used in texts and in the legend.
COLORS = {Slot.OFF: (229, 57, 53), Slot.MAYBE: (255, 179, 0), Slot.ON: (129, 199, 132)}
PAST_FADE = 0.6  # how far slots that are over are blended into the bezel


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size=size * SCALE)


def _fade(color: tuple[int, int, int]) -> tuple[int, int, int]:
    r, g, b = (round(c + (bg - c) * PAST_FADE) for c, bg in zip(color, BEZEL, strict=True))
    return r, g, b


class _Dial:
    """One watch face showing `hours` hours (24 or 12) from `start` (minutes after midnight)."""

    def __init__(
        self, draw: ImageDraw.ImageDraw, cx: float, cy: float, hours: int, start: int
    ) -> None:
        self.draw, self.cx, self.cy = draw, cx * SCALE, cy * SCALE
        self.hours, self.start = hours, start

    def angle(self, minutes: float) -> float:
        """Degrees as Pillow counts them (clockwise from 3 o'clock), `start` at the top."""
        return -90 + (minutes - self.start) / (self.hours * 60) * 360

    def box(self, radius: float) -> tuple[float, float, float, float]:
        r = radius * SCALE
        return self.cx - r, self.cy - r, self.cx + r, self.cy + r

    def point(self, radius: float, angle: float) -> tuple[float, float]:
        r, a = radius * SCALE, radians(angle)
        return self.cx + r * cos(a), self.cy + r * sin(a)

    def line(self, r0: float, r1: float, angle: float, fill: tuple[int, ...], width: float) -> None:
        self.draw.line([self.point(r0, angle), self.point(r1, angle)], fill, round(width * SCALE))

    def render(self, day: date, slots: DaySlots, now: datetime, caption: str) -> None:
        draw, hours = self.draw, self.hours
        today = now.date()
        minutes = now.hour * 60 + now.minute
        past = 0 if day > today else SLOTS_PER_DAY if day < today else minutes // 30
        first = self.start // 30
        shown = range(first, first + hours * 2)

        draw.ellipse(self.box(R_BEZEL), fill=BEZEL)
        for index in shown:
            color = COLORS[slots[index]] if index >= past else _fade(COLORS[slots[index]])
            start = self.angle(index * 30)
            draw.pieslice(self.box(R_OUTER), start, start + 180 / hours, fill=color)
        main_every = 6 if hours == 24 else 3
        for hour in range(hours):  # bezel-colored gaps between hours
            width = 3 if hour % main_every == 0 else 1
            self.line(R_INNER, R_OUTER + 1, self.angle(self.start + hour * 60), BEZEL, width)
        draw.ellipse(self.box(R_FACE), fill=FACE)

        ticks = hours * 4 if hours == 24 else 60  # quarter hours, or minutes like a real watch
        for tick in range(ticks):
            angle = -90 + tick * 360 / ticks
            hour_tick = tick % (ticks // hours) == 0
            if hour_tick:
                self.line(R_TICK - 10, R_TICK, angle, INK, 3)
            else:
                self.line(R_TICK - 4, R_TICK, angle, FAINT, 1.2)
        for hour in range(hours):
            main = hours == 12 or hour % main_every == 0
            self.draw.text(
                self.point(R_LABELS, -90 + hour * 360 / hours),
                str(self.start // 60 + hour),
                fill=INK if main else MUTED,
                font=_font(24 if hours == 12 else 20 if main else 15),
                anchor="mm",
            )

        label = day.strftime("%d.%m")
        here = day == today and self.start <= minutes < self.start + hours * 60
        if here and hours == 24:
            caption = now.strftime("%H:%M")
        # Below the centre, or above it when the hour hand points down, to keep clear of it.
        hand_down = here and sin(radians(self.angle(minutes))) > 0
        y = self.cy + (-82 if hand_down and caption else -52 if hand_down else 52) * SCALE
        draw.text((self.cx, y), label, fill=INK, font=_font(30), anchor="mm")
        if caption:
            draw.text((self.cx, y + 30 * SCALE), caption, MUTED, _font(18), anchor="mm")
        if here:  # hands, like a watch: the hour hand on this dial's scale
            self.line(0, R_HOUR_HAND, self.angle(minutes), INK, 9)
            self.line(0, R_MINUTE_HAND, -90 + now.minute * 6, INK, 5)
            draw.ellipse(self.box(8), fill=INK)


def render_schedule(schedule: GroupSchedule, now: datetime, hours: int = 24) -> bytes:
    """Watch faces for each day of `schedule` as a PNG. `hours` is 24 or 12; `now` is Kyiv time."""
    days = sorted(schedule.items())
    # Hyphens, as Pillow's default font has no en dash.
    halves = [(0, "")] if hours == 24 else [(0, "00-12"), (12 * 60, "12-24")]
    columns, rows = (max(len(days), 1), 1) if hours == 24 else (2, max(len(days), 1))
    size = (DIAL * columns, DIAL * rows)
    image = Image.new("RGB", (size[0] * SCALE, size[1] * SCALE), BACKGROUND)
    draw = ImageDraw.Draw(image)
    for number, (day, slots) in enumerate(days):
        for half, (start, caption) in enumerate(halves):
            column, row = (number, 0) if hours == 24 else (half, number)
            cx, cy = DIAL * column + DIAL / 2, DIAL * row + DIAL / 2
            _Dial(draw, cx, cy, hours, start).render(day, slots, now, caption)
    output = BytesIO()
    image.resize(size, Image.Resampling.LANCZOS).save(output, "PNG", optimize=True)
    return output.getvalue()
