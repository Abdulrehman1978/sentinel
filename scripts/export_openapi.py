#!/usr/bin/env python3
import json
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(repo_root))
sys.path.insert(0, str(repo_root / "services" / "inference-api"))

from src.config import Settings  # noqa: E402
from src.main import create_app  # noqa: E402

app = create_app(Settings())
openapi_spec = app.openapi()
out_dir = repo_root / "docs" / "api"
out_dir.mkdir(parents=True, exist_ok=True)
with open(out_dir / "openapi.json", "w") as f:
    json.dump(openapi_spec, f, indent=2)
print("Successfully generated docs/api/openapi.json")
