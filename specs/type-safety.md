# Type safety

Goal: a compiler-like gate. Type errors fail CI, the same as test failures. The
setup lives in config files, not per-file annotations. This doc says what's
enforced, where, and how the strict surface grows.

## What CI enforces (`.github/workflows/ci.yml`)

| Check | Config | Scope |
| --- | --- | --- |
| `pyright` | `pyrightconfig.json` | **standard** mode repo-wide; **strict** on the paths in its `strict` list |
| `ruff check .` | `ruff.toml` | `ANN401` (no explicit `Any`) and `PGH003` (no bare `# type: ignore`) everywhere; full `ANN` (annotations required) on the same strict paths |
| `npm run build` | `webapp/frontend/tsconfig.json` | `tsc` with `strict`, `noUncheckedIndexedAccess`, unused locals/params, before bundling |
| `npm run lint` | `webapp/frontend/eslint.config.js` | typescript-eslint `strictTypeChecked`: `no-explicit-any`, plus `no-unsafe-*`, which stop `any` leaking in from untyped values |
| API types in sync | `npm run gen:api` + `git diff` | `src/api-types.ts` must match the backend's current OpenAPI schema |

Tool versions are pinned in `requirements-dev.txt`, stubs included. Different
stub versions produce different errors.

## Python: two tiers and a ratchet

Banning `Any` in ruff only catches the `Any` people *write*. Here almost all
`Any` is *implicit*: an unannotated parameter, a bare `dict`, `resp.json()`.
Pyright reports those as `Unknown`, and only **strict** mode makes them errors.
The legacy code had ~4.6k strict errors, so:

- **standard** applies everywhere and is held at **0 errors**. It catches real
  bugs: `None` passed where a value is required, a bs4 `NavigableString` used
  as a `Tag`, unnarrowed unions.
- **strict** applies to a growing list of paths. Once a module passes strict,
  add it to `strict` in `pyrightconfig.json` **and** to the negated glob in
  `ruff.toml`'s `per-file-ignores`. Then it can't regress. The list only grows.

Suppressions must name the rule (`# pyright: ignore[reportX]`). Stale ones are
reported.

## Pydantic at trust boundaries

Untyped data is parsed into a model where it enters, and everything past that
point is typed:

- **LLM output**: `services/claude_service.py` (`CompanyFacts`,
  `SalaryExtraction`). Unknown keys are dropped, a bad enum rejects the answer,
  and an invalid answer returns `None` (heuristic fallback, as before).
- **HTTP responses**: `webapp/backend/schemas.py`. Every endpoint declares a
  response model. Role and profile models type the fields the UI uses and pass
  extra keys through (`extra="allow"`), so new frontmatter fields still flow
  through. Request bodies (`JobUpdate`, `ProfileUpdate`, …) live in `app.py`.
- **Run diffs**: `RunChange.model_validate_json` per `diff.jsonl` line.

Not yet modelled, and next in line: raw ATS postings
(`ListingResult.postings: list[dict]`), the YAML config, and store frontmatter.

## Backend → frontend: one schema

```
schemas.py (Pydantic) ──FastAPI──▶ OpenAPI ──openapi-typescript──▶ src/api-types.ts
                                                                     │
                     src/api.ts: openapi-fetch client ◀──────────────┘
```

`api.ts` exposes named calls (`api.job(id)`, `api.saveProfile(body)`, …). Paths,
path/query params, request bodies and response types are all checked by
`tsc`. After changing a response or request model:

```sh
cd webapp/frontend && npm run gen:api   # regenerate src/api-types.ts (needs the Python deps)
npm run build                           # tsc shows every UI site that no longer matches
```

Commit the regenerated `src/api-types.ts`. CI fails if it's stale.
