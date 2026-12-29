"""Start the app: python -m app"""

import logging
import sys

import uvicorn

from app.config import ConfigError, load_settings
from app.db import DatabaseError
from app.main import create_app


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        app = create_app(load_settings())
    except (ConfigError, DatabaseError) as error:
        print(f"Cannot start: {error}", file=sys.stderr)
        return 1
    # One process only: the background threads must not run twice.
    uvicorn.run(app, host="0.0.0.0", port=8000, access_log=False)  # noqa: S104
    return 0


if __name__ == "__main__":
    sys.exit(main())
