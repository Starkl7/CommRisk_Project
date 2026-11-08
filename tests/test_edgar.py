import threading
import time

import pandas as pd
import pytest

from commrisk import filings
from commrisk.edgar import EdgarClient


class FakeResp:
    def __init__(self, content=b"ok"):
        self.content = content

    def raise_for_status(self):
        pass


class FakeSession:
    def __init__(self):
        self.times, self.urls, self.headers = [], [], {}

    def get(self, url, timeout=None):
        self.times.append(time.monotonic())
        self.urls.append(url)
        return FakeResp()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "Test User test@university.edu")
    c = EdgarClient(cache_dir=tmp_path, max_per_sec=20)
    c.session = FakeSession()
    return c


def test_rate_limit_and_cache(client):
    urls = [f"https://www.sec.gov/x/{i}" for i in range(40)]
    ts = [threading.Thread(target=lambda u=u: client.get_bytes(u)) for u in urls]
    [t.start() for t in ts]
    [t.join() for t in ts]
    times = sorted(client.session.times)
    # 20/s => 40 calls need >= 39 * 0.05s. Check total elapsed (robust to scheduler jitter on single gaps).
    assert times[-1] - times[0] >= 39 * 0.05 * 0.9
    assert client.network_calls == 40
    client.get_bytes(urls[0])  # cache hit: no new call
    assert client.network_calls == 40


def test_refuses_non_sec_and_http(client):
    for bad in ["https://evil.com/x", "http://www.sec.gov/x", "https://www.sec.gov.evil.com/x"]:
        with pytest.raises(ValueError):
            client.get_bytes(bad)


def test_throttle_page_not_cached(client):
    client.session.get = lambda url, timeout=None: FakeResp(b"<html>Request Rate Threshold Exceeded")
    with pytest.raises(RuntimeError):
        client.get_bytes("https://www.sec.gov/x")
    assert not any(client.cache_dir.rglob("*"))  or all(p.is_dir() for p in client.cache_dir.rglob("*"))


def test_user_agent_required(monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    with pytest.raises(RuntimeError):
        EdgarClient()


def test_pagination_and_form_filter(client):
    root = {"filings": {"recent": {"accessionNumber": ["a1", "a2"], "form": ["10-D", "10-D/A"], "filingDate": ["2020-01-15", "2020-02-15"]},
                        "files": [{"name": "CIK0000000001-submissions-001.json"}]}}
    old = {"accessionNumber": ["a0", "a1"], "form": ["10-D", "10-D"], "filingDate": ["2010-01-15", "2020-01-15"]}
    client.get_json = lambda url, refresh=False: old if "submissions-001" in url else root
    df = filings.list_filings(client, 1)
    assert sorted(df.accessionNumber) == ["a0", "a1", "a2"]  # older page merged, duplicate a1 dropped
    assert list(filings.only_10d(df).accessionNumber) == ["a0", "a1"]
    assert list(filings.only_10d(df, "10-D/A").accessionNumber) == ["a2"]


def test_exhibit99_parsing_and_missing_table(client):
    page = ("<table><tr><th>Seq</th><th>Description</th><th>Document</th><th>Type</th></tr>"
            "<tr><td>1</td><td>x</td><td>form10-d.htm</td><td>10-D</td></tr>"
            "<tr><td>2</td><td>x</td><td>exhibit991.htm iXBRL</td><td>EX-99.1</td></tr></table>")
    client.get_text = lambda url, refresh=False: page
    assert filings.exhibit99_files(client, 1, "0001-26-000001") == ["exhibit991.htm"]
    client.get_text = lambda url, refresh=False: "<p>no tables</p>"
    with pytest.raises(ValueError):
        filings.exhibit99_files(client, 1, "0001-26-000001")
