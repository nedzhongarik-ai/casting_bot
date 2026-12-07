import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise ValueError("Не указан BOT_TOKEN в переменных окружения или файле .env")

raw_admins = os.getenv("ADMIN_IDS", "")
ADMIN_IDS: set[int] = {
    int(item.strip())
    for item in raw_admins.split(",")
    if item.strip().isdigit()
}
if not ADMIN_IDS:
    raise ValueError("Не указан ни один корректный ID в ADMIN_IDS")

DB_PATH: str = os.getenv("DB_PATH", "casting_bot.db").strip() or "casting_bot.db"
