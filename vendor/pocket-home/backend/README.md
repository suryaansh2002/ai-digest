# Pocket Home backend (FastAPI + Supabase)

Thin service for server-side extras (push, scheduled jobs, webhooks). Core gameplay never depends on it.

    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env      # then fill in values
    uvicorn pocket_home.main:app --reload
    pytest && ruff check .

For development/testing, also install `pip install -r requirements-test.txt`.
Run `python -m pytest -q --cov --cov-report=term-missing --cov-report=xml --cov-report=html`
for the coverage baseline. Unit tests use temporary settings and in-process ASGI
clients; they require no Supabase project or private keys. See
[`../docs/TESTING.md`](../docs/TESTING.md) and the
[testing phase tracker](../docs/TESTING_PHASES.md).

Supabase SQL lives in `supabase/`. In production this package is not run on its own: the `ai-digest` repo vendors it
(`git subtree`, `vendor/pocket-home`), `pip install`s `backend/` and mounts `pocket_home.main:app` at `/pocket`. See the
root README, Deployment. It can also run standalone (the uvicorn command above, or any host).

## Push notifications

Env vars (all prefixed `POCKET_`, see `.env.example`): `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` (the Supabase **secret** key, server only), `CORS_ORIGINS`, `WEBHOOK_SECRET`, `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` (a `mailto:` address you own).

Generate a VAPID pair (private key goes in `backend/.env` or Render, never the repo; the public one also goes in `frontend/.env.local` as `VITE_VAPID_PUBLIC_KEY`):

    python - <<'PY'
    import base64
    from py_vapid import Vapid
    from cryptography.hazmat.primitives import serialization as s
    v = Vapid(); v.generate_keys()
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
    print("public ", b64(v.public_key.public_bytes(s.Encoding.X962, s.PublicFormat.UncompressedPoint)))
    print("private", b64(v.private_key.private_numbers().private_value.to_bytes(32, "big")))
    PY

Endpoints: `POST|DELETE /v1/push/subscribe` (caller's token), `POST /v1/hooks/quest-posted` and `POST /v1/jobs/daily-reminder` (shared-secret header). The Supabase trigger and cron job are in `supabase/push_hooks.sql`.
