import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.types import ErrorEvent
from aiogram.client.default import DefaultBotProperties

from ideahub_bot import handlers
from ideahub_bot.config import require_bot_token, CHANNEL_ID, DB_PATH
from ideahub_bot.database.db import Database
from ideahub_bot.middlewares.db import DbMiddleware
from ideahub_bot.utils.channel import build_channel_post_link


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("bot.log", encoding="utf-8")
        ],
    )


async def main() -> None:
    setup_logging()
    logger = logging.getLogger("ideahub")

    try:
        token = require_bot_token()
    except ValueError as e:
        logger.error(str(e))
        raise SystemExit(2)

    bot = Bot(token=token, default=DefaultBotProperties(parse_mode="Markdown"))
    dp = Dispatcher()

    # Database
    db = Database(DB_PATH)
    await db.connect()
    await db.init()

    # Middlewares
    db_mw = DbMiddleware(db)
    dp.update.outer_middleware(db_mw)
    dp.message.outer_middleware(db_mw)
    dp.callback_query.outer_middleware(db_mw)

    # Routers
    dp.include_router(handlers.common.router)
    dp.include_router(handlers.user.router)
    dp.include_router(handlers.admin.router)

    async def on_error(event: ErrorEvent) -> None:
        logging.getLogger("ideahub").exception("Unhandled error: %s", event.exception)
        try:
            if event.update.message:
                await event.update.message.answer("⚠️ Произошла ошибка. Попробуйте позже.")
        except Exception:
            pass

    dp.errors.register(on_error)

    logger.info("🚀 Bot starting polling...")
    try:
        await dp.start_polling(bot)
    finally:
        await db.close()
        logger.info("✅ Shutdown completed")


if __name__ == "__main__":
    asyncio.run(main())
