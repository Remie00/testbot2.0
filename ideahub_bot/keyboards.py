from aiogram import types


def get_user_menu() -> types.ReplyKeyboardMarkup:
    kb = [
        [types.KeyboardButton(text="🆕 Новая идея / заказ")],
        [types.KeyboardButton(text="📦 Мои заказы")],
        [types.KeyboardButton(text="🔐 Войти в админ-панель")],
        [types.KeyboardButton(text="👤 Моя статистика")],
        [types.KeyboardButton(text="❓ Помощь")],
    ]
    return types.ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)


def get_admin_menu() -> types.ReplyKeyboardMarkup:
    kb = [
        [types.KeyboardButton(text="🆕 Новая идея / заказ")],
        [types.KeyboardButton(text="📦 Мои заказы")],
        [types.KeyboardButton(text="🛠 Управление черновиками")],
        [types.KeyboardButton(text="🚪 Выйти из админ-панели")],
        [types.KeyboardButton(text="❓ Помощь")],
    ]
    return types.ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

