'''
Shared fixtures. Every test works on a fresh, empty library in its own temp directory.

The OOK_* settings are pointed at a throwaway directory before anything imports ook,
so no test can open a real library (e.g. from a .env file) or write to logs/.
'''
import atexit
import itertools
import os
import shutil
import struct
import tempfile
import zlib

_SANDBOX = tempfile.mkdtemp(prefix="ook-tests-")
atexit.register(shutil.rmtree, _SANDBOX, ignore_errors=True)
os.environ.update({
    "OOK_LIBRARY": os.path.join(_SANDBOX, "unused.ook"),
    "OOK_LOGFILE": os.path.join(_SANDBOX, "test.log"),
    "OOK_LOGLEVEL": "WARNING",
    "OOK_BACKGROUND_SECONDS": "0",
})

import bcrypt
import pytest
from ook.config import settings
from ook.core import auth, ook


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch):
    '''
    Settings a developer's .env might change that would alter behaviour under test
    '''
    for name, value in {"bibfile": None, "ssl_keyfile": None, "ssl_certfile": None,
                        "background_seconds": 0, "page_size": 25, "max_session_minutes": 60*24}.items():
        monkeypatch.setattr(settings, name, value)


@pytest.fixture(autouse=True)
def fast_bcrypt(monkeypatch):
    '''
    bcrypt's default cost takes ~0.25s per hash: use the minimum in tests
    '''
    gensalt = bcrypt.gensalt
    monkeypatch.setattr(auth.bcrypt, "gensalt", lambda rounds=4, prefix=b"2b": gensalt(4, prefix))


@pytest.fixture
def library(tmp_path):
    '''
    Path of an empty library directory (graph.db is created when it is opened)
    '''
    path = tmp_path/"test.ook"
    for sub in ("Files", "INBOX", "TRASH"):
        (path/sub).mkdir(parents=True)
    return path


@pytest.fixture
def G(library):
    graph = ook.OokGraph(str(library))
    yield graph
    graph.close()


@pytest.fixture
def make_user(G):
    def make(email="alice@test", name="Alice", password="secret"):
        return auth.add_user(G, email, name, password)
    return make


def pdf_bytes(text="hello"):
    '''
    A small valid one-page PDF; different text gives a different file
    '''
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


@pytest.fixture
def pdf():
    return pdf_bytes


def png_bytes(width=4, height=3, rgb=(200, 40, 40)):
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@pytest.fixture
def png():
    return png_bytes


SVG = (b'<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 250">'
       b'<rect width="400" height="250" fill="#3a3"/><script>alert(1)</script></svg>')


@pytest.fixture
def svg():
    return SVG


@pytest.fixture
def make_document(G, tmp_path):
    '''
    Build a Document directly in the graph, as an import would leave it (people, source,
    groups, attached PDF, caches and search index), without running the eeks.
    '''
    counter = itertools.count()

    def make(title="Quantum Widgets", year=2020, authors=(("Ada", "Lovelace"),), type="article",
             source="Physical Review A", groups=(), attach_pdf=True, **extra):
        i = next(counter)
        doc = G.Node("Document", type=type, title=title, date=[year],
                     author=[{"given": [given], "family": family} for given, family in authors], **extra)
        if source:
            doc["source"] = {"name": source}
        doc["citekey"] = ook.makeCitekey(doc)
        doc.save()
        ook.linkOrCreatePeople(doc)
        ook.linkOrCreateSource(doc)
        if groups:
            ook.linkOrCreateGroups(doc, list(groups))
        if attach_pdf:
            path = tmp_path/f"upload-{i}.pdf"
            path.write_bytes(pdf_bytes(f"{title} {i}"))
            fnode = ook.addFile(G, path)["node"]
            G.Edge(doc, "Attached", fnode, order=0).save()
            ook.updatePostEdit(fnode)
        ook.updatePostEdit(doc)
        return doc
    return make
