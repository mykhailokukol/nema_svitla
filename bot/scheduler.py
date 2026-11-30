import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

from bot.dtek.models import kyiv_now

logger = logging.getLogger(__name__)

HALF_HOUR = timedelta(minutes=30)

Job = Callable[[datetime], Awaitable[None]]


def next_tick(moment: datetime) -> datetime:
    """The next :00 or :30 strictly after `moment` (wall-clock time in moment's zone)."""
    floor = moment.replace(minute=moment.minute // 30 * 30, second=0, microsecond=0)
    return floor + HALF_HOUR


async def run_every_half_hour(job: Job) -> None:
    """Call `job(tick)` at every :00 and :30 Kyiv time. Job errors are logged, not raised."""
    tick = next_tick(kyiv_now())
    while True:
        delay = tick.timestamp() - time.time()
        if delay > 0:
            await asyncio.sleep(delay)
            continue  # re-check: sleep can wake up slightly early
        try:
            await job(tick)
        except Exception:
            logger.exception("Scheduled job failed at %s", tick)
        # max() skips ticks missed while the job ran long or the host was suspended.
        tick = next_tick(max(tick, kyiv_now()))
