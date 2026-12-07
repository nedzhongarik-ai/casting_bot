import asyncio
import html
import json
import math
from aiogram import Bot, F, Router
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import ADMIN_IDS
from database import Database
from handlers import (
    delete_messages_safe,
    format_age,
    format_user_link,
    send_application_card,
)
from handlers.user import show_user_start_screen
from keyboards import (
    BTN_ADMIN_APPROVED,
    BTN_ADMIN_AS_USER,
    BTN_ADMIN_MENU,
    BTN_ADMIN_TINDER,
    admin_approved_card_kb,
    admin_approved_del_confirm_kb,
    admin_approved_list_kb,
    admin_back_to_menu_kb,
    admin_close_confirm_kb,
    admin_close_link_kb,
    admin_main_menu_kb,
    admin_new_project_step1_kb,
    admin_new_project_step2_kb,
    admin_no_project_kb,
    admin_reopen_kb,
    admin_reply_kb,
    admin_tinder_kb,
)
from states import AdminStates

admin_router = Router(name="admin")
admin_router.message.filter(F.from_user.id.in_(ADMIN_IDS))
admin_router.callback_query.filter(F.from_user.id.in_(ADMIN_IDS))

APPROVED_PER_PAGE = 10


async def cleanup_admin_cards(bot: Bot, chat_id: int, state: FSMContext) -> None:
    data = await state.get_data()
    card_ids: list[int] = data.get("card_msg_ids", [])
    if card_ids:
        await delete_messages_safe(bot, chat_id, card_ids)
        await state.update_data(card_msg_ids=[])


async def render_admin_menu(
    bot: Bot, chat_id: int, state: FSMContext, db: Database, note: str | None = None
) -> None:
    await cleanup_admin_cards(bot, chat_id, state)
    await state.set_state(None)

    project = await db.get_project()
    if not project:
        text = "Активного проекта пока нет."
        if note:
            text = f"{note}\n\n{text}"
        await bot.send_message(chat_id, text, reply_markup=admin_no_project_kb())
        return

    counts = await db.get_counts()
    status_label = "🟢 Открыт" if project["status"] == "open" else "🔴 Закрыт"

    lines = []
    if note:
        lines.append(note)
        lines.append("")

    lines.append(f"<b>Проект:</b> {html.escape(project['title'])}")
    lines.append(f"<b>Статус:</b> {status_label}")
    if project.get("extra_criteria") and project["status"] == "open":
        lines.append(
            f"<b>Добор (доп. критерии):</b> {html.escape(project['extra_criteria'])}"
        )
    lines.append(
        f"\n<b>Анкеты:</b> Новых: {counts['pending']} | "
        f"Одобрено: {counts['approved']} | Отклонено: {counts['rejected']}"
    )

    await bot.send_message(
        chat_id=chat_id,
        text="\n".join(lines),
        reply_markup=admin_main_menu_kb(
            status=project["status"],
            pending_count=counts["pending"],
            approved_count=counts["approved"],
        ),
    )


async def show_next_tinder_card(
    bot: Bot, chat_id: int, state: FSMContext, db: Database
) -> None:
    await cleanup_admin_cards(bot, chat_id, state)

    app = await db.get_next_pending()
    if not app:
        await render_admin_menu(bot, chat_id, state, db, note="✅ Новых заявок больше нет.")
        return

    media_list = json.loads(app["media_json"])
    desc = html.escape(app["description"]) if app.get("description") else "—"
    caption = (
        f"<b>Заявка #{app['id']}</b>\n\n"
        f"<b>Имя:</b> {html.escape(app['name'])}\n"
        f"<b>Возраст:</b> {format_age(app['age'])}\n"
        f"<b>О себе:</b> {desc}\n"
        f"<b>Профиль:</b> {format_user_link(app['user_id'], app['name'], app['username'])}"
    )

    sent_ids = await send_application_card(
        bot=bot,
        chat_id=chat_id,
        media_list=media_list,
        caption=caption,
        reply_markup=admin_tinder_kb(app["id"]),
    )
    await state.update_data(card_msg_ids=sent_ids)


async def show_approved_list(
    bot: Bot, chat_id: int, state: FSMContext, db: Database, page: int
) -> None:
    await cleanup_admin_cards(bot, chat_id, state)

    items, total = await db.get_approved_page(page, APPROVED_PER_PAGE)
    if total == 0:
        await bot.send_message(
            chat_id,
            "Список одобренных участников пуст.",
            reply_markup=admin_back_to_menu_kb(),
        )
        return

    total_pages = math.ceil(total / APPROVED_PER_PAGE)
    if page >= total_pages:
        page = total_pages - 1
        items, total = await db.get_approved_page(page, APPROVED_PER_PAGE)

    start_num = page * APPROVED_PER_PAGE + 1
    lines = [f"<b>Одобренные участники (всего {total}):</b>\n"]
    for idx, item in enumerate(items):
        num = start_num + idx
        lines.append(f"{num}. {html.escape(item['name'])}, {format_age(item['age'])}")

    await bot.send_message(
        chat_id=chat_id,
        text="\n".join(lines),
        reply_markup=admin_approved_list_kb(items, page, total_pages, start_num),
    )


# --- Вход в админку (/start и /admin) и кнопки нижней панели ---

@admin_router.message(CommandStart())
@admin_router.message(Command("admin"))
async def cmd_admin_start(message: Message, state: FSMContext, db: Database) -> None:
    await cleanup_admin_cards(message.bot, message.chat.id, state)
    await state.clear()
    await message.answer("👋 Вы вошли как организатор.", reply_markup=admin_reply_kb())
    await render_admin_menu(message.bot, message.chat.id, state, db)


@admin_router.message(F.text == BTN_ADMIN_MENU)
async def btn_admin_menu(message: Message, state: FSMContext, db: Database) -> None:
    await cleanup_admin_cards(message.bot, message.chat.id, state)
    await state.clear()
    await render_admin_menu(message.bot, message.chat.id, state, db)


@admin_router.message(F.text == BTN_ADMIN_TINDER)
async def btn_admin_tinder(message: Message, state: FSMContext, db: Database) -> None:
    await cleanup_admin_cards(message.bot, message.chat.id, state)
    await state.clear()
    project = await db.get_project()
    if not project:
        await render_admin_menu(message.bot, message.chat.id, state, db)
        return
    await show_next_tinder_card(message.bot, message.chat.id, state, db)


@admin_router.message(F.text == BTN_ADMIN_APPROVED)
async def btn_admin_approved(message: Message, state: FSMContext, db: Database) -> None:
    await cleanup_admin_cards(message.bot, message.chat.id, state)
    await state.clear()
    project = await db.get_project()
    if not project:
        await render_admin_menu(message.bot, message.chat.id, state, db)
        return
    await show_approved_list(message.bot, message.chat.id, state, db, page=0)


@admin_router.message(F.text == BTN_ADMIN_AS_USER)
async def btn_admin_as_user(message: Message, state: FSMContext, db: Database) -> None:
    await cleanup_admin_cards(message.bot, message.chat.id, state)
    await state.clear()
    await show_user_start_screen(message, db, is_admin_preview=True)


@admin_router.callback_query(F.data == "adm:menu")
async def cb_admin_menu(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await render_admin_menu(callback.bot, callback.message.chat.id, state, db)
    await callback.answer()


@admin_router.callback_query(F.data == "adm:noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await callback.answer()


# --- Создание проекта ---

@admin_router.callback_query(F.data == "adm:create_project")
async def cb_create_project(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.creating_title)
    await callback.message.answer(
        "Шаг 1 из 2.\nВведите название проекта (его видите только вы):"
    )
    await callback.answer()


@admin_router.message(AdminStates.creating_title, ~CommandStart(), ~Command("admin"))
async def process_project_title(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.strip():
        await message.answer("Введите название проекта текстом:")
        return

    await state.update_data(project_title=message.text.strip())
    await state.set_state(AdminStates.creating_requirements)
    await message.answer(
        "Шаг 2 из 2.\nВведите текст с требованиями, датой и условиями съёмки "
        "(этот текст увидят участники при входе в бота):"
    )


@admin_router.message(
    AdminStates.creating_requirements, ~CommandStart(), ~Command("admin")
)
async def process_project_requirements(
    message: Message, state: FSMContext, db: Database
) -> None:
    if not message.text or not message.text.strip():
        await message.answer("Введите требования текстом:")
        return

    data = await state.get_data()
    title = data["project_title"]
    requirements = message.text.strip()

    await db.create_project(title=title, requirements=requirements)
    await state.clear()

    me = await message.bot.get_me()
    bot_link = f"https://t.me/{me.username}"

    await render_admin_menu(
        message.bot,
        message.chat.id,
        state,
        db,
        note=(
            "✅ Проект создан и открыт для набора!\n"
            f"Ссылка для публикации в канале: {bot_link}"
        ),
    )


# --- Режим «Тиндера» ---

@admin_router.callback_query(F.data == "adm:tinder")
async def cb_tinder(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await show_next_tinder_card(callback.bot, callback.message.chat.id, state, db)
    await callback.answer()


@admin_router.callback_query(F.data.startswith("adm:tinder_approve:"))
async def cb_tinder_approve(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    app_id = int(callback.data.split(":")[2])
    await db.set_application_status(app_id, "approved")
    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await callback.answer("✅ Одобрено")
    await show_next_tinder_card(callback.bot, callback.message.chat.id, state, db)


@admin_router.callback_query(F.data.startswith("adm:tinder_reject:"))
async def cb_tinder_reject(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    app_id = int(callback.data.split(":")[2])
    await db.set_application_status(app_id, "rejected")
    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await callback.answer("❌ Отклонено")
    await show_next_tinder_card(callback.bot, callback.message.chat.id, state, db)


# --- Список одобренных и карточка участника ---

@admin_router.callback_query(F.data.startswith("adm:approved:"))
async def cb_approved_list(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    page = int(callback.data.split(":")[2])
    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await show_approved_list(callback.bot, callback.message.chat.id, state, db, page)
    await callback.answer()


@admin_router.callback_query(F.data.startswith("adm:view_approved:"))
async def cb_view_approved(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    _, _, app_id_str, page_str = callback.data.split(":")
    app_id = int(app_id_str)
    page = int(page_str)

    app = await db.get_application_by_id(app_id)
    if not app or app["status"] != "approved":
        await callback.answer("Этот участник уже не в списке одобренных.", show_alert=True)
        await delete_messages_safe(
            callback.bot, callback.message.chat.id, [callback.message.message_id]
        )
        await show_approved_list(callback.bot, callback.message.chat.id, state, db, page)
        return

    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )

    media_list = json.loads(app["media_json"])
    desc = html.escape(app["description"]) if app.get("description") else "—"
    notified_mark = "Да" if app["notified"] == 1 else "Ещё нет"
    caption = (
        f"<b>Одобренный участник #{app['id']}</b>\n\n"
        f"<b>Имя:</b> {html.escape(app['name'])}\n"
        f"<b>Возраст:</b> {format_age(app['age'])}\n"
        f"<b>О себе:</b> {desc}\n"
        f"<b>Профиль:</b> {format_user_link(app['user_id'], app['name'], app['username'])}\n"
        f"<b>Ссылка на чат отправлена:</b> {notified_mark}"
    )

    sent_ids = await send_application_card(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        media_list=media_list,
        caption=caption,
        reply_markup=admin_approved_card_kb(app_id, page),
    )
    await state.update_data(card_msg_ids=sent_ids)
    await callback.answer()


@admin_router.callback_query(F.data.startswith("adm:del_ask:"))
async def cb_del_ask(callback: CallbackQuery) -> None:
    _, _, app_id_str, page_str = callback.data.split(":")
    await callback.message.edit_reply_markup(
        reply_markup=admin_approved_del_confirm_kb(int(app_id_str), int(page_str))
    )
    await callback.answer("Подтвердите удаление из одобренных")


@admin_router.callback_query(F.data.startswith("adm:del_cancel:"))
async def cb_del_cancel(callback: CallbackQuery) -> None:
    _, _, app_id_str, page_str = callback.data.split(":")
    await callback.message.edit_reply_markup(
        reply_markup=admin_approved_card_kb(int(app_id_str), int(page_str))
    )
    await callback.answer("Отменено")


@admin_router.callback_query(F.data.startswith("adm:del_confirm:"))
async def cb_del_confirm(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    _, _, app_id_str, page_str = callback.data.split(":")
    app_id = int(app_id_str)
    page = int(page_str)

    await db.set_application_status(app_id, "rejected")
    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await callback.answer("Участник удалён из одобренных")
    await show_approved_list(callback.bot, callback.message.chat.id, state, db, page)


# --- Закрытие набора и рассылка ---

@admin_router.callback_query(F.data == "adm:close_start")
async def cb_close_start(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    project = await db.get_project()
    if not project or project["status"] != "open":
        await callback.answer("Набор уже закрыт.", show_alert=True)
        return

    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await state.set_state(AdminStates.closing_chat_link)

    prev_link = project.get("chat_link")
    if prev_link:
        text = (
            "Отправьте ссылку на чат для одобренных участников "
            "или оставьте прошлую:\n\n"
            f"<b>Прошлая ссылка:</b> {html.escape(prev_link)}"
        )
    else:
        text = "Отправьте ссылку на чат для одобренных участников:"

    await callback.message.answer(
        text, reply_markup=admin_close_link_kb(bool(prev_link))
    )
    await callback.answer()


async def ask_close_confirmation(
    bot: Bot, chat_id: int, state: FSMContext, db: Database, chat_link: str
) -> None:
    await state.update_data(pending_chat_link=chat_link)
    await state.set_state(None)

    counts = await db.get_unnotified_counts()
    text = (
        f"<b>Ссылка на чат:</b> {html.escape(chat_link)}\n\n"
        f"Ссылку получат <b>{counts['approved']}</b> новых одобренных.\n"
        f"Отказ получат <b>{counts['other']}</b> не принятых.\n\n"
        "Закрыть набор и разослать?"
    )
    await bot.send_message(chat_id, text, reply_markup=admin_close_confirm_kb())


@admin_router.callback_query(AdminStates.closing_chat_link, F.data == "adm:close_keep_link")
async def cb_close_keep_link(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    project = await db.get_project()
    if not project or not project.get("chat_link"):
        await callback.answer("Прошлая ссылка не найдена.", show_alert=True)
        return

    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await ask_close_confirmation(
        callback.bot, callback.message.chat.id, state, db, project["chat_link"]
    )
    await callback.answer()


@admin_router.message(AdminStates.closing_chat_link, ~CommandStart(), ~Command("admin"))
async def process_chat_link(
    message: Message, state: FSMContext, db: Database
) -> None:
    if not message.text or not message.text.strip():
        await message.answer("Пожалуйста, отправьте ссылку текстом:")
        return

    await ask_close_confirmation(
        message.bot, message.chat.id, state, db, message.text.strip()
    )


async def send_safe_broadcast(bot: Bot, user_id: int, text: str) -> bool:
    try:
        await bot.send_message(chat_id=user_id, text=text)
        return True
    except TelegramRetryAfter as e:
        await asyncio.sleep(e.retry_after)
        try:
            await bot.send_message(chat_id=user_id, text=text)
            return True
        except (TelegramForbiddenError, TelegramBadRequest):
            return False
    except (TelegramForbiddenError, TelegramBadRequest):
        return False


@admin_router.callback_query(F.data == "adm:close_confirm")
async def cb_close_confirm(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    data = await state.get_data()
    chat_link: str | None = data.get("pending_chat_link")
    if not chat_link:
        project = await db.get_project()
        chat_link = project.get("chat_link") if project else None

    if not chat_link:
        await callback.answer("Ссылка на чат не указана. Попробуйте снова.", show_alert=True)
        return

    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await db.close_project(chat_link)
    await state.update_data(pending_chat_link=None)

    status_msg = await callback.message.answer("⏳ Набор закрыт. Выполняю рассылку...")
    await callback.answer()

    approved_users = await db.get_unnotified_approved()
    other_users = await db.get_unnotified_not_approved()

    delivered_approved = 0
    delivered_other = 0
    failed = 0

    approved_text = (
        "🎉 Поздравляем! Вы прошли отбор на съёмки.\n\n"
        f"Ссылка на чат участников: {html.escape(chat_link)}"
    )
    rejected_text = "Набор закрыт. Спасибо за участие"

    for app in approved_users:
        ok = await send_safe_broadcast(callback.bot, app["user_id"], approved_text)
        if ok:
            delivered_approved += 1
        else:
            failed += 1
        await db.mark_notified(app["id"])
        await asyncio.sleep(0.05)

    for app in other_users:
        ok = await send_safe_broadcast(callback.bot, app["user_id"], rejected_text)
        if ok:
            delivered_other += 1
        else:
            failed += 1
        await db.mark_notified(app["id"])
        await asyncio.sleep(0.05)

    report = (
        "✅ <b>Набор закрыт, рассылка завершена.</b>\n\n"
        f"Доставлено приглашений (одобренным): {delivered_approved}\n"
        f"Доставлено сообщений о закрытии: {delivered_other}\n"
        f"Не доставлено (заблокировали бота / ошибка): {failed}"
    )
    await status_msg.edit_text(report, reply_markup=admin_back_to_menu_kb())


# --- Добор ---

@admin_router.callback_query(F.data == "adm:reopen_start")
async def cb_reopen_start(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    project = await db.get_project()
    if not project or project["status"] != "closed":
        await callback.answer("Проект уже открыт.", show_alert=True)
        return

    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await state.set_state(AdminStates.reopening_extra_criteria)
    await callback.message.answer(
        "Введите дополнительные критерии для добора "
        "(или нажмите «Пропустить», чтобы оставить прежние требования):",
        reply_markup=admin_reopen_kb(),
    )
    await callback.answer()


@admin_router.callback_query(AdminStates.reopening_extra_criteria, F.data == "adm:reopen_skip")
async def cb_reopen_skip(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await db.reopen_project(extra_criteria=None)
    await render_admin_menu(
        callback.bot,
        callback.message.chat.id,
        state,
        db,
        note="✅ Добор открыт с прежними требованиями.",
    )
    await callback.answer()


@admin_router.message(
    AdminStates.reopening_extra_criteria, ~CommandStart(), ~Command("admin")
)
async def process_reopen_criteria(
    message: Message, state: FSMContext, db: Database
) -> None:
    if not message.text or not message.text.strip():
        await message.answer("Введите дополнительные критерии текстом или нажмите «Пропустить»:")
        return

    await db.reopen_project(extra_criteria=message.text.strip())
    await render_admin_menu(
        message.bot,
        message.chat.id,
        state,
        db,
        note="✅ Добор открыт! Новые критерии будут показаны участникам.",
    )


# --- Сброс и начало нового проекта (двойное подтверждение) ---

@admin_router.callback_query(F.data == "adm:new_project_step1")
async def cb_new_project_step1(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "⚠️ Все текущие заявки и данные проекта будут безвозвратно удалены.\n"
        "Точно начать новый проект?",
        reply_markup=admin_new_project_step1_kb(),
    )
    await callback.answer()


@admin_router.callback_query(F.data == "adm:new_project_step2")
async def cb_new_project_step2(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "🚨 <b>Последнее подтверждение!</b>\n"
        "Таблица заявок и текущий проект будут полностью очищены. Восстановить данные невозможно.",
        reply_markup=admin_new_project_step2_kb(),
    )
    await callback.answer()


@admin_router.callback_query(F.data == "adm:new_project_confirm")
async def cb_new_project_confirm(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    await db.reset_project()
    await state.clear()
    await state.set_state(AdminStates.creating_title)
    await callback.message.edit_text(
        "🗑 Предыдущий проект и все заявки удалены.\n\n"
        "Шаг 1 из 2.\nВведите название нового проекта (его видите только вы):"
    )
    await callback.answer()
