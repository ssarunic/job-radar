"""Stable IDs, URL canonicalisation, slug generation (SPEC §6.2)."""
from models.job_posting import JobPosting, _slugify, canonical_url


def _jp(title_raw: str = "Senior Product Manager", locations: list[str] | None = None,
        job_ad_url: str = "https://job-boards.greenhouse.io/monzo/jobs/123",
        description: str = "") -> JobPosting:
    return JobPosting(company="Monzo", company_slug="monzo", title_raw=title_raw,
                      locations=["London"] if locations is None else locations,
                      job_ad_url=job_ad_url, description=description)


def test_id_stable_for_same_url():
    assert _jp().id == _jp().id


def test_id_stable_across_location_change():
    """#3: URL-backed id must NOT change when location labels change."""
    assert _jp(locations=["London"]).id == _jp(locations=["Remote", "Edinburgh"]).id


def test_id_is_8_hex():
    jid = _jp().id
    assert len(jid) == 8
    int(jid, 16)  # valid hex


def test_id_without_url_uses_composite():
    a = _jp(job_ad_url="", description="alpha body text")
    b = _jp(job_ad_url="", description="alpha body text")
    assert a.id == b.id  # deterministic from company+title+desc+locations


def test_id_without_url_varies_by_location():
    """No-URL fallback still distinguishes by location (product-spec §15)."""
    a = _jp(job_ad_url="", locations=["London"])
    b = _jp(job_ad_url="", locations=["Manchester"])
    assert a.id != b.id


def test_canonical_url_strips_query_fragment_and_trailing_slash():
    assert canonical_url("https://Example.com/Jobs/123/?utm=x#frag") == \
        "https://example.com/Jobs/123"


def test_canonical_url_lowercases_host_only():
    # path case preserved, host lowercased
    assert canonical_url("HTTPS://JOBS.LEVER.CO/Acme/Abc") == \
        "https://jobs.lever.co/Acme/Abc"


def test_id_ignores_url_query_changes():
    a = _jp(job_ad_url="https://x.com/jobs/9?ref=a")
    b = _jp(job_ad_url="https://x.com/jobs/9?ref=b")
    assert a.id == b.id


def test_canonical_url_keeps_job_id_query_param():
    # Toast's Greenhouse embed carries the job id only in the query — two roles on
    # the same board must not collapse onto one id.
    a = canonical_url("https://careers.toasttab.com/jobs?gh_jid=8147296")
    b = canonical_url("https://careers.toasttab.com/jobs?gh_jid=8141220")
    assert a != b
    assert a == "https://careers.toasttab.com/jobs?gh_jid=8147296"


def test_canonical_url_drops_tracking_but_keeps_job_id():
    assert canonical_url("https://careers.toasttab.com/jobs?gh_src=abc&gh_jid=1&utm_source=x") == \
        "https://careers.toasttab.com/jobs?gh_jid=1"


def test_id_differs_for_query_identified_jobs():
    a = _jp(job_ad_url="https://careers.toasttab.com/jobs?gh_jid=8147296")
    b = _jp(job_ad_url="https://careers.toasttab.com/jobs?gh_jid=8141220")
    assert a.id != b.id


def test_role_slug():
    assert _slugify("Senior PM, Payments! (Remote)") == "senior-pm-payments-remote"
    assert _jp(title_raw="Head of Product").role_slug == "head-of-product"
