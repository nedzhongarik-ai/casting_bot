import html
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from database import Database
from handlers import delete_messages_safe, format_age, send_application_card
from keyboards import (
    BTN_USER_APPLY,
    BTN_USER_INFO,
    BTN_USER_STATUS,
    user_media_kb,
    user_preview_kb,
    user_reply_kb,
    user_start_kb,
)
from states import ApplyStates

user_router = Router(name="user")


def build_project_info_text(project: dict) -> str:
    parts: list[str] = []
    if project.get("extra_criteria"):
        parts.append(
            "🔔 <b>Дополнительные критерии добора:</b>\n"
            f"{html.escape(project['extra_criteria'])}"
        )
    parts.append(html.escape(project["requirements"]))
    parts.append("<i>Все ответы и ссылки приходят только от этого бота.</i>")
    return "\n\n".join(parts)


async def show_user_status(message: Message, db: Database, with_reply_kb: bool = True) -> None:
    kb = user_reply_kb() if with_reply_kb else None
    project = await db.get_project()
    existing = await db.get_application_by_user(message.from_user.id)

    if not existing:
        if not project or project["status"] != "open":
            await message.answer("Набор закрыт. Спасибо за участие", reply_markup=kb)
        else:
            await message.answer(
                "Вы ещё не подавали заявку на текущие съёмки.\n"
                "Нажмите «📝 Подать заявку» на панели ниже.",
                reply_markup=kb,
            )
        return

    if existing["notified"] == 1:
        if existing["status"] == "approved":
            await message.answer(
                "Вы уже прошли отбор в этом проекте. "
                "Ссылка на чат участников приходила в сообщении выше.",
                reply_markup=kb,
            )
        else:
            await message.answer(
                "Ваша заявка в этом проекте уже была рассмотрена ранее. "
                "Повторная подача недоступна.",
                reply_markup=kb,
            )
    else:
        await message.answer(
            "Ваша заявка уже отправлена и находится на рассмотрении. "
            "Изменить её нельзя.",
            reply_markup=kb,
        )


async def show_user_start_screen(
    message: Message, db: Database, is_admin_preview: bool = False
) -> None:
    project = await db.get_project()
    reply_kb = None if is_admin_preview else user_reply_kb()

    if not project or project["status"] != "open":
        await message.answer("Набор закрыт. Спасибо за участие", reply_markup=reply_kb)
        return

    existing = await db.get_application_by_user(message.from_user.id)
    if existing:
        await show_user_status(message, db, with_reply_kb=not is_admin_preview)
        return

    text = build_project_info_text(project)
    if is_admin_preview:
        await message.answer(
            "👁 <b>Так экран видят участники:</b>\n\n" + text,
            reply_markup=user_start_kb(),
        )
    else:
        await message.answer(
            text + "\n\n👇 Выберите действие на панели ниже:",
            reply_markup=user_reply_kb(),
        )


async def begin_application_flow(
    message: Message, user_id: int, state: FSMContext, db: Database
) -> None:
    project = await db.get_project()
    if not project or project["status"] != "open":
        await state.clear()
        await message.answer("Набор закрыт. Спасибо за участие")
        return

    existing = await db.get_application_by_user(user_id)
    if existing:
        await message.answer(
            "Ваша заявка уже отправлена и находится на рассмотрении. Изменить её нельзя."
        )
        return

    await state.clear()
    await state.update_data(media=[], editing=False, preview_msg_ids=[])
    await state.set_state(ApplyStates.waiting_name)
    await message.answer("Шаг 1 из 4.\nВведите ваше имя (от 2 до 50 символов):")


async def show_preview(bot: Bot, chat_id: int, state: FSMContext) -> None:
    data = await state.get_data()

    old_ids: list[int] = data.get("preview_msg_ids", [])
    if old_ids:
        await delete_messages_safe(bot, chat_id, old_ids)

    name: str | None = data.get("name")
    age: int | None = data.get("age")
    description: str | None = data.get("description")
    media: list[dict[str, str]] = data.get("media", [])

    can_submit = bool(name and age is not None and description and len(media) >= 1)
    safe_name = html.escape(name) if name else "—"
    age_text = format_age(age) if age is not None else "—"
    safe_desc = html.escape(description) if description else "—"

    caption = (
        "<b>Проверьте вашу анкету перед отправкой:</b>\n\n"
        f"<b>Имя:</b> {safe_name}\n"
        f"<b>Возраст:</b> {age_text}\n"
        f"<b>О себе:</b> {safe_desc}"
    )

    sent_ids = await send_application_card(
        bot=bot,
        chat_id=chat_id,
        media_list=media,
        caption=caption,
        reply_markup=user_preview_kb(can_submit),
    )
    await state.update_data(preview_msg_ids=sent_ids, editing=False)
    await state.set_state(ApplyStates.preview)


# --- Вход и кнопки нижней панели участника ---

@user_router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, db: Database) -> None:
    await state.clear()
    await show_user_start_screen(message, db, is_admin_preview=False)


@user_router.message(F.text == BTN_USER_APPLY)
async def btn_user_apply(message: Message, state: FSMContext, db: Database) -> None:
    await begin_application_flow(message, message.from_user.id, state, db)


@user_router.message(F.text == BTN_USER_STATUS)
async def btn_user_status(message: Message, state: FSMContext, db: Database) -> None:
    await state.clear()
    await show_user_status(message, db, with_reply_kb=True)


@user_router.message(F.text == BTN_USER_INFO)
async def btn_user_info(message: Message, state: FSMContext, db: Database) -> None:
    await state.clear()
    project = await db.get_project()
    if not project or project["status"] != "open":
        await message.answer(
            "Набор закрыт. Спасибо за участие", reply_markup=user_reply_kb()
        )
        return
    await message.answer(build_project_info_text(project), reply_markup=user_reply_kb())


@user_router.callback_query(F.data == "usr:apply")
async def cb_start_apply(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await begin_application_flow(callback.message, callback.from_user.id, state, db)
    await callback.answer()


# --- Шаг 1: Имя ---

@user_router.message(ApplyStates.waiting_name, ~CommandStart(), ~Command("admin"))
async def process_name(message: Message, state: FSMContext) -> None:
    if not message.text:
        await message.answer("Пожалуйста, введите имя текстом (от 2 до 50 символов).")
        return

    name = message.text.strip()
    if not (2 <= len(name) <= 50):
        await message.answer("Имя должно содержать от 2 до 50 символов. Попробуйте ещё раз:")
        return

    data = await state.get_data()
    await state.update_data(name=name)

    if data.get("editing"):
        await show_preview(message.bot, message.chat.id, state)
    else:
        await state.set_state(ApplyStates.waiting_age)
        await message.answer("Шаг 2 из 4.\nВведите ваш возраст (числом от 14 до 80):")


# --- Шаг 2: Возраст ---

@user_router.message(ApplyStates.waiting_age, ~CommandStart(), ~Command("admin"))
async def process_age(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.strip().isdigit():
        await message.answer("Пожалуйста, введите возраст целым числом (от 14 до 80):")
        return

    age = int(message.text.strip())
    if not (14 <= age <= 80):
        await message.answer("Возраст должен быть от 14 до 80 лет. Попробуйте ещё раз:")
        return

    data = await state.get_data()
    await state.update_data(age=age)

    if data.get("editing"):
        await show_preview(message.bot, message.chat.id, state)
    else:
        await state.set_state(ApplyStates.waiting_description)
        await message.answer(
            "Шаг 3 из 4.\nНапишите короткое описание о себе (до 100 символов):"
        )


# --- Шаг 3: Короткое описание (до 100 символов) ---

@user_router.message(ApplyStates.waiting_description, ~CommandStart(), ~Command("admin"))
async def process_description(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.strip():
        await message.answer(
            "Пожалуйста, напишите описание текстом (до 100 символов):"
        )
        return

    desc = message.text.strip()
    if len(desc) > 100:
        await message.answer(
            f"Слишком длинное описание ({len(desc)}/100 символов).\n"
            "Сократите текст до 100 символов и отправьте снова:"
        )
        return

    data = await state.get_data()
    await state.update_data(description=desc)

    if data.get("editing"):
        await show_preview(message.bot, message.chat.id, state)
    else:
        await state.set_state(ApplyStates.waiting_media)
        await message.answer(
            "Шаг 4 из 4.\n"
            "Отправьте от 1 до 3 фото и/или видео (можно альбомом или по одному):"
        )


# --- Шаг 4: Фото / видео ---

@user_router.message(ApplyStates.waiting_media, ~CommandStart(), ~Command("admin"))
async def process_media(
    message: Message,
    state: FSMContext,
    album: list[Message] | None = None,
) -> None:
    incoming = album if album else [message]
    extracted: list[dict[str, str]] = []

    for msg in incoming:
        if msg.photo:
            extracted.append({"type": "photo", "file_id": msg.photo[-1].file_id})
        elif msg.video:
            extracted.append({"type": "video", "file_id": msg.video.file_id})

    if not extracted:
        await message.answer(
            "Можно загрузить только фото или видео (не файлом/документом, "
            "не стикером и не текстом). Попробуйте ещё раз:"
        )
        return

    data = await state.get_data()
    media: list[dict[str, str]] = list(data.get("media", []))

    remaining = 3 - len(media)
    if remaining > 0:
        media.extend(extracted[:remaining])

    await state.update_data(media=media)

    if len(media) >= 3:
        await show_preview(message.bot, message.chat.id, state)
    else:
        await message.answer(
            f"Загружено файлов: {len(media)}/3.\n"
            "Отправьте ещё фото/видео или нажмите «Продолжить».",
            reply_markup=user_media_kb(len(media)),
        )


@user_router.callback_query(ApplyStates.waiting_media, F.data == "usr:media_done")
async def media_done(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    media: list[dict[str, str]] = data.get("media", [])
    if len(media) < 1:
        await callback.answer("Нужно загрузить хотя бы 1 фото или видео.", show_alert=True)
        return

    await delete_messages_safe(
        callback.bot, callback.message.chat.id, [callback.message.message_id]
    )
    await show_preview(callback.bot, callback.message.chat.id, state)
    await callback.answer()


# --- Редактирование на этапе предпросмотра ---

@user_router.callback_query(ApplyStates.preview, F.data == "usr:edit_name")
async def edit_name(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(editing=True)
    await state.set_state(ApplyStates.waiting_name)
    await callback.message.answer("Введите новое имя (от 2 до 50 символов):")
    await callback.answer()


@user_router.callback_query(ApplyStates.preview, F.data == "usr:edit_age")
async def edit_age(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(editing=True)
    await state.set_state(ApplyStates.waiting_age)
    await callback.message.answer("Введите новый возраст (от 14 до 80):")
    await callback.answer()


@user_router.callback_query(ApplyStates.preview, F.data == "usr:edit_desc")
async def edit_desc(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(editing=True)
    await state.set_state(ApplyStates.waiting_description)
    await callback.message.answer("Введите новое описание о себе (до 100 символов):")
    await callback.answer()


@user_router.callback_query(ApplyStates.preview, F.data == "usr:edit_media")
async def edit_media(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    old_ids: list[int] = data.get("preview_msg_ids", [])
    if old_ids:
        await delete_messages_safe(callback.bot, callback.message.chat.id, old_ids)

    await state.update_data(media=[], editing=True, preview_msg_ids=[])
    await state.set_state(ApplyStates.waiting_media)
    await callback.message.answer(
        "Отправьте от 1 до 3 новых фото и/или видео (старые будут заменены):"
    )
    await callback.answer()


# --- Финальная отправка ---

@user_router.callback_query(ApplyStates.preview, F.data == "usr:submit")
async def submit_application(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    project = await db.get_project()
    if not project or project["status"] != "open":
        await state.clear()
        await callback.message.answer("Набор закрыт. Спасибо за участие")
        await callback.answer()
        return

    data = await state.get_data()
    name: str | None = data.get("name")
    age: int | None = data.get("age")
    description: str | None = data.get("description")
    media: list[dict[str, str]] = data.get("media", [])

    if not name or age is None or not description or len(media) < 1:
        await callback.answer(
            "Заполните все поля и загрузите хотя бы 1 фото/видео.",
            show_alert=True,
        )
        return

    saved = await db.add_application(
        user_id=callback.from_user.id,
        username=callback.from_user.username,
        name=name,
        age=age,
        description=description,
        media_list=media,
    )

    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass

    await state.clear()

    if not saved:
        await callback.message.answer(
            "Ваша заявка уже отправлена и находится на рассмотрении. Изменить её нельзя."
        )
    else:
        await callback.message.answer(
            "Заявка отправлена! Ожидайте результатов — ответ придёт прямо в этот бот"
        )
    await callback.answer()
