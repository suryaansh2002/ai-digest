# Verification log (HANDOVER Section 15)

Checked on 2026-10-18 against:
- **Lumibot 4.6.20**: installed wheel at `.venv/lib/python3.11/site-packages/lumibot/` (released 2026-10-18, the latest on PyPI).
- **QuantHarness** at commit `2e64c7befa75a88d254a426f5f29fa61b0b56732` (`vendor/QuantHarness`).
- **alpaca-py 0.44.0**, **langchain-openai 1.7.2**, **pandas-market-calendars 5.5.0**.
- Official Alpaca and LLM-provider docs (URLs inline), read on 2026-10-18.

Line numbers refer to those exact versions.

Status key:
- ✅ confirmed
- ⚠️ confirmed, and it changes the plan
- ❓ could not be confirmed from source or official docs; needs a live test

---

## Findings that change the architecture or plan (summary)

| # | Finding | Impact |
|---|---|---|
| A1 | **QuantHarness never outputs entry, take-profit or stop-loss prices.** `final_trade_decision` is JSON text with `decision` (LONG/SHORT), `justification`, `risk_reward_ratio` and `forecast_horizon`. **HOLD is explicitly prohibited** by the prompt, and the example JSON has a trailing comma (invalid JSON). (V7) | Our code must derive entry, stop and target. Entry = last price. Stop comes from a deterministic rule (e.g. ATR or swing low; **operator decision**). TP = entry + rr × (entry − stop). `NONE` only ever means a parse failure or error. The model is forced to pick a side every hour, so expect frequent LONG signals on flat charts. The guards and the Section 7 mapping (SHORT closes a long) bound the churn. The `Decision` dataclass stays as is, but `entry`, `take_profit` and `stop_loss` are computed, not parsed. |
| A2 | **No QuantHarness patch is needed for new providers.** `SetGraph(agent_llm, graph_llm, toolkit)` accepts any LangChain chat model, and QuantHarness already ships a native `gemini` provider over Google's OpenAI-compatible endpoint. (V8) | `qh_adapter` builds the graph itself: `SetGraph(router_llm, router_llm, TechnicalTools()).set_graph()`. That skips `TradingGraph._create_llm`, so `patches/` is unnecessary. The router must be a `BaseChatModel` that supports `.bind_tools()`, because the Indicator agent calls it. LangChain's `with_fallbacks()` wrapper does not support `bind_tools`, so failover has to live inside a custom model class. |
| A3 | **Hidden retries.** The Pattern and Trend agents retry each LLM call 3× on *any* exception, sleeping 8 s and 4 s. The OpenAI SDK also retries 2× by default. One 429 can become up to 9 HTTP attempts. (V8, V10) | Build every `ChatOpenAI` with `max_retries=0`. The router owns retries (HANDOVER: max 2, exponential backoff). The router should raise a non-retryable error type once a provider is exhausted, so the agents' 3× loop fails fast. QuantHarness re-raises after its retries, and `qh_adapter` turns that into `NONE`. |
| A4 | **`bars: 30` is too short.** TA-Lib MACD(12,26,9) needs ≥34 bars before the signal line has values; with 30 bars it is all NaN, which the toolkit converts to 0. QuantHarness's own UI sends 45 bars. (V6) | `config.yaml` now sets `run.bars: 45`. |
| A5 | **Cadence syntax.** `"1H"` runs at the top of each *clock* hour (10:00…15:00 ET, 6 runs/day) and misses the open. `"60M"` runs every 60 minutes from session start (≈09:31, 10:31 … 15:31, 7 runs/day). (V1) | `config.yaml` now sets `run.cadence: "60M"`. |
| A6 | **Lumibot's hourly bars are clock-aligned, IEX, 16 minutes late, and the last one is partial.** (V2) | Recommendation: `qh_adapter` fetches bars itself with alpaca-py. It should use an explicit feed, keep RTH only, build **session-aligned** 60-min bars (09:30–10:30, …, 15:30–16:00) and drop the in-progress bar. **Operator decision on feed**; see V2. |
| A7 | **Huge vision payload, plus CWD side effects.** The pattern chart is base64 PNG at dpi=600 (**5751×3518 px**, ~300 KB per call). Both chart functions write `kline_chart.png`, `trend_graph.png` and `record.csv` into the current directory. (V11) | `qh_adapter` renders charts with a lower-dpi copy of `static_util` (or downsizes them) and runs in a per-run temp directory. Calls stay sequential, never threaded. Free tiers often cap image size and tokens, so measure this in Phase 1. |
| A8 | **PDT is gone.** Alpaca says FINRA retired the Pattern Day Trader rule on 2026-06-04: no $25k minimum and no day-trade counting. (V13) | The day-trading-rule caveat in Section 14 is resolved. Reg T and intraday-margin checks still apply. |
| A9 | **A $10k paper account can short by default.** (V13) | Belt and braces: Phase 2 sets `no_shorting: true` through `PATCH /v2/account/configurations` (a config change, not an order), on top of the code guard. Optionally also `max_margin_multiplier: "1"`. |
| A11 | **Free-tier capacity is unproven.** OpenRouter `:free` allows 50 requests/day until a one-time ≥$10 credit purchase (then 1,000/day). Gemini no longer publishes free limits (visible only in AI Studio). NVIDIA's trial terms say "evaluation, not production". (V12) | The load is 350–420 calls/day. Before Phase 1, either buy $10 of OpenRouter credit (counts against the $40 cap; **operator approval**) or plan on the prefilter or 5-ticker mitigation. |
| A10 | **A bracket needs both TP and SL.** It allows `day` or `gtc`, not fractional shares, and can't be modified while legs are open in some cases. The SHORT→close path must cancel the open legs first. (V3, V13) | Use a whole-share **GTC bracket**, with TP computed from the rr (A1). Use OTO stop-only only if we decide to drop TP. Closing a long means cancelling the child legs first, otherwise Alpaca rejects the sell because the legs reserve the quantity. `fractional: false` stays. |

---

## V1. Lumibot `sleeptime` syntax for hourly ⚠️

**Answer.** Valid forms are an int (minutes) or a string `<n><unit>` with unit `S`, `M`/`T`, `H` or `D`. Both `"1H"` and `"60M"` parse, but they schedule differently:
- `"1H"` gives `CronTrigger(hour="*")`, with APScheduler defaulting minute and second to 0. It fires at the top of each local clock hour. Only `force_start_immediately=True` changes the minute, and then it uses "now + 1 min".
- `"60M"` gives `CronTrigger(minute="*")` with `cron_count_target=60`. Every minute tick increments a counter, and the iteration runs when the counter reaches 60.
  - At setup `cron_count = cron_count_target`, so the first tick after the session starts runs immediately (around 09:30–09:31).
  - After each run the counter is set to `runtime // 60`, so the next run is 60 min after the previous *start*.
  - A running iteration blocks the scheduler, and overrunning ticks are skipped.

Evidence:
- `strategies/strategy_executor.py`:
  - `calculate_strategy_trigger()` L1880–1995
  - `_on_trading_iteration()` L1471–1486, L1552–1554
  - `_setup_live_trading_scheduler()` L2208–2233
  - `_sleeptime_to_seconds()` L1827–1851
- Docstring at `strategies/strategy.py` L323–369.

Related details:
- The live loop calls `_setup_market_session()`, which waits for the open before creating the scheduler.
- `is_market_open()` is checked inside every iteration (L1495).
- `minutes_before_closing` defaults to 1 (`_strategy.py` L531).

Impact: use `cadence: "60M"`, which gives 7 iterations/day at roughly :31. On the 27 Nov early close that is 4 iterations (09:31, 10:31, 11:31, 12:31). LLM load per day = 7 × tickers analyzed.

## V2. `get_historical_prices` with hourly Alpaca data ⚠️

**Signature** (`strategies/strategy.py` L4691):
```python
get_historical_prices(asset, length, timestep="", timeshift=None, quote=None, exchange=None,
                      include_after_hours=True, ...) -> Bars
```

Use `bars.pandas_df`. `.df` still exists (`entities/bars.py` L334), but the docs point to `pandas_df`.

**Path for `"1h"` / `"hour"` / `"1 hour"`:**
1. `_parse_timestep` converts it to `(60, "minute")` (L4653–4681).
2. `AlpacaData` has no `supports_native_timestep`; only `bitunix_data.py` does. Lumibot therefore fetches `length × 60` **one-minute** bars and resamples them in pandas with `resample("60min", label="left", closed="left").dropna()` (L4865–4872, L5001–5029).

Properties of the resulting bars:
- **Columns:** `open, high, low, close, volume` (lower-case). Index is a tz-aware `DatetimeIndex` in **America/New_York** (`LUMIBOT_DEFAULT_TIMEZONE`, `data_sources/data_source.py` L21). The timestamp is the **bar start**.
- **Alignment:** clock-aligned (09:00, 10:00, …).
- **Extended hours:** with `include_after_hours=True` (the default), pre- and post-market minutes are included, so you get hourly bars from 04:00 to 19:00. With `include_after_hours=False`, minutes are filtered to 09:30–16:00 *before* resampling (`alpaca_data.py` L1196–1198; the filter applies because the fetched timestep is `minute`). The first bar of the day is then a 30-minute stub labelled 09:00.
- **Delay:** `AlpacaData` defaults to `delay=16` minutes unless `DATA_SOURCE_DELAY` is set (L340–341). Data ends 16 minutes ago.
- **Partial last bar:** an iteration at 10:31 sees data up to 10:15, so the "10:00" bar covers only 15 minutes. `remove_incomplete_current_bar` only handles minute and day bars (L1201–1209).
- **Feed:** `StockBarsRequest` is sent **without `feed`** (L1155–1166). Alpaca then uses its "best available" feed for the subscription, which on the free plan is IEX (see V13). The bar API reference lists `sip` as the schema default, so the docs conflict, and Lumibot gives no way to pin it.
- **Lookback:** `(length // 390) + 1` trading days of minute bars, then trimmed to `length` (L1111–1121, L1212). For 45×60 = 2700 minutes that is 7 trading days, enough even after the RTH filter.

**Impact (A6).** Lumibot's hourly bars are clock-aligned with a 30-minute stub, a partial final bar, a 16-minute lag and an unpinned feed. That is not what we want to feed the agents.

Recommendation: `qh_adapter` fetches bars itself with `alpaca-py`. It requests 1-minute or 30-minute bars with an explicit `feed`, filters to RTH, resamples **session-aligned** (`origin` 09:30) to 60-minute bars and drops the in-progress bar. With iterations at about :31, the newest bar is then complete. Two feed options:
- **IEX (recommended).** Real-time on the free plan and the only data a paper-only account is entitled to. Prices are fine for these 10 liquid names; volume is IEX-only, about 2–3% of the tape.
- **SIP.** Allowed on the free plan only if `end` is ≥15 minutes old. Iterations would have to shift to about :46, and the newest bar would be 15 minutes stale.

**Empirical check (2026-10-18, paper account, market closed, last session Fri 16 Oct): `smoke_alpaca.py --bars 45 --lumibot` passed for all 10 tickers on both paths.**
- **Direct `1Hour`, `feed=iex`:** clock-aligned bar-start timestamps, with extended-hours bars included. For example, SPY has a 16:00 bar with 70 shares of volume. Per-ticker start times vary because pre- and post-market IEX bars are sparse.
- **Lumibot path:** RTH-only, clock-aligned, with the 09:00 stub bar, as predicted. Its SPY hourly volumes are about 40× the IEX volumes (e.g. 4.0M vs 121k for the 10:00 bar). So with no `feed` pinned and data ≥15 minutes old, **Alpaca served SIP, not IEX**. That matches the API reference default, not the FAQ wording.
- **Takeaway:** always pin `feed`. IEX volume is a small slice of the tape. QuantHarness never sees volume (V6), but the prefilter's `volume_mult` does; IEX volume is internally consistent, so compare it only against its own history.

**Operator decision (2026-10-18):** IEX, session-aligned, RTH-only bars built in `qh_adapter` (`run.data_feed`, `run.bar_alignment` in `config.yaml`).

## V3. Order API: bracket/stop orders and overnight TIF ✅

Lumibot side:
- `Strategy.create_order(..., secondary_limit_price=, secondary_stop_price=, secondary_stop_limit_price=, time_in_force="gtc", order_class=Order.OrderClass.BRACKET | OTO | OCO)` (`strategies/strategy.py` L547). The **Strategy API defaults `time_in_force` to `"gtc"`**; constructing `Order` directly defaults to `"day"`.
- `entities/order.py` `_set_order_class_children()` L944–1075: BRACKET requires both a limit and a stop child. OTO takes exactly one of them, so a stop-only OTO is possible.
- `brokers/alpaca.py` `_submit_order()` L1117–1270:
  - Forces `type=market` for BRACKET and OTO entries (L1145), so entries are market orders.
  - Sends `take_profit={limit_price}` and `stop_loss={stop_price[, limit_price]}`, with a single parent `time_in_force`.
  - Rounds stock prices to $0.01 at or above $1.
- Lumibot 4.6.20 bug, harmless for stocks: L1123 `if order.time_in_force != "gtc" or "ioc":` is always true, but it only runs for crypto.

Alpaca side ([Orders at Alpaca](https://docs.alpaca.markets/docs/orders-at-alpaca)):
- A bracket needs both `take_profit.limit_price` and `stop_loss.stop_price`. **`time_in_force` must be `day` or `gtc`.**
- Exit legs activate once the entry fully fills. If one leg is cancelled, the whole group is.
- GTC orders auto-cancel after 90 days, well beyond our run.
- Brackets don't support `extended_hours`. Stops elect on the consolidated print; trailing stops never trigger outside RTH.
- OTO orders cannot be replaced.
- ❓ No page explicitly says the legs persist overnight under gtc. It is implied by gtc, so confirm it in Phase 4 by holding a position overnight.

**Impact (A10):** use a whole-share GTC bracket. Closing a long means cancelling its legs first.

## V4. How Lumibot handles paper mode and which env vars it reads ⚠️

- `credentials.py` L359–365 `ALPACA_CONFIG` reads `ALPACA_API_KEY`, `ALPACA_API_SECRET`, `ALPACA_OAUTH_TOKEN` and `ALPACA_IS_PAPER`. `PAPER = (ALPACA_IS_PAPER.lower() == "true")` if the variable is set, **otherwise `True`**.
- `brokers/alpaca.py` `_update_attributes_from_config()` L486–523: any config key containing "paper" sets `self.is_paper`, and API key/secret take precedence over OAuth.
- The TradingClient is created lazily with `TradingClient(key, secret, paper=self.is_paper)` (L443–452).
- alpaca-py picks `https://paper-api.alpaca.markets` when `paper=True`, else `https://api.alpaca.markets` (`alpaca/trading/client.py` L79–84, `alpaca/common/enums.py` L9–10).

**Lumibot never asserts paper mode.** If `ALPACA_IS_PAPER=false` it trades live.

Our guard in `src/lab/config.py`:
- `require_paper_env()` requires `ALPACA_IS_PAPER` to be exactly `true`; a missing value is refused.
- `assert_paper_client()` checks that `client._base_url == https://paper-api.alpaca.markets`. It works on alpaca-py clients and on Lumibot's `broker.api`.
- Tests are in `tests/test_config.py`.

Phase 2 must call `assert_paper_client(broker.api)` right after building the Lumibot broker, and before `trader.run_all()`.

Also:
- Leave **`LUMIWEALTH_API_KEY` unset.** When it is set, `_Strategy._send_update_to_cloud()` (`strategies/_strategy.py` L3996–4040) pushes portfolio, positions and orders to BotSpot every minute.
- The default `MARKET` is `"NASDAQ"` (`brokers/broker.py` L537). It has the same holidays as NYSE (V5).

## V5. Market calendar: holidays and early closes ✅

How Lumibot decides:
- `Alpaca.is_market_open()` uses `pandas_market_calendars` for `self.market`, default NASDAQ (`brokers/alpaca.py` L554–590).
- `get_time_to_open()` and `get_time_to_close()` use Alpaca's `/v2/clock`, which is authoritative for early closes.

Checked with pandas-market-calendars 5.5.0, NYSE and NASDAQ both:
- **Thu 26 Nov 2026 is absent** (closed).
- **Fri 27 Nov 2026 closes at 13:00 ET.**
- Mon 26 Oct → Wed 25 Nov 2026 contains **23 trading days**.
- US DST ends Sun 1 Nov 2026. All times are computed in America/New_York.

## V6. QuantHarness `kline_data` structure ⚠️

Source: `web_interface.py` `run_analysis()` L301–378 and `agent_state.py`. It is a plain dict of equal-length lists:
```python
{"Datetime": ["2026-10-16 09:30:00", ...],   # naive strings, "%Y-%m-%d %H:%M:%S"
 "Open": [...], "High": [...], "Low": [...], "Close": [...]}   # no Volume
```

How it is used:
- The UI uses `df.tail(45)`.
- Charts are **precomputed** with `static_util.generate_kline_image(kd)` and `generate_trend_image(kd)`, then passed in the initial state:
  ```python
  {"kline_data": kd, "analysis_results": None, "messages": [], "time_frame": "1hour",
   "stock_name": "AAPL", "pattern_image": <b64>, "trend_image": <b64>}
  ```
  The graph is then run with `graph.invoke(state)`.
- The kline chart uses the last 40 bars and the trend chart the last 50.
- The Indicator agent puts the whole `kline_data` JSON into its system prompt.
- Indicator tools return the last 28 values; `compute_macd`'s `macd` line returns all of them (`graph_util.py` L320–461).
- **MACD(12,26,9) needs ≥34 bars** before the signal line has values, hence `bars: 45` (A4).

Datetime strings carry no tz. We pass NY local times and record the tz in the journal.

## V7. QuantHarness `final_trade_decision` format ⚠️

Source: `decision_agent.py` L20–101. `final_trade_decision` is the raw `response.content` string. The prompt asks for:
```
{ "forecast_horizon": "...", "decision": "<LONG or SHORT>",
  "justification": "...", "risk_reward_ratio": "<float between 1.2 and 1.8>", }
```

Notes:
- The example is wrapped in a ``` fence, has a **trailing comma** and declares `risk_reward_ratio` as a string.
- "HOLD is prohibited."
- There are **no price levels**.
- The UI's parser (`web_interface.py` L423–482) slices from the first `{` to the last `}` and calls `json.loads`; on failure it returns the raw text.

**Impact (A1):** our strict parser should:
- strip any code fence,
- take the `{…}` span,
- remove trailing commas,
- `json.loads` it,
- require `decision ∈ {LONG, SHORT}` (case-insensitive),
- coerce `risk_reward_ratio` to a float clamped to [1.2, 1.8] or `None`.

Anything else becomes `NONE` with the raw text logged. Entry, stop and TP are computed by our code.

## V8. Passing models and config into the graph without the web UI; MiniMax wiring ✅

- `TradingGraph(config: dict)` (`trading_graph.py` L45–74) builds `agent_llm` and `graph_llm` via `_create_llm(provider, model, temperature)`.
  - Providers: `openai`, `anthropic`, `qwen`, `minimax`, `minimax_cn` and **`gemini`**. Gemini is new and missing from HANDOVER.
  - Keys come from config (`api_key`, `gemini_api_key`, …) or from env (`OPENAI_API_KEY`, `GOOGLE_API_KEY`, `MINIMAX_API_KEY`, …).
- **MiniMax and Gemini** are both plain `ChatOpenAI(model=, temperature=, api_key=, openai_api_base=<url>)` (L243–259):
  - MiniMax uses `https://api.minimax.io/v1`, with temperature clamped to (0, 1].
  - Gemini uses `https://generativelanguage.googleapis.com/v1beta/openai/`.
- Which model handles which role (`graph_setup.py` L28–80):
  - **Indicator** uses `graph_llm` with tool calling.
  - **Pattern** and **Trend** use `agent_llm` only for the tool-call fallback when no image is precomputed; their vision call uses `graph_llm`.
  - **Decision** uses `graph_llm`.
  - With precomputed images, `agent_llm` is never called.
- Simplest integration, with no vendor patch (A2):
  ```python
  sys.path.insert(0, "vendor/QuantHarness")   # flat modules: `from default_config import ...`
  from graph_setup import SetGraph; from graph_util import TechnicalTools
  graph = SetGraph(llm, llm, TechnicalTools()).set_graph()
  ```
  Here `llm` is our router-backed `BaseChatModel`.
- Importing `web_interface.py` would import Flask and build a default `TradingGraph`, so we never import it (rule 7).

**Calls per decision, with precomputed images:**

| Agent | Calls | Notes |
|---|---|---|
| Indicator | ≥2, ≤6 | Text with tool calls: one call to request tools, then up to 5 follow-ups (`indicator_agent.py` L54–101) |
| Pattern | 1 | Vision |
| Trend | 1 | Vision |
| Decision | 1 | Text |

That is **at least 5 calls and 2 images per decision**, typically 5–6. Without precomputed images it would be 7+.

## V9. `time_frame` label format ✅

`web_interface.py` L344–356 maps the UI's `"1h"` to `"1hour"` (`m` → `min`, `d` → `day`). The label is free text interpolated into the prompts ("the OHLC data provided is from a 1hour intervals"); nothing parses it. Use `"1hour"`.

## V10. Token usage capture per call, including images ✅

- `langchain-openai` 1.7.2 `ChatOpenAI` returns `AIMessage.usage_metadata` (`input_tokens`, `output_tokens`, `total_tokens`).
- Image tokens are counted inside `input_tokens` by the provider; there is no separate image count, so the router counts images itself from the message content.
- `include_response_headers=True` (default False; `chat_models/base.py` L1167) puts HTTP headers in `response_metadata["headers"]`, which is how the router reads `x-ratelimit-*` headers where providers send them.
- `langchain_core.callbacks.get_usage_metadata_callback()` aggregates usage across a whole `graph.invoke`.
- The router should also set `max_retries=0` (A3).

## V11. Chart rendering system dependencies ✅

- `graph_util.py` and `static_util.py` call `matplotlib.use("Agg")`, so rendering is headless. Rendering worked headless on macOS with the venv.
- Fonts: "Helvetica Neue", "Arial", then "DejaVu Sans" (`color_style.py`). DejaVu ships with matplotlib, so a slim Docker image needs no extra fonts; it just logs font-fallback warnings.
- Set `MPLCONFIGDIR` to a writable path in containers.
- Measured on synthetic 45-bar data:

| Chart | Size | base64 | Render time |
|---|---|---|---|
| Pattern image | **5751×3518 px** | ~306 KB | 0.7 s |
| Trend image | 1200×600 px | ~56 KB | 0.35 s |

- Both functions write `kline_chart.png`, `trend_graph.png` and `record.csv` into the CWD (A7).

## V12. Gemini / OpenRouter / NVIDIA ⚠️ (partly ❓)

All three expose OpenAI-compatible chat completions, so they plug into `ChatOpenAI(base_url=...)` and need no QuantHarness patch (A2). Free-tier capacity is the binding constraint. Each decision makes 5–6 calls, including 2 images and 1 tool-calling call; at 10 tickers × 7 iterations that is **350–420 calls/day**.

| | Gemini (AI Studio) | OpenRouter `:free` | NVIDIA API catalog |
|---|---|---|---|
| Base URL | `https://generativelanguage.googleapis.com/v1beta/openai/` ([docs](https://ai.google.dev/gemini-api/docs/openai)) | `https://openrouter.ai/api/v1` ([docs](https://openrouter.ai/docs/quickstart)) | `https://integrate.api.nvidia.com/v1` ([docs](https://docs.api.nvidia.com/nim/reference/llm-apis)) |
| Vision via compat layer | ✅ base64 `image_url` data URI, shown in the official example | Per model; the live models API lists `input_modalities` | ✅ for VLMs; base64 data URIs on the hosted catalog ❓ |
| Tool calling | ✅ shown in the official example (compat layer is still marked "beta") | Per model, via `supported_parameters` containing `tools` | ❓ inconsistent; `llama-3.2-90b-vision-instruct` says "Function Calling: Not supported" |
| Candidate models (vision and tools) | Free tier on the [pricing page](https://ai.google.dev/gemini-api/docs/pricing): `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-2.5-flash`, plus flash-lite variants | `google/gemma-4-31b-it:free`, `google/gemma-4-26b-a4b-it:free`, `thinkingmachines/inkling:free` (from `/api/v1/models` on 2026-10-18) | `nvidia/nemotron-3.5-super-vl-120b-a12b`, `google/gemma-4-31b-it` (tool calling ❓) |
| Free limits | ❓ **No longer published**; visible only in AI Studio (login). Limits are **per project**, and RPD resets at midnight Pacific ([rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)) | **20 RPM; 50 requests/day** with fewer than 10 credits ever purchased; **1,000/day after a one-time ≥$10 credit purchase** ([limits](https://openrouter.ai/docs/api-reference/limits)) | ❓ Not on an official page. NVIDIA staff on the forums say about 40 RPM and that credits were removed |
| Data use | Free tier: Google uses prompts and outputs to improve products, **with human review** ([terms](https://ai.google.dev/gemini-api/terms)) | OpenRouter stores no prompts by default; the upstream provider's policy applies (Gemma `:free` is served by Google AI Studio) ([privacy](https://openrouter.ai/docs/guides/privacy/data-collection)) | Trial terms: for "**internal testing and evaluation, not in production**"; NVIDIA may use content to improve its models ([trial ToS PDF](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf)) |

Impact:
- **OpenRouter without credits (50/day) cannot carry the load.** With a one-time $10 purchase (1,000/day) it can, for both primary and fallback use. That spend counts against the $40 cap and needs operator approval (Section 9, mitigation 4).
- **Gemini free capacity is unknown until you read the numbers in AI Studio.** Phase 1 must record them in `docs/llm_baseline.md`.
- **NVIDIA's trial terms say "not in production."** A month-long unattended paper run is arguably evaluation, but treat NVIDIA as the last-resort fallback, and note that vision-model tool calling is unproven.
- Prompts contain only public market data (Section 9 privacy note). Free tiers train on that data, which is acceptable here.

## V13. Alpaca: data feed, bracket/fractional, paper reset, day-trading rules ⚠️

**Data:**
- IEX is the only feed usable without a subscription.
- Historical SIP is allowed on the free plan only if `end` is ≥15 minutes old.
- The latest-data SIP endpoints need a subscription.
- The `/v2/stocks/bars` default feed is the "best" one for your subscription (IEX for free users) per the FAQ, while the API reference schema lists `sip`. **Always pass `feed` explicitly.**
- "As an Alpaca Paper Only Account holder, you are only entitled to … IEX market data."
- The historical rate limit on Basic is 200 requests/min.
- Bar timestamp = left edge (bar start).
- Hourly bars are built from minute bars, which include extended-hours trades. There is no RTH-only parameter (❓ not stated explicitly).
- Sources: [historical stock data](https://docs.alpaca.markets/docs/historical-stock-data-1), [market data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq), [about market data](https://docs.alpaca.markets/docs/about-market-data-api), [stock bars reference](https://docs.alpaca.markets/reference/stockbars), [paper trading](https://docs.alpaca.markets/docs/paper-trading).

**Bracket:** see V3.

**Fractional:**
- Allowed only for market, limit, stop and stop-limit orders with **TIF=day**. No GTC, and no fractional shorting ([fractional trading](https://docs.alpaca.markets/docs/fractional-trading)).
- Fractional brackets are ❓ not documented; forum reports say they are rejected ("fractional orders must be simple orders").
- Brackets accept day or gtc, fractional orders only day, so **keep `fractional: false`** to get GTC brackets.

**Paper balance reset:**
- You can no longer reset a paper account. You **delete it and create a new one** from the dashboard: account number (top-left) → "Open New Paper Account", with a configurable starting balance (default $100k).
- A new paper account **needs new API keys**.
- Paper simulation quirks: no dividends, fills at the NBBO, random partial fills 10% of the time.
- Source: [paper trading](https://docs.alpaca.markets/docs/paper-trading).

**Day-trading rules (A8):**
- FINRA retired PDT on 2026-06-04. Alpaca removed the PDT designation, the $25k minimum and day-trade counting, and replaced them with intraday buying power and margin checks. Intraday 4× margin needs $2k.
- The PDT fields (`pattern_day_trader`, `daytrade_count`, …) were removed from the account API by 2026-07-06.
- Whether paper follows the new framework is ❓ not stated.
- Sources: [Alpaca blog, 2026-04-27, updated 2026-06-04](https://alpaca.markets/blog/finra-retires-the-pdt-rule-introducing-alpacas-new-intraday-margin-framework/), [intraday margin rule](https://docs.alpaca.markets/us/docs/the-intraday-margin-rule).

**Shorting (A9):**
- Accounts with ≥$2k equity get margin and shorting, and paper supports both.
- `PATCH /v2/account/configurations {"no_shorting": true}` makes the account long-only. The reference lists the paper server. ❓ Confirm with a GET after setting it.
- Source: [patch account config](https://docs.alpaca.markets/reference/patchaccountconfig-1).

**Trading API rate limit:** 200 requests/min per account, then HTTP 429 ([usage limit](https://alpaca.markets/support/usage-limit-api-calls)).

## V14. Free earnings-calendar source ✅

**Recommended: Alpha Vantage `EARNINGS_CALENDAR`** ([docs](https://www.alphavantage.co/documentation/#earnings-calendar)).
- One call **with no `symbol`** and `horizon=3month` returns every US company expected to report, as CSV: `symbol,name,reportDate,fiscalDateEnding,estimate,currency,timeOfTheDay`.
- The free key allows 25 requests/day ([premium](https://www.alphavantage.co/premium/)). One call per day pre-market covers the whole candidate pool, filtered locally.

**Fallback / cross-check: Finnhub `/calendar/earnings`** ([docs](https://finnhub.io/docs/api/earnings-calendar)).
- Free tier allows 60 calls/min and is licensed for personal use.
- Adds BMO/AMC timing.

Rejected:
- Nasdaq's calendar has no official public API.
- yfinance is unofficial and for personal use only.
- FMP's free-tier coverage could not be verified.

This needs an `ALPHAVANTAGE_API_KEY` in Phase 8. It is non-blocking.

## V15. Telegram library; Lumibot's built-in Telegram ✅

- **Library:** `python-telegram-bot==22.8` (async, with `Application.run_polling()` for long polling), pinned in `pyproject.toml`. The smoke script uses raw Bot API calls via `requests`.
- **Lumibot built-in:** `lumibot/components/notifications/telegram.py` `TelegramNotificationProvider` is **send-only**: it POSTs to `sendMessage` and has no command handling.
  - It reads **`TELEGRAM_BOT_TOKEN`**, the same name we use, plus **`TELEGRAM_CHAT_ID`**.
  - It only sends when a strategy calls `self.notify(...)` (`strategies/_strategy.py` L998–1000, L4207).
  - We don't set `TELEGRAM_CHAT_ID` and never call `notify`, so it stays inert. Process B owns Telegram, as planned.
