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
