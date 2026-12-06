"""Small SensorBio REST client: HTTP/2, org API key, pacing and retries.

Error messages name the endpoint and HTTP status only, never response bodies or
user IDs, so health data cannot leak into logs.
"""
import logging
import time
from collections.abc import Callable, Iterator
from datetime import date
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

import httpx

import configs

log = logging.getLogger(__name__)
# httpx/httpcore log full request URLs, which contain SensorBio user IDs. Silenced here so
# every entry point (CLI, server, tests) is covered, not just `python -m data_sync`.
for _noisy in ("httpx", "httpcore"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)

RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_ACTIVITY_PAGES = 50  # safety stop for pagination


class SensorBioError(RuntimeError):
    """A request failed. `status` is None for network errors."""

    def __init__(self, path: str, status: Optional[int]):
        self.path = path
        self.status = status
        super().__init__(f"SensorBio {path} failed (HTTP {status})")


class SensorBioClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = configs.SENSORBIO_API_BASE,
        min_interval_s: float = configs.SENSORBIO_MIN_REQUEST_INTERVAL_S,
        max_retries: int = 3,
        transport: Optional[httpx.BaseTransport] = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._http = httpx.Client(
            base_url=base_url,
            http2=True,
            timeout=30.0,
            transport=transport,
            headers={"Authorization": f"APIKey {api_key}", "Accept": "application/json"},
        )
        self._min_interval_s = min_interval_s
        self._max_retries = max_retries
        self._sleep = sleep
        self._last_request_at = 0.0

    @classmethod
    def from_configs(cls) -> "SensorBioClient":
        return cls(api_key=configs.require("SENSORBIO_ORG_API_KEY"))

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "SensorBioClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # --- core request ---------------------------------------------------------

    def _pace(self) -> None:
        wait = self._last_request_at + self._min_interval_s - time.monotonic()
        if wait > 0:
            self._sleep(wait)
        self._last_request_at = time.monotonic()

    def get(self, path: str, params: dict[str, Any]) -> Optional[dict[str, Any]]:
        """GET with retries. Returns parsed JSON, or None for 204 No Content."""
        status: Optional[int] = None
        for attempt in range(self._max_retries + 1):
            self._pace()
            try:
                resp = self._http.get(path, params=params)
            except (httpx.TimeoutException, httpx.NetworkError):
                status = None
            else:
                status = resp.status_code
                if status == 204:
                    return None
                if status < 400:
                    try:
                        return resp.json()
                    except ValueError:
                        raise SensorBioError(path, status) from None
                if status not in RETRY_STATUSES:
                    raise SensorBioError(path, status)
                retry_after = resp.headers.get("retry-after", "")
                if status == 429 and retry_after.replace(".", "", 1).isdigit():
                    self._sleep(float(retry_after))
            if attempt < self._max_retries:
                log.warning("SensorBio %s: retrying after HTTP %s", path, status)
                self._sleep(0.5 * 2**attempt)
        raise SensorBioError(path, status)

    # --- endpoints ------------------------------------------------------------

    def user_ids(self) -> list[str]:
        body = self.get("/v1/organizations/users/ids", {}) or {}
        return [str(x) for x in body.get("user_ids", [])]

    def user_names(self) -> dict[str, str]:
        """SensorBio user ID -> display name. Other profile fields are ignored on purpose."""
        names: dict[str, str] = {}
        page = 1
        while True:
            body = self.get("/v1/organizations/users", {"page": page, "items_per_page": 100}) or {}
            for user in body.get("users", []):
                names[str(user.get("id"))] = str(user.get("name") or "")
            pages = (body.get("pagination") or {}).get("available_pages") or 1
            if page >= pages:
                return names
            page += 1

    def scores(self, user_id: str, day: date) -> Optional[dict[str, Any]]:
        return self.get("/v1/scores", {"user_id": user_id, "date": day.isoformat()})

    def sleep(self, user_id: str, day: date) -> Optional[dict[str, Any]]:
        return self.get("/v1/sleep", {"user_id": user_id, "date": day.isoformat()})

    def steps(self, user_id: str, day: date) -> Optional[dict[str, Any]]:
        params = {"user_id": user_id, "date": day.isoformat(), "granularity": "day"}
        return self.get("/v1/step/details", params)

    def calories(self, user_id: str, day: date) -> Optional[dict[str, Any]]:
        params = {"user_id": user_id, "date": day.isoformat(), "granularity": "day"}
        return self.get("/v1/calorie/details", params)

    def activities(self, user_id: str, since_ms: int, until_ms: int) -> Iterator[dict[str, Any]]:
        """Activities with since_ms <= timestamp < until_ms (pages run oldest first)."""
        cursor = since_ms
        for _ in range(MAX_ACTIVITY_PAGES):
            params = {"user_id": user_id, "limit": 100, "last-timestamp": cursor}
            body = self.get("/v1/activities", params) or {}
            items = body.get("data") or []
            for item in items:
                ts = item.get("timestamp")
                if isinstance(ts, (int, float)) and since_ms <= ts < until_ms:
                    yield item
            next_cursor = _next_last_timestamp(body)
            last_ts = max((i.get("timestamp") or 0 for i in items), default=0)
            if not items or next_cursor is None or next_cursor <= cursor or last_ts >= until_ms:
                return
            cursor = next_cursor


def _next_last_timestamp(body: dict[str, Any]) -> Optional[int]:
    next_url = (body.get("links") or {}).get("next")
    if not isinstance(next_url, str):
        return None
    values = parse_qs(urlparse(next_url).query).get("last-timestamp")
    try:
        return int(values[0]) if values else None
    except ValueError:
        return None
