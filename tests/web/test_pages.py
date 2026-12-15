'''
Home, search (with pagination), node pages, rating
'''
import pytest
from ook.config import settings
from ook.core import images, spaces
from ook.web.pagination import make_page


def test_home_shows_stats(client, make_document):
    make_document()
    r = client.get("/")
    assert r.status_code == 200 and "Document" in r.text


def test_search_text(client, make_document):
    make_document(title="Entanglement of widgets")
    make_document(title="Classical gadgets")
    r = client.get("/search", params={"q": "entangle"})
    assert "Entanglement of widgets" in r.text and "Classical gadgets" not in r.text


def test_search_default_lists_documents(client, make_document):
    make_document(title="Entanglement of widgets")
    assert "Entanglement of widgets" in client.get("/search").text


def test_search_excludes_users_spaces_images(G, client, alice, png):
    spaces.create_space(G, alice, "Secret plans")
    image, _ = images.add_image(G, alice, "Holiday.png", png())
    for q in ("", "ki:Space", "ki:User", "ki:Image"):
        text = client.get("/search", params={"q": q}).text
        for hidden in (image["uid"], "Secret plans", "alice@test\n"):
            assert hidden not in text


def test_search_rating_filter(client, make_document):
    make_document(title="Loved", rating=5)
    make_document(title="Meh", rating=2)
    text = client.get("/search", params={"q": "ra:45"}).text
    assert "Loved" in text and "Meh" not in text


def test_search_bad_sort_reports_error(client):
    r = client.get("/search", params={"q": "so:sideways"})
    assert r.status_code == 200 and "Unknown sort order" in r.text


def test_search_pagination(client, make_document, monkeypatch):
    monkeypatch.setattr(settings, "page_size", 2)
    for i in range(5):
        make_document(title=f"Paper number {i}", attach_pdf=False)
    titles = lambda page: {f"Paper number {i}" for i in range(5) if f"Paper number {i}" in
                           client.get("/search", params={"q": "so:created ki:Document", "page": page}).text}
    pages = [titles(p) for p in (1, 2, 3)]
    assert [len(p) for p in pages] == [2, 2, 1]
    assert set().union(*pages) == {f"Paper number {i}" for i in range(5)}
    assert titles(99) == pages[2]     # clamped to the last page


def test_make_page():
    page = make_page(3, 51, size=10)
    assert (page.number, page.pages, page.offset, page.first, page.last) == (3, 6, 20, 21, 30)
    assert page.window() == [1, 2, 3, 4, 5, 6]
    assert make_page(10, 200, size=10).window() == [1, None, 8, 9, 10, 11, 12, None, 20]
    assert make_page(0, 0, size=10).number == 1


@pytest.mark.parametrize("kind", ["Document", "Person", "Group", "File"])
def test_node_pages(G, client, make_document, kind):
    doc = make_document(groups=["Reading"])
    node = doc if kind == "Document" else doc.outN(f'n.kind = "{kind}"').one
    r = client.get(f"/node/{node['uid']}")
    assert r.status_code == 200


def test_node_page_unknown(client):
    assert client.get("/node/NOPE").status_code == 404


def test_rating(G, client, make_document):
    doc = make_document()
    r = client.post("/x/rating", data={"uid": doc["uid"], "rating": "4"})
    assert r.status_code == 200 and G.getuid(doc["uid"])["rating"] == 4
    assert client.post("/x/rating", data={"uid": doc["uid"], "rating": "9"}).status_code == 400
    assert client.post("/x/rating", data={"uid": "NOPE", "rating": "1"}).status_code == 404
