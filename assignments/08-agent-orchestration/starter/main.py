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
import unicodedata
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
    if not -(2**63) <= recipe_id < 2**63:  # SQLite can't bind larger integers
        raise HTTPException(status_code=404, detail="unknown recipe")
    with closing(get_db()) as conn:
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="unknown recipe")
    return _row_to_recipe(row)


# A leading "200", "1.5", ".5", "1/2", "1 / 2", "1 1/2", "½" or "1½".
_GLYPHS = "¼-¾⅐-⅞"  # single-character fractions
_SLASH = "[/⁄]"  # ASCII slash or U+2044 fraction slash
_NUMBER = (
    rf"\d{{1,9}}\s*[{_GLYPHS}]|[{_GLYPHS}]"
    rf"|(?:\d{{1,9}}\s+)?\d{{1,9}}\s*{_SLASH}\s*\d{{1,9}}"
    # The digit cap keeps results within float range.
    rf"|\d{{1,9}}(?:\.\d{{1,9}})?|\.\d{{1,9}}"
)
# A second amount means scaling only the first would be wrong.
_UNIT = (
    r"(?:(?:fl\.?\s*oz|fluid\s+ounces?|ounces?|oz|pounds?|lbs?|kg|mg|grams?|g|ml"
    r"|lit(?:er|re)s?|l|cups?|tablespoons?|tbsp|teaspoons?|tsp|pints?|quarts?)"
    r"(?![^\W\d_])\.?)"
)
_JOINER = r"(?:[-–—~+&]|(?<![^\W\d_])(?:to|or|and|plus)(?![^\W\d_]))"
_AMOUNT_START = rf"(?:\.?\d|[{_GLYPHS}]|an?\s+(?:half|quarter|third))"
# A whole word: it can't be split into shorter ones, which would let a long word
# or a long run of spaces take seconds or minutes to reject. For the same reason
# the patterns below never let two "\s*" meet.
_WORD = r"(?<![^\W\d_])[^\W\d_]+(?:-[^\W\d_]+)*(?![^\W\d_])\.?"
# "2-3", "2 or 3", "1 and 1/2", "1 cup, plus 2 tbsp", "2 fl oz to 3 fl oz"
_JOINED_AMOUNT = (
    rf"\s*(?:(?:{_UNIT}|{_WORD})\s*)?(?:,\s*)?{_JOINER}\s*{_AMOUNT_START}"
)
# "1 large egg plus 1 yolk". "plus" and "+" always add an amount, so they can be
# further away than "and" or "to", which also appear in ingredient names.
_ADDED_AMOUNT = (
    rf"\s*(?:{_WORD}\s*){{0,4}}(?:,\s*)?"
    rf"(?:\+|(?<![^\W\d_])plus(?![^\W\d_]))\s*{_AMOUNT_START}"
)
# "1 lb 2 oz", "200 g/7 oz", "200 g (7 oz)": known units on both, so that
# "200 g 70% chocolate" is still scaled.
_DUAL_AMOUNT = rf"\s*{_UNIT}\s*(?:[,/(]\s*)?(?:{_NUMBER})\s*{_UNIT}"
_QUANTITY = re.compile(
    rf"^\s*(?!0\d)({_NUMBER})"  # a redundant zero is a name: "00 flour"
    rf"(?![\d.,⁄/{_GLYPHS}]"  # the number continues: "1,000"
    rf"|\s*%|[-‐‑–][^\W\d_]"  # part of a name or size: "2% milk", "9-inch"
    rf"|\s+\d{{3}}(?!\d)"  # or is space-grouped: "1 000"
    rf"|\s*[{_GLYPHS}¹²³⁰-₉]|\s+\d+\s*{_SLASH}"  # an unparsed fraction follows
    rf"|{_JOINED_AMOUNT}|{_ADDED_AMOUNT}|{_DUAL_AMOUNT})",
    re.IGNORECASE,
)


def _parse_quantity(text: str) -> Fraction:
    """Sum the parts of a matched number, so "1 1/2" and "1½" are both 3/2."""
    # Close up "1 / 2". (re.sub with a leading "\s*" is slow on long space runs.)
    text = "/".join(side.strip() for side in re.split(_SLASH, text))
    total = Fraction(0)
    for part in re.findall(rf"[{_GLYPHS}]|[^\s{_GLYPHS}]+", text):
        if re.fullmatch(rf"[{_GLYPHS}]", part):
            total += Fraction(unicodedata.numeric(part)).limit_denominator(10)
        else:
            total += Fraction(part)
    return total


def _format_quantity(quantity: Fraction) -> str:
    """Render as a decimal with at most two places."""
    value = float(quantity)
    number = f"{value:.2f}".rstrip("0").rstrip(".")
    if number == "0" and value:
        number = f"{value:.2g}"  # don't round a small quantity away
    return number


def _scale_ingredient(item: str, factor: Fraction) -> str:
    """Multiply the leading quantity; return the item unchanged if unsure of it."""
    match = _QUANTITY.match(item)
    if match is None:
        return item
    try:
        quantity = _parse_quantity(match[1])
    except ZeroDivisionError:
        return item
    return _format_quantity(quantity * factor) + item[match.end():]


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
