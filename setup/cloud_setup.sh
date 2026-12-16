#!/usr/bin/env bash
# Reproducible setup for a fresh Claude Code cloud container (also used as the environment's
# setup script). Installs the offline engine's two Python dependencies from PyPI and runs the tests.
# No credentials are needed: Google access goes through the Claude connectors.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
python3 -m pip install --quiet --disable-pip-version-check -r requirements.txt
python3 -m unittest discover -s tests >/dev/null 2>&1 \
  && echo "viAct scout: setup OK, tests pass." \
  || { echo "viAct scout: tests FAILED. Run: python3 -m unittest discover -s tests -v"; exit 1; }
mkdir -p scratch
