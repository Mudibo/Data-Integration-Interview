from __future__ import annotations

import json
import threading
from urllib.request import Request, urlopen

import mock_gateway


def test_gateway_uses_render_host_and_port_and_serves_health(monkeypatch) -> None:
    monkeypatch.setenv("HOST", "0.0.0.0")
    monkeypatch.setenv("PORT", "0")
    server = mock_gateway.create_server()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address

    try:
        assert host == "0.0.0.0"
        assert port != 0
        with urlopen(f"http://127.0.0.1:{port}/health") as response:
            assert response.status == 200
            assert json.loads(response.read()) == {"status": "ok"}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_gateway_accepts_batches_and_replays_idempotently(monkeypatch) -> None:
    monkeypatch.setattr(mock_gateway, "STORE", {})
    monkeypatch.setattr(mock_gateway, "RECEIPTS", {})
    monkeypatch.setattr(mock_gateway, "SEEN_NEW", [0])
    monkeypatch.setattr(mock_gateway, "FAILED_ONCE", set())
    monkeypatch.setenv("HOST", "127.0.0.1")
    monkeypatch.setenv("PORT", "0")
    server = mock_gateway.create_server()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    request_body = json.dumps(
        {
            "records": [
                {
                    "kra_pin": "A123456789B",
                    "period": "2026-10",
                    "paye": "15503.60",
                }
            ]
        }
    ).encode()
    url = f"http://{host}:{port}/v1/returns/batch"

    try:
        first_request = Request(
            url,
            data=request_body,
            headers={
                "Content-Type": "application/json",
                "Idempotency-Key": "test-batch",
            },
        )
        with urlopen(first_request) as response:
            first_result = json.loads(response.read())
            assert response.status == 200

        replay_request = Request(
            url,
            data=request_body,
            headers={
                "Content-Type": "application/json",
                "Idempotency-Key": "test-batch",
            },
        )
        with urlopen(replay_request) as response:
            assert response.status == 200
            assert response.headers["X-Idempotent-Replay"] == "true"
            assert json.loads(response.read()) == first_result
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
