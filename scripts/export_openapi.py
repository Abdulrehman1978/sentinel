import json
from pathlib import Path

from src.config import Settings
from src.main import create_app

app = create_app(Settings())
openapi_spec = app.openapi()
out_dir = Path("docs/api")
out_dir.mkdir(parents=True, exist_ok=True)
with open(out_dir / "openapi.json", "w") as f:
    json.dump(openapi_spec, f, indent=2)
print("Successfully generated docs/api/openapi.json")
