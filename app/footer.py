"""The line at the bottom of every page."""

import os
from datetime import datetime

# Set in the image by the pipeline. See Dockerfile.
VERSION = os.environ.get("BUILD_VERSION", "")
BUILD_DATE = os.environ.get("BUILD_DATE", "")


def footer() -> str:
    year = datetime.now().astimezone().year
    build = f"version {VERSION} ({BUILD_DATE})" if VERSION else "local build"
    return (
        '<footer class="site-footer">Radio Diary · Built by '
        f'<a href="https://github.com/nedevski">@nedevski</a> · © {year}'
        f'<span class="dot"> · </span><span class="build">{build}</span></footer>'
    )
