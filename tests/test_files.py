from __future__ import annotations

import http.client
import threading

import pytest

from engine.api.files import Unsatisfiable, parse_range
from engine.api.real import RealBackend
from engine.api.server import make_server
from engine.store.db import Store
from engine.store.vectors import VectorIndex
from tests.fakes import HashingEmbedder
from tests.helpers import make_file

BODY = bytes(range(256)) * 40  # 10,240 bytes, every byte value appears


@pytest.mark.parametrize(
    ("header", "size", "expected"),
    [
        (None, 100, None),
        ("", 100, None),
        ("bytes=0-9", 100, (0, 9)),
        ("bytes=90-", 100, (90, 99)),
        ("bytes=90-500", 100, (90, 99)),
        ("bytes=-10", 100, (90, 99)),
        ("bytes=-500", 100, (0, 99)),
        ("bytes=0-0", 100, (0, 0)),
        ("bytes=0-1,5-6", 100, None),  # multi-range: send everything
        ("items=0-9", 100, None),
        ("bytes=-", 100, None),
    ],
)
def test_parse_range(header, size, expected):
    assert parse_range(header, size) == expected


@pytest.mark.parametrize("header", ["bytes=100-", "bytes=100-120", "bytes=9-5", "bytes=-0"])
def test_parse_range_unsatisfiable(header):
    with pytest.raises(Unsatisfiable):
        parse_range(header, 100)


@pytest.fixture
def served(tmp_path):
    pdf = tmp_path / "book.pdf"
    pdf.write_bytes(BODY)
    secret = tmp_path / "secret.txt"
    secret.write_text("not indexed")

    store = Store()
    store.upsert_file(make_file(pdf.as_posix()))
    backend = RealBackend(store, VectorIndex(dim=64), HashingEmbedder(64))
    server = make_server(backend, port=0)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    port = server.server_address[1]

    def get(path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", path, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp, data

    get.pdf = pdf
    get.secret = secret
    yield get
    server.shutdown()
    server.server_close()


def url(path):
    from urllib.parse import quote

    return "/file?path=" + quote(path.as_posix(), safe="")


def test_serves_whole_file(served):
    resp, data = served(url(served.pdf))
    assert resp.status == 200
    assert data == BODY
    assert resp.getheader("Content-Type") == "application/pdf"
    assert resp.getheader("Accept-Ranges") == "bytes"


def test_serves_byte_range(served):
    resp, data = served(url(served.pdf), {"Range": "bytes=256-511"})
    assert resp.status == 206
    assert data == BODY[256:512]
    assert resp.getheader("Content-Range") == f"bytes 256-511/{len(BODY)}"
    assert resp.getheader("Content-Length") == "256"


def test_serves_suffix_range(served):
    resp, data = served(url(served.pdf), {"Range": "bytes=-100"})
    assert (resp.status, data) == (206, BODY[-100:])


def test_range_past_the_end_is_416(served):
    resp, _ = served(url(served.pdf), {"Range": f"bytes={len(BODY)}-"})
    assert resp.status == 416
    assert resp.getheader("Content-Range") == f"bytes */{len(BODY)}"


def test_file_larger_than_one_chunk_streams_intact(tmp_path):
    big = bytes(range(256)) * 3000  # 768 KB, three chunks
    pdf = tmp_path / "big.pdf"
    pdf.write_bytes(big)
    store = Store()
    store.upsert_file(make_file(pdf.as_posix()))
    server = make_server(RealBackend(store, VectorIndex(dim=64), HashingEmbedder(64)), port=0)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    conn.request("GET", url(pdf))
    assert conn.getresponse().read() == big
    server.shutdown()
    server.server_close()


def test_unindexed_file_is_not_served(served):
    resp, _ = served(url(served.secret))
    assert resp.status == 404


def test_traversal_and_missing_params_are_404(served):
    assert served("/file")[0].status == 404
    assert served("/file?path=")[0].status == 404
    assert served("/file?path=/etc/passwd")[0].status == 404
    traversal = served.pdf.parent.as_posix() + "/../" + served.secret.name
    assert served("/file?path=" + traversal)[0].status == 404


def test_indexed_but_deleted_file_is_404(served):
    served.pdf.unlink()
    assert served(url(served.pdf))[0].status == 404


def test_cors_exposes_range_headers_to_the_app_only(served):
    resp, _ = served(url(served.pdf), {"Origin": "http://localhost:1420", "Range": "bytes=0-9"})
    assert resp.getheader("Access-Control-Allow-Origin") == "http://localhost:1420"
    assert "Content-Range" in resp.getheader("Access-Control-Expose-Headers")
    resp, _ = served(url(served.pdf), {"Origin": "https://evil.example"})
    assert resp.status == 403


def test_mock_backend_serves_nothing():
    from engine.api.mock import MockBackend

    assert MockBackend().resolve_file("C:/Courses/os/operating-systems.pdf") is None
