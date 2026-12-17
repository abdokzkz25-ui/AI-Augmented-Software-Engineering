"""Recipe Box — starter app for Week 8.

A tiny FastAPI service for recipes and tags, with a static frontend. Use it as the
playground for concurrent multi-agent work and a generator-critic loop.

Run:
    pip install -r requirements.txt
    uvicorn main:app --reload
    # open http://localhost:8000/
Test:
    pytest
"""
import json
import re
import sqlite3
from contextlib import closing
from fractions import Fraction
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

BASE = Path(__file__).parent
DB_PATH = BASE / "recipes.db"

app = FastAPI(title="Recipe Box")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(get_db()) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS recipes (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT NOT NULL,
                ingredients TEXT NOT NULL,  -- JSON list of strings
                tags        TEXT NOT NULL   -- JSON list of strings
            )"""
        )
        conn.commit()


init_db()


class RecipeIn(BaseModel):
    title: str
    ingredients: list[str] = []
    tags: list[str] = []


def _row_to_recipe(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "ingredients": json.loads(row["ingredients"]),
        "tags": json.loads(row["tags"]),
    }


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")


@app.post("/recipes")
def create_recipe(recipe: RecipeIn):
    with closing(get_db()) as conn:
        cur = conn.execute(
            "INSERT INTO recipes (title, ingredients, tags) VALUES (?, ?, ?)",
            (recipe.title, json.dumps(recipe.ingredients), json.dumps(recipe.tags)),
        )
        conn.commit()
        rid = cur.lastrowid
    return {"id": rid, **recipe.model_dump()}


@app.get("/recipes")
def list_recipes(tag: str | None = None):
    with closing(get_db()) as conn:
        rows = conn.execute("SELECT * FROM recipes ORDER BY id").fetchall()
    recipes = [_row_to_recipe(r) for r in rows]
    if tag is not None:
        recipes = [r for r in recipes if tag in r["tags"]]
    return recipes


@app.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: int):
    with closing(get_db()) as conn:
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="unknown recipe")
    return _row_to_recipe(row)


# A leading "200", "1.5", "1/2" or "1 1/2". Ranges ("2-3 eggs") and numbers like
# "1,000" don't match, so they are never half-scaled. The digit cap keeps the
# result within float range.
_QUANTITY = re.compile(
    r"^\s*(\d{1,9}\s+\d{1,9}/\d{1,9}|\d{1,9}/\d{1,9}|\d{1,9}(?:\.\d{1,9})?)"
    r"(?![\d/.,]|\s*[-–]\s*\.?\d|\s+to\s+\d|\s+\d+/)"
)


def _scale_ingredient(item: str, factor: Fraction) -> str:
    """Multiply the leading quantity; return the item unchanged if it has none."""
    match = _QUANTITY.match(item)
    if match is None:
        return item
    try:
        quantity = sum(Fraction(part) for part in match[1].split())
    except ZeroDivisionError:
        return item
    value = float(quantity * factor)
    number = f"{value:.2f}".rstrip("0").rstrip(".")
    if number == "0" and value:
        number = f"{value:.2g}"  # don't round a small quantity away
    return number + item[match.end():]


@app.get("/recipes/{recipe_id}/scaled")
def scaled_recipe(recipe_id: int, factor: float = Query(gt=0, le=1000)):
    recipe = get_recipe(recipe_id)
    exact = Fraction(str(factor))
    recipe["ingredients"] = [_scale_ingredient(i, exact) for i in recipe["ingredients"]]
    return recipe


def _parse_ids(ids: str) -> list[int]:
    """Parse "1,2,3" into ints. Blank input means no recipes."""
    if not ids.strip():
        return []
    parts = [part.strip() for part in ids.split(",")]
    # The length cap keeps values inside SQLite's 64-bit integer range.
    if not all(p.isascii() and p.isdigit() and len(p) <= 18 for p in parts):
        raise HTTPException(status_code=422, detail="ids must be comma-separated integers")
    return [int(p) for p in parts]


@app.get("/shopping-list")
def shopping_list(ids: str):
    # A repeated id counts once: the list is de-duplicated, not summed.
    recipe_ids = list(dict.fromkeys(_parse_ids(ids)))
    merged: dict[str, str] = {}  # comparison key -> first spelling seen
    unknown: list[int] = []
    with closing(get_db()) as conn:
        for rid in recipe_ids:
            row = conn.execute("SELECT ingredients FROM recipes WHERE id = ?", (rid,)).fetchone()
            if row is None:
                unknown.append(rid)
                continue
            for item in json.loads(row["ingredients"]):
                name = " ".join(item.split())
                if name:
                    merged.setdefault(name.casefold(), name)
    if unknown:
        missing = ", ".join(map(str, unknown))
        raise HTTPException(status_code=404, detail=f"unknown recipe ids: {missing}")
    return {"ingredients": list(merged.values())}
