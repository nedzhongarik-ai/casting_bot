from typing import Any
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

# --- Тексты кнопок нижней панели (ReplyKeyboard) ---

BTN_USER_APPLY = "📝 Подать заявку"
BTN_USER_STATUS = "📌 Моя заявка"
BTN_USER_INFO = "ℹ️ Условия съёмки"

BTN_ADMIN_MENU = "📋 Админ-панель"
BTN_ADMIN_TINDER = "🔥 Новые заявки"
BTN_ADMIN_APPROVED = "👥 Одобренные"
BTN_ADMIN_AS_USER = "👁 Вид участника"


def user_reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_USER_APPLY), KeyboardButton(text=BTN_USER_STATUS)],
            [KeyboardButton(text=BTN_USER_INFO)],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


def admin_reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_ADMIN_TINDER), KeyboardButton(text=BTN_ADMIN_APPROVED)],
            [KeyboardButton(text=BTN_ADMIN_MENU), KeyboardButton(text=BTN_ADMIN_AS_USER)],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


# --- Inline-клавиатуры участника ---

def user_start_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📝 Подать заявку", callback_data="usr:apply")
    return kb.as_markup()


def user_media_kb(count: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(
        text=f"➡️ Продолжить (загружено {count}/3)",
        callback_data="usr:media_done",
    )
    return kb.as_markup()


def user_preview_kb(can_submit: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if can_submit:
        kb.row(InlineKeyboardButton(text="✅ Отправить заявку", callback_data="usr:submit"))
    kb.row(
        InlineKeyboardButton(text="✏️ Изменить имя", callback_data="usr:edit_name"),
        InlineKeyboardButton(text="✏️ Изменить возраст", callback_data="usr:edit_age"),
    )
    kb.row(
        InlineKeyboardButton(text="✏️ Изменить описание", callback_data="usr:edit_desc"),
        InlineKeyboardButton(text="✏️ Заменить медиа", callback_data="usr:edit_media"),
    )
    return kb.as_markup()


# --- Inline-клавиатуры админа ---

def admin_no_project_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Создать заявку на съёмки", callback_data="adm:create_project")
    return kb.as_markup()


def admin_main_menu_kb(
    status: str, pending_count: int, approved_count: int
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text=f"🔥 Смотреть новые заявки ({pending_count})",
            callback_data="adm:tinder",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text=f"👥 Одобренные ({approved_count})",
            callback_data="adm:approved:0",
        )
    )
    if status == "open":
        kb.row(
            InlineKeyboardButton(
                text="🔒 Закрыть набор", callback_data="adm:close_start"
            )
        )
    else:
        kb.row(
            InlineKeyboardButton(
                text="➕ Устроить добор", callback_data="adm:reopen_start"
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="🆕 Начать новый проект", callback_data="adm:new_project_step1"
        )
    )
    return kb.as_markup()


def admin_tinder_kb(app_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="✅ Принять", callback_data=f"adm:tinder_approve:{app_id}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"adm:tinder_reject:{app_id}"),
    )
    kb.row(InlineKeyboardButton(text="◀️ В меню", callback_data="adm:menu"))
    return kb.as_markup()


def admin_approved_list_kb(
    items: list[dict[str, Any]], page: int, total_pages: int, start_num: int
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()

    num_buttons = [
        InlineKeyboardButton(
            text=str(start_num + idx),
            callback_data=f"adm:view_approved:{item['id']}:{page}",
        )
        for idx, item in enumerate(items)
    ]
    for i in range(0, len(num_buttons), 5):
        kb.row(*num_buttons[i : i + 5])

    if total_pages > 1:
        nav_row: list[InlineKeyboardButton] = []
        if page > 0:
            nav_row.append(
                InlineKeyboardButton(text="⬅️", callback_data=f"adm:approved:{page - 1}")
            )
        nav_row.append(
            InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="adm:noop")
        )
        if page < total_pages - 1:
            nav_row.append(
                InlineKeyboardButton(text="➡️", callback_data=f"adm:approved:{page + 1}")
            )
        kb.row(*nav_row)

    kb.row(InlineKeyboardButton(text="◀️ В меню", callback_data="adm:menu"))
    return kb.as_markup()


def admin_approved_card_kb(app_id: int, page: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="🗑 Удалить из одобренных",
            callback_data=f"adm:del_ask:{app_id}:{page}",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="⬅️ Назад к списку",
            callback_data=f"adm:approved:{page}",
        )
    )
    return kb.as_markup()


def admin_approved_del_confirm_kb(app_id: int, page: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="✅ Да, удалить",
            callback_data=f"adm:del_confirm:{app_id}:{page}",
        ),
        InlineKeyboardButton(
            text="❌ Отмена",
            callback_data=f"adm:del_cancel:{app_id}:{page}",
        ),
    )
    return kb.as_markup()


def admin_close_link_kb(has_prev_link: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if has_prev_link:
        kb.row(
            InlineKeyboardButton(
                text="🔗 Оставить прошлую ссылку",
                callback_data="adm:close_keep_link",
            )
        )
    kb.row(InlineKeyboardButton(text="❌ Отмена", callback_data="adm:menu"))
    return kb.as_markup()


def admin_close_confirm_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="✅ Закрыть набор и разослать",
            callback_data="adm:close_confirm",
        )
    )
    kb.row(InlineKeyboardButton(text="❌ Отмена", callback_data="adm:menu"))
    return kb.as_markup()


def admin_reopen_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="⏭ Пропустить", callback_data="adm:reopen_skip"))
    kb.row(InlineKeyboardButton(text="❌ Отмена", callback_data="adm:menu"))
    return kb.as_markup()


def admin_new_project_step1_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="⚠️ Да, хочу начать новый проект",
            callback_data="adm:new_project_step2",
        )
    )
    kb.row(InlineKeyboardButton(text="❌ Отмена", callback_data="adm:menu"))
    return kb.as_markup()


def admin_new_project_step2_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="🗑 Точно удалить всё безвозвратно",
            callback_data="adm:new_project_confirm",
        )
    )
    kb.row(InlineKeyboardButton(text="❌ Отмена", callback_data="adm:menu"))
    return kb.as_markup()


def admin_back_to_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="◀️ В меню", callback_data="adm:menu")
    return kb.as_markup()
