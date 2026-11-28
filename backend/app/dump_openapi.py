"""Print the OpenAPI schema (used by the frontend's `pnpm gen:api`)."""

import json
import sys

from app.main import app

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else None
    data = json.dumps(app.openapi(), indent=1)
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(data)
    else:
        print(data)
