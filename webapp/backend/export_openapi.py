"""Print the web API's OpenAPI schema (JSON) — input to the frontend's generated
TypeScript types. Usage: python webapp/backend/export_openapi.py > openapi.json
(the frontend's `npm run gen:api` does this)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import app  # noqa: E402

if __name__ == "__main__":
    json.dump(app.openapi(), sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
