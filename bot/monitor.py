import logging
from collections.abc import Awaitable, Callable
from datetime import datetime

from bot.dtek.models import kyiv_now
from bot.scheduler import run_every_half_hour
from bot.services.outages import GroupUpdate, OutageService

logger = logging.getLogger(__name__)

Notify = Callable[[dict[str, GroupUpdate]], Awaitable[None]]


async def monitor_outages(service: OutageService, notify: Notify) -> None:
    """Runs for the bot's lifetime: checks schedules every half hour and notifies users."""

    async def check(now: datetime, *, with_events: bool = True) -> None:
        updates = await service.check(now, with_events=with_events)
        if updates:
            await notify(updates)

    # On startup (not aligned to a slot) only sync schedules; "now" events wait for a tick.
    try:
        await check(kyiv_now(), with_events=False)
    except Exception:
        logger.exception("Initial schedule check failed")
    await run_every_half_hour(check)
