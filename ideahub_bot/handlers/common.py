import logging
from aiogram import Router, F, types
from aiogram.filters import Command

from ideahub_bot.admins import ADMINS
from ideahub_bot.keyboards import get_admin_menu, get_user_menu


logger = logging.getLogger(__name__)

router = Router(name=__name__)


@router.message(Command("start"))
async def start(message: types.Message) -> None:
    await message.answer(
        "Привет! Это IdeaHub. Выберите действие ниже.",
        reply_markup=get_user_menu() if message.from_user.id not in ADMINS else get_admin_menu(),
    )


@router.message(F.text == "❓ Помощь")
@router.message(Command("help"))
async def help_info(message: types.Message) -> None:
    text = (
        "Как пользоваться ботом:\n\n"
        "• 🆕 Новая идея / заказ — отправьте ваш контент.\n"
        "• 📦 Мои заказы — посмотреть публикации и взятые заказы.\n"
        "• 👤 Моя статистика — краткая личная статистика.\n"
        "• (Админам) 🛠 Управление черновиками — модерация и публикация.\n\n"
        "Шаги публикации:\n"
        "1) Отправьте идею/заказ — текст и при желании медиа.\n"
        "2) Дождитесь модерации и публикации.\n"
        "3) Для заказов: исполнители откликаются кнопкой под постом."
    )
    await message.answer(text)
    if message.from_user.id in ADMINS:
        await message.answer("Главное меню (админ):", reply_markup=get_admin_menu())
    else:
        await message.answer("Главное меню:", reply_markup=get_user_menu())


@router.message(F.text == "🔙 Вернуться в меню")
async def back_to_menu(message: types.Message) -> None:
    if message.from_user.id in ADMINS:
        await message.answer("Главное меню (админ):", reply_markup=get_admin_menu())
    else:
        await message.answer("Главное меню:", reply_markup=get_user_menu())

