#!/usr/bin/env bash
# research-env setup: create .env, install the package, report next steps.
set -euo pipefail

cd "$(dirname "$0")"

echo "==> research-env setup"

# --- .env ------------------------------------------------------------------
if [ -f .env ]; then
    echo "  .env already exists - leaving it untouched."
else
    cp env.sample .env
    echo "  Created .env from env.sample. Edit it to add API keys / overrides."
fi

# --- Python package --------------------------------------------------------
PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
    echo "  ERROR: '$PY' not found. Set PYTHON=/path/to/python and re-run." >&2
    exit 1
fi

echo "==> Installing package with $($PY --version 2>&1)"
"$PY" -m pip install --upgrade pip >/dev/null
"$PY" -m pip install -e ".[dev]"

echo ""
echo "==> Verifying the 'research' CLI"
research --help >/dev/null && echo "  research CLI installed."

cat <<'EOF'

==> Done. Next steps:

  1. Edit .env with any API keys you need (OPENAI_API_KEY, etc.).

  2. Full stack via Docker (GROBID + Temporal + API + worker):
       docker compose up -d
       docker compose run --rm worker research quick "your topic" --wait

  3. Or run pieces locally:
       research serve                 # paper search API on :8003
       research worker                # Temporal worker (needs Temporal on :7233)
       research ingest paper.pdf      # PDF -> TEI XML (needs GROBID on :8070)

  4. Run the tests:
       pytest

EOF
