import json
from collections.abc import AsyncIterator
from pathlib import Path

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from bot.dtek.client import OutageDataClient
from bot.dtek.models import ScheduleUnavailable, Snapshot

FIXTURE = Path(__file__).parent / "fixtures" / "odesa.json"


@pytest.fixture
async def server() -> AsyncIterator[TestServer]:
    async def ok(_: web.Request) -> web.Response:
        # raw.githubusercontent.com serves JSON as text/plain
        return web.Response(text=FIXTURE.read_text(encoding="utf-8"), content_type="text/plain")

    async def stale(_: web.Request) -> web.Response:
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        payload["lastUpdateStatus"] = {"ok": False, "code": 403}
        return web.json_response(payload)

    def returning(response: web.Response) -> web.Handler:
        async def handler(_: web.Request) -> web.Response:
            return response

        return handler

    app = web.Application()
    app.router.add_get("/ok", ok)
    app.router.add_get("/stale", stale)
    app.router.add_get("/html", returning(web.Response(text="<html>", content_type="text/html")))
    app.router.add_get("/list", returning(web.json_response([])))
    app.router.add_get("/500", returning(web.Response(status=500)))
    async with TestServer(app) as test_server:
        yield test_server


async def fetch(server: TestServer, path: str) -> object:
    async with aiohttp.ClientSession() as session:
        return await OutageDataClient(session, str(server.make_url(path))).fetch()


@pytest.mark.parametrize("path", ["/ok", "/stale"])
async def test_fetch_parses_schedules_and_announcement(server: TestServer, path: str) -> None:
    snapshot = await fetch(server, path)
    assert isinstance(snapshot, Snapshot) and snapshot.schedules["1.1"]
    assert snapshot.announcement.startswith("За наказом НЕК Укренерго")
    assert snapshot.announcement.endswith("світло.")  # trailing space stripped


@pytest.mark.parametrize("path", ["/html", "/list", "/500", "/missing"])
async def test_fetch_failures_raise_schedule_unavailable(server: TestServer, path: str) -> None:
    with pytest.raises(ScheduleUnavailable):
        await fetch(server, path)
