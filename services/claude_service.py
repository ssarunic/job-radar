"""Claude API — fuzzy parsing ONLY, with hard fallback to heuristics (product-spec §21.4, §22).

Disabled by default (settings.use_claude=false) so a run costs nothing. When
enabled, every response is validated against a Pydantic model at this trust
boundary; any failure returns None so the caller falls back to regex/heuristics.
Successful extractions are cached in-process.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, StrictStr, TypeAdapter, ValidationError, field_validator

if TYPE_CHECKING:
    import anthropic

_cache: dict[str, dict[str, object]] = {}
_JSON_OBJECT = TypeAdapter(dict[str, object])

Currency = Literal["GBP", "USD", "EUR"]
CompensationType = Literal["Base Only", "Base+Bonus", "OTE", "Equity", "Not Stated"]


def _as_int(v: object) -> int | None:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


class _LLMModel(BaseModel):
    # Drop hallucinated keys; never let the model mutate a validated result.
    model_config = ConfigDict(extra="ignore", frozen=True)


class CompanyFacts(_LLMModel):
    """product-spec §22 enrich output, projected to the known schema."""

    description: StrictStr
    industry: str = ""
    sub_industry: str = ""
    hq_location: str = ""
    total_funding: str = ""
    employee_count: str = ""
    year_founded: int | None = None

    @field_validator("description")
    @classmethod
    def _non_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("description is blank")
        return v

    @field_validator("industry", "sub_industry", "hq_location", "total_funding",
                     "employee_count", mode="before")
    @classmethod
    def _to_str(cls, v: object) -> str:
        return "" if v is None else str(v)

    @field_validator("year_founded", mode="before")
    @classmethod
    def _year(cls, v: object) -> int | None:
        return v if isinstance(v, int) and not isinstance(v, bool) else None


class SalaryExtraction(_LLMModel):
    """Salary output. A bad enum rejects the whole answer; bad numbers coerce to None."""

    salary_min: int | None = None
    salary_max: int | None = None
    currency: Currency | None = None
    compensation_type: CompensationType
    original_text: str = ""

    @field_validator("salary_min", "salary_max", mode="before")
    @classmethod
    def _int(cls, v: object) -> int | None:
        return _as_int(v)

    @field_validator("original_text", mode="before")
    @classmethod
    def _text(cls, v: object) -> str:
        return str(v or "")


class ClaudeService:
    def __init__(self, settings: Mapping[str, object]) -> None:
        api_key = settings.get("anthropic_api_key")
        self.enabled = bool(settings.get("use_claude")) and bool(api_key)
        self.model = str(settings.get("anthropic_model") or "claude-haiku-4-5-20251001")
        self._client: anthropic.Anthropic | None = None
        if self.enabled:
            try:
                import anthropic
                self._client = anthropic.Anthropic(api_key=str(api_key))
            except Exception:
                self.enabled = False

    def _ask_json(self, prompt: str) -> dict[str, object] | None:
        if not self.enabled or self._client is None:
            return None
        import anthropic

        # stable content hash (Python's salted str hash() is not stable across runs)
        key = hashlib.sha1(f"{self.model}\n{prompt}".encode("utf-8")).hexdigest()
        if key in _cache:
            return _cache[key]
        try:
            msg = self._client.messages.create(
                model=self.model, max_tokens=400,
                messages=[{"role": "user", "content": prompt}],
            )
            text = "".join(b.text for b in msg.content
                           if isinstance(b, anthropic.types.TextBlock))
            m = re.search(r"\{.*\}", text, re.DOTALL)
            if not m:
                return None
            data = _JSON_OBJECT.validate_json(m.group(0))   # not a JSON object -> raises
        except Exception:
            return None
        _cache[key] = data
        return data

    def extract_company(self, text: str, company_name: str) -> CompanyFacts | None:
        """Summarise a company from job-description text (product-spec §22 enrich prompt)."""
        if not self.enabled or not text:
            return None
        prompt = (
            f"From this job-posting text for {company_name}, extract company facts. "
            "Return ONLY JSON with keys description (1-2 sentence summary), industry "
            "(broad), sub_industry (narrow), hq_location ('City, Country'), "
            "total_funding (original string or ''), employee_count (string or ''), "
            "year_founded (YYYY or null). Use '' / null when not stated; do not invent.\n\n"
            + text[:6000])
        data = self._ask_json(prompt)
        if not data:
            return None
        try:
            return CompanyFacts.model_validate(data)
        except ValidationError:
            return None

    def extract_salary(self, text: str) -> SalaryExtraction | None:
        if not self.enabled or not text:
            return None
        prompt = (
            "Extract salary info from this job text. Return ONLY JSON with keys "
            "salary_min (int|null), salary_max (int|null), currency "
            "(GBP|USD|EUR|null), compensation_type "
            "(Base Only|Base+Bonus|OTE|Equity|Not Stated), original_text (string). "
            "Do not convert currency.\n\n" + text[:4000])
        data = self._ask_json(prompt)
        if not data:
            return None
        try:
            return SalaryExtraction.model_validate(data)
        except ValidationError:
            return None
