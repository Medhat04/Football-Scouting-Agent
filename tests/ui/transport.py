"""Sync httpx transport backed by FastAPI TestClient for offline UI tests."""

from __future__ import annotations

import httpx
from fastapi.testclient import TestClient


class SyncTestTransport(httpx.BaseTransport):
    def __init__(self, app) -> None:
        self._client = TestClient(app)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        response = self._client.request(
            request.method,
            request.url.path,
            content=request.content or None,
            headers={key: value for key, value in request.headers.items() if key.lower() != "host"},
        )
        return httpx.Response(response.status_code, content=response.content, headers=dict(response.headers))
