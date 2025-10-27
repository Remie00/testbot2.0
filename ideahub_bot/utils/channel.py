import os
import re
import asyncio
from typing import Optional
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from ideahub_bot.config import CHANNEL_ID

# Создаём отдельный экземпляр бота для запросов (без циклических импортов)
bot = Bot(token=os.getenv("BOT_TOKEN"), default=DefaultBotProperties(parse_mode="MarkdownV2"))

# Кэш для сведений о канале
CHANNEL_CHAT_ID_CACHE: Optional[int] = None
CHANNEL_USERNAME_CACHE: Optional[str] = None


# ================= Вспомогательные функции =================

def escape_md_v2(text: str) -> str:
    """
    Экранирует специальные символы MarkdownV2, чтобы Telegram не ломал ссылки.
    """
    return re.sub(r'([_*\[\]()~`>#+\-=|{}.!])', r'\\\1', text)


def _private_channel_link_id(chat_id: int) -> str:
    """Преобразует ID приватного канала в формат для t.me/c/..."""
    s = str(abs(int(chat_id)))  # -100123... → 100123...
    return s[3:] if s.startswith("100") else s


# ================= Основная функция =================

async def build_channel_post_link(message_id: int) -> Optional[str]:
    """
    Возвращает корректную ссылку на пост в канале.
    Поддерживает публичные (@username) и приватные (-100...) каналы.
    Работает с MarkdownV2, не ломает подчёркивания.
    """
    global CHANNEL_CHAT_ID_CACHE, CHANNEL_USERNAME_CACHE

    channel_id = CHANNEL_ID or os.getenv("CHANNEL_ID")
    if not channel_id:
        print("⚠️ CHANNEL_ID not set in environment")
        return None

    # 1️⃣ Запрашиваем сведения о канале (с таймаутом и кэшированием)
    try:
        if CHANNEL_CHAT_ID_CACHE is None and CHANNEL_USERNAME_CACHE is None:
            chat = await asyncio.wait_for(bot.get_chat(channel_id), timeout=5)
            CHANNEL_CHAT_ID_CACHE = chat.id
            CHANNEL_USERNAME_CACHE = getattr(chat, "username", None)
    except asyncio.TimeoutError:
        print("⚠️ Timeout: bot.get_chat(channel) took too long")
        return None
    except Exception as e:
        print("⚠️ build_channel_post_link get_chat error:", e)
        return None

    # 2️⃣ Публичный канал (@username)
    if CHANNEL_USERNAME_CACHE:
        username = escape_md_v2(CHANNEL_USERNAME_CACHE)
        return f"https://t.me/{username}/{message_id}"

    # 3️⃣ Приватный канал (-100...)
    if CHANNEL_CHAT_ID_CACHE is not None:
        trimmed = _private_channel_link_id(CHANNEL_CHAT_ID_CACHE)
        return f"https://t.me/c/{trimmed}/{message_id}"

    # 4️⃣ На крайний случай — ничего не найдено
    print("⚠️ Не удалось определить тип канала для ссылки.")
    return None
