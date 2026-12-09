"""Pydantic models for every JSON response the web API returns — the HTTP trust
boundary in the other direction. FastAPI validates each handler's return value
against its `response_model`, and the OpenAPI schema they produce is the source
of the frontend's generated TypeScript types (webapp/frontend/src/api-types.ts;
regenerate with `npm run gen:api`). Change a model here → regenerate → `tsc`
flags every UI call site that no longer matches.

Role and profile models declare the fields the UI relies on but allow extras:
new frontmatter / profile keys still flow through untouched (the `role_summary`
denylist design), they just aren't typed until someone adds them here.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict

RoleStatus = Literal["open", "suspected_filled", "closed", "applied", "rejected"]
ChangeKind = Literal["added", "reopened", "updated", "suspected_filled", "closed"]


def _iso(v: object) -> object:
    # Hand-edited YAML frontmatter may carry an unquoted date, which PyYAML loads
    # as a `date`; the wire format is always the ISO string.
    return v.isoformat() if isinstance(v, date) else v


IsoDate = Annotated[str, BeforeValidator(_iso)]


class _Out(BaseModel):
    """Base for response models. A serialized field with a default is always
    present, so the OpenAPI schema marks it required -> non-optional in TS."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class _Open(_Out):
    """Declared fields typed; unknown keys passed through (forward-compatible)."""

    model_config = ConfigDict(extra="allow", json_schema_serialization_defaults_required=True)


# --- roles ----------------------------------------------------------------------

class Salary(_Out):
    min: int | None = None
    max: int | None = None
    currency: str | None = None
    original_text: str | None = None


class RoleSummary(_Open):
    id: str
    company: str = ""
    company_slug: str = ""
    title_raw: str = ""
    title_normalised: str = ""
    seniority_level: str = ""
    seniority_rank: int = 0
    employment_type: str = ""
    workplace_model: str = ""
    locations: list[str] = []
    remote_eligible_regions: str = ""
    salary: Salary = Salary()
    compensation_type: str = "Not Stated"
    posted_date: IsoDate | None = None
    job_ad_url: str = ""
    source_type: str = ""
    source_detail: str = ""
    status: RoleStatus = "open"
    first_seen: IsoDate | None = None
    last_seen: IsoDate | None = None


class RoleDetail(RoleSummary):
    ad_markdown: str = ""
    notes: str = ""


class JobList(_Out):
    count: int
    jobs: list[RoleSummary]


class Stats(_Out):
    open: int
    new_7d: int
    companies: int
    total: int
    last_run: str | None


# --- companies ------------------------------------------------------------------

class CompanyView(_Out):
    name: str
    slug: str
    ats_type: str
    ats_slug: str
    careers_url: str
    active: bool
    open_roles: int


class CompanyList(_Out):
    count: int
    companies: list[CompanyView]


class CompanyDetail(_Out):
    company: CompanyView
    roles: list[RoleSummary]


class FollowResult(_Out):
    company: CompanyView
    scanned: bool


class ActiveResult(_Out):
    slug: str
    active: bool


# --- search profile -------------------------------------------------------------

class SearchProfile(_Open):
    """config/search_profile.yaml. Only the Settings page's fields are typed; the
    rest (selectors, packs, operational knobs) round-trips as extras."""

    search_label: str | None = None
    seniority_min: int | None = None
    include_product_owner: bool | None = None
    include_ai_innovation: bool | None = None
    allow_remote: bool | None = None
    exclude_titles: list[str] | None = None
    employment: list[str] | None = None
    workplace: list[str] | None = None
    recency_days: int | None = None
    max_roles_per_company: int | None = None
    custom_patterns: list[dict[str, object]] | None = None


class LocationTerms(_Out):
    home_city: str
    home_terms: list[str]
    workplace: list[str]
    remote_regions: list[str]


class ProfileSaved(_Out):
    profile: SearchProfile
    location: LocationTerms


class ProfileView(ProfileSaved):
    companies_followed: int


# --- refresh (background seek) --------------------------------------------------

class SeekStarted(_Out):
    started: bool


class SeekStatus(_Out):
    running: bool = False
    started_at: str | None = None
    finished_at: str | None = None
    added: int | None = None
    summary: str | None = None
    error: str | None = None
    total: int | None = None
    done: int = 0
    current: str | None = None


# --- run history ----------------------------------------------------------------

class RunChange(_Out):
    """One line of runs/<ts>/diff.jsonl (services/reconciler._diff_row)."""

    change: ChangeKind
    id: str | None = None
    company: str | None = None
    title: str | None = None
    location: str = ""
    status: str | None = None
    url: str | None = None
    changes: dict[str, list[object]] | None = None   # field -> [old, new]


class RunSummary(BaseModel):
    # Plain BaseModel (not _Out): /api/runs drops `matched` when there's no query
    # (response_model_exclude_none), so it must stay optional in the schema.
    ts: str
    counts: dict[str, int]
    total: int
    matched: list[str] | None = None


class RunList(_Out):
    count: int
    runs: list[RunSummary]


class RunDetail(_Out):
    ts: str
    changes: list[RunChange]
    summary: str
    counts: dict[str, int]
