from typing import Protocol

import aiohttp

from bot.dtek.models import Schedules, ScheduleUnavailable
from bot.dtek.parser import parse_schedules

URL = "https://www.dtek-oem.com.ua/ua/shutdowns"
# The site is behind bot protection; a regular browser User-Agent is required.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0 Safari/537.36"
)
TIMEOUT = aiohttp.ClientTimeout(total=30)


class ScheduleSource(Protocol):
    async def fetch(self) -> Schedules:
        """Raises ScheduleUnavailable on any failure."""
        ...


class DtekClient:
    def __init__(self, session: aiohttp.ClientSession, url: str = URL) -> None:
        self._session = session
        self._url = url

    async def fetch(self) -> Schedules:
        try:
            async with self._session.get(
                self._url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT
            ) as response:
                response.raise_for_status()
                html = await response.text()
        except (aiohttp.ClientError, TimeoutError) as error:
            raise ScheduleUnavailable(f"failed to download {self._url}") from error
        return parse_schedules(html)
