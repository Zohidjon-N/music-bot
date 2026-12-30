"""SQLite: sevimlilar va Telegram file_id keshi."""
import os
import sqlite3
from contextlib import closing
from pathlib import Path

DB_PATH = Path(os.getenv("DB_PATH", Path(__file__).parent / "data" / "music.db"))


def run(sql: str, args=()) -> list:
    with closing(sqlite3.connect(DB_PATH, timeout=10)) as con:
        con.row_factory = sqlite3.Row
        with con:
            return [dict(r) for r in con.execute(sql, args).fetchall()]


def init():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    run("""CREATE TABLE IF NOT EXISTS favorites(
        user_id INTEGER, video_id TEXT, title TEXT, channel TEXT, duration INTEGER,
        thumbnail TEXT, file_id TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(user_id, video_id))""")
    # sevimli bo'lmagan qo'shiqlarning file_id si ham saqlanishi uchun
    run("CREATE TABLE IF NOT EXISTS cache(q TEXT PRIMARY KEY, data TEXT, at INTEGER)")
    run("CREATE TABLE IF NOT EXISTS blocked(video_id TEXT PRIMARY KEY, at INTEGER)")
    run("CREATE TABLE IF NOT EXISTS files(video_id TEXT PRIMARY KEY, file_id TEXT)")


def list_favorites(user_id):
    return run("SELECT video_id AS id, title, channel, duration, thumbnail FROM favorites "
               "WHERE user_id=? ORDER BY created_at DESC, rowid DESC", (user_id,))


def add_favorite(user_id, video_id, title, channel, duration, thumbnail):
    run("INSERT OR IGNORE INTO favorites(user_id,video_id,title,channel,duration,thumbnail,file_id) "
        "VALUES(?,?,?,?,?,?,?)",
        (user_id, video_id, title, channel, duration, thumbnail, get_file_id(video_id)))


def delete_favorite(user_id, video_id):
    run("DELETE FROM favorites WHERE user_id=? AND video_id=?", (user_id, video_id))


def get_file_id(video_id):
    rows = run("SELECT file_id FROM files WHERE video_id=?", (video_id,))
    return rows[0]["file_id"] if rows else None


def set_file_id(video_id, file_id):
    if file_id:
        run("INSERT OR REPLACE INTO files VALUES(?,?)", (video_id, file_id))
    else:
        run("DELETE FROM files WHERE video_id=?", (video_id,))
    run("UPDATE favorites SET file_id=? WHERE video_id=?", (file_id, video_id))


def cache_get(q, ttl=7 * 86400):
    rows = run("SELECT data FROM cache WHERE q=? AND at > strftime('%s','now') - ?", (q, ttl))
    return rows[0]["data"] if rows else None


def cache_set(q, data):
    run("INSERT OR REPLACE INTO cache VALUES(?,?,strftime('%s','now'))", (q, data))


def block(video_id):
    run("INSERT OR REPLACE INTO blocked VALUES(?, strftime('%s','now'))", (video_id,))


def blocked_ids(ttl=7 * 86400) -> set:
    rows = run("SELECT video_id FROM blocked WHERE at > strftime('%s','now') - ?", (ttl,))
    return {r["video_id"] for r in rows}
