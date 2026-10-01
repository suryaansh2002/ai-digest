"""Hermetic test environment: set before ANY autoapply module is imported
(autoapply.config's Settings is a cached singleton). Real env vars win over a
.env file, so these also guarantee tests never touch a real database or bot."""
import os

os.environ["AUTOAPPLY_APP_ENV"] = "dev"
os.environ["AUTOAPPLY_MONGO_URL"] = "mongodb://localhost:27017"
os.environ["AUTOAPPLY_ENCRYPTION_KEY"] = "kf1V6M9m2h8p9q0r7s6t5u4v3w2x1y0z9a8b7c6d5e0="
os.environ["AUTOAPPLY_API_KEY"] = "test-autoapply-token"
os.environ["AUTOAPPLY_TELEGRAM_BOT_TOKEN"] = "000000:test-token"
os.environ["AUTOAPPLY_OWNER_CHAT_ID"] = "0"
os.environ["AUTOAPPLY_GROQ_API_KEY"] = "test-key"
