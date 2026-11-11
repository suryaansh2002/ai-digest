FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
# libmagic1: imported by neonize (wa_scheduler's WhatsApp client).
RUN apt-get update && apt-get install -y --no-install-recommends libmagic1 \
 && rm -rf /var/lib/apt/lists/*
# No browser here on purpose: the AutoApply job loop (Playwright/Chromium)
# runs on the owner's Mac (scripts/autoapply_runner.py), not on Render — a
# headless Chromium was measured OOM-killed in 512MB. This service only runs
# the digest bot, the to-do bot and AutoApply's Telegram commands.
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# The AutoApply package (Telegram commands only here) — vendored from
# github.com/suryaansh2002/autoapply-bot with git subtree; its dependencies
# are already in requirements.txt.
RUN pip install --no-cache-dir --no-deps ./vendor/autoapply-bot
# Trading lab (paper trading; mounted at /trading) — vendored from
# github.com/suryaansh2002/trading-test-bot with git subtree. Installed WITH its
# deps (pandas, TA-Lib wheels, LangGraph...): only the hourly child process
# `python -m lab.iteration` imports those; the always-on part inside this server
# stays light (~30 MB on top of what this app already loads). QuantHarness is
# downloaded at the commit pinned in vendor/trading-lab/config.yaml.
RUN pip install --no-cache-dir ./vendor/trading-lab \
 && python vendor/trading-lab/scripts/fetch_quantharness.py \
 && TRADING_HOME=/app/vendor/trading-lab python -m lab.iteration --check
# ^ fails the build (Render keeps the previous deploy) if the trading child can't import its stack;
#   a rebuild once dropped `six` and every round crashed unnoticed for a week.
# Pocket Home server (push notifications; mounted at /pocket) — vendored from
# github.com/suryaansh2002/pocket-home with git subtree (only backend/ is installed). Its one
# extra dependency (pywebpush) is in requirements.txt, so no deps here.
RUN pip install --no-cache-dir --no-deps ./vendor/pocket-home/backend
ENV TRADING_HOME=/app/vendor/trading-lab \
    MPLCONFIGDIR=/tmp/matplotlib
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
