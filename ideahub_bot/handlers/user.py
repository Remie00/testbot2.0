import logging
import os
from typing import Optional, Tuple
from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State

from ideahub_bot.database.db import Database
from ideahub_bot.keyboards import get_user_menu
from ideahub_bot.utils.channel import build_channel_post_link
from ideahub_bot.bans import BANNED
from ideahub_bot.config import CHANNEL_ID

logger = logging.getLogger(__name__)
router = Router(name=__name__)


class IdeaForm(StatesGroup):
    waiting_for_type = State()
    waiting_for_text = State()
    waiting_for_media = State()


@router.message(Command("start"))
async def start_welcome_channel(message: types.Message) -> None:
    channel_id = CHANNEL_ID or ""
    channel_link = None

    if isinstance(channel_id, str) and channel_id.startswith("@"):
        channel_link = f"https://t.me/{channel_id.lstrip('@')}"
    else:
        env_link = os.getenv("CHANNEL_URL")
        if env_link:
            channel_link = env_link

    if channel_link:
        kb = types.InlineKeyboardMarkup(
            inline_keyboard=[[types.InlineKeyboardButton(text="Перейти в канал", url=channel_link)]]
        )
        await message.answer(
            "Добро пожаловать! Подпишитесь на наш канал:",
            reply_markup=kb,
        )


@router.callback_query(F.data.startswith("take_order_"))
async def take_order(callback: types.CallbackQuery, db: Database) -> None:
    try:
        entry_id = int((callback.data or "").split("_", 2)[2])
    except Exception:
        return await callback.answer("Некорректный идентификатор.")

    entry = await db.get_entry(entry_id)
    if not entry or not entry.get("is_order"):
        return await callback.answer("Это не заказ.")
    if int(entry.get("is_closed") or 0) == 1:
        return await callback.answer("Заказ уже закрыт.")

    uid = callback.from_user.id
    author_id = int(entry.get("author_id") or 0)
    if uid == author_id:
        return await callback.answer("Нельзя взять собственный заказ.")

    # Проверим, не участвует ли уже пользователь
    already = await db.is_order_participant(entry_id, uid)
    if already:
        return await callback.answer("Вы уже участвуете в этом заказе.")

    await db.take_order(entry_id, uid)
    await callback.answer("Готово! Вы взялись за заказ.")

@router.message(F.text == "💡 Новая идея / Заказ")
@router.message(Command("new"))
async def new_entry(message: types.Message, state: FSMContext) -> None:
    if message.from_user.id in BANNED:
        return await message.answer("Вы заблокированы и не можете создавать новые идеи/заказы.", reply_markup=get_user_menu())

    kb = types.ReplyKeyboardMarkup(
        keyboard=[
            [types.KeyboardButton(text="Идея")],
            [types.KeyboardButton(text="Заказ")],
            [types.KeyboardButton(text="Отмена")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )

    await message.answer("Выберите тип публикации:", reply_markup=kb)
    await state.set_state(IdeaForm.waiting_for_type)


@router.message(IdeaForm.waiting_for_type)
async def process_type(message: types.Message, state: FSMContext) -> None:
    if message.text in ("Отмена", "Выход"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=get_user_menu())

    if message.text not in ("Идея", "Заказ"):
        return await message.answer("Пожалуйста, выберите один из вариантов: Идея или Заказ.")

    await state.update_data(type=message.text)
    await state.set_state(IdeaForm.waiting_for_text)

    cancel_kb = types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text="Отмена")]], resize_keyboard=True
    )
    await message.answer("Опишите свою идею или заказ (можно кратко):", reply_markup=cancel_kb)


@router.message(IdeaForm.waiting_for_text)
async def process_text(message: types.Message, state: FSMContext) -> None:
    if message.text in ("Отмена", "Выход"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=get_user_menu())

    await state.update_data(text=message.text or "")
    await state.set_state(IdeaForm.waiting_for_media)
    kb2 = types.ReplyKeyboardMarkup(
        keyboard=[
            [types.KeyboardButton(text="🖼 Добавить фото/видео")],
            [types.KeyboardButton(text="✅ Без медиа")],
            [types.KeyboardButton(text="🔙 Назад")],
        ],
        resize_keyboard=True,
    )
    await message.answer("Хотите добавить фото/видео к посту?", reply_markup=kb2)

    await message.answer("Теперь прикрепите фото или видео (если нужно). Если медиа нет — просто отправьте 'Пропустить'.")


@router.message(IdeaForm.waiting_for_media)
async def process_media(message: types.Message, state: FSMContext, db: Database) -> None:
    # Управление шагом добавления медиа
    if message.text == "🔙 Назад":
        await state.set_state(IdeaForm.waiting_for_text)
        kb = types.ReplyKeyboardMarkup(
            keyboard=[[types.KeyboardButton(text="❌ Отмена")]], resize_keyboard=True
        )
        return await message.answer("Напишите текст для поста (можно без медиа):", reply_markup=kb)
    if message.text == "🖼 Добавить фото/видео":
        kb2 = types.ReplyKeyboardMarkup(
            keyboard=[[types.KeyboardButton(text="🔙 Назад")]], resize_keyboard=True
        )
        return await message.answer("Пришлите фото или видео сообщением.", reply_markup=kb2)
    if message.text in ("Отмена", "Выход"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=get_user_menu())

    data = await state.get_data()
    idea_type = str(data.get("type", "Идея"))
    text = str(data.get("text", ""))
    username = message.from_user.username or message.from_user.full_name

    caption = f"📢 Новая {idea_type.lower()} от @{username}\n\n{text}"
    is_order = idea_type == "Заказ"

    media: Optional[Tuple[str, str]] = None
    if message.photo:
        media = ("photo", message.photo[-1].file_id)
    elif message.video:
        media = ("video", message.video.file_id)

    await db.add_draft(
        author_id=message.from_user.id,
        caption=caption,
        media=media,
        is_order=is_order,
    )

    await state.clear()
    await message.answer("✅ Ваша публикация сохранена и отправлена на модерацию.")
    await message.answer("Возвращаемся в меню:", reply_markup=get_user_menu())


@router.message(F.text == "📂 Мои заказы / публикации")
async def my_orders_menu(message: types.Message) -> None:
    kb = types.ReplyKeyboardMarkup(
        keyboard=[
            [types.KeyboardButton(text="📢 Мои публикации")],
            [types.KeyboardButton(text="📦 Взятые заказы")],
            [types.KeyboardButton(text="⬅️ Назад в меню")],
        ],
        resize_keyboard=True,
    )
    await message.answer("Выберите категорию:", reply_markup=kb)


@router.message(F.text == "📢 Мои публикации")
async def my_publications(message: types.Message, db: Database) -> None:
    rows = await db.list_user_publications(message.from_user.id, limit=10)
    if not rows:
        return await message.answer("Публикаций пока нет.")

    lines: list[str] = []
    for r in rows:
        cap = (r.get("caption") or "").strip().splitlines()[0]
        cap = cap[:80] + ("…" if len(cap) > 80 else "")
        link = None
        if r.get("channel_message_id"):
            link = await build_channel_post_link(int(r["channel_message_id"]))
        if link:
            lines.append(f"🔗 {cap}\n  {link}")
        else:
            lines.append(f"📄 {cap}")
    await message.answer("Ваши последние публикации (до 10):\n\n" + "\n\n".join(lines))


@router.message(F.text == "📦 Взятые заказы")
async def my_taken_orders(message: types.Message, db: Database) -> None:
    rows = await db.list_taken_orders(message.from_user.id, limit=10)
    if not rows:
        return await message.answer("Вы пока не брали заказы.")

    lines: list[str] = []
    for r in rows:
        cap = (r.get("caption") or "").strip().splitlines()[0]
        cap = cap[:80] + ("…" if len(cap) > 80 else "")
        link = None
        if r.get("channel_message_id"):
            link = await build_channel_post_link(int(r["channel_message_id"]))
        if link:
            lines.append(f"🔗 {cap}\n  {link}")
        else:
            lines.append(f"📄 {cap}")
    await message.answer("Ваши активные заказы (до 10):\n\n" + "\n\n".join(lines))


@router.message(F.text == "👤 Мой профиль")
@router.message(Command("me"))
async def user_stats(message: types.Message, db: Database) -> None:
    uid = message.from_user.id
    posts = await db.count_user_publications(uid)
    taken = await db.count_taken_orders(uid)
    text = (
        "📊 Ваша статистика:\n\n"
        f"📢 Публикаций: {posts}\n"
        f"📦 Взятых заказов: {taken}"
    )
    back_kb = types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text="⬅️ Назад в меню")]],
        resize_keyboard=True,
    )
    await message.answer(text, reply_markup=back_kb)
