"""Thin HTTP client for the Streamlit UI; injectable transport for offline tests."""

from __future__ import annotations

import os
from typing import Any

import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8000"


class APIError(RuntimeError):
    """Raised when the API returns an error or cannot be reached."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class ScoutAPIClient:
    """Calls the scouting FastAPI endpoints; never computes numbers locally."""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.base_url = (base_url or os.getenv("SCOUTAI_API_URL") or DEFAULT_BASE_URL).rstrip("/")
        self._client = httpx.Client(base_url=self.base_url, transport=transport, timeout=timeout)

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        try:
            kwargs: dict[str, Any] = {"json": payload}
            if timeout is not None:
                kwargs["timeout"] = timeout
            response = self._client.request(method, path, **kwargs)
        except httpx.HTTPError as error:
            raise APIError(0, "connection_error", f"cannot reach {self.base_url}: {error}") from error
        try:
            body = response.json()
        except ValueError:
            raise APIError(response.status_code, "invalid_response", "API did not return JSON") from None
        if response.status_code >= 400:
            error = body.get("error", {}) if isinstance(body, dict) else {}
            raise APIError(
                response.status_code,
                str(error.get("code", "http_error")),
                str(error.get("message") or body.get("detail") or response.text),
            )
        return body

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health")

    def metadata(self) -> dict[str, Any]:
        return self._request("GET", "/metadata")

    def players(self, **filters: Any) -> dict[str, Any]:
        return self._request("POST", "/players", {key: value for key, value in filters.items() if value is not None})

    def rank(self, pool: str, role: str, top_n: int = 10) -> dict[str, Any]:
        return self._request("POST", "/rank", {"pool": pool, "role": role, "top_n": top_n})

    def compare(self, pool: str, player_ids: list[int], role: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"pool": pool, "player_ids": player_ids}
        if role is not None:
            payload["role"] = role
        return self._request("POST", "/compare", payload)

    def report(self, pool: str, role: str, top_n: int = 5) -> dict[str, Any]:
        return self._request("POST", "/report", {"pool": pool, "role": role, "top_n": top_n})

    def ask(self, question: str, *, offline: bool = False) -> dict[str, Any]:
        return self._request(
            "POST",
            "/ask",
            {"question": question, "offline": offline},
            timeout=None if offline else 60.0,
        )
