import asyncio
import json
import os
import sqlite3
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton `nfrom typing import Optional, List, Dict

# Конфигурация
BOT_TOKEN = "7388826423:AAFO3L-aTQUM5XmpmzRJo-LuJ7prJUvmoH8"
CHANNEL_ID = "@test_ideas_channel"
ADMIN_PASSWORD = "rusyacool2002"
ADMINS_FILE = "admins.json"
DB_PATH = "ideahub.db"

# Инициализация бота
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode="Markdown"))
dp = Dispatcher()

# Память для черновиков (просмотр админом)
drafts: List[dict] = []
current_index: Dict[int, int] = {}

# Модерация
if os.path.exists(ADMINS_FILE):
    with open(ADMINS_FILE, "r", encoding="utf-8") as f:
        try:
            ADMINS = set(json.load(f))
        except Exception:
            ADMINS = set()
else:
    ADMINS = set()

def save_admins():
    with open(ADMINS_FILE, "w", encoding="utf-8") as f:
        json.dump(list(ADMINS), f)

# База данных
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

def init_db():
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author_id INTEGER NOT NULL,
            caption TEXT,
            media_type TEXT,
            file_id TEXT,
            is_order INTEGER NOT NULL DEFAULT 0,
            is_published INTEGER NOT NULL DEFAULT 0,
            channel_message_id INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS order_takes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_id INTEGER NOT NULL,
            freelancer_id INTEGER NOT NULL,
            taken_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(entry_id, freelancer_id)
        )
        """
    )
    conn.commit()

init_db()

# Клавиатуры
def get_user_menu() -> types.ReplyKeyboardMarkup:
    kb = [
        [types.KeyboardButton(text="🆕 Новая идея / заказ")],
        [types.KeyboardButton(text="📋 Мои заказы")],
        [types.KeyboardButton(text="👤 Моя статистика")],
        [types.KeyboardButton(text="ℹ️ Помощь")],
    ]
    return types.ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def get_admin_menu() -> types.ReplyKeyboardMarkup:
    kb = [
        [types.KeyboardButton(text="🆕 Новая идея / заказ")],
        [types.KeyboardButton(text="📋 Мои заказы")],
        [types.KeyboardButton(text="📋 Просмотр заказов")],
        [types.KeyboardButton(text="🚪 Выйти из админ-режима")],
        [types.KeyboardButton(text="ℹ️ Помощь")],
    ]
    return types.ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

async def show_main_menu(message: types.Message):
    if message.from_user.id in ADMINS:
        await message.answer("Главное меню (админ):", reply_markup=get_admin_menu())
    else:
        await message.answer("Главное меню:", reply_markup=get_user_menu())

# FSM
class IdeaForm(StatesGroup):
    waiting_for_type = State()
    waiting_for_text = State()
    waiting_for_media = State()

class AdminAuth(StatesGroup):
    waiting_for_password = State()

# Команды и меню
@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer(
        "Привет! Я IdeaHub бот. Выбери действие в меню ниже.",
        reply_markup=get_user_menu() if message.from_user.id not in ADMINS else get_admin_menu(),
    )

@dp.message(Command("admin"))
async def admin_login(message: types.Message, state: FSMContext):
    if message.from_user.id in ADMINS:
        return await message.answer("Ты уже в режиме админа.", reply_markup=get_admin_menu())
    await message.answer("🔑 Введи пароль для входа в режим администратора:")
    await state.set_state(AdminAuth.waiting_for_password)

@dp.message(AdminAuth.waiting_for_password)
async def check_admin_password(message: types.Message, state: FSMContext):
    if message.text and message.text.strip() == ADMIN_PASSWORD:
        ADMINS.add(message.from_user.id)
        save_admins()
        await message.answer("✅ Готово, админ-режим активирован.", reply_markup=get_admin_menu())
    else:
        await message.answer("❌ Неверный пароль.", reply_markup=get_user_menu())
    await state.clear()

# Новая запись (идея/заказ)
@dp.message(F.text == "🆕 Новая идея / заказ")
@dp.message(Command("new"))
async def new_entry(message: types.Message, state: FSMContext):
    kb = types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text="Идея")], [types.KeyboardButton(text="Заказ")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await message.answer("Выбери тип:", reply_markup=kb)
    await state.set_state(IdeaForm.waiting_for_type)

@dp.message(IdeaForm.waiting_for_type)
async def process_type(message: types.Message, state: FSMContext):
    if message.text not in ("Идея", "Заказ"):
        return await message.answer("Пожалуйста, выбери в клавиатуре: Идея или Заказ.")
    await state.update_data(type=message.text)
    await state.set_state(IdeaForm.waiting_for_text)
    await message.answer("Опиши идею/заказ текстом:", reply_markup=types.ReplyKeyboardRemove())

@dp.message(IdeaForm.waiting_for_text)
async def process_text(message: types.Message, state: FSMContext):
    await state.update_data(text=message.text)
    await state.set_state(IdeaForm.waiting_for_media)
    await message.answer("Прикрепи фото/видео (по желанию) или отправь любой текст, чтобы пропустить.")

@dp.message(IdeaForm.waiting_for_media)
async def process_media(message: types.Message, state: FSMContext):
    data = await state.get_data()
    idea_type = data.get("type", "Идея")
    text = data.get("text", "")
    username = message.from_user.username or message.from_user.full_name
    caption = f"🧠 *{idea_type} от @{username}*\n\n{text}"
    is_order = 1 if idea_type == "Заказ" else 0

    media = None
    if message.photo:
        media = ("photo", message.photo[-1].file_id)
    elif message.video:
        media = ("video", message.video.file_id)

    drafts.append({
        "author_id": message.from_user.id,
        "caption": caption,
        "media": media,
        "is_order": is_order,
    })

    await state.clear()
    await message.answer("✅ Черновик добавлен. Отправь администратору на публикацию.")
    await show_main_menu(message)

# Админ-панель: просмотр черновиков
@dp.message(F.text.in_(["📋 Просмотр заказов", "📋 Черновики"]))
async def admin_panel(message: types.Message):
    if message.from_user.id not in ADMINS:
        return await message.answer("❌ Нет доступа.", reply_markup=get_user_menu())
    if not drafts:
        return await message.answer("Пока нет черновиков.")
    current_index[message.from_user.id] = 0
    await show_draft(message, uid=message.from_user.id)

async def show_draft(message: types.Message, uid: Optional[int] = None):
    if uid is None:
        uid = message.from_user.id
    idx = current_index.get(uid, 0)
    if not drafts or idx < 0 or idx >= len(drafts):
        return await message.answer("Черновик не найден.")

    draft = drafts[idx]
    nav_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️", callback_data="prev"), InlineKeyboardButton(text="➡️", callback_data="next")],
        [InlineKeyboardButton(text="🚀 Опубликовать", callback_data="publish")],
        [InlineKeyboardButton(text="🚪 Закрыть", callback_data="exit")],
    ])

    if draft.get("media"):
        mtype, fid = draft["media"]
        if mtype == "photo":
            await bot.send_photo(message.chat.id, photo=fid, caption=draft["caption"], reply_markup=nav_kb)
        else:
            await bot.send_video(message.chat.id, video=fid, caption=draft["caption"], reply_markup=nav_kb)
    else:
        await message.answer(draft["caption"], reply_markup=nav_kb)

@dp.callback_query(F.data.in_(["next", "prev"]))
async def carousel_nav(callback: types.CallbackQuery):
    uid = callback.from_user.id
    if uid not in ADMINS or not drafts:
        return await callback.answer("Нет доступа/данных.")
    idx = current_index.get(uid, 0)
    if callback.data == "next":
        idx = (idx + 1) % len(drafts)
    else:
        idx = (idx - 1) % len(drafts)
    current_index[uid] = idx
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_draft(callback.message, uid=uid)
    await callback.answer()

@dp.callback_query(F.data == "exit")
async def exit_panel(callback: types.CallbackQuery):
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer("Закрыто.")

@dp.callback_query(F.data == "publish")
async def publish(callback: types.CallbackQuery):
    uid = callback.from_user.id
    if uid not in ADMINS:
        return await callback.answer("Нет доступа.")
    if not drafts:
        return await callback.answer("Нет черновиков.")
    idx = current_index.get(uid, 0)
    if idx < 0 or idx >= len(drafts):
        return await callback.answer("Черновик не найден.")

    draft = drafts.pop(idx)

    # Сохраняем запись в БД
    media_type = None
    file_id = None
    if draft.get("media"):
        media_type, file_id = draft["media"]

    cur = conn.cursor()
    cur.execute(
        "INSERT INTO entries (author_id, caption, media_type, file_id, is_order, is_published) VALUES (?, ?, ?, ?, ?, 1)",
        (draft.get("author_id"), draft.get("caption"), media_type, file_id, int(draft.get("is_order", 0)))
    )
    entry_id = cur.lastrowid

    # Кнопка для заказа
    kb = None
    if draft.get("is_order"):
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💼 Берусь за заказ", callback_data=f"take_order_{entry_id}")]
        ])

    sent = None
    if media_type == "photo" and file_id:
        sent = await bot.send_photo(CHANNEL_ID, file_id, caption=draft["caption"], reply_markup=kb)
    elif media_type == "video" and file_id:
        sent = await bot.send_video(CHANNEL_ID, file_id, caption=draft["caption"], reply_markup=kb)
    else:
        sent = await bot.send_message(CHANNEL_ID, draft["caption"], reply_markup=kb)

    try:
        channel_msg_id = sent.message_id if sent else None
        cur.execute("UPDATE entries SET channel_message_id = ? WHERE id = ?", (channel_msg_id, entry_id))
        conn.commit()
    except Exception:
        conn.rollback()

    await callback.answer("✅ Опубликовано!")
    try:
        await callback.message.delete()
    except Exception:
        pass
    # Показать следующий черновик, если есть
    if drafts:
        # Сдвигаем индекс назад на один, т.к. текущий удалили
        current_index[uid] = min(idx, len(drafts) - 1)
        await show_draft(callback.message, uid=uid)

# Взять заказ
@dp.callback_query(F.data.startswith("take_order_"))
async def take_order(callback: types.CallbackQuery):
    try:
        entry_id = int(callback.data.split("_")[2])
    except Exception:
        return await callback.answer("Ошибка.")

    cur = conn.cursor()
    cur.execute("SELECT author_id, is_order FROM entries WHERE id = ?", (entry_id,))
    row = cur.fetchone()
    if not row or not row["is_order"]:
        return await callback.answer("Заказ недоступен.")

    author_id = row["author_id"]
    try:
        cur.execute(
            "INSERT OR IGNORE INTO order_takes (entry_id, freelancer_id) VALUES (?, ?)",
            (entry_id, callback.from_user.id)
        )
        conn.commit()
    except Exception:
        conn.rollback()

    name = callback.from_user.username or callback.from_user.full_name
    await callback.message.reply(f"⚡ @{name} взял(а) этот заказ!")
    await callback.answer("Вы взялись за заказ ✅", show_alert=True)
    try:
        await bot.send_message(author_id, f"🔔 Твой заказ взял @{name}!")
    except Exception:
        pass

# Мои заказы
@dp.message(F.text == "📋 Мои заказы")
async def my_orders_menu(message: types.Message):
    kb = types.ReplyKeyboardMarkup(
        keyboard=[
            [types.KeyboardButton(text="📝 Мои публикации")],
            [types.KeyboardButton(text="💼 Принятые заказы")],
            [types.KeyboardButton(text="🔙 Назад в меню")],
        ],
        resize_keyboard=True,
    )
    await message.answer("Выбери категорию:", reply_markup=kb)

@dp.message(F.text == "🔙 Назад в меню")
async def back_to_menu(message: types.Message):
    await show_main_menu(message)

@dp.message(F.text == "📝 Мои публикации")
async def my_publications(message: types.Message):
    cur = conn.cursor()
    cur.execute(
        "SELECT id, caption, channel_message_id FROM entries WHERE author_id = ? AND is_published = 1 ORDER BY created_at DESC LIMIT 10",
        (message.from_user.id,)
    )
    rows = cur.fetchall()
    if not rows:
        return await message.answer("Пока нет опубликованных записей.")

    channel_username = CHANNEL_ID.lstrip("@")
    lines: list[str] = []
    for r in rows:
        cap = (r["caption"] or "").strip().splitlines()[0]
        cap = cap[:80] + ("…" if len(cap) > 80 else "")
        if r["channel_message_id"] and channel_username:
            link = f"https://t.me/{channel_username}/{r['channel_message_id']}"
            lines.append(f"• {cap}\n  {link}")
        else:
            lines.append(f"• {cap}")
    await message.answer("Твои публикации (последние 10):\n\n" + "\n\n".join(lines))

@dp.message(F.text == "💼 Принятые заказы")
async def my_taken_orders(message: types.Message):
    cur = conn.cursor()
    cur.execute(
        """
        SELECT e.caption, e.channel_message_id
        FROM order_takes ot
        JOIN entries e ON e.id = ot.entry_id
        WHERE ot.freelancer_id = ?
        ORDER BY ot.taken_at DESC
        LIMIT 10
        """,
        (message.from_user.id,)
    )
    rows = cur.fetchall()
    if not rows:
        return await message.answer("У тебя пока нет принятых заказов.")

    channel_username = CHANNEL_ID.lstrip("@")
    lines: list[str] = []
    for r in rows:
        cap = (r["caption"] or "").strip().splitlines()[0]
        cap = cap[:80] + ("…" if len(cap) > 80 else "")
        if r["channel_message_id"] and channel_username:
            link = f"https://t.me/{channel_username}/{r['channel_message_id']}"
            lines.append(f"• {cap}\n  {link}")
        else:
            lines.append(f"• {cap}")
    await message.answer("Твои принятые заказы (последние 10):\n\n" + "\n\n".join(lines))

# Помощь
@dp.message(F.text == "ℹ️ Помощь")
@dp.message(Command("help"))
async def help_info(message: types.Message):
    text = (
        "🤖 *Помощь по боту*\n\n"
        "🔹 *🆕 Новая идея / заказ* — добавь проект или заказ.\n"
        "🔹 *📋 Мои заказы* — просмотр твоих публикаций и принятых заказов.\n"
        "🔹 *👤 Моя статистика* — количество твоих публикаций и принятых заказов.\n"
        "🔹 (для админов) *📋 Просмотр заказов* — карусель черновиков.\n\n"
        "📌 Процесс:\n1) Создаёшь идею/заказ → попадает в черновики.\n"
        "2) Админ просматривает и публикует в канал.\n3) Под заказом нажимают «Берусь за заказ». Заказчик получает уведомление."
    )
    await message.answer(text)
    await show_main_menu(message)

# Статистика пользователя
@dp.message(F.text == "👤 Моя статистика")
@dp.message(Command("me"))
async def user_stats(message: types.Message):
    uid = message.from_user.id
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS c FROM entries WHERE author_id = ? AND is_published = 1", (uid,))
    posts = cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) AS c FROM order_takes WHERE freelancer_id = ?", (uid,))
    taken = cur.fetchone()["c"]
    text = (
        "📊 Твоя статистика:\n\n"
        f"• Опубликовано постов: {posts}\n"
        f"• Принято заказов: {taken}"
    )
    back_kb = types.ReplyKeyboardMarkup(keyboard=[[types.KeyboardButton(text="🔙 Назад в меню")]], resize_keyboard=True)
    await message.answer(text, reply_markup=back_kb)

async def main():
    print("🚀 Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

