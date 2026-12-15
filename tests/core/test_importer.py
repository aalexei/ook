'''
The import queue. The real import runs the eeks (external tools, network metadata),
so import_file is replaced by a stand-in; only its error handling is tested directly.
'''
import time
import pytest
from ook.core import importer, ook


def wait_until(condition, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


def finished(*jobs):
    '''
    All jobs finished, files moved (job.done is already true while the file is being moved)
    '''
    return wait_until(lambda: all(j.finished is not None for j in jobs))


@pytest.fixture
def fake_import(monkeypatch):
    '''
    import_file stand-in: the outcome is chosen by the file name
    '''
    calls = []
    def import_file(G, path):
        calls.append(path.name)
        if "bad" in path.name:
            return {"status": "failed", "error": "No text"}
        status = "exists" if "old" in path.name else "new"
        return {"status": status, "document": {"uid": "D" + path.stem, "citekey": "k", "title": "T"}}
    monkeypatch.setattr(importer, "import_file", import_file)
    return calls


@pytest.fixture
def queue(G, fake_import):
    q = importer.ImportQueue(G)
    yield q
    q.stop()


@pytest.mark.parametrize("name,ok", [("a.pdf", True), ("B.DJVU", True), ("c.djv", True),
                                     ("notes.txt", False), (".hidden.pdf", False)])
def test_importable(name, ok):
    assert importer.importable(name) == ok


def test_jobs_imported_and_moved(G, queue, pdf):
    queue.start()
    paths = {}
    for name in ("new.pdf", "old.pdf", "bad.pdf"):
        paths[name] = G.inboxpath/name
        paths[name].write_bytes(pdf(name))
    jobs = [queue.submit(paths[n], name=f"My {n}", owner="alice@test") for n in paths]
    assert finished(*jobs)

    assert [j.status for j in jobs] == ["new", "exists", "failed"]
    assert jobs[0].document["uid"] == "Dnew"
    assert jobs[2].error == "No text"
    assert list(G.inboxpath.iterdir()) == []
    assert len(list(G.trashpath.iterdir())) == 2
    failed = G.failedpath/"My bad.pdf"
    assert failed.exists()
    assert (G.failedpath/"My bad.pdf.error.txt").read_text() == "My bad.pdf\nNo text\n"


def test_jobs_visible_to_owner_only(G, queue, pdf):
    path = G.inboxpath/"new.pdf"
    path.write_bytes(pdf())
    job = queue.submit(path, owner="alice@test")
    assert queue.jobs([job.id], owner="alice@test") == [job]
    assert queue.jobs([job.id], owner="bob@test") == []
    assert queue.jobs(["unknown"], owner="alice@test") == []


def test_scan_inbox_queues_each_file_once(G, queue, fake_import, pdf):
    (G.inboxpath/"new1.pdf").write_bytes(pdf("1"))
    (G.inboxpath/"notes.txt").write_text("skip me")
    (G.inboxpath/".partial.pdf").write_bytes(pdf("2"))
    first = queue.scan_inbox()
    assert [j.name for j in first] == ["new1.pdf"]
    assert queue.scan_inbox() == []           # still queued
    queue.start()                             # start() scans too
    assert finished(first[0])
    assert fake_import == ["new1.pdf"]
    assert sorted(p.name for p in G.inboxpath.iterdir()) == [".partial.pdf", "notes.txt"]


def test_failed_names_dont_collide(G, queue, pdf):
    queue.start()
    jobs = []
    for i in range(2):
        path = G.inboxpath/f"bad{i}.pdf"
        path.write_bytes(pdf(str(i)))
        jobs.append(queue.submit(path, name="bad.pdf"))
    assert finished(*jobs)
    assert sorted(p.name for p in G.failedpath.glob("*.pdf")) == ["bad (2).pdf", "bad.pdf"]


def test_missing_file_fails(G, queue):
    queue.start()
    job = queue.submit(G.inboxpath/"gone.pdf")
    assert finished(job)
    assert job.status == "failed" and "no longer" in job.error


def test_import_file_reports_errors(G, monkeypatch, tmp_path):
    def boom(G, path):
        raise RuntimeError("pdftotext missing")
    monkeypatch.setattr(ook, "addDocumentNodeFromFile", boom)
    assert importer.import_file(G, tmp_path/"x.pdf") == {"status": "failed", "error": "pdftotext missing"}
    monkeypatch.setattr(ook, "addDocumentNodeFromFile", lambda G, p: {"status": "error", "error": "bad file"})
    assert importer.import_file(G, tmp_path/"x.pdf") == {"status": "failed", "error": "bad file"}


def test_import_file_existing_document(G, make_document, monkeypatch, tmp_path):
    doc = make_document()
    monkeypatch.setattr(ook, "addDocumentNodeFromFile", lambda G, p: {"status": "exists", "document": doc})
    result = importer.import_file(G, tmp_path/"x.pdf")
    assert result == {"status": "exists", "document": {"uid": doc["uid"], "citekey": doc["citekey"], "title": doc["title"]}}
