#!/usr/bin/env bash
# Runs the migrations + RLS checks against a throwaway local Postgres (needs Docker).
set -euo pipefail
cd "$(dirname "$0")/../../backend/supabase"
docker rm -f pocket-pgtest >/dev/null 2>&1 || true
docker run -d --name pocket-pgtest -e POSTGRES_PASSWORD=pw postgres:16-alpine >/dev/null
trap 'docker rm -f pocket-pgtest >/dev/null' EXIT
until docker exec pocket-pgtest pg_isready -U postgres >/dev/null 2>&1; do sleep 1; done; sleep 3
for f in tests/stubs.sql migrations/0001_init.sql migrations/0002_seed.sql migrations/0004_pets_hatchable.sql migrations/0005_push.sql seed_catalog.sql tests/rls_test.sql tests/quest_rewards_test.sql tests/pets_test.sql tests/push_test.sql; do
  docker exec -i pocket-pgtest psql -U postgres -v ON_ERROR_STOP=1 -q < "$f" | grep -E "ERROR|PASSED" || true
done
