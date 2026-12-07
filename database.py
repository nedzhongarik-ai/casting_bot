import json
import os
from typing import Any
import aiosqlite


class Database:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def init(self) -> None:
        parent_dir = os.path.dirname(self.db_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    requirements TEXT NOT NULL,
                    extra_criteria TEXT,
                    chat_link TEXT,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS applications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER UNIQUE NOT NULL,
                    username TEXT,
                    name TEXT NOT NULL,
                    age INTEGER NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    media_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    notified INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

            cursor = await db.execute("PRAGMA table_info(applications)")
            columns = {row[1] for row in await cursor.fetchall()}
            if "description" not in columns:
                await db.execute(
                    "ALTER TABLE applications ADD COLUMN description TEXT NOT NULL DEFAULT ''"
                )

            await db.commit()

    # --- Работа с проектом ---

    async def get_project(self) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM projects ORDER BY id DESC LIMIT 1"
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def create_project(self, title: str, requirements: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM applications")
            await db.execute("DELETE FROM projects")
            await db.execute(
                """
                INSERT INTO projects (title, requirements, status)
                VALUES (?, ?, 'open')
                """,
                (title, requirements),
            )
            await db.commit()

    async def reset_project(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM applications")
            await db.execute("DELETE FROM projects")
            await db.commit()

    async def close_project(self, chat_link: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE projects SET status = 'closed', chat_link = ?",
                (chat_link,),
            )
            await db.commit()

    async def reopen_project(self, extra_criteria: str | None) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE projects SET status = 'open', extra_criteria = ?",
                (extra_criteria,),
            )
            await db.commit()

    # --- Работа с анкетами ---

    async def get_application_by_user(self, user_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM applications WHERE user_id = ?",
                (user_id,),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_application_by_id(self, app_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM applications WHERE id = ?",
                (app_id,),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def add_application(
        self,
        user_id: int,
        username: str | None,
        name: str,
        age: int,
        description: str,
        media_list: list[dict[str, str]],
    ) -> bool:
        media_json = json.dumps(media_list, ensure_ascii=False)
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    """
                    INSERT INTO applications (user_id, username, name, age, description, media_json, status, notified)
                    VALUES (?, ?, ?, ?, ?, ?, 'pending', 0)
                    """,
                    (user_id, username, name, age, description, media_json),
                )
                await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

    async def get_counts(self) -> dict[str, int]:
        counts = {"pending": 0, "approved": 0, "rejected": 0}
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT status, COUNT(*) FROM applications GROUP BY status"
            )
            rows = await cursor.fetchall()
            for status, count in rows:
                if status in counts:
                    counts[status] = count
        return counts

    async def get_next_pending(self) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM applications WHERE status = 'pending' ORDER BY id ASC LIMIT 1"
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def set_application_status(self, app_id: int, status: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE applications SET status = ? WHERE id = ?",
                (status, app_id),
            )
            await db.commit()

    async def get_approved_page(
        self, page: int, per_page: int = 10
    ) -> tuple[list[dict[str, Any]], int]:
        offset = page * per_page
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            count_cur = await db.execute(
                "SELECT COUNT(*) FROM applications WHERE status = 'approved'"
            )
            total_row = await count_cur.fetchone()
            total = total_row[0] if total_row else 0

            cursor = await db.execute(
                """
                SELECT * FROM applications
                WHERE status = 'approved'
                ORDER BY id ASC
                LIMIT ? OFFSET ?
                """,
                (per_page, offset),
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows], total

    async def get_unnotified_counts(self) -> dict[str, int]:
        async with aiosqlite.connect(self.db_path) as db:
            cur_approved = await db.execute(
                "SELECT COUNT(*) FROM applications WHERE status = 'approved' AND notified = 0"
            )
            approved_count = (await cur_approved.fetchone())[0]

            cur_other = await db.execute(
                "SELECT COUNT(*) FROM applications WHERE status IN ('rejected', 'pending') AND notified = 0"
            )
            other_count = (await cur_other.fetchone())[0]

        return {"approved": approved_count, "other": other_count}

    async def get_unnotified_approved(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM applications WHERE status = 'approved' AND notified = 0"
            )
            return [dict(row) for row in await cursor.fetchall()]

    async def get_unnotified_not_approved(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM applications WHERE status IN ('rejected', 'pending') AND notified = 0"
            )
            return [dict(row) for row in await cursor.fetchall()]

    async def mark_notified(self, app_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE applications SET notified = 1 WHERE id = ?",
                (app_id,),
            )
            await db.commit()
