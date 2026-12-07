# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Everything runs in Docker through `make`. Run `make` with no target to list them.

- `make up`: start the bot in dev mode with auto-reload. On first run it copies `.env.example` to `.env`; set `BOT_TOKEN` there.
- `make logs` / `make down` / `make restart`
- `make up-prod`: run with `docker-compose.yml` only, skipping the dev override.
- `make test`: run all tests. Run a single test with `make test T=tests/test_menu_handlers.py::test_remove_group`.
- `make lint`: ruff check plus a format check. `make format` auto-fixes both.
- `make shell`: open bash in a fresh container.
- `make build`: rebuild the image. Needed after changing `requirements*.txt`.

## Deployment

- `.github/workflows/ci-cd.yml` runs `make build`, `make lint` and `make test` on every push and PR. On `master`, if they pass, it SSHes to the server (`vars.DEPLOY_HOST`, currently `root@145.223.97.1`) using the `DEPLOY_SSH_KEY` and `DEPLOY_KNOWN_HOSTS` secrets.
- On the server the repo is cloned at `/opt/nema_svitla`. The CI key is restricted in `/root/.ssh/authorized_keys` (`command="/opt/nema_svitla/scripts/deploy.sh",restrict`), so whatever command it sends, it can only run that script. The script runs `git pull --ff-only`, then `docker compose -f docker-compose.yml up -d --build`: the production stack, without the dev override. Because the key's forced command runs the copy of the script already on the server, a change to `deploy.sh` takes effect from the deploy after the one that delivers it.
- The production `.env` lives only on the server (`/opt/nema_svitla/.env`, mode 600) and is not in git. Production uses the same bot token as development, and Telegram allows only one polling instance per token, so don't run `make up` locally while production is running.
- Put `[skip ci]` in a commit message to push without deploying.

## Architecture

- `docker-compose.yml` is the production-like base. `docker-compose.override.yml` is merged in automatically and adds the dev setup: a build arg that installs `requirements-dev.txt`, a bind mount of the repo to `/app`, and a `watchfiles` command that restarts `python -m bot` when anything in `bot/` changes. `make` targets run through `docker compose run`, so they use the dev image and see the live source.
- `bot/__main__.py` is the entry point. It loads `Settings` (`bot/config.py`, pydantic-settings, from env vars), creates the `Bot` with HTML parse mode as the default, and starts long polling.
- `bot/handlers/__init__.py` defines the root `Router` that includes every feature router. To add a feature, create `bot/handlers/<feature>.py` with its own `router` and register it there.
- **UI is buttons, not commands.** `/start` is the only command (`COMMANDS` in `bot/commands.py`, registered as the localized Telegram menu on startup and re-registered for a user's chat when they change language). `bot/screens.py` holds every screen (text plus inline keyboard) and the `CallbackData` classes its buttons send: main menu (the user's groups, "add group", language), the group picker, and a group card (schedule, one toggle per `Notification` kind, remove). `bot/handlers/menu.py` handles them, editing the pressed message in place via `show()`. In private chats a persistent "☰ Menu" reply keyboard is set on `/start`, any text opens the main menu, and sending `3.1` opens (and follows) that group. In group chats the menu is sent as a reply to the user's `/start`, and `MenuOwnerMiddleware` lets only that user press its buttons.
- **i18n**: the bot supports Ukrainian (default), English and Russian. Every user-facing string lives in `bot/i18n/locales/{uk,en,ru}.py` as a `MESSAGES` dict; never hardcode text in handlers. `I18nMiddleware` (an outer middleware on `update`) picks the locale in this order: the language the user saved with the language button, then their Telegram `language_code`, then `uk`. It injects `t: Translator` into handlers, which call `t("key", name=...)`. `Translator` HTML-escapes its arguments, so pass raw values. A test checks that every locale has the same keys and placeholders as `uk`, so a new key must be added to all three files.
- **Storage**: `bot/storage/` has one module per table: `users` (language), `group_subscriptions` (module `subscriptions`) and `schedules`, the last schedules fetched. `database.py` holds the whole schema, created with `CREATE TABLE IF NOT EXISTS`; there's no migration tool, so one-off data moves live in `database.py` and must be safe to run on every start (e.g. the old one-group-per-user `subscriptions` table is copied into `group_subscriptions` and dropped). `main()` opens one connection for the bot's lifetime and shares it between all storages. `create_dispatcher(language_storage)` passes the storage into the middleware's constructor and into the dispatcher's workflow data, so handlers receive it by naming a `language_storage` parameter. All three storages (`language_storage`, `subscription_storage`, `schedule_storage`) are injected this way. Don't name one `storage`, because aiogram's `Dispatcher` reserves that name for FSM storage. The database file is `DATABASE_PATH` (default `/data/bot.sqlite3`) on the named volume `bot-data`. `make down` keeps the volume; `docker compose down -v` deletes all data. The Dockerfile creates `/data` owned by `app` so that a new volume is writable by the non-root user. Tests use the `*_storage` fixtures in `tests/conftest.py`, backed by a real SQLite file in `tmp_path`.
- **Outage alerts** are the bot's purpose. The flow is DTEK mirror → `bot/dtek` → `bot/services/outages.py` → `bot/notifier.py` → Telegram:
  - `bot/dtek/` reads the schedules from the public mirror https://github.com/uapowerguardkit/outage-data-ua (it replaced `Baskerville42/outage-data-ua`, which went offline in December 2026) (`data/odesa.json`, via raw.githubusercontent.com, refreshed about every 5 minutes). The DTEK site itself (dtek-oem.com.ua/ua/shutdowns) is behind Incapsula bot protection, which blocks plain HTTP clients. The mirror republishes DTEK's own `DisconSchedule.fact` object unchanged: keyed by the day's Unix timestamp, then `GPV<group>`, then hours `"1"`–`"24"`. `parse_fact` turns it into `Schedules`: group → date → 48 half-hour `Slot`s (`on`/`off`/`maybe`) in Kyiv time. Every failure is raised as `ScheduleUnavailable`. If the mirror's `lastUpdateStatus.ok` is false, its data is still used and a warning is logged. `tests/fixtures/odesa.json` is a trimmed copy of the real mirror file.
  - `bot/services/outages.py` holds the pure logic. `events_at` produces "now" transitions and 30-minute warnings for `off` and `maybe` (no warning before power returns). `changed_days` finds new or changed days, from today onwards. `OutageService.check` compares a fresh fetch with the schedules saved last time. If fetching fails, it still computes events from the saved schedules. It defines the `ScheduleStorage` protocol it depends on.
  - `bot/monitor.py` starts on bot startup as an asyncio task. It first syncs schedules without sending "now" events, then `bot/scheduler.py` runs the check at every :00/:30 Kyiv time.
  - `bot/notifier.py` first drops the parts of each update a subscription has turned off (`filter_update`), then sends one message per chat, group, language and resulting content. In group chats it mentions every user the message is about (`@username`, or a `tg://user?id=` link for users without one). If a chat has blocked the bot or removed it, that chat's subscriptions are deleted.
  - A subscription is (chat, user, group): a user can follow several groups in the same chat, each with its own set of enabled `Notification`s (`now`: power goes off/comes back, `soon`: 30-minute warnings, `changes`: schedule changed). Subscriptions store the user's name, username and Telegram language code, so notifications can be formatted without fetching the user.
- Tests call handler functions directly with `AsyncMock` messages and a `Translator`. aiogram's `Message.edit_text`, `answer` and similar methods return awaitable objects rather than being `async def`, so a `spec=Message` mock needs them set to `AsyncMock()` explicitly; no Telegram connection is needed. Routers are module-level singletons, and each can be attached to only one `Dispatcher`, so call `create_dispatcher()` at most once per test process. pytest-asyncio runs in `auto` mode, so async tests need no decorator.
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
