#!/usr/bin/env bash
# Prepares a Linux cloud machine to build and test HowSure. Safe to run twice.
#   python3 becomes the API's environment, with pytest and Playwright
#   TEST_DATABASE_URL points at a local throwaway Postgres, unless it is already set
set -euo pipefail
cd "$(dirname "$0")/.."
repo=$PWD

(cd apps/api && uv sync --frozen --quiet)
npm ci --no-fund --no-audit

if [ -z "${TEST_DATABASE_URL:-}" ]; then
  pg_isready -q -h 127.0.0.1 || pg_ctlcluster 16 main start
  for _ in $(seq 20); do pg_isready -q -h 127.0.0.1 && break; sleep 0.5; done
  su postgres -c "psql -qAtc \"select 1 from pg_roles where rolname = 'howsure_test'\"" | grep -q 1 ||
    su postgres -c "psql -qc \"create role howsure_test login superuser password 'howsure_test'\""
  su postgres -c "psql -qAtc \"select 1 from pg_database where datname = 'howsure_test'\"" | grep -q 1 ||
    su postgres -c "createdb -O howsure_test howsure_test"
fi

# The harness starts tests with a bare `python3` and passes on only a few variables.
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/python3" <<WRAPPER
#!/bin/sh
: "\${TEST_DATABASE_URL:=postgresql://howsure_test:howsure_test@127.0.0.1:5432/howsure_test}"
export TEST_DATABASE_URL
[ -x "$repo/apps/api/.venv/bin/python3" ] || exec /usr/bin/python3 "\$@"
exec "$repo/apps/api/.venv/bin/python3" "\$@"
WRAPPER
chmod +x "$HOME/.local/bin/python3"
