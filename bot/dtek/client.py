import logging
from typing import Protocol

import aiohttp

from bot.dtek.models import ScheduleUnavailable, Snapshot
from bot.dtek.parser import ParseError, parse_attention, parse_fact

logger = logging.getLogger(__name__)

# The DTEK site (dtek-oem.com.ua/ua/shutdowns) is behind Incapsula bot protection that blocks
# plain HTTP clients. https://github.com/uapowerguardkit/outage-data-ua scrapes it every ~5 minutes
# and publishes the same "fact" object unchanged.
URL = "https://raw.githubusercontent.com/uapowerguardkit/outage-data-ua/main/data/odesa.json"
TIMEOUT = aiohttp.ClientTimeout(total=30)


class ScheduleSource(Protocol):
    async def fetch(self) -> Snapshot:
        """Raises ScheduleUnavailable on any failure."""
        ...


class OutageDataClient:
    def __init__(self, session: aiohttp.ClientSession, url: str = URL) -> None:
        self._session = session
        self._url = url

    async def fetch(self) -> Snapshot:
        try:
            async with self._session.get(self._url, timeout=TIMEOUT) as response:
                response.raise_for_status()
                payload = await response.json(content_type=None)  # served as text/plain
        except (aiohttp.ClientError, TimeoutError, ValueError) as error:
            raise ScheduleUnavailable(f"failed to download {self._url}") from error
        if not isinstance(payload, dict):
            raise ParseError("mirror payload is not an object")

        status = payload.get("lastUpdateStatus") or {}
        if not status.get("ok", True):
            # Data is the last successful scrape; still the best we have.
            logger.warning("Mirror's last DTEK scrape failed: %s", status)
        return Snapshot(parse_fact(payload.get("fact")), parse_attention(payload.get("attention")))
