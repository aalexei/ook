'''
Documents: citekeys, references, linking people/sources/groups, search index, BibTeX
'''
import pytest
from ook.core import bibtex, ook
from ook.tasks import files


@pytest.mark.parametrize("data,citekey", [
    ({"date": [2019], "author": [{"family": "Ölander"}], "startpage": "123"}, "2019ola123"),
    ({"date": [2021], "author": [{"family": "Lovelace"}], "preprintid": "2101.00042"}, "2021lov042"),
    ({"date": [2020], "author": [{"family": "Lovelace"}], "startpage": "7"}, "2020lov7"),
    ({"date": [1999], "editor": [{"family": "Smith"}], "title": "a Big book"}, "1999smiABB"),
    ({"title": "Untitled"}, "_______U"),
    ({}, "__________"),
    ({"citekeymanual": "mykey", "date": [2000]}, "mykey"),
])
def test_make_citekey(data, citekey):
    assert ook.makeCitekey(data) == citekey


def test_make_document_links_everything(G, make_document):
    doc = make_document(title="Widgets", authors=[("Ada", "Lovelace"), ("Charles", "Babbage")],
                        groups=["Reading", "Physics"], volume="12", startpage="345")
    assert [a["family"] for a in ook.getAuthorList(doc)] == ["Lovelace", "Babbage"]
    assert {g["name"] for g in doc.outN('n.kind = "Group"')} == {"Reading", "Physics"}
    ref = ook.formatReference(doc)
    assert ref["plain"] == "Physical Review A 12, 345 (2020)"
    assert doc["citekey"] == "2020lov345"


def test_people_and_sources_are_shared(G, make_document):
    a = make_document(title="One", authors=[("Ada", "Lovelace")])
    b = make_document(title="Two", authors=[("Ada", "Lovelace")])
    assert G.fetch("(n:Source)", COUNT=True) == 1
    person = a.outN('n.kind = "Person"').one
    assert b.outN('n.kind = "Person"').one["uid"] == person["uid"]
    ook.updatePostEdit(person)
    assert G.getuid(person["uid"])["var_doc_count"] == 2


def test_groups_link_and_delink(G, make_document):
    doc = make_document(groups=["A"])
    ook.linkOrCreateGroups(doc, ["A", "B"])
    assert sorted(g["name"] for g in doc.outN('n.kind = "Group"')) == ["A", "B"]
    assert G.fetch("(n:Group)", COUNT=True) == 2
    ook.delinkGroups(doc, ["A"])
    assert [g["name"] for g in doc.outN('n.kind = "Group"')] == ["B"]


def test_search_index(G, make_document):
    make_document(title="Entanglement of widgets", authors=[("Ada", "Lovelace")], groups=["Reading"])
    make_document(title="Classical gadgets", authors=[("Charles", "Babbage")])
    def search(q):
        return [n["title"] for n in G.fetch("(n:Document)", n_fts=q)]
    assert search("entangle") == ["Entanglement of widgets"]
    assert search("babbage") == ["Classical gadgets"]
    assert search("gr:Reading") == ["Entanglement of widgets"]
    ook.rebuildFTSCaches(G)
    assert search("gadget") == ["Classical gadgets"]


def test_document_from_citekey(G, make_document):
    doc = make_document()
    assert ook.getDocumentFromCitekey(G, doc["citekey"])["uid"] == doc["uid"]
    assert ook.getDocumentFromCitekey(G, "nope") is None


def test_bibtex_entry():
    entry = {"type": "article", "citekey": "2020lov345", "date": [2020], "title": "Widgets",
             "author": [{"given": ["Ada"], "family": "Lovelace"}], "source": {"name": "Phys. Rev. A"},
             "volume": "12", "startpage": "345"}
    bib = bibtex.toBibEntry(entry)
    assert bib.startswith("@ARTICLE{2020lov345,")
    for field in ("year = {2020}", "title = {Widgets}", "author = {Ada Lovelace}",
                  "journal = {Phys. Rev. A}", "pages = {345}", "volume = {12}"):
        assert field in bib


def test_parse_bibtex_entry():
    parsed = bibtex.parseBibTeXEntry("@article{key1,\n title = {A {T}itle},\n year = {2001},\n"
                                     " author = {Doe, Jane and Roe, Richard}\n}")
    assert parsed["class"] == "article" and parsed["bibkey"] == "key1"
    assert parsed["title"] == "A {T}itle" and parsed["year"] == "2001"
    assert parsed["author"] == [{"family": "Doe", "given": ["Jane"]}, {"family": "Roe", "given": ["Richard"]}]


def test_parse_bibtex_value_ending_in_braces():
    # Crossref's BibTeX (used by fetch_doi_meta) protects capitals like this
    parsed = bibtex.parseBibTeXEntry("@article{key1,\n title = {A {Title}},\n year = {2001}\n}")
    assert parsed["title"] == "A {Title}" and parsed["year"] == "2001"



def test_parse_bibtex_quoted_value_with_braces():
    parsed = bibtex.parseBibTeXEntry('@article{key1,\n title = "A {"} B",\n year = 1999,\n note = {x}\n}')
    assert parsed["title"] == 'A {"} B' and parsed["year"] == "1999" and parsed["note"] == "x"


def test_generate_bibfile(G, make_document, tmp_path):
    make_document(title="Widgets", startpage="001")
    make_document(title="Widgets again", startpage="001")     # same citekey: gets a/b suffixes
    make_document(title="No author", authors=[], year=0)       # ill-formed key: skipped
    bibpath = tmp_path/"all.bib"
    files.generate_bibfile(G, bibpath)
    text = bibpath.read_text()
    assert "{2020lov001a," in text and "{2020lov001b," in text
    assert "No author" not in text
    # unchanged library: the file isn't rewritten
    mtime = bibpath.stat().st_mtime_ns
    files.generate_bibfile(G, bibpath)
    assert bibpath.stat().st_mtime_ns == mtime


def test_generate_bibfile_missing_directory(G, make_document, tmp_path):
    make_document()
    files.generate_bibfile(G, tmp_path/"nope"/"all.bib")
    assert not (tmp_path/"nope").exists()
