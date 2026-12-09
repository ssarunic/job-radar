"""Ladder attempt loop + rung planning (#1)."""
from typing import Self

from scrapers.ladder import _attempt, _build_rungs
from scrapers.result import BLOCKED, EMPTY, ERROR, OK, ListingResult


class FakeHttp:
    def __init__(self, allowed=True):
        self._allowed = allowed
        self.settings = {}

    def allowed(self, url):
        return self._allowed

    def wait(self, url):
        pass


class FakeFetcher:
    needs_detail = False
    live_listing = False

    def __init__(self, result: ListingResult | BaseException, name: str = "r",
                 check_robots: bool = False):
        self.result, self.rung_name, self.check_robots = result, name, check_robots
        self.careers_url = "http://x"
        self.closed = False

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> bool:
        self.closed = True
        return False

    def listing(self) -> ListingResult:
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result

    def detail(self, url: str) -> str:
        return ""


class _Factory:
    """Rung factory that records every FakeFetcher it builds."""
    def __init__(self, result: ListingResult | BaseException, **kw):
        self.result, self.kw = result, kw
        self.created: list[FakeFetcher] = []

    def __call__(self) -> FakeFetcher:
        f = FakeFetcher(self.result, **self.kw)
        self.created.append(f)
        return f


def test_primary_ok_skips_fallbacks():
    fb = _Factory(ListingResult(OK, [{}], "fb"))
    f, res = _attempt(FakeHttp(), [(True, _Factory(ListingResult(OK, [{"t": 1}], "primary"))),
                                   (False, fb)])
    assert res.status == OK and res.rung == "primary"
    assert fb.created == []          # fallback never constructed
    assert isinstance(f, FakeFetcher) and not f.closed   # winner left open for detail


def test_blocked_primary_falls_through():
    prim = _Factory(ListingResult(BLOCKED, [], "primary"))
    f, res = _attempt(FakeHttp(), [(True, prim),
                                   (False, _Factory(ListingResult(OK, [{}], "fb")))])
    assert res.status == OK and res.rung == "fb"
    assert prim.created[0].closed   # failed primary was closed


def test_error_primary_falls_through():
    f, res = _attempt(FakeHttp(), [(True, _Factory(RuntimeError("boom"), name="primary")),
                                   (False, _Factory(ListingResult(OK, [{}], "fb")))])
    assert res.status == OK and res.rung == "fb"


def test_ats_empty_is_terminal():
    fb = _Factory(ListingResult(OK, [{}], "fb"))
    f, res = _attempt(FakeHttp(), [(True, _Factory(ListingResult(EMPTY, [], "primary"))),
                                   (False, fb)])
    assert res.status == EMPTY and res.rung == "primary"
    assert fb.created == []          # trusted empty -> no fallback
    assert f is None


def test_discovery_empty_continues():
    f, res = _attempt(FakeHttp(), [(False, _Factory(ListingResult(EMPTY, [], "playwright"))),
                                   (False, _Factory(ListingResult(OK, [{}], "static")))])
    assert res.status == OK and res.rung == "static"


def test_all_empty_returns_empty():
    f, res = _attempt(FakeHttp(), [(False, _Factory(ListingResult(EMPTY, [], "playwright"))),
                                   (False, _Factory(ListingResult(EMPTY, [], "static")))])
    assert res.status == EMPTY and f is None


def test_robots_disallow_blocks_rung():
    f, res = _attempt(FakeHttp(allowed=False),
                      [(False, _Factory(ListingResult(OK, [{}], "static"), check_robots=True))])
    assert res.status == BLOCKED and "robots" in res.error.lower()


def test_no_rungs_returns_error():
    f, res = _attempt(FakeHttp(), [])
    assert res.status == ERROR and f is None


def test_build_rungs_ats_has_fallbacks_terminal_on_empty():
    rungs = _build_rungs({"ats_type": "greenhouse", "slug": "x", "careers_url": "u"},
                         {}, FakeHttp())
    assert len(rungs) == 3
    assert rungs[0][0] is True        # ATS primary: empty is terminal


def test_build_rungs_revolutpeople_dispatches_web_or_api_by_host():
    from scrapers.ats.revolut_people import RevolutPeopleFetcher, RevolutWebFetcher
    api = _build_rungs({"ats_type": "revolutpeople", "slug": "cleo-ai", "ats_slug": "cleo",
                        "careers_url": "https://revolutpeople.com/cleo/public/careers"},
                       {}, FakeHttp())
    web = _build_rungs({"ats_type": "revolutpeople", "slug": "revolut",
                        "careers_url": "https://www.revolut.com/careers"},
                       {}, FakeHttp())
    assert api[0][0] is True and isinstance(api[0][1](), RevolutPeopleFetcher)
    assert web[0][0] is True and isinstance(web[0][1](), RevolutWebFetcher)


def test_build_rungs_custom_is_discovery_only():
    rungs = _build_rungs({"ats_type": "custom", "slug": "x", "careers_url": "u"},
                         {}, FakeHttp())
    assert len(rungs) == 2
    assert rungs[0][0] is False       # discovery: keep trying on empty
