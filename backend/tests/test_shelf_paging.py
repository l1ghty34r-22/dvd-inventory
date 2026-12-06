"""Paging through a shelf by position (keyset), and searching it by part of a title."""

from datetime import UTC, datetime, timedelta

from app.database import get_db
from app.main import app
from app.models import InventoryItem


def add(client, headers, title, **extra):
    response = client.post("/api/inventory", json={"title": title, **extra}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def page(client, headers, **params):
    response = client.get("/api/inventory", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def all_pages(client, headers, **params):
    ids, after = [], None
    while True:
        body = page(client, headers, **params, **({"after": after} if after else {}))
        ids += [item["id"] for item in body["items"]]
        after = body["next_cursor"]
        if after is None:
            return ids, body["total"]


def set_added_at(item_id, when):
    db = next(app.dependency_overrides[get_db]())
    db.get(InventoryItem, item_id).added_at = when
    db.commit()
    db.close()


def test_pages_cover_the_shelf_newest_first_without_repeats(client, auth_headers):
    ids = [add(client, auth_headers, f"Film {n}") for n in range(7)]

    first = page(client, auth_headers, limit=3)
    assert first["total"] == 7
    assert [i["id"] for i in first["items"]] == ids[::-1][:3]
    assert first["next_cursor"]

    seen, total = all_pages(client, auth_headers, limit=3)
    assert seen == ids[::-1]
    assert total == 7


def test_discs_added_at_the_same_moment_are_not_skipped(client, auth_headers):
    ids = [add(client, auth_headers, f"Film {n}") for n in range(5)]
    same = datetime(2026, 1, 1, tzinfo=UTC)
    for item_id in ids:
        set_added_at(item_id, same)

    seen, _ = all_pages(client, auth_headers, limit=2)
    # Ties on the time fall back to the id, newest id first.
    assert seen == sorted(ids, reverse=True)


def test_a_disc_added_meanwhile_does_not_shift_the_next_page(client, auth_headers):
    ids = [add(client, auth_headers, f"Film {n}") for n in range(4)]
    first = page(client, auth_headers, limit=2)
    add(client, auth_headers, "Added while reading")  # goes on top, not into page two
    second = page(client, auth_headers, limit=2, after=first["next_cursor"])
    assert [i["id"] for i in second["items"]] == ids[::-1][2:4]


def test_last_page_has_no_cursor(client, auth_headers):
    add(client, auth_headers, "Only one")
    body = page(client, auth_headers, limit=5)
    assert len(body["items"]) == 1 and body["next_cursor"] is None


def test_older_discs_come_after_newer_ones(client, auth_headers):
    old = add(client, auth_headers, "Old")
    new = add(client, auth_headers, "New")
    set_added_at(old, datetime.now(UTC) - timedelta(days=400))
    assert [i["id"] for i in page(client, auth_headers)["items"]] == [new, old]


def test_a_broken_cursor_is_refused(client, auth_headers):
    for bad in ["not-a-cursor", "%%%", "bm9waXBl"]:
        response = client.get("/api/inventory", params={"after": bad}, headers=auth_headers)
        assert response.status_code == 422


def test_search_pages_too(client, auth_headers):
    for n in range(5):
        add(client, auth_headers, f"Matrix tape {n}")
        add(client, auth_headers, f"Other {n}")
    seen, total = all_pages(client, auth_headers, q="matrix", limit=2)
    assert total == 5 and len(seen) == 5


def test_search_matches_any_part_of_the_title(client, auth_headers):
    add(client, auth_headers, "The Matrix", tmdb_id=603)
    add(client, auth_headers, "Heat", tmdb_id=949)
    titles = [i["movie"]["title"] for i in page(client, auth_headers, q="ATRI")["items"]]
    assert titles == ["The Matrix"]


def test_search_treats_percent_and_underscore_as_text(client, auth_headers):
    add(client, auth_headers, "100% Wolf")
    add(client, auth_headers, "Snake_Eyes")
    add(client, auth_headers, "Snake Eyes")
    assert [i["movie"]["title"] for i in page(client, auth_headers, q="%")["items"]] == [
        "100% Wolf"
    ]
    assert [i["movie"]["title"] for i in page(client, auth_headers, q="e_E")["items"]] == [
        "Snake_Eyes"
    ]


def test_each_user_pages_only_their_own_shelf(client, auth_headers):
    from tests.conftest import register_and_login

    add(client, auth_headers, "Mine")
    other = register_and_login(client, "someone@example.com")
    assert page(client, other)["total"] == 0
