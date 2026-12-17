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
