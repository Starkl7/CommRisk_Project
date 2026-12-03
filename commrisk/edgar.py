"""Rate-limited SEC EDGAR client: User-Agent on every request, rate limit, retries, on-disk cache.

Cache hits never touch the network and never count against the rate limit.
"""
import hashlib
import json
import os
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from . import config

ALLOWED_HOSTS = {"www.sec.gov", "data.sec.gov"}


class EdgarClient:
    def __init__(self, cache_dir: Path | None = None, max_per_sec: float | None = None):
        self.cache_dir = Path(cache_dir) if cache_dir else config.RAW_DIR / "http"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_interval = 1.0 / (max_per_sec or config.MAX_REQUESTS_PER_SEC)
        self._lock = threading.Lock()
        self._last = 0.0
        self.network_calls = 0
        self.session = requests.Session()
        self.session.headers["User-Agent"] = config.user_agent()
        self.session.headers["Accept-Encoding"] = "gzip, deflate"
        retry = Retry(
            total=5,
            backoff_factor=1.0,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET",),
            respect_retry_after_header=True,
        )
        self.session.mount("https://", HTTPAdapter(max_retries=retry))

    def _cache_path(self, url: str) -> Path:
        key = hashlib.sha256(url.encode()).hexdigest()[:40]
        return self.cache_dir / key[:2] / key

    def _throttle(self) -> None:
        # Reserve the next send slot under the lock, sleep outside it.
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._last + self.min_interval)
            self._last = slot
            self.network_calls += 1
        delay = slot - time.monotonic()
        if delay > 0:
            time.sleep(delay)

    def get_bytes(self, url: str, refresh: bool = False) -> bytes:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.netloc not in ALLOWED_HOSTS:
            raise ValueError(f"Refusing non-SEC or non-https URL: {url}")
        path = self._cache_path(url)
        if path.exists() and not refresh:
            return path.read_bytes()
        self._throttle()
        resp = self.session.get(url, timeout=30)
        resp.raise_for_status()
        head = resp.content[:2000].lower()
        if b"request rate threshold" in head or b"undeclared automated" in head:
            raise RuntimeError(f"SEC returned a throttling page for {url}; lower the request rate")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_bytes(resp.content)
        tmp.replace(path)  # atomic: a killed run never leaves a half-written cache file
        return resp.content

    def get_text(self, url: str, refresh: bool = False) -> str:
        return self.get_bytes(url, refresh).decode("utf-8", errors="replace")

    def get_json(self, url: str, refresh: bool = False):
        return json.loads(self.get_bytes(url, refresh))
