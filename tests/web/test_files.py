'''
Add dialog (uploads queued for import), file viewer, file download, annotated uploads
'''
import re
import threading
import time
import pytest
from ook.core import importer


@pytest.fixture
def release_import(monkeypatch):
    '''
    import_file stand-in that waits until the test sets the returned event
    '''
    release = threading.Event()
    def import_file(G, path):
        release.wait(10)
        return {"status": "new", "document": {"uid": "DOC1", "citekey": "2020abc", "title": "Imported"}}
    monkeypatch.setattr(importer, "import_file", import_file)
    yield release
    release.set()


def test_add_dialog(client):
    r = client.get("/x/add")
    assert 'hx-post="/x/add"' in r.text and 'type="file"' in r.text


def test_add_upload_queues_and_polls(G, client, bob_client, release_import, pdf):
    r = client.post("/x/add", files=[("files", ("Paper.PDF", pdf(), "application/pdf")),
                                     ("files", ("notes.txt", b"hi", "text/plain"))])
    assert "notes.txt" in r.text and "Not a PDF or DjVu" in r.text
    assert "every 1s" in r.text
    ids = re.search(r"ids=([0-9a-f,]+)", r.text).group(1)
    [waiting] = list(G.inboxpath.iterdir())
    assert waiting.suffix == ".pdf" and waiting.name != "Paper.PDF"
    release_import.set()
    deadline = time.monotonic() + 10
    while "hx-trigger" in (html := client.get("/x/add/jobs", params={"ids": ids}).text):
        assert time.monotonic() < deadline
        time.sleep(0.05)
    assert 'href="/node/DOC1"' in html
    # the file leaves INBOX just after the job reports done
    while list(G.inboxpath.iterdir()):
        assert time.monotonic() < deadline
        time.sleep(0.02)
    # another user can't see the job
    assert "DOC1" not in bob_client.get("/x/add/jobs", params={"ids": ids}).text


def test_view_document_and_file(G, client, make_document):
    doc = make_document()
    fnode = doc.outN('n.kind = "File"').one
    assert client.get(f"/view/{doc['uid']}").status_code == 200
    assert client.get(f"/view/{fnode['uid']}").status_code == 200
    person = doc.outN('n.kind = "Person"').one
    assert client.get(f"/view/{person['uid']}").status_code == 400
    assert client.get("/view/NOPE").status_code == 404


def test_download_file(G, client, make_document):
    doc = make_document()
    fnode = doc.outN('n.kind = "File"').one
    r = client.get(f"/file/{fnode['uid']}")
    assert r.status_code == 200 and r.content == G.filepath(fnode).read_bytes()


def test_annotated_upload(G, client, make_document, pdf):
    doc = make_document()
    fnode = doc.outN('n.kind = "File"').one
    original = G.filepath(fnode).read_bytes()
    r = client.post("/upload", data={"fuid": fnode["uid"]},
                    files={"uploadfile": ("x.pdf", pdf("annotated"), "application/pdf")})
    assert r.status_code == 201
    anode = fnode.outN('e.kind = "Annotated"').one
    assert G.filepath(anode).read_bytes() == pdf("annotated")
    assert G.filepath(fnode).read_bytes() == original
    assert not any(G.dbdirpath.rglob("ANNOTATE"))
