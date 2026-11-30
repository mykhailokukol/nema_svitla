from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest

from bot.monitor import monitor_outages
from bot.services.outages import Event, GroupUpdate

UPDATES = {"1.1": GroupUpdate(events=(Event.OFF_NOW,))}


async def test_startup_syncs_without_events_then_ticks_notify() -> None:
    service = AsyncMock()
    service.check.side_effect = [{}, UPDATES]
    notify = AsyncMock()

    async def fake_scheduler(job) -> None:  # noqa: ANN001
        await job(datetime(2026, 11, 30, 10, 0))

    with patch("bot.monitor.run_every_half_hour", fake_scheduler):
        await monitor_outages(service, notify)

    assert service.check.await_args_list[0].kwargs == {"with_events": False}
    assert service.check.await_args_list[1].kwargs == {"with_events": True}
    notify.assert_awaited_once_with(UPDATES)


async def test_startup_failure_does_not_stop_monitor() -> None:
    service = AsyncMock()
    service.check.side_effect = RuntimeError("boom")
    scheduler = AsyncMock()
    with patch("bot.monitor.run_every_half_hour", scheduler):
        await monitor_outages(service, AsyncMock())
    scheduler.assert_awaited_once()


@pytest.fixture(autouse=True)
def _quiet_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("CRITICAL", logger="bot.monitor")
