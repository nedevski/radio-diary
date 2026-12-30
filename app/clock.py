"""Time in milliseconds, as it is saved in the database."""

import time

HOUR = 3600 * 1000
DAY = 24 * HOUR


def now_ms() -> int:
    return int(time.time() * 1000)
