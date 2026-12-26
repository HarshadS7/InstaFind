from __future__ import annotations

import http.client
import json
import threading

import pytest

from engine.api.mock import MockBackend
from engine.api.server import make_server

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


@pytest.fixture
def api():
    backend = MockBackend()
    server = make_server(backend, port=0)
    thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
    thread.start()
    port = server.server_address[1]

    def call(method, path, payload=None, headers=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        body = raw if raw is not None else (json.dumps(payload) if payload is not None else None)
        hdrs = {"Content-Type": "application/json", **(headers or {})}
        conn.request(method, path, body=body, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp, data

    call.backend = backend
    call.server = server
    yield call
    server.shutdown()
    server.server_close()


def test_binds_to_loopback_only(api):
    assert api.server.server_address[0] == "127.0.0.1"


def test_search_returns_contract_shape(api):
    resp, data = api("POST", "/search", {"query": "deadlock", "limit": 2})
    body = json.loads(data)
    assert resp.status == 200
    assert body["took_ms"] >= 0
    assert len(body["results"]) == 2
    first = body["results"][0]
    expected = {"path", "title", "score", "kind", "page", "chapter", "snippet", "highlight"}
    assert expected <= set(first)
    assert first["kind"] == "text"
    assert first["highlight"]["page_size"] == [595.0, 842.0]
    assert len(first["highlight"]["boxes"][0]) == 4


def test_search_accepts_scope(api):
    resp, _ = api(
        "POST", "/search", {"query": "x", "scope": {"folders": ["C:/a"], "exts": ["pdf"]}}
    )
    assert resp.status == 200


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"query": ""},
        {"query": "   "},
        {"query": 5},
        {"query": "x", "limit": 0},
        {"query": "x", "limit": 101},
        {"query": "x", "limit": True},
        {"query": "x", "scope": "everything"},
        {"query": "x", "scope": {"folders": "C:/a"}},
    ],
)
def test_search_rejects_bad_input(api, payload):
    resp, data = api("POST", "/search", payload)
    assert resp.status == 400
    assert "error" in json.loads(data)


def test_search_rejects_invalid_json(api):
    resp, _ = api("POST", "/search", raw="{nope")
    assert resp.status == 400


def test_status(api):
    resp, data = api("GET", "/status")
    body = json.loads(data)
    assert resp.status == 200
    assert body["files"] > 0 and body["pages"] > 0
    assert {"name", "done", "total"} == set(body["tiers"][0])


def test_settings_round_trip_and_partial_update(api):
    _, data = api("GET", "/settings")
    assert json.loads(data) == {"folders": [], "paused": False}
    _, data = api("POST", "/settings", {"folders": ["C:/Courses"]})
    assert json.loads(data) == {"folders": ["C:/Courses"], "paused": False}
    _, data = api("POST", "/settings", {"paused": True})
    assert json.loads(data) == {"folders": ["C:/Courses"], "paused": True}
    resp, _ = api("POST", "/settings", {"paused": "yes"})
    assert resp.status == 400


def test_open_pdf(api):
    resp, data = api("POST", "/open-pdf", {"path": "C:/a.pdf"})
    assert resp.status == 202 and json.loads(data) == {"queued": True}
    assert api.backend.opened == ["C:/a.pdf"]
    resp, _ = api("POST", "/open-pdf", {})
    assert resp.status == 400


def test_thumbnail(api):
    resp, data = api("GET", "/thumb/1")
    assert resp.status == 200
    assert resp.getheader("Content-Type") == "image/png"
    assert data.startswith(PNG_MAGIC)
    assert api("GET", "/thumb/abc")[0].status == 404
    assert api("GET", "/thumb/0")[0].status == 404


def test_unknown_route_and_wrong_method(api):
    assert api("GET", "/nope")[0].status == 404
    assert api("GET", "/search")[0].status == 405
    assert api("POST", "/status", {})[0].status == 405


def test_cors_allows_the_app_origin_only(api):
    origin = {"Origin": "http://localhost:1420"}
    resp, _ = api("OPTIONS", "/search", headers=origin)
    assert resp.status == 204
    assert resp.getheader("Access-Control-Allow-Origin") == "http://localhost:1420"
    resp, _ = api("GET", "/status", headers=origin)
    assert resp.getheader("Access-Control-Allow-Origin") == "http://localhost:1420"

    for evil in ({"Origin": "https://evil.example"},):
        assert api("OPTIONS", "/search", headers=evil)[0].status == 403
        resp, _ = api("POST", "/search", {"query": "x"}, headers=evil)
        assert resp.status == 403
        assert resp.getheader("Access-Control-Allow-Origin") is None


def test_rejects_foreign_host_header(api):
    resp, _ = api("GET", "/status", headers={"Host": "evil.example"})
    assert resp.status == 403
    resp, _ = api("GET", "/status", headers={"Host": "localhost:8765"})
    assert resp.status == 200


def test_mock_with_a_real_pdf_serves_it_and_honours_scope(tmp_path):
    from engine.api.mock import MockBackend
    from engine.contracts import ResultKind, Scope

    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    mock = MockBackend(pdf)

    results = mock.search("deadlock", Scope(paths=(pdf.as_posix(),)), 10)
    assert [r.kind for r in results] == [ResultKind.TEXT, ResultKind.FIGURE]
    assert {r.path for r in results} == {pdf.as_posix()}
    assert mock.resolve_file(pdf.as_posix()) == pdf
    assert mock.resolve_file("C:/elsewhere.pdf") is None


def test_engine_exits_when_stdin_closes():
    """The app keeps our stdin open; if it dies, the engine must not linger."""
    import subprocess
    import sys

    proc = subprocess.Popen(
        [sys.executable, "-m", "engine.api", "--mock", "--port", "0", "--exit-on-stdin-close"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        assert "http://127.0.0.1:" in proc.stdout.readline()
        assert proc.stdin is not None
        proc.stdin.close()
        assert proc.wait(timeout=10) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
