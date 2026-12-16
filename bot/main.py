import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ErrorEvent

from bot.config import Settings
from db.repository import Repository
from handlers import admin, booking, start
from services.reminders import reminder_loop

logger = logging.getLogger(__name__)


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


async def on_error(event: ErrorEvent) -> bool:
    exc = event.exception
    if exc is not None:
        logger.error(
            "Unhandled error",
            exc_info=(type(exc), exc, exc.__traceback__),
        )
    else:
        logger.error("Unhandled error without exception payload")
    update = event.update
    try:
        if update.callback_query is not None:
            await update.callback_query.answer(
                "Coś się nie udało. Spróbuj jeszcze raz.",
                show_alert=True,
            )
        elif update.message is not None:
            await update.message.answer(
                "Coś się nie udało. Spróbuj jeszcze raz albo wpisz /start."
            )
    except Exception:
        logger.debug("Could not tell the user about the failure", exc_info=True)
    return True


async def main() -> None:
    config = Settings()
    setup_logging(config.log_level)

    repo = await Repository.connect(config.db_path)
    if config.seed_demo and await repo.seed_demo_data():
        logger.info("Seeded demo services, masters and working hours")

    bot = Bot(
        token=config.token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp["config"] = config
    dp["repo"] = repo
    dp.include_router(start.router)
    dp.include_router(booking.router)
    dp.include_router(admin.router)
    dp.errors.register(on_error)

    reminder_task = asyncio.create_task(
        reminder_loop(bot, repo, config), name="reminders"
    )
    logger.info("SlotBook is starting")
    try:
        await dp.start_polling(
            bot, allowed_updates=dp.resolve_used_update_types()
        )
    finally:
        reminder_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await reminder_task
        await bot.session.close()
        await repo.close()
        logger.info("SlotBook stopped")


if __name__ == "__main__":
    asyncio.run(main())
