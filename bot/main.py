import asyncio
import os
from aiogram import Bot, Dispatcher
from bot.handlers import register_handlers


async def main() -> None:
    bot = Bot(token=os.environ["TG_BOT_TOKEN"])
    dp = Dispatcher()
    register_handlers(dp)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
