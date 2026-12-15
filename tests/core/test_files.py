'''
The file store: atomic writes, hashing, adding files, annotated copies and deletion
'''
import pytest
from ook.core import ook


def test_human_size():
    assert ook.humanSize(0) == "0 B"
    assert ook.humanSize(1536) == "1.5 KB"
    assert ook.humanSize(5 * 1024**3) == "5 GB"


def test_atomic_write_replaces_whole_file(tmp_path):
    target = tmp_path/"f.txt"
    ook.atomicWrite(target, "first")
    ook.atomicWrite(target, b"second")
    assert target.read_bytes() == b"second"
    assert [p.name for p in tmp_path.iterdir()] == ["f.txt"]


def test_atomic_write_keeps_symlink(tmp_path):
    real = tmp_path/"real.txt"
    real.write_text("old")
    link = tmp_path/"link.txt"
    link.symlink_to(real)
    ook.atomicWrite(link, "new")
    assert link.is_symlink() and real.read_text() == "new"


def test_atomic_write_failure_leaves_original(tmp_path, monkeypatch):
    target = tmp_path/"f.txt"
    target.write_text("original")
    def fail(*args):
        raise OSError("disk full")
    monkeypatch.setattr(ook.os, "replace", fail)
    with pytest.raises(OSError):
        ook.atomicWrite(target, "new")
    assert target.read_text() == "original"
    assert [p.name for p in tmp_path.iterdir()] == ["f.txt"]


def test_atomic_copy(tmp_path):
    source = tmp_path/"a.bin"
    source.write_bytes(b"abc")
    ook.atomicCopy(source, tmp_path/"b.bin")
    assert (tmp_path/"b.bin").read_bytes() == b"abc"


def test_hash_file(tmp_path):
    a, b = tmp_path/"a", tmp_path/"b"
    a.write_bytes(b"x" * 2_000_000)
    b.write_bytes(b"x" * 2_000_000)
    assert ook.hashFile(a) == ook.hashFile(b)
    assert len(ook.hashFile(a)) == 32
    b.write_bytes(b"y")
    assert ook.hashFile(a) != ook.hashFile(b)


def test_add_file_dedups(G, tmp_path, pdf):
    source = tmp_path/"Paper.PDF"
    source.write_bytes(pdf("one"))
    first = ook.addFile(G, source)
    assert first["status"] == "ok"
    fnode = first["node"]
    assert fnode["ext"] == ".pdf" and fnode["mime_type"] == "application/pdf"
    assert fnode["size"] == source.stat().st_size
    assert G.filepath(fnode).read_bytes() == source.read_bytes()
    again = ook.addFile(G, source)
    assert again["status"] == "exists" and again["node"]["uid"] == fnode["uid"]
    dup = ook.addFile(G, source, allow_duplicates=True)
    assert dup["status"] == "ok" and dup["node"]["uid"] != fnode["uid"]
    assert ook.addFile(G, tmp_path/"missing.pdf")["status"] == "error"


def test_save_annotated_never_changes_original(G, make_document, pdf):
    doc = make_document()
    fnode = doc.outN('n.kind = "File"').one
    original = G.filepath(fnode).read_bytes()

    anode = ook.saveAnnotated(fnode, pdf("annotated v1"))
    assert anode["uid"] != fnode["uid"]
    assert G.filepath(fnode).read_bytes() == original
    assert G.filepath(anode).read_bytes() == pdf("annotated v1")
    assert ook.getAnnotatedOrMain(doc)["uid"] == anode["uid"]
    assert ook.getAnnotatedOrSelf(fnode)["uid"] == anode["uid"]
    assert ook.getDocumentFromNode(anode)["uid"] == doc["uid"]

    # saving again (via the original or the copy) updates the same copy
    assert ook.saveAnnotated(fnode, pdf("v2"))["uid"] == anode["uid"]
    assert ook.saveAnnotated(G.getuid(anode["uid"]), pdf("v3"))["uid"] == anode["uid"]
    assert G.filepath(anode).read_bytes() == pdf("v3")
    assert G.getuid(anode["uid"])["blake2b"] == ook.hashFile(G.filepath(anode))
    assert G.getuid(doc["uid"])["var_file"] == {"uid": anode["uid"], "annotated": True, "pages": 0}


def test_delete_document_removes_files(G, make_document, pdf):
    doc = make_document(groups=["Reading"])
    fnode = doc.outN('n.kind = "File"').one
    anode = ook.saveAnnotated(fnode, pdf("notes"))
    folders = [G.filepath(n).parent for n in (fnode, anode)]
    person = doc.outN('n.kind = "Person"').one

    actions = ook.deleteActions(doc)
    assert {a.cmd for a in actions} >= {"deletenode", "deletefile", "updatevar"}
    ook.doDeleteActions(actions)

    for uid in (doc["uid"], fnode["uid"], anode["uid"]):
        assert G.getuid(uid) is None
    for folder in folders:
        assert not folder.exists() and (G.trashpath/folder.name).exists()
    # people stay, with updated counts
    assert G.getuid(person["uid"])["var_doc_count"] == 0
    assert G.fetch('(n:Group)', COUNT=True) == 1


def test_delete_document_updates_group_count(G, make_document):
    doc = make_document(groups=["Reading"])
    make_document(title="Other", groups=["Reading"])
    group = G.fetch('(n:Group)').one
    ook.updatePostEdit(group)
    assert G.getuid(group["uid"])["var_doc_count"] == 2
    ook.doDeleteActions(ook.deleteActions(doc))
    assert G.getuid(group["uid"])["var_doc_count"] == 1


def test_delete_annotated_edge_keeps_original(G, make_document, pdf):
    doc = make_document()
    fnode = doc.outN('n.kind = "File"').one
    anode = ook.saveAnnotated(fnode, pdf("notes"))
    edge = fnode.outE('e.kind = "Annotated"').one
    ook.doDeleteActions(ook.deleteActions(edge))
    assert G.getuid(anode["uid"]) is None
    assert G.getuid(fnode["uid"]) is not None
    assert ook.getAnnotatedOrMain(doc)["uid"] == fnode["uid"]
