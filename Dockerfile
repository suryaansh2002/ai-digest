FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
# No browser here on purpose: the AutoApply job loop (Playwright/Chromium)
# runs on the owner's Mac (scripts/autoapply_runner.py), not on Render — a
# headless Chromium was measured OOM-killed in 512MB. This service only runs
# the digest bot, the to-do bot and AutoApply's Telegram commands.
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
