# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Everything runs in Docker through `make`. Run `make` with no target to list them.

- `make up`: start the bot in dev mode with auto-reload. On first run it copies `.env.example` to `.env`; set `BOT_TOKEN` there.
- `make logs` / `make down` / `make restart`
- `make up-prod`: run with `docker-compose.yml` only, skipping the dev override.
- `make test`: run all tests. Run a single test with `make test T=tests/test_common_handlers.py::test_help`.
- `make lint`: ruff check plus a format check. `make format` auto-fixes both.
- `make shell`: open bash in a fresh container.
- `make build`: rebuild the image. Needed after changing `requirements*.txt`.

## Architecture

- `docker-compose.yml` is the production-like base. `docker-compose.override.yml` is merged in automatically and adds the dev setup: a build arg that installs `requirements-dev.txt`, a bind mount of the repo to `/app`, and a `watchfiles` command that restarts `python -m bot` when anything in `bot/` changes. `make` targets run through `docker compose run`, so they use the dev image and see the live source.
- `bot/__main__.py` is the entry point. It loads `Settings` (`bot/config.py`, pydantic-settings, from env vars), creates the `Bot` with HTML parse mode as the default, and starts long polling.
- `bot/handlers/__init__.py` defines the root `Router` that includes every feature router. To add a feature, create `bot/handlers/<feature>.py` with its own `router` and register it there.
- `bot/texts.py` holds all user-facing strings. Escape user-supplied values with `html.escape`, because messages use HTML parse mode.
- Tests call handler functions directly with `AsyncMock` messages; no Telegram connection is needed. pytest-asyncio runs in `auto` mode, so async tests need no decorator.
- Dependencies are pinned in `requirements.txt` (runtime) and `requirements-dev.txt` (dev, which includes the runtime file). `pyproject.toml` holds only tool configuration for ruff and pytest.

## Tech stack

- **Python 3.14** (`python:3.14-slim` image), linted and formatted with **ruff**, tested with **pytest**.
- **aiogram 3**: the Telegram bot framework. It is async-first, has routers for splitting handlers by feature, middlewares, FSM, and type hints throughout. Use it rather than python-telegram-bot or pyTelegramBotAPI.
- **Docker + docker-compose**: the app always runs in containers, in development too. Configuration comes from environment variables (an `.env` file loaded by compose). Never hardcode the bot token.
- **watchfiles**: dev-only auto-reload (see Architecture).
- **make**: the single entry point for routine tasks. Add a target for any new routine action instead of documenting a raw `docker compose` command.

## Design principles

- **SOLID**: handlers stay thin. They parse the update, call a service, and send the reply. Business logic goes in services that don't import aiogram. External I/O (HTTP APIs, storage) goes behind small interfaces that are injected into services, so they can be swapped out or faked in tests.
- **DRY**: shared logic such as keyboards, message texts, and formatting lives in one place. Don't copy it between handlers.
- **KISS**: choose the simplest solution that works. Don't add layers, abstractions, or dependencies until a concrete need appears.
