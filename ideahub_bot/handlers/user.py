import logging
from typing import Optional, Tuple

from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State

from ideahub_bot.database.db import Database
from ideahub_bot.keyboards import get_user_menu
from ideahub_bot.utils.channel import build_channel_post_link


logger = logging.getLogger(__name__)

router = Router(name=__name__)


class IdeaForm(StatesGroup):
    waiting_for_type = State()
    waiting_for_text = State()
    waiting_for_media = State()


@router.message(F.text == "🆕 Новая идея / заказ")
@router.message(Command("new"))
async def new_entry(message: types.Message, state: FSMContext) -> None:
    kb = types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text="Идея")], [types.KeyboardButton(text="Заказ")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await message.answer("Выберите тип:", reply_markup=kb)
    await state.set_state(IdeaForm.waiting_for_type)


@router.message(IdeaForm.waiting_for_type)
async def process_type(message: types.Message, state: FSMContext) -> None:
    if message.text not in ("Идея", "Заказ"):
        return await message.answer("Пожалуйста, выберите: Идея или Заказ.")
    await state.update_data(type=message.text)
    await state.set_state(IdeaForm.waiting_for_text)
    await message.answer("Отправьте текст идеи/заказа (а затем можно медиа)", reply_markup=types.ReplyKeyboardRemove())


@router.message(IdeaForm.waiting_for_text)
async def process_text(message: types.Message, state: FSMContext) -> None:
    await state.update_data(text=message.text or "")
    await state.set_state(IdeaForm.waiting_for_media)
    await message.answer("Теперь пришлите фото/видео (необязательно), или просто напишите любой текст — и черновик будет создан.")


@router.message(IdeaForm.waiting_for_media)
async def process_media(message: types.Message, state: FSMContext, db: Database) -> None:
    data = await state.get_data()
    idea_type = str(data.get("type", "Идея"))
    text = str(data.get("text", ""))
    username = message.from_user.username or message.from_user.full_name
    caption = f"Новый {idea_type} от @{username}\n\n{text}"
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
    await message.answer("Готово: черновик создан и отправлен на модерацию.")
    await message.answer("Главное меню:", reply_markup=get_user_menu())


@router.message(F.text == "📦 Мои заказы")
async def my_orders_menu(message: types.Message) -> None:
    kb = types.ReplyKeyboardMarkup(
        keyboard=[
            [types.KeyboardButton(text="🗒 Мои публикации")],
            [types.KeyboardButton(text="🧰 Мои взятые заказы")],
            [types.KeyboardButton(text="🔙 Вернуться в меню")],
        ],
        resize_keyboard=True,
    )
    await message.answer("Ваши заказы:", reply_markup=kb)


@router.message(F.text == "🗒 Мои публикации")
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
            lines.append(f"• {cap}\n  {link}")
        else:
            lines.append(f"• {cap}")
    await message.answer("Последние публикации (до 10):\n\n" + "\n\n".join(lines))


@router.message(F.text == "🧰 Мои взятые заказы")
async def my_taken_orders(message: types.Message, db: Database) -> None:
    rows = await db.list_taken_orders(message.from_user.id, limit=10)
    if not rows:
        return await message.answer("Вы ещё не брали заказы.")

    lines: list[str] = []
    for r in rows:
        cap = (r.get("caption") or "").strip().splitlines()[0]
        cap = cap[:80] + ("…" if len(cap) > 80 else "")
        link = None
        if r.get("channel_message_id"):
            link = await build_channel_post_link(int(r["channel_message_id"]))
        if link:
            lines.append(f"• {cap}\n  {link}")
        else:
            lines.append(f"• {cap}")
    await message.answer("Взятые заказы (до 10):\n\n" + "\n\n".join(lines))


@router.message(F.text == "👤 Моя статистика")
@router.message(Command("me"))
async def user_stats(message: types.Message, db: Database) -> None:
    uid = message.from_user.id
    posts = await db.count_user_publications(uid)
    taken = await db.count_taken_orders(uid)
    text = (
        "Ваша статистика:\n\n"
        f"• Кол-во публикаций: {posts}\n"
        f"• Взятые заказы: {taken}"
    )
    back_kb = types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text="🔙 Вернуться в меню")]], 
        resize_keyboard=True,
    )
    await message.answer(text, reply_markup=back_kb)

