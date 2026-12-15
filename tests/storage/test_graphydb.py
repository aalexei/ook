'''
graphydb: nodes, edges, queries, transactions, settings, full-text search and backup
'''
import threading
import apsw
import pytest
from ook.storage import graphydb


@pytest.fixture
def g(tmp_path):
    graph = graphydb.Graph(str(tmp_path/"g.db"))
    yield graph
    graph.close()


def test_node_save_and_getuid(g):
    n = g.Node("Thing", name="a", tags=["x", "y"], nested={"k": 1})
    n.save()
    got = g.getuid(n["uid"])
    assert got["kind"] == "Thing"
    assert got["name"] == "a" and got["tags"] == ["x", "y"] and got["nested"] == {"k": 1}
    assert got["ctime"] <= got["mtime"]
    assert g.exists(n["uid"])
    assert g.getuid("NOPE") is None


def test_edges_and_neighbours(g):
    a, b, c = (g.Node("Thing", name=x).save() for x in "abc")
    g.Edge(a, "Likes", b, weight=2).save()
    g.Edge(a, "Hates", c).save()
    assert {n["name"] for n in a.outN()} == {"b", "c"}
    assert [n["name"] for n in a.outN('e.kind = "Likes"')] == ["b"]
    assert b.inN().one["uid"] == a["uid"]
    edge = a.outE('e.kind = "Likes"').one
    assert edge["weight"] == 2 and edge.start["uid"] == a["uid"] and edge.end["uid"] == b["uid"]
    assert a.bothE(COUNT=True) == 2


def test_fetch_where_order_limit_count(g):
    for i in range(5):
        g.Node("Num", value=i).save()
    g.Node("Other", value=99).save()
    assert g.fetch("(n:Num)", COUNT=True) == 5
    got = g.fetch("(n:Num)", WHERE="n.data.value >= :v", v=2, ORDER="n.data.value DESC", LIMIT=2)
    assert [n["value"] for n in got] == [4, 3]
    page2 = g.fetch("(n:Num)", ORDER="n.data.value", LIMIT=2, OFFSET=2)
    assert [n["value"] for n in page2] == [2, 3]


def test_fetch_chain(g):
    doc = g.Node("Document", title="T").save()
    for order, family in enumerate(["Curie", "Bohr"]):
        g.Edge(doc, "Author", g.Node("Person", family=family).save(), order=order).save()
    people = g.fetch("(d:Document) -(e:Author)> [p:Person]", ORDER="e.data.order")
    assert [p["family"] for p in people] == ["Curie", "Bohr"]


def test_update_and_mtime(g):
    n = g.Node("Thing", name="a").save()
    first = g.getuid(n["uid"])["mtime"]
    n["name"] = "b"
    n.save()
    got = g.getuid(n["uid"])
    assert got["name"] == "b" and got["mtime"] >= first


def test_delete_connected_node_needs_disconnect(g):
    a, b = g.Node("Thing").save(), g.Node("Thing").save()
    edge = g.Edge(a, "Link", b).save()
    with pytest.raises(graphydb.GraphyDBException):
        a.delete()
    a.delete(disconnect=True)
    assert g.getuid(a["uid"]) is None and g.getuid(edge["uid"]) is None
    assert g.getuid(b["uid"]) is not None


def test_transaction_commits_and_rolls_back(g):
    with g.transaction():
        kept = g.Node("Thing", name="kept").save()
    with pytest.raises(RuntimeError):
        with g.transaction():
            g.Node("Thing", name="lost").save()
            raise RuntimeError("boom")
    names = {n["name"] for n in g.fetch("(n:Thing)")}
    assert names == {"kept"}
    assert g.getuid(kept["uid"]) is not None


def test_nested_transaction_is_a_savepoint(g):
    with g.transaction():
        g.Node("Thing", name="outer").save()
        with pytest.raises(ValueError):
            with g.transaction():
                g.Node("Thing", name="inner").save()
                raise ValueError
    assert {n["name"] for n in g.fetch("(n:Thing)")} == {"outer"}


def test_other_threads_see_committed_writes(g):
    g.Node("Thing", name="main").save()
    seen = []
    def worker():
        seen.append(g.fetch("(n:Thing)", COUNT=True))
        with g.transaction():
            g.Node("Thing", name="thread").save()
    t = threading.Thread(target=worker)
    t.start()
    t.join()
    assert seen == [1]
    assert g.fetch("(n:Thing)", COUNT=True) == 2


def test_settings(g):
    with pytest.raises(KeyError):
        g.getsetting("missing")
    g.savesetting("prefs", {"theme": "dark", "n": [1, 2]})
    assert g.getsetting("prefs") == {"theme": "dark", "n": [1, 2]}
    g.savesetting("prefs", 3)
    assert g.getsetting("prefs") == 3


def test_uid_prefix(g):
    n = g.Node("Thing").save()
    prefix = g.uidprefix(n["uid"])
    assert n["uid"].startswith(prefix) and len(prefix) >= 5
    assert [x["uid"] for x in g.getuidprefix(prefix)] == [n["uid"]]


def test_fts(tmp_path):
    class FTSGraph(graphydb.Graph):
        FTSnodefields = ["ti"]
    g = FTSGraph(str(tmp_path/"fts.db"))
    a = g.Node("Doc", title="Entanglement witnesses").save()
    b = g.Node("Doc", title="Classical optics").save()
    a.updatefts(ti=a["title"])
    b.updatefts(ti=b["title"])
    assert [n["uid"] for n in g.fetch("(n)", n_fts="entangle")] == [a["uid"]]
    assert g.fetch("(n)", n_fts="optic", COUNT=True) == 1
    g.close()


def test_backup(g, tmp_path):
    g.Node("Thing", name="saved").save()
    result = g.backup(tmp_path/"backups"/"copy.db")
    assert result["check"] == "ok" and result["bytes"] > 0
    copy = graphydb.Graph(result["path"])
    assert [n["name"] for n in copy.fetch("(n:Thing)")] == ["saved"]
    copy.close()
    with pytest.raises(FileExistsError):
        g.backup(tmp_path/"backups"/"copy.db")
    g.backup(tmp_path/"backups"/"copy.db", overwrite=True)
    assert not list((tmp_path/"backups").glob(".*partial*"))


def test_uses_wal(g):
    assert g.connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"

