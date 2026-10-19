# HANDOVER: Multi-Agent LLM Intraday Paper-Trading Lab (v2)

> **For Claude Code.** Read this whole file before writing any code.
> Prepared: 2026-10-18 (v2, after operator Q&A). Status: research done, nothing built yet.
> Everything marked **[VERIFY]** is an assumption that has not been confirmed against source code or docs. Confirm it before relying on it.
>
> **Phase 0 update (2026-10-18):** Section 15 items have been checked against Lumibot 4.6.20, QuantHarness `2e64c7b` and official docs. Details are in `docs/verification.md`. Resolved notes below are marked **[✅ V#]** (confirmed) or **[⚠️ V#]** (corrected). **Findings that change the plan:**
> 1. **QuantHarness outputs only LONG/SHORT plus a risk-reward ratio.** It gives no entry, stop or target, and the prompt forbids HOLD. Our code must compute the stop (rule to be decided) and the target (TP = entry + rr × risk). `NONE` only means a parse failure. (A1)
> 2. **No QuantHarness patch is needed.** Build the graph with `SetGraph(llm, llm, TechnicalTools())` using a router-backed chat model that supports `bind_tools`. Gemini is already a native provider. Disable SDK retries, because the agents retry 3× internally. (A2, A3)
> 3. **Bars: 45, not 30**, because MACD needs ≥34. **Cadence: `"60M"`, not `"1H"`**, because `"1H"` fires on clock hours and misses the open. (A4, A5)
> 4. **Fetch bars in `qh_adapter` with alpaca-py**, session-aligned, RTH only, explicit feed, with the in-progress bar dropped. Lumibot's hourly path is clock-aligned, 16 minutes delayed, has a partial last bar and an unpinned feed. (A6)
> 5. **Free-tier capacity is the main risk.** OpenRouter `:free` allows 50/day without a one-time $10 credit purchase. Gemini's free limits are visible only in AI Studio. (A11)
> **Deployment changed (2026-10-18, operator decision):** the system is **co-hosted inside ai-digest on Render** (free plan, 512 MB shared), with **MongoDB Atlas** as the journal (`trading_lab`). Details and measurements are in `docs/deployment.md`. Consequences that override parts of this document:
> - **Lumibot is no longer in the runtime.** An always-on light service (`lab.service`) schedules iterations from Alpaca's calendar. Each iteration runs as a child process (`python -m lab.iteration`) so its memory and any crash stay out of ai-digest.
> - **Section 5's "two processes" became "one light service plus an hourly child".** The trader and bot now share a process, so the external uptime pinger on `/trading/health` covers process death.
> - **The journal moved from SQLite to MongoDB** (Section 12 tables became collections, with bars embedded per decision). Env vars are `TRADING_*`-prefixed. QuantHarness is fetched at its pinned commit instead of being a submodule.
> - **Chart DPI is capped at 150** (upstream 600 dpi peaked at ~570 MB). Measured under Render's limits, a full iteration peaked at **423 MB of 512 MB** with no OOM.
>
> **Operator decisions (2026-10-18):**
> - **Stop:** entry − 1.5 × ATR(14) on hourly bars, clamped to 0.2–8%. **Target:** entry + rr × risk.
> - **Bars:** IEX feed, session-aligned, RTH only.
> - **LLM:** free tiers only (no paid fallback, no OpenRouter credit purchase). NVIDIA is primary, then Gemini, then OpenRouter (50/day).
> - **Phase 0 status:** acceptance passed. `smoke_alpaca.py` passed for all 10 tickers on a fresh $10,000 paper account. The Telegram token works; the operator's chat ID is still to be set (the allowlist held the bot's own ID).
>
> **Phase 1 status (2026-10-18): acceptance passed.** 10/10 parsed decisions, baseline in `docs/llm_baseline.md`, 54 unit tests.
> - Primary model: NVIDIA `nemotron-3.5-super-vl-120b-a12b` (thinking off). Fallbacks: OpenRouter's copy of the same model, then Gemini `gemini-3.8-flash`.
> - Measured 5.8 calls and ~68 s per decision, about 406 calls/day. NVIDIA alone covers the load on free access.
> - Router failover was exercised for real: NVIDIA 500s led to a Gemini failover, tagged `mixed:`.
>
> 6. **PDT rule retired** (FINRA, 2026-06-04). Paper accounts **can short by default**; we'll set `no_shorting: true`. Paper "reset" now means **creating a new paper account, which comes with new keys**. (A8, A9)

---

## 1. TL;DR

Build a local system that:

1. **Every hour** during US market hours, fetches recent price bars for a **10-ticker** watchlist of US stocks and ETFs from Alpaca.
2. Sends those bars to a **multi-agent LLM decision engine** (QuantHarness, formerly QuantAgent), which returns LONG/SHORT plus entry, exit and stop levels.
3. Passes each decision through **deterministic Python risk guards** (long-only by default).
4. Places orders on an **Alpaca paper account ($10,000 starting balance)** via **Lumibot**. Overnight holds are allowed.
5. Logs every input, decision, order, fill, LLM call and rate-limit event.
6. Reports to the operator through a **Telegram bot**: two digests a day, immediate critical alerts, and control commands.
7. Runs unattended for **about one month**, then gets analyzed against simple baselines.

**Paper trading only. Never live money.**

---

## 2. Operator profile and constraints

| Item | Value |
|---|---|
| Goal | Run a credible multi-agent LLM system on paper money for about a month, understand its architecture, analyze performance. Longer-term: build own system. |
| Skill | Strong coder |
| Markets | US stocks and ETFs only |
| Broker | Alpaca **paper** account, starting balance **$10,000** |
| Cadence | **Hourly** (15-minute is a possible later experiment) |
| Watchlist | 10 tickers, static for month 1 (Section 8). A watchlist engine runs in shadow mode only (Phase 8). |
| Positions | **Overnight holds allowed** (`flatten_eod: false`). **Long-only** (`allow_short: false`). |
| LLM | **Free tiers for month 1:** Google Gemini, OpenRouter, NVIDIA. Must be **vision-capable** (Section 9). |
| Budget | Target $0 LLM spend in month 1. Hard cap stays at **$40/month** if any paid fallback is ever used. |
| Notifications | Telegram: alerts plus control commands. Digests **twice a day**; critical alerts immediately. |
| Operator location | Singapore (UTC+8). The US session is overnight local time, so the bot must run unattended on an always-on machine. |
| Build start | **Mon 19 Oct 2026** |
| Run start (target) | **Mon 26 Oct 2026**, once all acceptance criteria pass |
| Phase "Lumibot AI template test" | **Skipped** (operator decision). Go straight to the combined system. |

### Time-zone and calendar notes
- US regular session: 09:30–16:00 America/New_York.
- Until US DST ends on **Sun 1 Nov 2026**: 21:30–04:00 SGT. After that: 22:30–05:00 SGT. The run spans this shift.
- All code uses `America/New_York` internally. Never hardcode SGT offsets. Telegram digest times are computed relative to the market calendar.
- Market holiday: **Thu 26 Nov 2026 (Thanksgiving)**, closed. **Fri 27 Nov** is an early close (13:00 ET) **[✅ V5: pandas-market-calendars 5.5.0, NYSE and NASDAQ]**. Lumibot handles both: `is_market_open()` uses pandas-market-calendars, and time-to-close comes from Alpaca's `/clock` **[✅ V5]**. The window has 23 trading days.
- Planned run window: **Mon 26 Oct → Wed 25 Nov 2026**, about 23 trading days.

---

## 3. Hard rules (non-negotiable)

1. **Paper only.** Startup must hard-fail unless the Alpaca endpoint is the paper API. No code path may enable live trading.
2. **Secrets in `.env` only.** Commit `.env.example`, never `.env`. Add `.env` to `.gitignore` before the first commit. Never send secrets to Telegram or to LLM prompts.
3. **Budget and rate-limit safety.** Track every LLM call. Over the dollar cap, or when all providers are rate-limited, skip LLM calls and log/alert. Never retry in a tight loop.
4. **Risk guards live in code, not prompts.** The LLM can never bypass position limits, loss limits or long-only.
5. **Fail closed on bad output.** Unparseable or invalid decision means **no trade**, and the raw output is logged.
6. **Pin versions.** Pin the Lumibot version, the QuantHarness commit hash and the primary LLM model ID for the whole run.
7. **Don't run QuantHarness's Flask web UI.** Use its Python API only.
8. **Telegram bot answers only the operator's chat ID.** Destructive commands need explicit confirmation.

---

## 4. Decisions made and why

### 4.1 Chosen stack

| Layer | Project | Role | Why |
|---|---|---|---|
| Engine | **Lumibot** (`Lumiwealth/lumibot`, ~2.1k stars, active since 2020, GPL-3.0) | Scheduling, market calendar, Alpaca paper broker, orders, positions, logging | Mature; same strategy code for backtest, paper and live; Alpaca is first-class |
| Brain | **QuantHarness** (`Y-Research-SBU/QuantHarness`, formerly QuantAgent; ~2.9k stars, MIT, arXiv:2509.09995) | Multi-agent LLM decision on recent OHLC bars: Indicator, Pattern, Trend and Risk agents, plus a Decision agent | Designed for intraday, price-driven decisions; supports 1m–1d timeframes; Python API returns a structured trade decision |
| Ops | **Telegram bot** (python-telegram-bot or similar, long polling) | Digests, alerts, control commands | Operator is asleep during the US session; needs async visibility and a kill switch |
| Optional later | **TradingAgents** (`TauricResearch/TradingAgents`, ~98k stars) | Once-a-day pre-market filter | Best-studied design, but daily-only with no execution |

### 4.2 Rejected alternatives (don't revisit without a new reason)

| Project | Reason rejected |
|---|---|
| TradingAgents (as main brain) | One decision per ticker per date; no broker execution |
| ai-hedge-fund (virattt) | Educational simulation; no order placement |
| Vibe-Trading (HKUDS) | Research/backtest workspace; README says no trade execution |
| AI-Trader (HKUDS) | Hosted marketplace platform, not a local Alpaca loop |
| PrettyGoodTrader | 0 stars, single maintainer, alpha. Operator rejected it for lack of validation. |
| TradingGoose, TradingCrew, AutoTrader-AgentEdge | Small, unvalidated forks |
| QuantDinger | AI is a research/pre-trade filter, not an agent trader; heavy stack; frontend not open source |
| OpenAlice | Self-described experimental, beta trading layer |
| FinRL-X | ML/RL, not LLM agents |
| Alpaca MCP server | Interactive chat tooling, not an unattended scheduler |

---

## 5. Target architecture

Two long-running processes share one SQLite journal:

```
┌──────────── Process A: Trader (Lumibot) ────────────┐      ┌──── Process B: Telegram ops bot ────┐
│ QHStrategy.on_trading_iteration()  (hourly)          │      │ long-polling, allowlisted chat ID   │
│  0. read control flags (paused?) from journal        │◄────►│ writes control flags (pause/resume) │
│  for ticker in watchlist:                            │      │ reads journal + Alpaca (read-only)  │
│   1. bars = last 30 hourly bars (Alpaca via Lumibot) │      │ /flatten → Alpaca close-all + pause │
│   2. gate = prefilter(bars)            (no LLM)      │      │ scheduler: 2 digests/day            │
│   3. decision = qh_adapter.decide()    (LLM router)  │      │ alert sender: reads alerts queue    │
│   4. intent = map_decision(decision, position)       │      └──────────────────────────────────────┘
│   5. intent = risk_guards.apply(intent, account)     │
│   6. submit via Lumibot → Alpaca PAPER               │                 ▲
│   7. journal.record(...); heartbeat; enqueue alerts  │─────────────────┘ (alerts table)
└──────────────────────────────────────────────────────┘
          │                         │
          ▼                         ▼
   Alpaca paper API        LLM router (Gemini / OpenRouter / NVIDIA,
                           OpenAI-compatible endpoints, rate-limit aware)
```

Why two processes: a Telegram outage or bug must never stop trading, and a trader crash must still be reported (the bot detects a missing heartbeat).

Module boundaries:
- `qh_adapter`: the only module that imports QuantHarness. Bars in, typed `Decision` out.
- `llm_router`: provider selection, fallback, rate-limit tracking, usage and cost logging.
- `risk_guards`, `sizing`: pure functions, fully unit-tested.
- `journal`: append-only SQLite plus Parquet. Also holds `control`, `alerts` and `heartbeat` tables.
- `telegram_bot`: no trading logic. Reads state, writes control flags, and (only for `/flatten`) calls Alpaca to close positions.

---

## 6. Repo layout

```
trading-lab/
├── HANDOVER.md
├── README.md
├── .env.example
├── .gitignore                   # .env, data/, *.db, *.parquet, logs/
├── config.yaml
├── pyproject.toml               # pinned deps
├── vendor/QuantHarness/         # git submodule pinned to a commit hash
├── src/lab/
│   ├── strategy_qh.py           # Lumibot strategy (Process A)
│   ├── qh_adapter.py
│   ├── llm_router.py
│   ├── decision.py              # Decision / OrderIntent dataclasses
│   ├── risk_guards.py
│   ├── sizing.py
│   ├── prefilter.py
│   ├── journal.py               # incl. control, alerts, heartbeat tables
│   ├── alerts.py                # alert types + enqueue helpers
│   ├── watchlist_engine.py      # shadow mode only in month 1 (Phase 8)
│   ├── config.py
│   └── telegram_bot/            # Process B
│       ├── main.py
│       ├── commands.py
│       ├── digests.py
│       └── auth.py              # chat-ID allowlist
├── scripts/
│   ├── smoke_alpaca.py
│   ├── smoke_llm.py             # one vision call per provider
│   ├── smoke_qh.py
│   ├── smoke_telegram.py        # sends a test message, prints chat ID from getUpdates
│   ├── run_trader.py
│   ├── run_bot.py
│   └── analyze.py
├── deploy/
│   ├── docker-compose.yml       # trader + bot, restart: unless-stopped
│   └── systemd/                 # alternative to Docker
├── notebooks/analysis.ipynb
├── tests/
└── data/                        # gitignored
```

---

## 7. Phase plan

Work through the phases in order. Don't start a phase until the previous phase's acceptance criteria pass.

| Phase | Target dates (2026) |
|---|---|
| 0 Setup + verification | Mon 19 Oct |
| 1 LLM providers + QuantHarness standalone | Tue 20 Oct |
| 2 Integration strategy + risk guards | Wed 21 – Thu 22 Oct |
| 3 Telegram bot | Thu 22 Oct (in parallel) |
| 4 Deploy + dry-run session | Fri 23 Oct (US session = Fri night SGT) |
| 5 Month-long paper run | Mon 26 Oct → Wed 25 Nov |
| 6 Analysis | from Thu 26 Nov |
| 8 Watchlist engine (shadow) | anytime after Phase 2, non-blocking |

If a phase slips, the run start slips. **Don't start the month-long run with failing acceptance criteria.**

### Phase 0: Setup and verification (Mon 19 Oct)
1. Scaffold the repo per Section 6, Python 3.11 (conda recommended because of TA-Lib).
2. Add QuantHarness as a submodule; **record the commit hash** in `config.yaml`.
3. Pin Lumibot (latest stable release at build time).
4. Install TA-Lib (`conda install -c conda-forge ta-lib` if pip fails).
5. `smoke_alpaca.py`: confirm the paper endpoint, account equity ≈ $10,000, and fetch 30 hourly bars for each watchlist ticker.
6. Resolve every **[VERIFY]** item in Section 15. Write findings to `docs/verification.md`.

Acceptance: smoke script passes for all 10 tickers; all Section 15 items answered.

### Phase 1: LLM providers and QuantHarness standalone (Tue 20 Oct)
1. Read QuantHarness: `trading_graph.py`, `graph_setup.py`, `decision_agent.py`, `default_config.py`, `web_interface.py`, `graph_util.py`, `static_util.py`.
2. **Provider support:** QuantHarness natively supports OpenAI, Anthropic, Qwen, MiniMax and **Gemini**. MiniMax and Gemini are both `ChatOpenAI(openai_api_base=...)` **[✅ V8]**. Gemini, OpenRouter and NVIDIA all offer OpenAI-compatible endpoints; base URLs and vision support are confirmed, but tool calling on NVIDIA VLMs is unproven **[⚠️ V12]**. ~~Add a generic `openai_compatible` provider as a patch.~~ **No patch needed [⚠️ V8/A2]:** `qh_adapter` builds the graph with `SetGraph(llm, llm, TechnicalTools()).set_graph()`, where `llm` is the router's `BaseChatModel` (it must support `bind_tools`).
3. Build `llm_router.py` (Section 9).
4. `smoke_llm.py`: one image + text call per configured provider/model, printing latency, token usage and any rate-limit headers.
5. Work out the exact `kline_data` format and replicate it from Alpaca bars **[✅ V6: dict of lists `Datetime` (naive "%Y-%m-%d %H:%M:%S"), `Open`, `High`, `Low`, `Close`; no Volume; charts precomputed via `static_util`]**. Work out the `final_trade_decision` format and write a strict parser into `Decision` **[⚠️ V7: JSON-ish text with `decision` LONG|SHORT, `justification`, `risk_reward_ratio`, `forecast_horizon`. There are no price levels, so `entry`/`take_profit`/`stop_loss` are computed by our code, not parsed. HOLD is prohibited, so `NONE` means parse failure.]**:
   ```python
   @dataclass
   class Decision:
       ticker: str
       ts: datetime              # bar close time (America/New_York)
       direction: Literal["LONG", "SHORT", "NONE"]
       entry: float | None
       take_profit: float | None
       stop_loss: float | None
       risk_reward: float | None
       rationale: str
       model: str                # which model actually served the decision
       raw: str
   ```
6. `smoke_qh.py`: one decision for each of 10 tickers using the primary model; record latency, calls per decision, tokens per decision and rate-limit headroom.

Acceptance: 10 parsed decisions; `docs/llm_baseline.md` records calls per decision, latency and **projected daily request count against each provider's free-tier limits**. Parser unit tests cover malformed output, which yields `NONE`.

### Phase 2: Integration strategy and risk guards (Wed 21 – Thu 22 Oct)
`src/lab/strategy_qh.py`, a Lumibot `Strategy` subclass. Illustrative only; adjust to real APIs:

```python
class QHStrategy(Strategy):
    def initialize(self):
        self.cfg = load_config()
        self.sleeptime = self.cfg.run.cadence                 # [⚠️ V1] "60M" (session-aligned); "1H" = clock hours
        self.journal = Journal(self.cfg.journal.path)
        self.router = LLMRouter(self.cfg.llm, self.journal)
        self.qh = QHAdapter(self.cfg.qh, self.router)

    def on_trading_iteration(self):
        self.journal.heartbeat()
        if self.journal.control("paused"):
            self.journal.skip_all(reason="paused"); return
        acct = self.snapshot_account()
        for ticker in self.cfg.watchlist:
            bars_df = self.qh.fetch_bars(ticker)  # [⚠️ V2] own alpaca-py fetch; Lumibot's "1h" is clock-aligned, 16-min delayed, partial last bar
            if not prefilter.should_analyze(bars_df, self.cfg.prefilter):
                self.journal.skip(ticker, "prefilter"); continue
            if not self.router.has_capacity():
                self.journal.skip(ticker, "rate_limit_or_budget"); alerts.capacity_exhausted(); continue
            decision = self.qh.decide(ticker, bars_df)          # never raises; NONE on error
            intent = map_decision(decision, acct.position(ticker), self.cfg.risk)
            intent = risk_guards.apply(intent, acct, self.cfg.risk)
            order = self.execute(intent)                        # respects DRY_RUN
            self.journal.record(ticker, bars_df, decision, intent, order)
```

**Rate-limit pacing:** 10 tickers per hour means bursts of LLM calls. Process tickers sequentially, with the router enforcing per-minute limits. If an iteration can't finish before the next one, skip the remaining tickers, log it and alert.

**Decision → intent mapping (long-only):**

| QuantHarness says | No position | Already long |
|---|---|---|
| LONG | Buy, sized by `sizing.py`, as a whole-share **GTC bracket**: market entry, stop from our stop rule, TP = entry + rr × (entry − stop) **[✅ V3: Lumibot `create_order(order_class=BRACKET, secondary_limit_price, secondary_stop_price)`; Alpaca brackets need both legs, TIF day/gtc; OTO allows stop-only]** | Hold |
| SHORT | Do nothing | **Close the long.** Cancel the bracket legs first, because they reserve the qty **[⚠️ V3]** |
| NONE / invalid | Do nothing | Hold |

**Sizing ($10k account):**
- `qty = floor(min(max_position_pct × equity, cash_available) / price)`. With defaults that's about $1,000 per position.
- Risk cap: `qty ≤ floor(max_risk_per_trade_pct × equity / (entry − stop))`, i.e. at most about $100 at risk per trade.
- Reject if `qty < 1`. Fractional shares are optional and off by default **[⚠️ V13: fractional orders are DAY-only simple orders; fractional brackets are undocumented and reportedly rejected. Keep `fractional: false`.]**

**Risk guards** (pure functions with unit tests; defaults approved by operator):

| Guard | Default |
|---|---|
| Paper-endpoint assertion | always on |
| Long-only | `allow_short: false` |
| Max position size | 10% of equity (~$1,000) |
| Max gross exposure | 60% of equity |
| Max open positions | 5 (of the 10-ticker watchlist) |
| Max risk per trade | 1% of equity |
| Daily loss limit | −3% of start-of-day equity, then no new entries that day; send a critical alert |
| Max orders per ticker per day | 4 |
| Stop-loss sanity | below entry for longs, 0.2%–8% from price |
| Stale data | reject if the latest bar is older than 2× cadence |
| Duplicate order | reject if an open order exists for the ticker |
| Market hours only | regular session only |
| Overnight holds | allowed (`flatten_eod: false`). Stops stay active overnight as GTC orders **[✅ V3: bracket TIF may be `gtc`; Lumibot's `create_order` defaults to gtc. Legs persisting overnight is implied, not stated; confirm in Phase 4.]** |

Acceptance: unit tests pass; one session with `DRY_RUN=true` completes; the journal shows all 10 tickers processed or skipped with reasons.

**As built (2026-10-18). These are deviations from the illustrative code above:**
- **Execution goes through `src/lab/broker.py` (alpaca-py, paper client), not Lumibot's order API.** Lumibot still provides scheduling (`sleeptime "60M"`), the market calendar and session lifecycle. Reasons:
  - The Telegram bot's `/flatten` needs the same broker code without running Lumibot.
  - Closing a long must be sequenced: cancel the bracket legs, wait until they're gone, then sell.
  - It's testable with fakes.
  - Both the Lumibot broker and the alpaca-py client are paper-asserted at startup.
- **Iteration logic lives in `src/lab/trading_core.py`.** `QHStrategy` is a thin wrapper around it, and `scripts/run_trader.py --once` runs one iteration outside Lumibot, always in dry-run.
- **The stale-data guard is calendar-relative.** A bar is stale if the latest one is older than the newest session bar that should exist by now. A wall-clock "2× cadence" rule would block every 09:31 and Monday iteration, when the newest complete bar is legitimately the previous close.
- **Entries re-anchor to the live price.** The decision's stop distance and rr are kept, but anchored to the latest IEX trade at execution, and the entry is skipped if price drifted more than `max_entry_drift_pct` (1%) from the decision's bar close. Bars close at :30 and the 10th ticker is decided ~10 minutes later. Alpaca also rejects brackets whose legs sit on the wrong side of the current price.
- **Exits get fewer guards.** CLOSE is not blocked by the loss limit, order cap or exposure caps, so a guard can never trap us in a position. It is still blocked outside market hours, on stale data, by a duplicate working order, or if it would go short.
- **Two heartbeats:** `trader` every 60 s from a thread (process alive) and `trader_iteration` at each iteration's start and end (making progress).
- **Startup sets the account to long-only** (`no_shorting=true`); confirmed on the paper account 2026-10-18.
- **The 09:31 iteration** decides on the previous session's bars. The 1% drift guard skips entries after an overnight gap.

### Phase 3: Telegram bot (Thu 22 Oct, in parallel)
See Section 10 for the full spec.

**As built (2026-10-18):** `src/lab/telegram_bot/`, started with `scripts/run_bot.py`.
- `auth.py` is an allowlist gate (group -1) that runs before every handler. Strangers get no reply, are logged to `logs/bot.log`, and trigger a throttled `unauthorized` alert.
- `monitor.py` holds the pure rules:
  - trader liveness heartbeat older than 5 min → alert (killed trader alerts in ≤6 min);
  - no iteration since the open, or none for 2× cadence → alert;
  - digests run off the NYSE calendar: none on holidays, a shortened one on early-close days, and digests later than their grace window are skipped.
- `digests.py` reads data through `Ops` (journal plus read-only Alpaca); its formatting is pure.
- `commands.py` implements all Section 10 commands. `/flatten` pauses first, then calls `close_all_positions(cancel_orders=True)`, and needs a button or `/flatten CONFIRM` within 60 s.
- The `httpx` logger is set to WARNING, because Telegram request URLs contain the bot token.

Acceptance: from the operator's phone, `/help`, `/status`, `/positions`, `/pause`, `/resume` and `/flatten` (with confirmation) work against the paper account. A message from a non-allowlisted account is ignored and logged. Killing the trader process triggers a "heartbeat missing" critical alert within 2× cadence.

### Phase 4: Deploy and dry-run (Fri 23 Oct)
- Deploy both processes on the always-on machine (Docker Compose with `restart: unless-stopped`, or systemd).
- Run one full US session (Friday night SGT) with `DRY_RUN=true`, then flip to `DRY_RUN=false` for the last 2 hours of that session to place real paper orders.
- Confirm that the journal matches Alpaca's order history and that both digests arrive.

Acceptance: a clean session with no unhandled exceptions, digests delivered, and order reconciliation matching.

### Phase 5: The month-long run (Mon 26 Oct → Wed 25 Nov)
- Reset the Alpaca paper account to **$10,000** before the start **[⚠️ V13: reset is gone. Create a new paper account with a $10,000 starting balance in the dashboard, then generate new API keys and update `.env`. Do it before Phase 4 so the dry run uses the final account.]**
- Freeze code, config, models, Lumibot version and QuantHarness commit. Write `data/run_manifest.json`.
- **No changes mid-run**, except crash fixes, which are logged in the manifest with a date. **If a provider forces a model change, log it and segment the analysis by model.**
- The operator reviews the digests and can `/pause` or `/flatten` from Telegram.

### Phase 6: Analysis (from Thu 26 Nov)
`scripts/analyze.py` plus the notebook:
- **Performance:** total and daily returns, equity curve, max drawdown, volatility, exposure-adjusted return. Show Sharpe but label it unreliable at ~23 days.
- **Trades:** count, hit rate, average win and loss, payoff ratio, holding time (including overnight), turnover, overnight-gap P&L vs intraday P&L.
- **Baselines** (computed offline from logged bars, identical sizing and guards):
  1. Buy-and-hold SPY.
  2. Equal-weight buy-and-hold of the 10 tickers.
  3. A naive moving-average or momentum rule.
  4. Random direction, simulated many times, to see where the LLM result falls in the distribution.
- **LLM behavior:** LONG/SHORT/NONE distribution, parse failures, guard rejections by type, skips by reason (prefilter, rate limit, paused), and results by serving model.
- **Consistency test:** re-run QuantHarness 5× on ~20 logged bar windows; measure decision agreement.
- **Qualitative:** review rationales for the worst 5 and best 5 trades.
- **Framing:** this is a pipeline validation and behavioral study. One month can't prove an edge.

### Phase 7 (optional, after the run): TradingAgents daily filter
Run once per ticker pre-market; exclude tickers it rates SELL/UNDERWEIGHT from new LONG entries that day. Measure request budget first.

### Phase 8: Watchlist engine (shadow mode in month 1)
Operator wants an engine that can pick the watchlist. **In month 1 it must not change the trading list**, because changing the universe mid-run confounds the analysis. Build it to run in **shadow mode**: once a day pre-market it computes and logs the list it *would* trade, and that list is included in the pre-open digest.

Initial deterministic design (no LLM, zero cost):
- Candidate pool: a static list of large, liquid US stocks and ETFs (e.g. roughly S&P 100 constituents plus major index and sector ETFs), stored in `config.yaml`.
- Filters: price > $10; 20-day average dollar volume above a threshold; ATR% within a band (enough movement for hourly signals, not extreme).
- Optional: exclude tickers with earnings in the next 2 trading days, since overnight holds are allowed. This needs an earnings-calendar source **[✅ V14: Alpha Vantage `EARNINGS_CALENDAR` (one call with no symbol returns all US names, free 25/day); Finnhub as fallback]**.
- Rank by a simple score (e.g. liquidity × normalized ATR%), take the top 10, and cap sector concentration.

Data needed to evaluate it: save **daily bars for the entire candidate pool** every day (cheap, no LLM), plus hourly bars for any shadow-list ticker not in the active list. At month end, compare the shadow list vs the fixed list on (a) buy-and-hold returns and realized volatility of the picks, and (b) the naive baseline rule from Phase 6 replayed on both lists (zero LLM cost). Optionally replay QuantHarness on a sample of shadow-only tickers, if free-tier capacity allows.

Using it live is a month-2 decision. If adopted, refresh the list **weekly, not daily**, to limit churn. Tickers dropped from the list stop getting new entries, but open positions stay under normal exit logic.

The engine ranks **tradeability** (liquidity, enough movement, no imminent earnings). It does **not** predict returns; that stays the agents' job.

Pre-open digest line format, e.g.:
`Shadow list: SPY QQQ NVDA AMD TSLA META AMZN AVGO MSFT IWM | vs active: +AMD +TSLA +AVGO −AAPL −JPM −XOM`

---

## 8. Month-1 watchlist (static)

`[SPY, QQQ, IWM, AAPL, MSFT, NVDA, AMZN, META, JPM, XOM]`

Rationale: very liquid; a mix of 3 index ETFs, large-cap tech and two non-tech sectors (financials, energy) so results aren't purely one tech bet. Chosen for testing the pipeline, **not as investment picks**. Tech names are highly correlated, and the 60% gross-exposure cap limits concentration.

---

## 9. LLM providers (free tiers, month 1)

Requirements: **vision input** (QuantHarness's Pattern and Trend agents analyze chart images) and an **OpenAI-compatible endpoint** or LangChain support.

Candidates (operator is evaluating). **[⚠️ V12]** Base URLs and vision support are confirmed. OpenRouter `:free` allows **20 RPM and 50 requests/day, or 1,000/day after a one-time ≥$10 credit purchase**. Gemini free limits are no longer published (check AI Studio). NVIDIA trial terms say "evaluation, not production". The full table is in `docs/verification.md`.
- **Google Gemini** (AI Studio API key): likely primary. Flash-class models are vision-capable.
- **OpenRouter**: free-variant models (`:free` suffix) are subject to rate limits; some are vision-capable.
- **NVIDIA** (build.nvidia.com / NIM API): free credits or rate-limited access; some vision models.

`llm_router.py` design:
- Config lists providers in priority order: `{name, base_url, api_key_env, model, rpm_limit, rpd_limit, supports_vision, usd_per_mtok_in/out}`.
- Tracks requests per minute and per day per provider from the router's own counts and the rate-limit headers.
- On 429 or quota error: exponential backoff (max 2 retries), then fail over to the next provider. Record `model` on every decision.
- **Pinning:** use one primary model for the whole run. Fallback is for resilience only; analysis segments results by serving model.
- `has_capacity()` returns false when all providers are exhausted for the day; the strategy then skips the LLM and sends an alert.
- Dollar cap: $40/month across any paid usage (free-tier calls are logged at $0).

**Expected load (estimate; measure in Phase 1):** 10 tickers × 7 hourly iterations × 5–6 LLM calls per decision ≈ **350–420 calls per trading day**, with exactly 2 images per decision **[✅ V8: Indicator 2–6 text/tool calls, Pattern 1 vision, Trend 1 vision, Decision 1]**. **Many free tiers have daily request caps that may be below this.** Mitigations in order:
1. Turn on the prefilter (`prefilter.enabled: true`) so only tickers with a meaningful move get analyzed.
2. Spread load across providers. This raises consistency concerns, so log it.
3. Reduce to the most liquid 5 tickers for LLM analysis while still logging all 10.
4. Small paid fallback within the $40 cap (operator approval required).

Privacy: free tiers may use prompts to improve products. Prompts here contain only public market data. Never put secrets or account details in prompts.

---

## 10. Telegram bot spec

### Setup
- Operator creates the bot via @BotFather (`/newbot`) and supplies `TELEGRAM_BOT_TOKEN`.
- `scripts/smoke_telegram.py`: operator messages the bot, the script calls `getUpdates`, prints the chat ID and sends a test message. Save the ID to `TELEGRAM_ALLOWED_CHAT_IDS`.
- Use **long polling** (no webhook, so no public endpoint is needed).
- Library: `python-telegram-bot` (async) or `aiogram`; pin the version. Lumibot has a built-in **send-only** Telegram notifier that reads `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` and only fires on `self.notify()` **[✅ V15]**. We don't use it; the dedicated bot process handles control. Pinned `python-telegram-bot==22.8`.

### Security
- Ignore and log any update from a chat ID not in the allowlist.
- Never echo secrets, API keys or full config.
- `/flatten` requires a confirmation step (inline button or `/flatten CONFIRM` within 60 seconds).
- Bot-side Alpaca client uses the same paper keys; the bot process also asserts the paper endpoint.

### Scheduled digests (twice a day)
Times are relative to the NYSE calendar; SGT is shown for the operator.

| Digest | When | Contents |
|---|---|---|
| **Pre-open** | 30 min before the open (~21:00 SGT until 1 Nov, ~22:00 SGT after) | Account equity, cash, open positions with overnight P&L, today's watchlist plus the shadow watchlist, LLM provider status and remaining daily request headroom, paused/active state |
| **Post-close** | 30 min after the close (~04:30 SGT until 1 Nov, ~05:30 SGT after) | Day P&L ($ and %), vs SPY today, trades made (ticker, side, qty, price, short rationale), open positions carried overnight, decisions breakdown (LONG/SHORT/NONE/skipped by reason), guard rejections, LLM calls and $ today and month-to-date, errors, run-to-date return vs SPY |

No digests on market holidays. A shortened digest goes out on early-close days.

### Critical alerts (sent immediately)
- Trader heartbeat missing for more than 2× cadence during market hours, or a process restart.
- Daily loss limit hit.
- All LLM providers exhausted, rate-limited or failing (once per hour maximum).
- Broker order rejected, or repeated Alpaca API errors.
- Parse-failure streak (e.g. 5 consecutive).
- Budget cap reached (if any paid usage).

There are no per-trade alerts; trades go in the post-close digest. Configurable via `telegram.trade_alerts: false`.

### Commands
| Command | Effect |
|---|---|
| `/help` | List commands |
| `/status` | Running/paused, last iteration time, next iteration, provider headroom, uptime |
| `/positions` | Open positions with qty, avg cost, last price, unrealized P&L, stop level |
| `/pnl [today\|week\|run]` | P&L for the period vs SPY |
| `/orders` | Open orders and today's fills |
| `/decisions [TICKER]` | Last decisions (direction, levels, one-line rationale) |
| `/cost` | LLM calls and $ today and month-to-date, per provider |
| `/watchlist` | Active list plus today's shadow list |
| `/pause` | Set `paused=true`; strategy stops new entries; existing positions and stops remain |
| `/resume` | Clear pause |
| `/flatten` | Confirm, then close all positions via Alpaca and set `paused=true` |
| `/digest` | Send the post-close style digest now |

Control flow: the bot writes flags to the journal's `control` table; the strategy reads them at the start of each iteration. `/flatten` acts immediately through Alpaca and doesn't wait for the next iteration.

---

## 11. Configuration spec

`.env.example`
```dotenv
# Alpaca PAPER keys only
ALPACA_API_KEY=
ALPACA_API_SECRET=
ALPACA_IS_PAPER=true

# LLM providers (free tiers; fill those you use)
GEMINI_API_KEY=
OPENROUTER_API_KEY=
NVIDIA_API_KEY=

# Telegram
TELEGRAM_BOT_TOKEN=
TELEGRAM_ALLOWED_CHAT_IDS=      # comma-separated

DRY_RUN=true
```

`config.yaml`
```yaml
run:
  name: qh-paper-month-1
  timezone: America/New_York
  cadence: "60M"             # [⚠️ V1] was "1H" (clock hours, misses the open)
  timestep: "1h"             # [✅ V2] Lumibot-valid; qh_adapter does its own session-aligned fetch (A6)
  bars: 45                   # [⚠️ V6] was 30; MACD(12,26,9) needs >= 34
  start_equity: 10000
  window: { start: 2026-10-26, end: 2026-11-25 }

watchlist: [SPY, QQQ, IWM, AAPL, MSFT, NVDA, AMZN, META, JPM, XOM]

qh:
  repo_commit: "2e64c7befa75a88d254a426f5f29fa61b0b56732"  # pinned in Phase 0
  time_frame_label: "1hour"  # [✅ V9] free text in prompts; UI maps "1h" -> "1hour"
  temperature: 0.1

llm:
  providers:                 # priority order; base URLs ✅ V12, models/limits measured in Phase 1
    - name: gemini
      base_url: "<openai-compatible endpoint>"
      api_key_env: GEMINI_API_KEY
      model: "<vision-capable flash model>"
      rpm_limit: 0
      rpd_limit: 0
      supports_vision: true
      usd_per_mtok: { input: 0.0, output: 0.0 }
    - name: openrouter
      base_url: "https://openrouter.ai/api/v1"
      api_key_env: OPENROUTER_API_KEY
      model: "<vision-capable :free model>"
      rpm_limit: 0
      rpd_limit: 0
      supports_vision: true
      usd_per_mtok: { input: 0.0, output: 0.0 }
    - name: nvidia
      base_url: "<NIM openai-compatible endpoint>"
      api_key_env: NVIDIA_API_KEY
      model: "<vision-capable model>"
      rpm_limit: 0
      rpd_limit: 0
      supports_vision: true
      usd_per_mtok: { input: 0.0, output: 0.0 }
  monthly_cap_usd: 40
  max_retries: 2

prefilter:
  enabled: false             # turn on if Phase 1 shows free-tier caps are too tight
  atr_mult: 1.0
  volume_mult: 1.5

risk:
  allow_short: false
  flatten_eod: false
  max_position_pct: 0.10
  max_gross_exposure_pct: 0.60
  max_open_positions: 5
  max_risk_per_trade_pct: 0.01
  daily_loss_limit_pct: 0.03
  max_orders_per_ticker_per_day: 4
  stop_min_pct: 0.002
  stop_max_pct: 0.08
  fractional: false

telegram:
  digests:
    pre_open_minutes_before: 30
    post_close_minutes_after: 30
  trade_alerts: false
  operator_tz_display: Asia/Singapore

watchlist_engine:
  mode: shadow               # shadow | live (live not allowed in month 1)
  top_n: 10
  min_price: 10
  min_avg_dollar_volume: 500000000
  atr_pct_band: [0.01, 0.06]
  exclude_earnings_within_days: 2

journal:
  path: data/journal.db
  save_bars_parquet: true
  save_charts: true
```

---

## 12. Journal schema (SQLite)

| Table | Key columns |
|---|---|
| `iterations` | id, ts_ny, tickers_analyzed, tickers_skipped, duration_s, completed |
| `decisions` | id, iteration_id, ticker, bar_close_ts, direction, entry, tp, sl, rr, rationale, model, raw_output, parse_ok |
| `intents` | id, decision_id, action, qty, guard_results (JSON), final_action |
| `orders` | id, intent_id, alpaca_order_id, side, qty, type, tif, limit/stop, submitted_ts, status, filled_qty, avg_fill_price, filled_ts |
| `llm_calls` | id, decision_id, provider, model, in_tok, out_tok, images, usd, latency_ms, status (ok/429/error) |
| `equity` | ts_ny, equity, cash, gross_exposure, positions (JSON) |
| `skips` | ts_ny, ticker, reason |
| `control` | key, value, updated_ts, updated_by |
| `alerts` | id, ts, severity, type, message, sent_ts |
| `heartbeat` | process, ts |
| `shadow_watchlist` | date, rank, ticker, score, reasons (JSON) |

Bar windows are saved as Parquet (and chart images when available) so any decision can be replayed.

---

## 13. Testing requirements
- Unit: `risk_guards`, `sizing`, decision parser (malformed and partial), `map_decision`, `llm_router` failover and limits, Telegram auth allowlist, digest formatting.
- Integration (opt-in markers): one QuantHarness call on a saved bar window per provider; `smoke_telegram.py`.
- Dry-run session before any paper orders.
- `pytest` must pass before Phase 5.

---

## 14. Known caveats and risks
- **Free-tier limits may not cover 10 tickers hourly.** Phase 1 must measure this; see mitigations in Section 9.
- **Provider/model drift:** free models can be changed or removed. Pin the model and log any change.
- **Overnight holds** add gap risk (earnings, news). Stops don't protect against gaps. Track gap P&L separately in the analysis.
- **Market data:** Alpaca's free plan limits real-time stock data **[⚠️ V13: IEX is the only real-time feed; SIP only when `end` is ≥15 min old; paper-only accounts are entitled to IEX only. Lumibot sends no `feed` and adds a 16-min delay.]** Always pass `feed` explicitly and record it in the manifest.
- **Hourly bar alignment:** clock-aligned vs session-aligned (09:30) bars change what the model sees. Pick one deliberately **[⚠️ V2: Alpaca 1Hour bars and Lumibot "1h" are clock-aligned (bar-start timestamps, extended hours included unless filtered). Recommendation: session-aligned RTH bars built in `qh_adapter`.]**
- **QuantHarness was evaluated on different instruments at 4-hour intervals.** Hourly US equities is a different setting.
- **Non-determinism:** log raw outputs; run the consistency test.
- **Day-trading rules:** check Alpaca's current rules for the account type **[⚠️ V13: FINRA retired the PDT rule on 2026-06-04; Alpaca dropped the $25k minimum and day-trade counting. Reg T and intraday-margin checks remain. Paper can short by default, so set `no_shorting: true`.]**
- **Lumibot cloud sync:** if `LUMIWEALTH_API_KEY` is set, Lumibot pushes account, positions and orders to BotSpot every minute. Keep it unset **[✅ V4]**.
- **Lumibot doesn't assert paper mode:** a missing `ALPACA_IS_PAPER` defaults to paper, and `false` trades live. `src/lab/config.py` enforces paper (exact `true` plus an endpoint check) **[⚠️ V4]**.
- **Licenses:** Lumibot GPL-3.0, QuantHarness MIT. Fine for personal use.
- **Lumibot README is promotional** (BotSpot). Use only the open-source self-hosted path.

---

## 15. Verification checklist (resolve in Phase 0–1)

**Phase 0 status:** all 15 items are answered in `docs/verification.md`. Items still needing a live check: V2 empirical bar counts (run `smoke_alpaca.py --lumibot`), V3 legs persisting overnight (Phase 4), V12 Gemini free limits (AI Studio) and NVIDIA tool calling (Phase 1), V13 `no_shorting` on paper (Phase 2).

| # | Question |
|---|---|
| V1 | Lumibot `sleeptime` syntax for hourly |
| V2 | `get_historical_prices` signature, hourly `timestep` with Alpaca, DataFrame columns and timezone, bar alignment |
| V3 | Order API: bracket/stop orders, time-in-force for overnight stops |
| V4 | How Lumibot asserts paper mode and which env vars it reads |
| V5 | Lumibot market calendar handles holidays and early closes |
| V6 | QuantHarness `kline_data` structure (from `web_interface.py`) |
| V7 | QuantHarness `final_trade_decision` format |
| V8 | How to pass models/config into `TradingGraph` without the web UI; how MiniMax's OpenAI-compatible path is wired |
| V9 | `time_frame` label format |
| V10 | Token usage capture per call (LangChain), including images |
| V11 | Chart-rendering system dependencies (headless matplotlib, fonts) |
| V12 | Gemini / OpenRouter / NVIDIA: OpenAI-compatible base URLs, vision support, free-tier RPM/RPD limits, data-use terms |
| V13 | Alpaca: data feed on free plan, bracket and fractional support, paper balance reset, day-trading rules |
| V14 | Free earnings-calendar source (for the watchlist engine) |
| V15 | Telegram library choice and version; Lumibot's built-in Telegram notification capability |

---

## 16. Operator checklist (what the human provides)

| # | Item | Needed by |
|---|---|---|
| O1 | Alpaca **paper** API key + secret; paper balance set to $10,000 | Phase 0 |
| O2 | Free-tier LLM keys: Gemini (AI Studio), OpenRouter, NVIDIA (at least one; ideally two) | Phase 1 |
| O3 | Telegram bot token from @BotFather; message the bot once so the chat ID can be read | Phase 3 |
| O4 | Always-on deployment: **operator-owned**. Claude Code ships `deploy/` (Docker Compose + systemd) that is host-agnostic; operator handles hosting and uptime. | Phase 4 |
| O5 | Private GitHub repo; Claude Code installed | Phase 0 |
| O6 | Free-tier LLM setup and any paid fallback: **operator-owned**. Claude Code builds the router to be provider-agnostic and reports measured load vs limits. | Phase 1 |
| O7 | Long-only for month 1: **confirmed**. Watchlist in Section 8: **confirmed**. | Done |
| O8 | Stop rule (1.5×ATR(14), clamped), IEX session-aligned bars, free tiers only with NVIDIA primary: **confirmed 2026-10-18** | Done |

---

## 17. References
- Lumibot: https://github.com/Lumiwealth/lumibot · https://lumibot.lumiwealth.com
- QuantHarness: https://github.com/Y-Research-SBU/QuantHarness · https://arxiv.org/abs/2509.09995
- TradingAgents (optional): https://github.com/TauricResearch/TradingAgents
- Alpaca docs: https://docs.alpaca.markets
- Telegram Bot API: https://core.telegram.org/bots/api

---

## 18. First prompt for Claude Code

> Read `HANDOVER.md` fully. Do Phase 0 only: scaffold the repo per Section 6, pin dependencies, add QuantHarness as a submodule at a pinned commit, write `scripts/smoke_alpaca.py` and `scripts/smoke_telegram.py`, and resolve every item in Section 15 that can be answered from Lumibot and QuantHarness source or official docs. Write findings to `docs/verification.md` and update the **[VERIFY]** notes in this file. Don't place any orders. Tell me which operator items from Section 16 you're blocked on.

---

*Not financial advice. Paper trading only. One month of paper results says little about future performance.*
