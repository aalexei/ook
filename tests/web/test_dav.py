'''
WebDAV: Basic auth, PROPFIND listings, GET, PUT into Inbox and onto files, LOCK
'''
import base64
import re
import pytest
from ook.core import auth, spaces
from ook.dav import resources as dav
from ook.web import security


def basic(email, password):
    return {"Authorization": "Basic " + base64.b64encode(f"{email}:{password}".encode()).decode()}


@pytest.fixture
def dav_client(anon, alice):
    anon.headers.update(basic("alice@test", "secret"))
    return anon


def propfind(client, path, depth="1", body=b""):
    return client.request("PROPFIND", path, headers={"Depth": depth}, content=body)


def hrefs(xml):
    return re.findall(r"<href>(.*?)</href>", xml)


@pytest.mark.parametrize("headers", [
    {},
    basic("alice@test", "wrong"),
    basic("nobody@test", "secret"),
    {"Authorization": "Basic !!!notbase64"},
    {"Authorization": "Bearer abc"},
])
def test_auth_required(anon, alice, headers):
    r = anon.request("PROPFIND", "/dav/", headers={"Depth": "0", **headers})
    assert r.status_code == 401 and "Basic" in r.headers["www-authenticate"]


def test_disabled_and_changed_password(G, dav_client):
    assert propfind(dav_client, "/dav/", "0").status_code == 207
    auth.set_password(G, "alice@test", "new")
    assert propfind(dav_client, "/dav/", "0").status_code == 401    # cached check is invalidated
    dav_client.headers.update(basic("alice@test", "new"))
    auth.set_disabled(G, "alice@test", True)
    assert propfind(dav_client, "/dav/", "0").status_code == 401


def test_options(dav_client):
    r = dav_client.options("/dav/")
    assert r.headers["DAV"] == "1, 2" and "PROPFIND" in r.headers["Allow"]


def test_root_listing(dav_client):
    r = propfind(dav_client, "/dav/")
    assert r.status_code == 207
    assert set(hrefs(r.text)) >= {"/dav/", "/dav/Inbox/", "/dav/Groups/", "/dav/Spaces/", "/dav/Recent/"}
    assert propfind(dav_client, "/dav/", "infinity").status_code == 403


def test_group_and_file(G, dav_client, make_document, pdf):
    doc = make_document(title="Widgets", groups=["Reading"])
    fnode = doc.outN('n.kind = "File"').one
    listing = hrefs(propfind(dav_client, "/dav/Groups/Reading/").text)
    files = [h for h in listing if h.endswith(".pdf")]
    assert len(files) == 1 and doc["citekey"] in files[0]
    r = dav_client.get(files[0])
    assert r.status_code == 200 and r.content == G.filepath(fnode).read_bytes()
    assert propfind(dav_client, "/dav/Groups/Nope/").status_code == 404
    assert dav_client.get("/dav/Groups/Reading/._junk.pdf").status_code == 404

    # saving onto the file stores an annotated copy, which is then served
    assert dav_client.put(files[0], content=pdf("annotated")).status_code == 201
    assert dav_client.get(files[0]).content == pdf("annotated")
    assert G.filepath(fnode).read_bytes() != pdf("annotated")


def test_recent_and_spaces(G, dav_client, alice, make_document):
    doc = make_document()
    space = spaces.create_space(G, alice, "Plans")
    spaces.add_node(space, doc)
    assert any(h.endswith(".pdf") for h in hrefs(propfind(dav_client, "/dav/Recent/").text))
    assert "/dav/Spaces/Plans/" in hrefs(propfind(dav_client, "/dav/Spaces/").text)


def test_put_into_inbox(G, app_client, dav_client, monkeypatch, pdf):
    submitted = []
    monkeypatch.setattr(app_client.app.state.importer, "submit",
                        lambda path, name=None, owner=None: submitted.append((path, name, owner)))
    assert dav_client.put("/dav/Inbox/My Paper.pdf", content=pdf()).status_code == 201
    [(path, name, owner)] = submitted
    assert name == "My Paper.pdf" and owner == "alice@test"
    assert path.parent == G.inboxpath and path.name != "My Paper.pdf" and path.read_bytes() == pdf()
    # Finder metadata is accepted but not stored
    assert dav_client.put("/dav/Inbox/._My Paper.pdf", content=b"x").status_code == 201
    assert len(list(G.inboxpath.iterdir())) == 1
    assert dav_client.put("/dav/", content=b"x").status_code == 403


def test_lock_unlock(dav_client):
    body = b'<?xml version="1.0"?><D:lockinfo xmlns:D="DAV:"><D:lockscope><D:exclusive/></D:lockscope>' \
           b'<D:locktype><D:write/></D:locktype><D:owner><D:href>me&amp;co</D:href></D:owner></D:lockinfo>'
    r = dav_client.request("LOCK", "/dav/Recent/x.pdf", content=body)
    assert r.status_code == 200 and r.headers["Lock-Token"].startswith("<opaquelocktoken:")
    assert "<D:href>me&amp;co</D:href>" in r.text and "<D:exclusive/>" in r.text
    assert dav_client.request("UNLOCK", "/dav/Recent/x.pdf").status_code == 204
    assert dav_client.request("LOCK", "/dav/x", content=b"<not xml").status_code == 400


def test_dpath():
    p = dav.DPath("Groups/Reading/2020lov Widgets @ABCDE@.pdf")
    assert len(p) == 3 and p[0] == "Groups" and p.uid == "ABCDE" and p.ext == "pdf"
    assert dav.DPath("Groups").href == "/dav/Groups/"
    assert dav.DPath("Inbox/._x.pdf").dotfile


def test_propfind_specific_props(dav_client):
    body = b'<?xml version="1.0"?><D:propfind xmlns:D="DAV:"><D:prop><D:displayname/><D:quota/></D:prop></D:propfind>'
    r = propfind(dav_client, "/dav/", "0", body)
    assert "<displayname>dav</displayname>" in r.text and "404 Not Found" in r.text
