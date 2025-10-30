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
from ideahub_bot.bans import BANNED, save_banned


logger = logging.getLogger(__name__)
router = Router(name=__name__)

# ================= FSM ======================

class AdminAuth(StatesGroup):
    waiting_for_password = State()


class EditDraft(StatesGroup):
    waiting_input = State()


class DeleteDraft(StatesGroup):
    waiting_reason = State()


# ================= Навигатор черновиков ======================
draft_nav = DraftNavigator()

# ================= Админ меню ======================

@router.message(Command("admin"))
@router.message(F.text == "🛠 Админ-панель / Модерация")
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
        await message.answer("✅ Добро пожаловать в админ-панель!", reply_markup=get_admin_menu())
    else:
        await message.answer("❌ Неверный пароль.", reply_markup=get_user_menu())
    await state.clear()


# ================== Панель черновиков =====================

@router.message(F.text.in_(["📋 Модерация черновиков", "📜 Просмотр черновиков"]))
async def admin_panel(message: types.Message, db: Database) -> None:
    if message.from_user.id not in ADMINS:
        return await message.answer("🚫 Доступ запрещён.", reply_markup=get_user_menu())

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
        return await message.answer("Нет доступных черновиков.")

    draft = await db.get_draft_by_index(idx)
    if not draft:
        return await message.answer("Нет доступных черновиков.")

    # Клавиатура управления
    kb_rows = [
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="prev"),
         InlineKeyboardButton(text="Вперёд ➡️", callback_data="next")],
        [InlineKeyboardButton(text="✏️ Редактировать", callback_data="edit")],
        [InlineKeyboardButton(text="✅ Опубликовать", callback_data="publish")],
        [InlineKeyboardButton(text="🗑 Удалить черновик", callback_data="delete")],
    ]

    author_id = int(draft.get("author_id") or 0)
    if author_id in BANNED:
        kb_rows.append([InlineKeyboardButton(text="🔓 Разбанить автора", callback_data="unban")])
    else:
        kb_rows.append([InlineKeyboardButton(text="🚫 Забанить автора", callback_data="ban_reason")])

    kb_rows.append([InlineKeyboardButton(text="✖️ Закрыть", callback_data="exit")])
    nav_kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

    media_type: Optional[str] = draft.get("media_type")
    file_id: Optional[str] = draft.get("file_id")

    if media_type == "photo" and file_id:
        await message.answer_photo(file_id, caption=draft.get("caption"), reply_markup=nav_kb)
    elif media_type == "video" and file_id:
        await message.answer_video(file_id, caption=draft.get("caption"), reply_markup=nav_kb)
    else:
        await message.answer(draft.get("caption") or "", reply_markup=nav_kb)


# ============== Навигация по черновикам ==============

@router.callback_query(F.data.in_(["next", "prev"]))
async def carousel_nav(callback: types.CallbackQuery, db: Database) -> None:
    uid = callback.from_user.id
    if uid not in ADMINS:
        return await callback.answer("🚫 Нет доступа.")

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
    await callback.answer()


@router.callback_query(F.data == "exit")
async def exit_panel(callback: types.CallbackQuery) -> None:
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer("Закрыто.")


# ============== Редактирование черновика ==============

@router.callback_query(F.data == "edit")
async def edit_draft_start(callback: types.CallbackQuery, state: FSMContext, db: Database) -> None:
    uid = callback.from_user.id
    if uid not in ADMINS:
        return await callback.answer("Нет доступа.")

    idx = draft_nav.get(uid)
    total = await db.count_drafts()
    if idx < 0 or idx >= total:
        return await callback.answer("Черновик не найден.")

    await state.set_state(EditDraft.waiting_input)
    kb = types.ReplyKeyboardMarkup(
        keyboard=[
            [types.KeyboardButton(text="✏️ Изменить текст")],
            [types.KeyboardButton(text="🖼 Добавить фото/видео")],
            [types.KeyboardButton(text="❌ Отмена редактирования")],
        ],
        resize_keyboard=True,
    )
    try:
        await callback.message.answer(
            "Редактирование черновика. Выберите действие или просто отправьте новый текст/медиа.\nДля отмены используйте кнопку ниже.",
            reply_markup=kb,
        )
    except Exception:
        pass
    await callback.message.answer("✏️ Пришлите новый текст или медиа, чтобы заменить содержимое.\nДля отмены — /cancel")
    await callback.answer("Режим редактирования включён.")


@router.message(EditDraft.waiting_input)
async def apply_edit(message: types.Message, state: FSMContext, db: Database) -> None:
    uid = message.from_user.id
    if uid not in ADMINS:
        await state.clear()
        return await message.answer("Нет доступа.")

    # Обработка /cancel в режиме редактирования
    if message.text:
        cmd = (message.text or "").strip().split()[0].lower()
        if cmd.startswith("/cancel"):
            await state.clear()
            await message.answer("Отменено.", reply_markup=types.ReplyKeyboardRemove())
            return await show_draft(message, db, uid=uid)
    idx = draft_nav.get(uid)
    total = await db.count_drafts()
    if idx < 0 or idx >= total:
        await state.clear()
        return await message.answer("Черновик не найден.")

    draft = await db.get_draft_by_index(idx)
    if not draft:
        await state.clear()
        return await message.answer("Черновик не найден.")

    # Handle edit menu choices and cancel
    if message.text in ("❌ Отмена редактирования", "❌ Отмена"):
        await state.clear()
        await message.answer("Отменено.", reply_markup=types.ReplyKeyboardRemove())
        return await show_draft(message, db, uid=uid)
    if message.text == "🖼 Добавить фото/видео":
        await message.answer("Пришлите фото или видео для черновика. Или нажмите '❌ Отмена'.")
        return
    if message.text == "✏️ Изменить текст":
        await message.answer("Отправьте новый текст (подпись) для черновика. Или нажмите '❌ Отмена'.")
        return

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
    await message.answer("✅ Черновик обновлён.")
    await show_draft(message, db, uid=uid)


@router.message(Command("cancel"))
async def cancel_edit(message: types.Message, state: FSMContext, db: Database) -> None:
    cur_state = await state.get_state()
    if cur_state == EditDraft.waiting_input.state:
        uid = message.from_user.id
        await state.clear()
        await message.answer("Отменено.", reply_markup=types.ReplyKeyboardRemove())
        await show_draft(message, db, uid=uid)


# ============== Публикация ==============

@router.callback_query(F.data == "publish")
async def publish(callback: types.CallbackQuery, db: Database, bot: Bot) -> None:
    uid = callback.from_user.id
    if uid not in ADMINS:
        return await callback.answer("Нет доступа.")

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
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🤝 Взять заказ", callback_data=f"take_order_{entry_id}")],
                [InlineKeyboardButton(text="🔒 Закрыть заказ", callback_data=f"close_order_{entry_id}")]
            ]
        )


    if media and media[0] == "photo":
        sent = await bot.send_photo(CHANNEL_ID, media[1], caption=draft.get("caption"), reply_markup=kb)
    elif media and media[0] == "video":
        sent = await bot.send_video(CHANNEL_ID, media[1], caption=draft.get("caption"), reply_markup=kb)
    else:
        sent = await bot.send_message(CHANNEL_ID, draft.get("caption") or "", reply_markup=kb)

    try:
        if sent:
            await db.set_entry_channel_message_id(entry_id, sent.message_id)
    except Exception:
        logger.exception("Failed to update channel_message_id for entry %s", entry_id)

    await callback.answer("✅ Опубликовано.")
    try:
        await callback.message.delete()
    except Exception:
        pass

    total = await db.count_drafts()
    if total:
        draft_nav.set(uid, min(idx, total - 1))
        await show_draft(callback.message, db, uid=uid)


# ============== Бан / Разбан автора ==============

@router.callback_query(F.data == "ban")
async def ban_author(callback: types.CallbackQuery, db: Database) -> None:
    uid = callback.from_user.id
    if uid not in ADMINS:
        return await callback.answer("Нет доступа.")
    idx = draft_nav.get(uid)
    draft = await db.get_draft_by_index(idx)
    if not draft:
        return await callback.answer("Черновик не найден.")
    author_id = int(draft.get("author_id") or 0)
    BANNED.add(author_id)
    save_banned()
    await callback.answer("🚫 Пользователь забанен.")
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_draft(callback.message, db, uid=uid)


@router.callback_query(F.data == "unban")
async def unban_author(callback: types.CallbackQuery, db: Database) -> None:
    uid = callback.from_user.id
    if uid not in ADMINS:
        return await callback.answer("Нет доступа.")
    idx = draft_nav.get(uid)
    draft = await db.get_draft_by_index(idx)
    if not draft:
        return await callback.answer("Черновик не найден.")
    author_id = int(draft.get("author_id") or 0)
    if author_id in BANNED:
        BANNED.discard(author_id)
        save_banned()
    await callback.answer("🔓 Пользователь разбанен.")
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_draft(callback.message, db, uid=uid)
# ============== Удаление черновика ==============
@router.callback_query(F.data == "delete")
async def delete_draft_start(callback: types.CallbackQuery, state: FSMContext, db: Database) -> None:
    uid = callback.from_user.id
    if uid not in ADMINS:
        return await callback.answer("Нет доступа.")

    idx = draft_nav.get(uid)
    total = await db.count_drafts()
    if idx < 0 or idx >= total:
        return await callback.answer("Черновик не найден.")

    await state.set_state(DeleteDraft.waiting_reason)
    try:
        await callback.message.answer("Пожалуйста, укажите причину удаления черновика:")
    except Exception:
        pass
    await callback.answer("Введите причину удаления.")


# ============== Бан с уведомлением ==============
class BanUser(StatesGroup):
    waiting_reason = State()

@router.callback_query(F.data == "ban_reason")
async def ban_with_reason(callback: types.CallbackQuery, state: FSMContext, db: Database) -> None:
    uid = callback.from_user.id
    if uid not in ADMINS:
        return await callback.answer("Нет прав.")
    idx = draft_nav.get(uid)
    draft = await db.get_draft_by_index(idx)
    if not draft:
        return await callback.answer("Черновик не найден.")
    author_id = int(draft.get("author_id") or 0)
    await state.set_state(BanUser.waiting_reason)
    await state.update_data(ban_author_id=author_id)
    kb = types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text="❌ Отмена")]], resize_keyboard=True
    )
    await callback.message.answer("Укажите причину бана (или нажмите '❌ Отмена').", reply_markup=kb)
    await callback.answer()

@router.message(BanUser.waiting_reason)
async def ban_reason_apply(message: types.Message, state: FSMContext, db: Database, bot: Bot) -> None:
    uid = message.from_user.id
    if uid not in ADMINS:
        await state.clear()
        return await message.answer("Нет прав.")
    data = await state.get_data()
    author_id = int(data.get("ban_author_id") or 0)
    reason = (message.text or "").strip()
    if reason == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=types.ReplyKeyboardRemove())
        return await show_draft(message, db, uid=uid)
    if not reason:
        reason = "Публикация не была допущена в канал в связи с правилами пользованиями."
    BANNED.add(author_id)
    save_banned()
    await state.clear()
    try:
        await bot.send_message(author_id, f"Вы были забанены. Причина: {reason}")
    except Exception:
        pass
    await message.answer("Пользователь забанен и оповещен.")
    await show_draft(message, db, uid=uid)



# ============== Закрытие заказа ==============
@router.callback_query(F.data.startswith("close_order_"))
async def close_order(callback: types.CallbackQuery, db: Database, bot: Bot) -> None:
    try:
        entry_id = int((callback.data or "").split("_", 2)[2])
    except Exception:
        return await callback.answer("Некорректный запрос.")

    entry = await db.get_entry(entry_id)
    if not entry or not entry.get("is_order"):
        return await callback.answer("Это не заказ.")
    if int(entry.get("is_closed") or 0) == 1:
        return await callback.answer("Заказ уже закрыт.")

    uid = callback.from_user.id
    author_id = int(entry.get("author_id") or 0)
    if uid != author_id:
        return await callback.answer("Только автор может закрыть заказ.")

    await db.close_order(entry_id)

    ch_msg_id = entry.get("channel_message_id")
    if ch_msg_id:
        try:
            if entry.get("media_type") in ("photo", "video"):
                cap = (entry.get("caption") or "").strip()
                upd = "\n\nUPD: заказ закрыт"
                await bot.edit_message_caption(
                    chat_id=CHANNEL_ID,
                    message_id=int(ch_msg_id),
                    caption=(cap + upd)[:1024],
                )
            else:
                txt = (entry.get("caption") or "").strip()
                upd = "\n\nUPD: заказ закрыт"
                await bot.edit_message_text(
                    chat_id=CHANNEL_ID,
                    message_id=int(ch_msg_id),
                    text=(txt + upd),
                )
        except Exception:
            pass

    await callback.answer("Заказ закрыт.")

@router.message(DeleteDraft.waiting_reason)
async def delete_draft_apply(message: types.Message, state: FSMContext, db: Database) -> None:
    uid = message.from_user.id
    if uid not in ADMINS:
        await state.clear()
        return await message.answer("Нет прав.")
    if (message.text or "").strip() == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=types.ReplyKeyboardRemove())
        return await show_draft(message, db, uid=uid)
    idx = draft_nav.get(uid)
    draft = await db.get_draft_by_index(idx)
    if not draft:
        await state.clear()
        return await message.answer("Черновик не найден.")
    ok = await db.delete_draft(int(draft["id"]))
    await state.clear()
    if ok:
        await message.answer("🗑 Черновик удален.")
    else:
        await message.answer("Не удалось удалить черновик.")
    total = await db.count_drafts()
    if total > 0:
        draft_nav.set(uid, min(idx, total - 1))
        await show_draft(message, db, uid=uid)
    else:
        await message.answer("Черновиков больше нет.")



