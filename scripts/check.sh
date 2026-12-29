#!/bin/sh
# All checks, as run by the pipeline. Use "scripts/check.sh fix" to fix formatting first.
set -e
cd "$(dirname "$0")/.."
if [ "$1" = "fix" ]; then
  ruff check --fix .
  ruff format .
  biome check --write
fi
ruff check .
ruff format --check .
biome ci
python -m pytest
