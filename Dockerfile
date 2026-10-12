FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
# No browser here on purpose: the AutoApply job loop (Playwright/Chromium)
# runs on the owner's Mac (vendor/autoapply-bot/scripts/runner.py), not on Render — a
# headless Chromium was measured OOM-killed in 512MB. This service only runs
# the digest bot, the to-do bot and AutoApply's Telegram commands.
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# The AutoApply package (Telegram commands only here) — vendored from
# github.com/suryaansh2002/autoapply-bot with git subtree; its dependencies
# are already in requirements.txt.
RUN pip install --no-cache-dir --no-deps ./vendor/autoapply-bot
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
