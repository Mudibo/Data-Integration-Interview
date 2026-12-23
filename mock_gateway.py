"""Mock tax-authority submission gateway for the Etaxfiler technical assessment.

Run locally with ``python mock_gateway.py`` (127.0.0.1:8099). On Render, set
``HOST=0.0.0.0`` and configure ``PORT`` to the service's listening port.

POST /v1/returns/batch
  Headers: Content-Type: application/json, Idempotency-Key: <string>
  Body:    {"records": [{"kra_pin": "A123456789B", "period": "2026-10", "paye": "15503.60"}]}

GET /v1/receipts/<receipt>
GET /health
"""

from __future__ import annotations

import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

PIN = re.compile(r"^[AP]\d{9}[A-Z]$")
PERIOD = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
STORE: dict[str, dict[str, Any]] = {}
RECEIPTS: dict[str, dict[str, Any]] = {}
SEEN_NEW = [0]
LOCK = threading.Lock()
FAILED_ONCE: set[str] = set()


class MockGatewayHandler(BaseHTTPRequestHandler):
    def _send(
        self,
        code: int,
        payload: dict[str, Any],
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send(200, {"status": "ok"})
            return

        match = re.fullmatch(r"/v1/receipts/(RCPT-\d+)", self.path)
        if match and match.group(1) in RECEIPTS:
            self._send(200, RECEIPTS[match.group(1)])
            return
        self._send(404, {"error": "not found"})

    def do_POST(self) -> None:
        if self.path != "/v1/returns/batch":
            self._send(404, {"error": "not found"})
            return

        idempotency_key = self.headers.get("Idempotency-Key")
        if not idempotency_key:
            self._send(400, {"error": "Idempotency-Key header required"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            self._send(400, {"error": "invalid JSON"})
            return

        records = body.get("records") if isinstance(body, dict) else None
        if not isinstance(records, list) or not records:
            self._send(422, {"error": "records must be a non-empty list"})
            return

        with LOCK:
            if idempotency_key in STORE:
                self._send(
                    200,
                    STORE[idempotency_key],
                    {"X-Idempotent-Replay": "true"},
                )
                return
            if idempotency_key not in FAILED_ONCE:
                SEEN_NEW[0] += 1
                request_number = SEEN_NEW[0]
                if request_number % 3 == 0:
                    FAILED_ONCE.add(idempotency_key)
                    self._send(503, {"error": "temporarily unavailable"})
                    return
                if request_number % 5 == 0:
                    FAILED_ONCE.add(idempotency_key)
                    self._send(
                        429,
                        {"error": "slow down"},
                        {"Retry-After": "1"},
                    )
                    return

            rejected: list[dict[str, Any]] = []
            accepted = 0
            for index, record in enumerate(records):
                try:
                    if not isinstance(record, dict):
                        raise ValueError("invalid record")
                    if not PIN.fullmatch(str(record.get("kra_pin", ""))):
                        raise ValueError("invalid kra_pin")
                    if not PERIOD.fullmatch(str(record.get("period", ""))):
                        raise ValueError("invalid period")
                    paye = float(record.get("paye"))
                    if paye < 0:
                        raise ValueError("paye must be >= 0")
                    accepted += 1
                except (TypeError, ValueError) as exc:
                    rejected.append({"index": index, "reason": str(exc) or "invalid paye"})

            receipt = f"RCPT-{len(RECEIPTS) + 1:05d}"
            result = {
                "accepted": accepted,
                "rejected": rejected,
                "receipt": receipt,
            }
            STORE[idempotency_key] = result
            RECEIPTS[receipt] = result

        self._send(200, result)

    def log_message(self, _format: str, *_args: object) -> None:
        return


def create_server() -> ThreadingHTTPServer:
    """Create the gateway server using local defaults or Render's settings."""
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8099"))
    return ThreadingHTTPServer((host, port), MockGatewayHandler)


def main() -> None:
    server = create_server()
    print(f"Mock gateway listening on http://{server.server_address[0]}:{server.server_address[1]}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
