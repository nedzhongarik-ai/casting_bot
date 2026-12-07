import html
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardMarkup, InputMediaPhoto, InputMediaVideo


def format_age(age: int) -> str:
    last_two = age % 100
    last_one = age % 10
    if 11 <= last_two <= 14:
        word = "лет"
    elif last_one == 1:
        word = "год"
    elif 2 <= last_one <= 4:
        word = "года"
    else:
        word = "лет"
    return f"{age} {word}"


def format_user_link(user_id: int, name: str, username: str | None) -> str:
    safe_name = html.escape(name)
    link = f'<a href="tg://user?id={user_id}">{safe_name}</a>'
    if username:
        safe_username = html.escape(username)
        return f"{link} (@{safe_username})"
    return link


async def delete_messages_safe(bot: Bot, chat_id: int, message_ids: list[int]) -> None:
    for msg_id in set(message_ids):
        try:
            await bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except TelegramBadRequest:
            pass


async def send_application_card(
    bot: Bot,
    chat_id: int,
    media_list: list[dict[str, str]],
    caption: str,
    reply_markup: InlineKeyboardMarkup,
) -> list[int]:
    """
    Отправляет 1 фото/видео с подписью и кнопками,
    либо альбом (2-3 файла) + отдельное текстовое сообщение с кнопками.
    Возвращает список message_id всех отправленных сообщений.
    """
    sent_ids: list[int] = []

    if len(media_list) == 1:
        item = media_list[0]
        if item["type"] == "photo":
            msg = await bot.send_photo(
                chat_id=chat_id,
                photo=item["file_id"],
                caption=caption,
                reply_markup=reply_markup,
            )
        else:
            msg = await bot.send_video(
                chat_id=chat_id,
                video=item["file_id"],
                caption=caption,
                reply_markup=reply_markup,
            )
        sent_ids.append(msg.message_id)
    else:
        media_group = []
        for item in media_list:
            if item["type"] == "photo":
                media_group.append(InputMediaPhoto(media=item["file_id"]))
            else:
                media_group.append(InputMediaVideo(media=item["file_id"]))

        album_msgs = await bot.send_media_group(chat_id=chat_id, media=media_group)
        sent_ids.extend(m.message_id for m in album_msgs)

        text_msg = await bot.send_message(
            chat_id=chat_id,
            text=caption,
            reply_markup=reply_markup,
        )
        sent_ids.append(text_msg.message_id)

    return sent_ids
