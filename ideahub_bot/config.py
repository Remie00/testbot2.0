import os
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties

# ============== 🔧 Загрузка .env ==============
try:
    from dotenv import load_dotenv  # type: ignore
except ImportError:
    def load_dotenv(*args, **kwargs):  # type: ignore
        return False

# путь к .env (на уровень выше текущей папки)
dotenv_path = os.path.join(os.path.dirname(__file__), "..", ".env")
load_dotenv(dotenv_path)

# ============== ⚙️ Настройки ==============
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID = os.getenv("CHANNEL_ID")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "changeme")
ADMINS_FILE = os.getenv("ADMINS_FILE", "admins.json")
DB_PATH = os.getenv("DB_PATH", "ideahub.db")

# Проверка BOT_TOKEN (чтобы не запускался с пустым токеном)
if not BOT_TOKEN:
    raise ValueError("❌ BOT_TOKEN is not set in .env")

# ============== 🤖 Инициализация бота ==============
# Используем MarkdownV2 — Telegram больше не съедает подчёркивания "_"
bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode="MarkdownV2")
)
dp = Dispatcher()
