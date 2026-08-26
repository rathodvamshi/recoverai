"""
Export the checked-in OpenAPI contract (consumed by the Phase 6 frontend).

Usage (from the project root):
    python -m scripts.export_openapi
"""
from __future__ import annotations
import json
from pathlib import Path

from apps.api.config import Settings
from apps.api.main import create_app

OUT_PATH = Path(__file__).resolve().parents[1] / "apps" / "api" / "openapi.json"


def main() -> None:
    app = create_app(Settings(_env_file=None))  # schema only; lifespan never runs
    spec = app.openapi()
    OUT_PATH.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {OUT_PATH} ({len(spec['paths'])} paths)")


if __name__ == "__main__":
    main()
