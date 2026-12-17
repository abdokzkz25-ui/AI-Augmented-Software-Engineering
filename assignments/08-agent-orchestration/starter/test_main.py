import time
from uuid import uuid4

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_create_and_get_recipe():
    r = client.post(
        "/recipes",
        json={"title": "Pancakes", "ingredients": ["flour", "milk"], "tags": ["breakfast"]},
    )
    assert r.status_code == 200
    rid = r.json()["id"]
    r2 = client.get(f"/recipes/{rid}")
    assert r2.status_code == 200
    assert r2.json()["title"] == "Pancakes"
    assert r2.json()["tags"] == ["breakfast"]


def test_list_recipes():
    client.post("/recipes", json={"title": "Toast"})
    r = client.get("/recipes")
    assert r.status_code == 200
    assert any(rec["title"] == "Toast" for rec in r.json())


def test_list_recipes_filtered_by_tag():
    def create(title, tags):
        return client.post("/recipes", json={"title": title, "tags": tags}).json()["id"]

    # Unique tags: the database persists between test runs.
    tag = f"tag-{uuid4().hex}"
    match = create("Omelette", ["quick", tag])
    other = create("Stew", ["dinner"])
    longer = create("Granola", [f"{tag}-extra"])

    r = client.get("/recipes", params={"tag": tag})
    assert r.status_code == 200
    assert [rec["id"] for rec in r.json()] == [match]

    all_ids = [rec["id"] for rec in client.get("/recipes").json()]
    assert {match, other, longer} <= set(all_ids)


def test_list_recipes_unknown_tag_is_empty():
    r = client.get("/recipes", params={"tag": f"tag-{uuid4().hex}"})
    assert r.status_code == 200
    assert r.json() == []


def test_unknown_recipe_404():
    r = client.get("/recipes/99999")
    assert r.status_code == 404


def _make(*ingredients):
    r = client.post("/recipes", json={"title": "List", "ingredients": list(ingredients)})
    return r.json()["id"]


def _shop(ids):
    return client.get("/shopping-list", params={"ids": ids})


def test_shopping_list_merges_and_dedupes_in_request_order():
    a = _make("Flour", "milk", "  ")
    b = _make("flour ", "2 eggs", "MILK")
    r = _shop(f"{a},{b}")
    assert r.status_code == 200
    assert r.json() == {"ingredients": ["Flour", "milk", "2 eggs"]}
    assert _shop(f"{b},{a}").json() == {"ingredients": ["flour", "2 eggs", "MILK"]}


def test_shopping_list_repeated_and_spaced_ids():
    a = _make("salt")
    r = _shop(f" {a} , {a}")
    assert r.status_code == 200
    assert r.json() == {"ingredients": ["salt"]}


def test_shopping_list_unknown_id_404():
    a = _make("salt")
    r = _shop(f"{a},99999,88888")
    assert r.status_code == 404
    assert r.json()["detail"] == "unknown recipe ids: 99999, 88888"


def test_shopping_list_malformed_ids_422():
    for ids in ["abc", "1,abc", "1.5", "-1", "+1", "1_0", "1,,2", "1,", ",", "9" * 19]:
        assert _shop(ids).status_code == 422, ids


def test_shopping_list_empty_ids():
    for ids in ["", "   "]:
        r = _shop(ids)
        assert r.status_code == 200
        assert r.json() == {"ingredients": []}


def test_shopping_list_missing_ids_422():
    assert client.get("/shopping-list").status_code == 422


def _scaled(rid, factor):
    return client.get(f"/recipes/{rid}/scaled", params={"factor": factor})


def test_scaled_recipe():
    rid = _make("200 g flour", "1.5 cups milk", "2 eggs", "100g sugar", "salt to taste")
    r = _scaled(rid, 2)
    assert r.status_code == 200
    assert r.json() == {
        "id": rid,
        "title": "List",
        "ingredients": ["400 g flour", "3 cups milk", "4 eggs", "200g sugar", "salt to taste"],
        "tags": [],
    }
    # The stored recipe is not modified.
    assert client.get(f"/recipes/{rid}").json()["ingredients"][0] == "200 g flour"


def test_scaled_fractions_and_rounding():
    rid = _make("1/2 tsp salt", "1 1/2 cups water", "1 egg", "0.01 g saffron")
    assert _scaled(rid, 0.25).json()["ingredients"] == [
        "0.12 tsp salt",
        "0.38 cups water",
        "0.25 egg",
        "0.0025 g saffron",
    ]


def test_scaled_leaves_ambiguous_quantities_unchanged():
    items = ["2-3 eggs", "2 to 3 apples", "1,000 g rice", "1/0 cup oil", "9" * 400 + " g x"]
    rid = _make(*items)
    r = _scaled(rid, 2)
    assert r.status_code == 200
    assert r.json()["ingredients"] == items


def test_scaled_invalid_factor_422():
    rid = _make("200 g flour")
    for factor in ["0", "-1", "abc", "nan", "inf", "1001"]:
        assert _scaled(rid, factor).status_code == 422, factor
    assert client.get(f"/recipes/{rid}/scaled").status_code == 422


def test_scaled_unknown_recipe_404():
    # An id no existing database will have reached.
    assert _scaled(10**18, 2).status_code == 404


def test_scaled_unicode_fractions():
    rid = _make("½ cup oil", "1½ cups milk", "1 ½ cups x", "1 1⁄2 cup y", "2⁄3 cup z", "⅓ cup w")
    assert _scaled(rid, 3).json()["ingredients"] == [
        "1.5 cup oil",
        "4.5 cups milk",
        "4.5 cups x",
        "4.5 cup y",
        "2 cup z",
        "1 cup w",
    ]


def test_scaled_leaves_compound_quantities_unchanged():
    items = [
        "1 and 1/2 cups",
        "1 & 1/2 cups",
        "2 and a half cups",
        "2 or 3 eggs",
        "2~3 eggs",
        "2 TO 3 eggs",
        "2—3 eggs",
        "1 cup plus 2 tbsp milk",
        "200 g - 300 g flour",
        "1 ¹⁄₂ cups",
    ]
    rid = _make(*items)
    assert _scaled(rid, 2).json()["ingredients"] == items


def test_scaled_words_resembling_joiners():
    rid = _make("2 oranges", "2 tomatoes", "3 floor 5 tiles", "1 can tomatoes and basil")
    assert _scaled(rid, 2).json()["ingredients"] == [
        "4 oranges",
        "4 tomatoes",
        "6 floor 5 tiles",
        "2 can tomatoes and basil",
    ]


def test_scaled_leaves_dual_amounts_unchanged():
    items = [
        "1 cup, plus 2 tbsp milk",
        "2 fl oz to 3 fl oz rum",
        "1 lb 2 oz beef",
        "200 g/7 oz flour",
        "200 g (7 oz) flour",
        "1 000 g flour",
        "1 large egg plus 1 yolk",
        "2 whole eggs + 2 yolks",
        "1 heaped cup plus 2 tbsp flour",
    ]
    rid = _make(*items)
    assert _scaled(rid, 2).json()["ingredients"] == items


def test_scaled_spaced_slash_leading_dot_and_single_amounts():
    rid = _make(
        ".5 cup oil",
        "1 / 2 cup milk",
        "1 1 ⁄ 2 cups water",
        "200 g 70% chocolate",
        "1 can (14 oz) tomatoes",
    )
    assert _scaled(rid, 2).json()["ingredients"] == [
        "1 cup oil",
        "1 cup milk",
        "3 cups water",
        "400 g 70% chocolate",
        "2 can (14 oz) tomatoes",
    ]


def test_scaled_leaves_numbers_in_names_unchanged():
    items = [
        "2% milk",
        "70 % dark chocolate",
        "100% maple syrup",
        "5-spice powder",
        "7-Up soda",
        "00 flour",
        "000 flour",
        "1-inch piece ginger",
        "9-inch pie crust",
        "1½-inch cinnamon stick",
    ]
    rid = _make(*items)
    assert _scaled(rid, 2).json()["ingredients"] == items


def test_scaled_quantities_near_name_rules():
    rid = _make("200 g 70% chocolate", "100g sugar", "0.5 cup oil", "0 g salt")
    assert _scaled(rid, 2).json()["ingredients"] == [
        "400 g 70% chocolate",
        "200g sugar",
        "1 cup oil",
        "0 g salt",
    ]


def test_scaled_long_ingredients_are_fast():
    n = 20_000
    gap = " " * n
    rid = _make(
        "1 " + "a" * n,
        "1 " + "a-" * n,
        "1 " + "a." * n,
        "1" + gap + "x",
        "1 cup" + gap + "x",
        "1 g," + gap + "x",
        "1 a" + gap + "b",
        "1" + gap + "½",
        "1" + gap + "/" + gap + "x",
    )
    start = time.perf_counter()
    r = _scaled(rid, 2)
    elapsed = time.perf_counter() - start
    assert r.status_code == 200
    assert r.json()["ingredients"][0] == "2 " + "a" * n
    assert r.json()["ingredients"][7] == "3"
    # Generous for a slow machine; the backtracking bug took far longer.
    assert elapsed < 5


def test_oversized_recipe_id_404():
    for rid in [10**30, -(10**30), 2**63]:
        assert client.get(f"/recipes/{rid}").status_code == 404, rid
        assert _scaled(rid, 2).status_code == 404, rid
