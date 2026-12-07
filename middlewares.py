import asyncio
from typing import Any, Awaitable, Callable
from aiogram import BaseMiddleware
from aiogram.types import Message


class AlbumMiddleware(BaseMiddleware):
    def __init__(self, latency: float = 0.5) -> None:
        self.latency = latency
        self.album_data: dict[str, list[Message]] = {}

    async def __call__(
        self,
        handler: Callable[[Message, dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: dict[str, Any],
    ) -> Any:
        if not event.media_group_id:
            return await handler(event, data)

        group_id = event.media_group_id
        if group_id in self.album_data:
            self.album_data[group_id].append(event)
            return None

        self.album_data[group_id] = [event]
        await asyncio.sleep(self.latency)

        album = self.album_data.pop(group_id, [event])
        album.sort(key=lambda m: m.message_id)
        data["album"] = album
        return await handler(event, data)
