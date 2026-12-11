"""Entrypoint for running VazarBot."""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv
from loguru import logger

from bot import bot, bot_config


async def main() -> None:
    load_dotenv()
    bot_config.load()

    token = os.getenv("DISCORD_TOKEN")
    if not token:
        logger.error("DISCORD_TOKEN is not set. Add it to your .env file or environment.")
        sys.exit(1)

    await bot.start(token)


if __name__ == "__main__":
    asyncio.run(main())
