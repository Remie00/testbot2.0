from aiogram import types


def get_user_menu() -> types.ReplyKeyboardMarkup:
    kb = [
        [types.KeyboardButton(text="💡 Новая идея / Заказ")],
        [types.KeyboardButton(text="📂 Мои заказы / публикации")],
        [types.KeyboardButton(text="📜 Правила")],
        [types.KeyboardButton(text="🛠 Админ-панель / Модерация")],
        [types.KeyboardButton(text="👤 Мой профиль")],
        [types.KeyboardButton(text="❓ Помощь")],
    ]
    return types.ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)


def get_admin_menu() -> types.ReplyKeyboardMarkup:
    kb = [
        [types.KeyboardButton(text="💡 Новая идея / Заказ")],
        [types.KeyboardButton(text="📂 Мои заказы / публикации")],
        [types.KeyboardButton(text="📋 Модерация черновиков")],
        [types.KeyboardButton(text="🚪 Выйти из админ-панели")],
        [types.KeyboardButton(text="❓ Помощь")],
    ]
    return types.ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)
