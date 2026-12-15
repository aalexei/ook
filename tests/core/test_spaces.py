'''
Spaces: scratch space rules, naming, content, boxes, backgrounds and cytoscape elements
'''
import pytest
from ook.core import spaces
from ook.core.exceptions import ResourceNotFoundException, ValidationException


@pytest.fixture
def user(make_user):
    return make_user("alice@test")


def test_exactly_one_scratch_space(G, user):
    scratch = spaces.scratch_space(user)
    assert spaces.is_scratch(scratch) and scratch["name"] == spaces.SCRATCH_NAME
    assert spaces.scratch_space(user)["uid"] == scratch["uid"]
    assert len(user.outN('n.kind = "Space"')) == 1


def test_legacy_and_duplicate_scratch_spaces_repaired(G, user):
    legacy = G.Node("Space", name="", nodes={}, edges={}, boxes={}).save()
    G.Edge(user, "Has", legacy).save()
    extra = G.Node("Space", name="Scratch", scratch=True, nodes={"x": {}}, edges={}, boxes={}).save()
    G.Edge(user, "Has", extra).save()
    scratch = spaces.scratch_space(user)
    assert scratch["uid"] == legacy["uid"]           # the oldest is kept
    renamed = G.getuid(extra["uid"])
    assert not spaces.is_scratch(renamed) and renamed["name"] == "Old Scratch"
    assert renamed["nodes"] == {"x": {}}             # nothing lost


def test_ensure_scratch_spaces(G, make_user):
    a, b = make_user("a@test"), make_user("b@test")
    spaces.ensure_scratch_spaces(G)
    for u in (a, b):
        assert [s["name"] for s in spaces.user_spaces(u)] == ["Scratch"]


@pytest.mark.parametrize("name,message", [
    ("  ", "must not be empty"),
    ("a/b", "must not contain"),
    ("scratch", "reserved"),
    ("Taken", "already exists"),
])
def test_space_name_validation(G, user, name, message):
    spaces.create_space(G, user, "Taken")
    with pytest.raises(ValidationException, match=message):
        spaces.create_space(G, user, name)


def test_create_copy_rename_delete(G, user, make_document):
    doc = make_document()
    scratch = spaces.scratch_space(user)
    spaces.set_items(G, scratch, [{"uid": doc["uid"], "x": 1, "y": 2}])
    copy = spaces.create_space(G, user, "Copy", copy_from=scratch)
    assert copy["nodes"][doc["uid"]]["pos"] == [1, 2]
    assert [s["name"] for s in spaces.user_spaces(user)] == ["Scratch", "Copy"]
    assert spaces.space_by_name(user, "Copy")["uid"] == copy["uid"]

    spaces.rename_space(G, user, copy, "Renamed")
    assert spaces.space_by_name(user, "Renamed")["uid"] == copy["uid"]
    with pytest.raises(ResourceNotFoundException):
        spaces.space_by_name(user, "Copy")

    spaces.delete_space(copy)
    assert G.getuid(copy["uid"]) is None
    with pytest.raises(ValidationException):
        spaces.delete_space(scratch)


def test_renaming_scratch_moves_contents(G, user, make_document):
    doc = make_document()
    scratch = spaces.scratch_space(user)
    spaces.set_items(G, scratch, [{"uid": doc["uid"]}])
    spaces.update_positions(scratch, [], pan={"x": 5, "y": 6}, zoom=2.0)
    spaces.set_background(scratch, url="https://example.org/bg.png", scale=2.0, opacity=0.5)

    new = spaces.rename_space(G, user, scratch, "Kept")
    assert doc["uid"] in new["nodes"] and new["zoom"] == 2.0 and new["bgurl"] == "https://example.org/bg.png"
    emptied = G.getuid(scratch["uid"])
    assert spaces.is_scratch(emptied) and emptied["nodes"] == {}
    assert "zoom" not in emptied and "bgurl" not in emptied


def test_owned_space(G, user, make_user):
    other = make_user("bob@test")
    mine = spaces.scratch_space(user)
    assert spaces.owned_space(G, user, mine["uid"])["uid"] == mine["uid"]
    for uid in (mine["uid"], user["uid"], "NOPE"):
        with pytest.raises(ResourceNotFoundException):
            spaces.owned_space(G, other, uid)


def test_items_hide_expand(G, user, make_document):
    doc = make_document(groups=["Reading"])
    space = spaces.scratch_space(user)
    spaces.add_node(space, doc)
    added = spaces.expand(space, doc, "group")
    group = doc.outN('n.kind = "Group"').one
    assert {e["data"]["id"] for e in added if e["group"] == "nodes"} == {group["uid"]}
    spaces.expand(space, doc, "all")
    assert len(space["nodes"]) == 5          # document, group, person, source, file
    spaces.hide_items(space, [doc["uid"]])
    space = G.getuid(space["uid"])
    assert doc["uid"] not in space["nodes"] and space["edges"] == {}


def test_boxes(G, user, make_document):
    doc = make_document()
    space = spaces.scratch_space(user)
    spaces.add_node(space, doc)
    box = spaces.save_box(space, "Important")
    spaces.set_node_box(space, doc["uid"], box)
    elements = spaces.elements(G, G.getuid(space["uid"]))
    node = next(e for e in elements if e["data"]["id"] == doc["uid"])
    assert node["data"]["parent"] == f"{box}-parent"
    spaces.save_box(space, "Renamed", "#000000", boxuid=box)
    assert G.getuid(space["uid"])["boxes"][box]["name"] == "Renamed"
    with pytest.raises(ResourceNotFoundException):
        spaces.set_node_box(space, doc["uid"], "nobox")
    spaces.delete_box(space, box)
    space = G.getuid(space["uid"])
    assert space["boxes"] == {} and "box" not in space["nodes"][doc["uid"]]


def test_background(G, user):
    space = spaces.scratch_space(user)
    spaces.set_background(space, url="https://example.org/a.png", scale=2.0, opacity=0.5)
    assert {k: space[k] for k in ("bgurl", "bgscale", "bgopacity")} == {
        "bgurl": "https://example.org/a.png", "bgscale": 2.0, "bgopacity": 0.5}
    spaces.set_background(space, image="IMG", url="ignored")
    assert space["bgimage"] == "IMG" and "bgurl" not in space
    spaces.set_background(space)
    assert not any(k in G.getuid(space["uid"]) for k in ("bgurl", "bgimage", "bgscale", "bgopacity"))


def test_elements_drop_deleted_items(G, user, make_document):
    keep, gone = make_document(title="Keep"), make_document(title="Gone")
    space = spaces.scratch_space(user)
    spaces.set_items(G, space, [{"uid": keep["uid"]}, {"uid": gone["uid"]}])
    gone.delete(disconnect=True)
    elements = spaces.elements(G, G.getuid(space["uid"]))
    assert [e["data"]["id"] for e in elements] == [keep["uid"]]
    assert list(G.getuid(space["uid"])["nodes"]) == [keep["uid"]]


def test_item_labels(make_document):
    doc = make_document(title="Line\nbreak", rating=2)
    assert spaces.item_label(doc) == f"★★\n{doc['citekey']}\nLinebreak"
    person = doc.outN('n.kind = "Person"').one
    assert spaces.item_label(person) == "Lovelace"
