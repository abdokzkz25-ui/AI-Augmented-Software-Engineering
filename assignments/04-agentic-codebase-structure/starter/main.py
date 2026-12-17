"""Link Shortener — starter app for Week 5.

A deliberately tiny FastAPI service you will make *agent-native*. Run it, read it,
then use your coding agent (Antigravity by default) plus the tasks in docs/TASKS.md.

Run:
    pip install -r requirements.txt
    uvicorn main:app --reload
Test:
    pytest
"""
import re
import sqlite3
import string
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

DB_PATH = Path(__file__).parent / "links.db"
ALPHABET = string.ascii_letters + string.digits
ALIAS_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,32}")
# FastAPI serves these paths itself, so GET /{code} would never see them.
RESERVED_ALIASES = {"docs", "redoc"}

app = FastAPI(title="Link Shortener")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(get_db()) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS links (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE,
                url  TEXT NOT NULL
            )"""
        )
        conn.commit()


init_db()


def encode(n: int) -> str:
    """Base62-encode a row id into a short code."""
    base = len(ALPHABET)
    if n == 0:
        return ALPHABET[0]
    chars = []
    while n > 0:
        n, r = divmod(n, base)
        chars.append(ALPHABET[r])
    return "".join(reversed(chars))


class ShortenRequest(BaseModel):
    url: str
    alias: str | None = None


@app.post("/shorten")
def shorten(req: ShortenRequest):
    if not req.url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="url must start with http:// or https://")
    if req.alias is not None:
        if not ALIAS_PATTERN.fullmatch(req.alias):
            raise HTTPException(status_code=400, detail="alias must be 1-32 characters of A-Z, a-z, 0-9, _ or -")
        if req.alias in RESERVED_ALIASES:
            raise HTTPException(status_code=409, detail="alias is reserved")
    with closing(get_db()) as conn:
        if req.alias is not None:
            try:
                conn.execute("INSERT INTO links (code, url) VALUES (?, ?)", (req.alias, req.url))
            except sqlite3.IntegrityError:
                raise HTTPException(status_code=409, detail="alias is already taken")
            code = req.alias
        else:
            code = insert_generated(conn, req.url)
        conn.commit()
    return {"code": code, "short_url": f"/{code}"}


def insert_generated(conn: sqlite3.Connection, url: str) -> str:
    """Store a URL under the next generated code that no alias has claimed."""
    while True:
        row_id = conn.execute("INSERT INTO links (url) VALUES (?)", (url,)).lastrowid
        code = encode(row_id)
        try:
            conn.execute("UPDATE links SET code = ? WHERE id = ?", (code, row_id))
            return code
        except sqlite3.IntegrityError:
            # AUTOINCREMENT never reuses a deleted id, so the next insert moves on.
            conn.execute("DELETE FROM links WHERE id = ?", (row_id,))


@app.get("/{code}")
def redirect(code: str):
    with closing(get_db()) as conn:
        row = conn.execute("SELECT url FROM links WHERE code = ?", (code,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="unknown code")
    return RedirectResponse(url=row["url"], status_code=307)
