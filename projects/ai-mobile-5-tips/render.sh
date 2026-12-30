#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

python3 -m pip install -q playwright edge-tts
python3 -m playwright install chromium

python3 render.py "$@"
