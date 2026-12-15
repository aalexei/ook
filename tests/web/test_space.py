'''
Space page, dialogs and JSON endpoints, including access control between users
'''
import json
import re
import pytest
from ook.core import images, spaces


def page_config(html):
    '''
    The JSON config the space page passes to space.js
    '''
    return json.loads(re.search(r'<script id="space-config" type="application/json">(.*?)</script>', html, re.S).group(1))


@pytest.fixture
def scratch(alice):
    return spaces.scratch_space(alice)


def test_scratch_page(client, scratch, make_document):
    doc = make_document()
    r = client.get("/space/", params={"uids": json.dumps([{"uid": doc["uid"], "x": 1, "y": 2}])})
    config = page_config(r.text)
    assert config["spaceuid"] == scratch["uid"]
    assert [e["data"]["id"] for e in config["elements"]] == [doc["uid"]]
    assert config["background"] is None


def test_fill_scratch_from_form(G, client, scratch, make_document):
    doc = make_document()
    r = client.post("/space/", data={"uids": json.dumps([{"uid": doc["uid"]}])}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/space/?layout"
    assert list(G.getuid(scratch["uid"])["nodes"]) == [doc["uid"]]


def test_named_space_page(G, client, alice):
    spaces.create_space(G, alice, "Plans")
    assert client.get("/space/Plans").status_code == 200
    assert client.get("/space/Nope").status_code == 404
    assert client.get("/space/scratch", follow_redirects=False).headers["location"] == "/space/"


def test_new_copy_rename_delete(G, client, alice, scratch):
    r = client.post(f"/x/space/{scratch['uid']}/name", data={"mode": "new", "name": "Plans"})
    assert r.headers["HX-Redirect"] == "/space/Plans"
    plans = spaces.space_by_name(alice, "Plans")

    r = client.post(f"/x/space/{plans['uid']}/name", data={"mode": "new", "name": "Plans"})
    assert r.status_code == 200 and "already exists" in r.text

    r = client.post(f"/x/space/{plans['uid']}/name", data={"mode": "rename", "name": "My plans"})
    assert r.headers["HX-Redirect"] == "/space/My%20plans"

    assert client.get(f"/x/space/{plans['uid']}/delete").status_code == 200
    assert client.delete(f"/x/space/{plans['uid']}").headers["HX-Redirect"] == "/space/"
    assert G.getuid(plans["uid"]) is None
    assert client.get(f"/x/space/{scratch['uid']}/delete").status_code == 400


def test_switch_dialog_lists_spaces(G, client, alice, scratch):
    spaces.create_space(G, alice, "Plans")
    text = client.get(f"/x/space/{scratch['uid']}/switch").text
    assert "Plans" in text and "Scratch" in text


def test_positions_hide_expand(G, client, scratch, make_document):
    doc = make_document(groups=["Reading"])
    spaces.add_node(scratch, doc)
    base = f"/x/space/{scratch['uid']}"
    r = client.post(f"{base}/positions", json={"nodes": [{"uid": doc["uid"], "x": 10, "y": 20}],
                                              "pan": {"x": 1, "y": 2}, "zoom": 1.5})
    assert r.status_code == 204
    space = G.getuid(scratch["uid"])
    assert space["nodes"][doc["uid"]]["pos"] == [10, 20] and space["zoom"] == 1.5

    added = client.post(f"{base}/expand/group/{doc['uid']}").json()
    assert {e["data"]["kind"] for e in added} == {"Group", "In"}
    assert client.post(f"{base}/expand/sideways/{doc['uid']}").status_code == 422
    assert client.post(f"{base}/expand/all/NOPE").status_code == 404

    assert client.post(f"{base}/hide", json={"items": [doc["uid"]]}).status_code == 204
    assert doc["uid"] not in G.getuid(scratch["uid"])["nodes"]


def test_boxes(G, client, scratch, make_document):
    doc = make_document()
    spaces.add_node(scratch, doc)
    base = f"/x/space/{scratch['uid']}"
    assert client.get(f"{base}/box").status_code == 200
    assert client.post(f"{base}/box", data={"name": " Key papers "}).headers["HX-Refresh"] == "true"
    boxuid, box = next(iter(G.getuid(scratch["uid"])["boxes"].items()))
    assert box["name"] == "Key papers"
    assert client.get(f"{base}/box/{boxuid}").status_code == 200
    assert client.get(f"{base}/box/NOPE").status_code == 404
    assert client.post(f"{base}/boxitem", json={"item": doc["uid"], "box": boxuid}).status_code == 204
    assert G.getuid(scratch["uid"])["nodes"][doc["uid"]]["box"] == boxuid
    client.delete(f"{base}/box/{boxuid}")
    assert G.getuid(scratch["uid"])["boxes"] == {}


def test_manage_items(G, client, scratch, make_document):
    doc = make_document(title="Entanglement of widgets")
    base = f"/x/space/{scratch['uid']}"
    assert client.get(f"{base}/manage").status_code == 200
    assert "Entanglement of widgets" in client.post(f"{base}/items", data={"query": "entangle"}).text
    assert "Entanglement of widgets" in client.post(f"{base}/items", data={}).text   # recent documents
    assert client.post(f"{base}/items/toggle", data={"uid": doc["uid"], "on": "1"}).status_code == 204
    assert "Entanglement of widgets" in client.post(f"{base}/items", data={"current": "1"}).text
    client.post(f"{base}/items/toggle", data={"uid": doc["uid"]})
    assert G.getuid(scratch["uid"])["nodes"] == {}
    assert client.post(f"{base}/items/toggle", data={"uid": "NOPE", "on": "1"}).status_code == 404


def test_detail_panel(client, scratch, make_document):
    doc = make_document(title="Entanglement of widgets")
    r = client.post(f"/x/space/{scratch['uid']}/detail", data={"selected": f"{doc['uid']},NOPE"})
    assert r.status_code == 200 and "Entanglement of widgets" in r.text


def test_background_url(G, client, scratch):
    base = f"/x/space/{scratch['uid']}"
    r = client.post(f"{base}/background", data={"choice": "url", "url": " https://example.org/a.png ",
                                                "scale": "500", "opacity": "-1"})
    assert r.headers["HX-Refresh"] == "true"
    space = G.getuid(scratch["uid"])
    assert space["bgurl"] == "https://example.org/a.png"
    assert space["bgscale"] == 100.0 and space["bgopacity"] == 0.0     # clamped
    assert page_config(client.get("/space/").text)["background"]["url"] == "https://example.org/a.png"
    client.post(f"{base}/background", data={"choice": "none"})
    assert "bgurl" not in G.getuid(scratch["uid"])


def test_background_image(G, client, alice, scratch, svg):
    image, _ = images.add_image(G, alice, "logo.svg", svg)
    base = f"/x/space/{scratch['uid']}"
    r = client.get(f"{base}/background")
    assert f'value="image:{image["uid"]}"' in r.text
    client.post(f"{base}/background", data={"choice": f"image:{image['uid']}", "scale": "2", "opacity": "0.5"})
    config = page_config(client.get("/space/").text)["background"]
    assert config == {"url": f"/x/images/{image['uid']}", "width": 400, "height": 250, "scale": 2.0, "opacity": 0.5}
    assert re.search(rf'value="image:{image["uid"]}"[^>]*\s+checked', client.get(f"{base}/background").text)


def test_other_users_space_is_hidden(G, client, bob_client, bob, scratch, make_document):
    doc = make_document()
    bobs = spaces.scratch_space(bob)
    base = f"/x/space/{scratch['uid']}"
    for method, path, kwargs in [
        ("get", f"{base}/name", {}),
        ("get", f"{base}/switch", {}),
        ("get", f"{base}/background", {}),
        ("post", f"{base}/hide", {"json": {"items": []}}),
        ("post", f"{base}/positions", {"json": {"nodes": []}}),
        ("post", f"{base}/items/toggle", {"data": {"uid": doc["uid"], "on": "1"}}),
        ("delete", base, {}),
    ]:
        assert getattr(bob_client, method)(path, **kwargs).status_code == 404, path
    assert G.getuid(scratch["uid"])["nodes"] == {}
    assert bob_client.get(f"/x/space/{bobs['uid']}/switch").status_code == 200


def test_cant_use_another_users_image(G, client, bob, scratch, png):
    image, _ = images.add_image(G, bob, "b.png", png())
    r = client.post(f"/x/space/{scratch['uid']}/background", data={"choice": f"image:{image['uid']}"})
    assert r.status_code == 404 and "bgimage" not in G.getuid(scratch["uid"])
