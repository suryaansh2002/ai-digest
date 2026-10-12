"""Make app imports hermetic for unit tests: provide a dummy required secret and
force the dev DB, BEFORE any app module (and thus Settings) is imported. The
selection-math functions under test are pure — no network/DB is ever touched —
but importing app.config constructs Settings, which requires GROQ_API_KEY. Env
vars take priority over the .env file, so these also guarantee tests never point
at the real Mongo cluster."""
import os

os.environ["GROQ_API_KEY"] = "test-key"
os.environ["APP_ENV"] = "dev"
os.environ["MONGO_URL"] = "mongodb://localhost:27017"

# autoapply/config.py's Settings is an lru_cache'd singleton, constructed the
# first time ANY test module imports autoapply.db/.config — which can happen
# before a given test file's own os.environ.setdefault runs, depending on
# pytest's collection order. Set these here instead so they're guaranteed to
# exist before that first import, however collection is ordered.
os.environ["AUTOAPPLY_ENCRYPTION_KEY"] = "kf1V6M9m2h8p9q0r7s6t5u4v3w2x1y0z9a8b7c6d5e0="
os.environ["AUTOAPPLY_API_KEY"] = "test-autoapply-token"
# Same for gh_approver/config.py: test_gh_approver.py authenticates with this key, but
# any earlier-collected test that imports app.main (which mounts the approver) would
# otherwise construct its Settings first, with the key unset -> /approve fails closed.
os.environ["GH_API_KEY"] = "test-gh-key"
