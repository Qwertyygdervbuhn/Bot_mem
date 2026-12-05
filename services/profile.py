from datetime import date
from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parent.parent / "bot_data.db"

FREE_DAILY_LIMIT = 5
PREMIUM_DAILY_LIMIT = 50


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_profile_db() -> None:
    with _get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id INTEGER PRIMARY KEY,
                is_subscribed INTEGER NOT NULL DEFAULT 0,
                ai_memes_count INTEGER NOT NULL DEFAULT 0,
                classic_memes_count INTEGER NOT NULL DEFAULT 0,
                phrases_count INTEGER NOT NULL DEFAULT 0,
                used_today INTEGER NOT NULL DEFAULT 0,
                last_reset_date TEXT NOT NULL
            )
            """
        )


def get_or_create_profile(user_id: int) -> dict:
    init_profile_db()
    today_str = date.today().isoformat()

    with _get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM user_profiles WHERE user_id = ?",
            (user_id,),
        ).fetchone()

        if row is None:
            conn.execute(
                """
                INSERT INTO user_profiles (
                    user_id, is_subscribed, ai_memes_count,
                    classic_memes_count, phrases_count, used_today, last_reset_date
                )
                VALUES (?, 0, 0, 0, 0, 0, ?)
                """,
                (user_id, today_str),
            )
            row = conn.execute(
                "SELECT * FROM user_profiles WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        elif row["last_reset_date"] != today_str:
            conn.execute(
                """
                UPDATE user_profiles
                SET used_today = 0, last_reset_date = ?
                WHERE user_id = ?
                """,
                (today_str, user_id),
            )
            row = conn.execute(
                "SELECT * FROM user_profiles WHERE user_id = ?",
                (user_id,),
            ).fetchone()

    data = dict(row)
    daily_limit = PREMIUM_DAILY_LIMIT if data["is_subscribed"] else FREE_DAILY_LIMIT
    data["daily_limit"] = daily_limit
    data["remaining_today"] = max(0, daily_limit - data["used_today"])
    return data


def set_subscription(user_id: int, subscribed: bool = True) -> dict:
    """Включает или отключает подписку пользователю (1 — активна, 0 — нет)."""
    get_or_create_profile(user_id)
    flag = 1 if subscribed else 0
    with _get_connection() as conn:
        conn.execute(
            """
            UPDATE user_profiles
            SET is_subscribed = ?
            WHERE user_id = ?
            """,
            (flag, user_id),
        )
    return get_or_create_profile(user_id)


def toggle_subscription(user_id: int) -> dict:
    """Переключает статус подписки между активной и неактивной."""
    current = get_or_create_profile(user_id)
    return set_subscription(user_id, subscribed=not bool(current["is_subscribed"]))


def can_use_generation(user_id: int) -> tuple[bool, dict]:
    profile = get_or_create_profile(user_id)
    return profile["remaining_today"] > 0, profile


def record_action(user_id: int, action_type: str, consume_limit: bool = True) -> dict:
    """
    action_type: 'ai_meme' | 'classic_meme' | 'phrase'
    """
    get_or_create_profile(user_id)

    column_map = {
        "ai_meme": "ai_memes_count",
        "classic_meme": "classic_memes_count",
        "phrase": "phrases_count",
    }
    column = column_map.get(action_type)
    if not column:
        raise ValueError(f"Неизвестный тип действия: {action_type}")

    with _get_connection() as conn:
        if consume_limit:
            conn.execute(
                f"""
                UPDATE user_profiles
                SET {column} = {column} + 1,
                    used_today = used_today + 1
                WHERE user_id = ?
                """,
                (user_id,),
            )
        else:
            conn.execute(
                f"""
                UPDATE user_profiles
                SET {column} = {column} + 1
                WHERE user_id = ?
                """,
                (user_id,),
            )

    return get_or_create_profile(user_id)