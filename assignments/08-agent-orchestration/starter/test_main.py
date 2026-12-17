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
