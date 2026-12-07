#!/bin/sh
set -eu

cd "$(dirname "$0")"

if ! command -v python3 >/dev/null || ! command -v npm >/dev/null; then
    printf '%s\n' "Installez Python 3 avec venv et Node.js avec npm, puis relancez ce script." >&2
    exit 1
fi

if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
if [ ! -f .venv/.requirements-ready ] || [ requirements.txt -nt .venv/.requirements-ready ]; then
    .venv/bin/python -m pip install -r requirements.txt
    touch .venv/.requirements-ready
fi

if [ ! -x web/node_modules/.bin/vite ] || [ ! -f web/node_modules/.dependencies-ready ] || \
   [ web/package-lock.json -nt web/node_modules/.dependencies-ready ]; then
    npm --prefix web ci --no-audit --no-fund
    touch web/node_modules/.dependencies-ready
fi
npm --prefix web run build

exec .venv/bin/python -m hunter.local "$@"
