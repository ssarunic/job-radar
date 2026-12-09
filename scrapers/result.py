"""Shared scraper contract (#1). Every adapter's listing() returns a ListingResult
so the ladder can make structured fall-through decisions."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, Self

# status values
OK = "ok"          # postings fetched successfully (may still be 0 PM matches later)
EMPTY = "empty"    # source reachable but returned no postings at all
BLOCKED = "blocked"  # bot challenge / robots disallow — a real browser/human might see more
ERROR = "error"    # network/parse failure after retries


@dataclass
class ListingResult:
    status: str
    postings: list = field(default_factory=list)
    rung: str = ""
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.status == OK


class Fetcher(Protocol):
    """One rung of the scraping ladder. Used as a context manager: entered before
    listing(), kept open for detail() calls, exited when the company is done."""

    rung_name: str
    needs_detail: bool    # listing lacks descriptions -> call detail() per posting
    check_robots: bool    # HTML/browser discovery rung: honour robots.txt (constitution §2)
    live_listing: bool    # source lists only currently-open roles (ATS feeds)

    def __enter__(self) -> Self: ...
    def __exit__(self, *exc: object) -> bool: ...
    def listing(self) -> ListingResult: ...
    def detail(self, url: str) -> str: ...
