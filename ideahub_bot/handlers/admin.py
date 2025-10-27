import logging
from typing import Optional, Tuple

from aiogram import Router, F, types, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from ideahub_bot.admins import ADMINS, save_admins
from ideahub_bot.config import ADMIN_PASSWORD, CHANNEL_ID
from ideahub_bot.database.db import Database
from ideahub_bot.keyboards import get_admin_menu, get_user_menu
from ideahub_bot.services.draft_nav import DraftNavigator
from ideahub_bot.utils.channel import build_channel_post_link


logger = logging.getLogger(__name__)
router = Router(name=__name__)


# ================= FSM ======================

class AdminAuth(StatesGroup):
    waiting_for_password = State()


class EditDraft(StatesGroup):
    waiting_input = State()


# ================= Навигатор ======================
draft_nav = DraftNavigator()

# ================= Хэндлеры ======================

@router.message(Command("admin"))
@router.message(F.text == "🔐 Войти в админ-панель")
async def admin_login(message: types.Message, state: FSMContext) -> None:
    if message.from_user.id in ADMINS:
        await message.answer("Вы уже в админ-панели.", reply_markup=get_admin_menu())
    else:
        await message.answer("Введите пароль администратора:")
        await state.set_state(AdminAuth.waiting_for_password)


@router.message(Command("logout"))
@router.message(F.text == "🚪 Выйти из админ-панели")
async def admin_logout(message: types.Message, state: FSMContext) -> None:
    ADMINS.discard(message.from_user.id)
    save_admins()
    await state.clear()
    await message.answer("Вы вышли из админ-панели.", reply_markup=get_user_menu())


@router.message(AdminAuth.waiting_for_password)
async def check_admin_password(message: types.Message, state: FSMContext) -> None:
    if message.text and message.text.strip() == ADMIN_PASSWORD:
        ADMINS.add(message.from_user.id)
        save_admins()
        await message.answer("Готово. Добро пожаловать в админ-панель!", reply_markup=get_admin_menu())
    else:
        await message.answer("Неверный пароль.", reply_markup=get_user_menu())
    await state.clear()


# ================== Черновики =====================

@router.message(F.text.in_(["🛠 Управление черновиками", "📋 Показать черновики"]))
async def admin_panel(message: types.Message, db: Database) -> None:
    if message.from_user.id not in ADMINS:
        return await message.answer("Недостаточно прав.", reply_markup=get_user_menu())

    total = await db.count_drafts()
    if total <= 0:
        return await message.answer("Черновиков пока нет.")

    draft_nav.set(message.from_user.id, 0)
    await show_draft(message, db)


async def show_draft(message: types.Message, db: Database, uid: Optional[int] = None) -> None:
    if uid is None:
        uid = message.from_user.id

    idx = draft_nav.get(uid)
    total = await db.count_drafts()
    if total <= 0 or idx < 0 or idx >= total:
        return await message.answer("Не найден черновик.")

    draft = await db.get_draft_by_index(idx)
    if not draft:
        return await message.answer("Не найден черновик.")

    nav_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data="prev"),
         InlineKeyboardButton(text="Вперёд ▶️", callback_data="next")],
        [InlineKeyboardButton(text="✏️ Редактировать", callback_data="edit")],
        [InlineKeyboardButton(text="🚀 Опубликовать", callback_data="publish")],
        [InlineKeyboardButton(text="❌ Закрыть", callback_data="exit")],
    ])

    media_type: Optional[str] = draft.get("media_type")
    file_id: Optional[str] = draft.get("file_id")

    if media_type == "photo" and file_id:
        await message.answer_photo(file_id, caption=draft.get("caption"), reply_markup=nav_kb)
    elif media_type == "video" and file_id:
        await message.answer_video(file_id, caption=draft.get("caption"), reply_markup=nav_kb)
    else:
        await message.answer(draft.get("caption") or "", reply_markup=nav_kb)


# ============== Навигация между черновиками ==============

@router.callback_query(F.data.in_(["next", "prev"]))
async def carousel_nav(callback: types.CallbackQuery, db: Database) -> None:
    uid = callback.from_user.id
    if uid not in ADMINS:
        return await callback.answer("Недостаточно прав.")

    total = await db.count_drafts()
    if total <= 0:
        return await callback.answer("Черновиков нет.")

    if callback.data == "next":
        draft_nav.next(uid, total)
    else:
        draft_nav.prev(uid, total)

    try:
        await callback.message.delete()
    except Exception:
        pass

    await show_draft(callback.message, db, uid=uid)
    await callback.answer()  # ✅ Telegram не зависает


@router.callback_query(F.data == "exit")
async def exit_panel(callback: types.CallbackQuery) -> None:
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer("Закрыто ✅")  # ✅ Telegram получает ответ


# ============== Редактирование черновика ==============

@router.callback_query(F.data == "edit")
async def edit_draft_start(callback: types.CallbackQuery, state: FSMContext, db: Database) -> None:
    uid = callback.from_user.id
    if uid not in ADMINS:
        return await callback.answer("Недостаточно прав.")

    idx = draft_nav.get(uid)
    total = await db.count_drafts()
    if idx < 0 or idx >= total:
        return await callback.answer("Черновик не найден.")

    await state.set_state(EditDraft.waiting_input)
    await callback.message.answer("Отправьте новый текст, фото или видео. Команда /cancel — отмена.")
    await callback.answer("Режим редактирования активирован ✏️")  # ✅


@router.message(EditDraft.waiting_input)
async def apply_edit(message: types.Message, state: FSMContext, db: Database) -> None:
    uid = message.from_user.id
    if uid not in ADMINS:
        await state.clear()
        return await message.answer("Нет прав.")

    idx = draft_nav.get(uid)
    total = await db.count_drafts()
    if idx < 0 or idx >= total:
        await state.clear()
        return await message.answer("Черновик не найден.")

    draft = await db.get_draft_by_index(idx)
    if not draft:
        await state.clear()
        return await message.answer("Черновик не найден.")

    new_caption: Optional[str] = None
    new_media: Optional[Tuple[str, str]] = None
    if message.photo:
        new_media = ("photo", message.photo[-1].file_id)
    elif message.video:
        new_media = ("video", message.video.file_id)
    elif message.text:
        cap = (draft.get("caption") or "").strip()
        if "\n\n" in cap:
            header = cap.split("\n\n", 1)[0]
            new_caption = f"{header}\n\n{message.text}"
        else:
            new_caption = message.text

    await db.update_draft(draft_id=int(draft["id"]), caption=new_caption, media=new_media)
    await state.clear()
    await message.answer("Сохранено. Черновик обновлён.")
    await show_draft(message, db, uid=uid)


@router.message(Command("cancel"))
async def cancel_edit(message: types.Message, state: FSMContext, db: Database) -> None:
    cur_state = await state.get_state()
    if cur_state == EditDraft.waiting_input.state:
        uid = message.from_user.id
        await state.clear()
        await message.answer("Отменено.")
        await show_draft(message, db, uid=uid)


# ============== Публикация поста ==============

@router.callback_query(F.data == "publish")
async def publish(callback: types.CallbackQuery, db: Database, bot: Bot) -> None:
    uid = callback.from_user.id
    if uid not in ADMINS:
        return await callback.answer("Недостаточно прав.")

    idx = draft_nav.get(uid)
    draft = await db.pop_draft_by_index(idx)
    if not draft:
        return await callback.answer("Черновик не найден.")

    media: Optional[Tuple[str, str]] = None
    if draft.get("media_type") and draft.get("file_id"):
        media = (draft["media_type"], draft["file_id"])

    entry_id = await db.create_entry(
        author_id=int(draft["author_id"]),
        caption=draft.get("caption") or "",
        media=media,
        is_order=bool(draft.get("is_order")),
    )

    kb = None
    if draft.get("is_order"):
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🧰 Готов выполнить заказ", callback_data=f"take_order_{entry_id}")]
        ])

    sent: Optional[types.Message] = None
    if media and media[0] == "photo":
        sent = await bot.send_photo(CHANNEL_ID, media[1], caption=draft.get("caption"), reply_markup=kb)
    elif media and media[0] == "video":
        sent = await bot.send_video(CHANNEL_ID, media[1], caption=draft.get("caption"), reply_markup=kb)
    else:
        sent = await bot.send_message(CHANNEL_ID, draft.get("caption") or "", reply_markup=kb)

    try:
        channel_msg_id = sent.message_id if sent else None
        await db.set_entry_channel_message_id(entry_id, channel_msg_id)
    except Exception:
        logger.exception("Failed to update channel_message_id for entry %s", entry_id)

   
    await callback.answer("Опубликовано ✅")  # ✅ Telegram получает ответ
    try:
        await callback.message.delete()
    except Exception:
        pass


    total = await db.count_drafts()
    if total:
        draft_nav.set(uid, min(idx, total - 1))
        await show_draft(callback.message, db, uid=uid)


# ============== Отклик на заказ ==============

@router.callback_query(F.data.startswith("take_order_"))
async def take_order(callback: types.CallbackQuery, db: Database, bot: Bot) -> None:
    try:
        entry_id = int(callback.data.split("_")[2])
    except Exception:
        return await callback.answer("Ошибка.")

    async with db.conn.execute("SELECT author_id, is_order FROM entries WHERE id = ?", (entry_id,)) as cur:
        row = await cur.fetchone()
    if not row or not row["is_order"]:
        return await callback.answer("Не заказ.")

    author_id = int(row["author_id"])
    try:
        await db.take_order(entry_id, callback.from_user.id)
    except Exception:
        logger.exception("Failed to record order take: entry=%s user=%s", entry_id, callback.from_user.id)

    name = callback.from_user.username or callback.from_user.full_name
    await callback.message.reply(f"✅ @{name} откликнулся(лась) на этот заказ!")
    await callback.answer("Отклик отправлен ✅", show_alert=True)  # ✅ Telegram больше не “ждёт”

    try:
        await bot.send_message(author_id, f"У вашего заказа новый отклик: @{name}")
    except Exception:
        pass

# ================= Очистка базы (только для админов) =================

@router.message(Command("clear_db"))
async def clear_database(message: types.Message, db: Database) -> None:
    """Очищает таблицы entries, drafts и order_takes (только для админов)."""
    if message.from_user.id not in ADMINS:
        return await message.answer("⛔ У вас нет прав на очистку базы.", reply_markup=get_user_menu())

    await db.conn.execute("DELETE FROM entries")
    await db.conn.execute("DELETE FROM drafts")
    await db.conn.execute("DELETE FROM order_takes")
    await db.conn.commit()

    await message.answer("🧹 База данных успешно очищена.", reply_markup=get_admin_menu())

