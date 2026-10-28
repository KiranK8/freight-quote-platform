"""Print the API's OpenAPI description as JSON (used by the website's `npm run gen:api`).

Built from the code (create_app), so no running API is needed:
    python -m quote_api.openapi > openapi.json
"""

from __future__ import annotations

import json
import sys

from quote_api.config import load_settings
from quote_api.main import create_app


def main() -> int:
    app = create_app(load_settings(app_env="dev", api={"docs_environments": ["dev"]}))
    sys.stdout.write(json.dumps(app.openapi(), ensure_ascii=False, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
