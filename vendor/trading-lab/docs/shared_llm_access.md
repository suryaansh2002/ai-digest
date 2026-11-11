# Free LLM access for the daily 07:30 SGT job

How the trading lab uses its three free LLM providers, and how a second project can borrow them
without disturbing the trading run. The API keys are **not in this file**: they are in
`.env.shared-llm` (git-ignored), which is the file to hand over. Never commit keys or paste them into prompts.

## Strategy

Three providers, all OpenAI-compatible (`/chat/completions`), tried in priority order. Everything is free; no
paid key is configured and nothing should fall back to one.

| # | Provider | Base URL | Model | Env var | Free limits |
|---|---|---|---|---|---|
| 1 | NVIDIA (build.nvidia.com trial) | `https://integrate.api.nvidia.com/v1` | `nvidia/nemotron-3.5-super-vl-120b-a12b` | `NVIDIA_API_KEY` | about 40 requests/min, no daily cap |
| 2 | OpenRouter | `https://openrouter.ai/api/v1` | `nvidia/nemotron-3.5-super-vl:free` | `OPENROUTER_API_KEY` | 20 requests/min, **50 requests/day** |
| 3 | Google AI Studio (Gemini) | `https://generativelanguage.googleapis.com/v1beta/openai/` | `gemini-3.5-flash-lite` | `GEMINI_API_KEY` | 15 requests/min, 250K tokens/min, **500 requests/day** |

All three accept image input. Providers 1 and 2 serve the same model, so failing over between them does not change
the answers; Gemini is a different model, so it goes last and should be recorded as the serving model.

## Fallback logic

1. Call NVIDIA. On any error or timeout, go to OpenRouter, then Gemini.
2. Enforce a **hard wall-clock limit per call** in your own code (thread or `asyncio.wait_for`), not just the SDK
   timeout: OpenRouter sends keep-alive whitespace that defeats SDK timeouts (a call once ran 246 s).
   Limits used by the lab: NVIDIA 75 s, OpenRouter 120 s, Gemini 90 s. Do not retry the same provider on a timeout.
3. Failures cluster: after one NVIDIA failure the next call fails 35-55% of the time. Move on at once; don't loop.
4. Observed NVIDIA failure rate: 0.6% to 42% per day (median about 20%). Expect to reach OpenRouter or Gemini on
   some days. Plan for all three failing: the job should log it and exit cleanly, not retry for hours.
5. Keep your own per-provider request counter and stop calling OpenRouter at 40 and Gemini at 400 per day.

## Provider quirks

- **NVIDIA** is a reasoning model. Turn thinking off or it spends the whole token budget and returns empty content:
  send `"chat_template_kwargs": {"enable_thinking": false}` (OpenAI SDK: `extra_body={...}`). Usually 1-3 s for a
  short prompt, up to about 70 s for a long vision prompt. Its trial terms say "evaluation, not production".
- **OpenRouter** needs `"reasoning": {"enabled": false}` in the body for the same reason. A 429 means the daily 50 is used up.
- **Gemini 3** rejects replayed tool-call turns it did not sign (`thought_signature`). If you use tools, send the
  tool history flattened into plain text. Plain chat has no such problem.
- Free tiers may log prompts and use them for improvement. Send nothing sensitive.

## Will it clash with trading?

No. Trading runs only on weekdays, rounds at :31 past each hour from 09:31 to 15:31 ET, each taking 10-35 minutes
(the last one ends by about 16:10 ET). 07:30 SGT is **19:30 ET** now (EDT) and **18:30 ET** after US clocks go back
on 1 Nov. That is hours after the last round, and the trader makes no LLM calls overnight, so the per-minute limits
(the only ones that need timing) never overlap.

The daily counters are shared, and the 07:30 SGT job counts toward the same day as that day's trading
(OpenRouter resets at 00:00 UTC = 08:00 SGT; Gemini at midnight Pacific):

| Pool | Trading uses per day | Left for you |
|---|---|---|
| NVIDIA | about 350-420 calls, no cap | no limit; stay under 30/min |
| OpenRouter (50) | up to about 45 on a bad NVIDIA day | **assume 5** |
| Gemini (500) | 5-60 | **about 400** |

So: use NVIDIA first and Gemini second, and treat OpenRouter as a last resort of a few calls. A once-a-day job
of up to a few hundred calls is safe. Cut the budget if the job grows past that.

## Minimal client

```python
import os, threading
from openai import OpenAI

PROVIDERS = [  # name, base_url, key env, model, extra_body, wall-clock limit (s)
    ("nvidia", "https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY",
     "nvidia/nemotron-3.5-super-vl-120b-a12b", {"chat_template_kwargs": {"enable_thinking": False}}, 75),
    ("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY",
     "nvidia/nemotron-3.5-super-vl:free", {"reasoning": {"enabled": False}}, 120),
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY",
     "gemini-3.5-flash-lite", {}, 90),
]

def ask(messages, max_tokens=1500):
    errors = []
    for name, url, env, model, extra, limit in PROVIDERS:
        out = {}
        def call():
            try:
                c = OpenAI(base_url=url, api_key=os.environ[env], max_retries=0, timeout=limit)
                r = c.chat.completions.create(model=model, messages=messages, max_tokens=max_tokens,
                                              temperature=0.1, extra_body=extra)
                out["text"] = r.choices[0].message.content or ""
            except Exception as exc:
                out["err"] = f"{type(exc).__name__}: {exc}"[:200]
        t = threading.Thread(target=call, daemon=True); t.start(); t.join(limit)
        if out.get("text"):
            return name, out["text"]
        errors.append(f"{name}: {out.get('err', 'timed out')}")
    raise RuntimeError("all providers failed: " + "; ".join(errors))
```

## Handing the keys over

- `.env.shared-llm` holds the three keys as `NAME=value` lines. Load it in the other project's environment (cron
  environment, `.env` or secret store). Do not commit it.
- These keys are shared, so one leak affects both projects. If the provider allows, create separate keys for the
  other project in each dashboard (all three allow several keys and revoking one without touching the others). The
  quotas are per account, so separate keys help only with revoking.
- If the keys ever need replacing, replace them in Render and the trading `.env` too.
