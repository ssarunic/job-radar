"""Shared HTTP client: retry/backoff + robots (#8). Network-free via a fake session."""
import pytest
from requests import ConnectionError as ReqConnError
from requests import HTTPError

from scrapers.http_client import HttpClient


class _Resp:
    def __init__(self, status=200, text="", json_data=None):
        self.status_code, self.text, self._json = status, text, json_data

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            e = HTTPError(str(self.status_code))
            e.response = self
            raise e


class _Session:
    def __init__(self, responses):
        self.responses, self.calls, self.headers = list(responses), [], {}

    def request(self, method, url, **kw):
        self.calls.append((method, url))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def get(self, url, **kw):
        return self.request("GET", url, **kw)


class _Limiter:
    def wait(self, url):
        pass


def _client(monkeypatch, responses, **settings):
    """-> (client, fake session, recorded backoff sleeps)."""
    s = {"retries": 2, "request_timeout": 5, "user_agent": "t", **settings}
    sleeps: list[float] = []
    c = HttpClient(s, _Limiter(), sleep=sleeps.append)
    session = _Session(responses)
    monkeypatch.setattr(c, "session", session)
    return c, session, sleeps


def test_retry_on_503_then_success(monkeypatch):
    c, session, sleeps = _client(monkeypatch, [_Resp(503), _Resp(200, json_data={"ok": 1})])
    assert c.get_json("http://x") == {"ok": 1}
    assert len(session.calls) == 2
    assert len(sleeps) == 1            # one backoff


def test_no_retry_on_404(monkeypatch):
    c, session, _ = _client(monkeypatch, [_Resp(404)])
    with pytest.raises(HTTPError):
        c.get("http://x")
    assert len(session.calls) == 1     # permanent, not retried


def test_retry_on_connection_error(monkeypatch):
    c, session, _ = _client(monkeypatch,
                            [ReqConnError("boom"), _Resp(200, json_data={"a": 1})])
    assert c.get_json("http://x") == {"a": 1}
    assert len(session.calls) == 2


def test_retries_exhausted_raises(monkeypatch):
    # retries=2 -> 3 attempts
    c, session, sleeps = _client(monkeypatch, [_Resp(503), _Resp(503), _Resp(503)])
    with pytest.raises(HTTPError):
        c.get("http://x")
    assert len(session.calls) == 3
    assert len(sleeps) == 2


def test_backoff_is_exponential(monkeypatch):
    c, _, sleeps = _client(monkeypatch, [_Resp(503), _Resp(503), _Resp(200, json_data={})])
    c.get_json("http://x")
    assert sleeps == [1.0, 2.0]


def test_robots_disallow(monkeypatch):
    c, session, _ = _client(monkeypatch,
                            [_Resp(200, text="User-agent: *\nDisallow: /private\n")])
    assert c.allowed("http://x.com/jobs") is True
    assert c.allowed("http://x.com/private/x") is False   # cached, no 2nd fetch
    assert len(session.calls) == 1


def test_robots_fails_open_on_challenge(monkeypatch):
    c, _, _ = _client(monkeypatch, [_Resp(403, text="<html>Just a moment</html>")])
    assert c.allowed("http://x.com/anything") is True


def test_respect_robots_off_skips_fetch(monkeypatch):
    c, session, _ = _client(monkeypatch, [], respect_robots=False)
    assert c.allowed("http://x.com/whatever") is True
    assert len(session.calls) == 0
