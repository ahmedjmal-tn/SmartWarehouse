import os
import sqlite3
import time
from typing import List, Tuple


def _db_path() -> str:
    return os.getenv("CHAT_DB_PATH", "./chat_history.db")


def init_chat_db() -> None:
    conn = sqlite3.connect(_db_path())
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                ts REAL NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def add_message(session_id: str, role: str, content: str) -> None:
    conn = sqlite3.connect(_db_path())
    try:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO messages (session_id, role, content, ts) VALUES (?, ?, ?, ?)",
            (session_id, role, content, time.time()),
        )
        conn.commit()
    finally:
        conn.close()


def get_recent_messages(session_id: str, limit: int = 6) -> List[Tuple[str, str]]:
    conn = sqlite3.connect(_db_path())
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT role, content
            FROM messages
            WHERE session_id = ?
            ORDER BY ts DESC
            LIMIT ?
            """,
            (session_id, limit),
        )
        rows = cursor.fetchall()
        return list(reversed(rows))
    finally:
        conn.close()
