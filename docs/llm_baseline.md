# LLM baseline (Phase 1)

Measured on 2026-10-18 (a Sunday, so markets were closed). Bars are real IEX session-aligned hourly bars up to Fri 16 Oct.

- **Pipeline:** QuantHarness `2e64c7b`, run through `qh_adapter`: stock toolkit, charts precomputed with QuantHarness's `static_util`, graph built with `SetGraph(router, router, ...)`.
- **Router settings:** `max_retries=2`; SDK retries off.
- **Raw data:** `data/smoke_qh/20261018_024151/` (gitignored). It holds `decisions.jsonl` (with raw output and all three agent reports), `calls.jsonl` (one row per HTTP attempt) and the charts.

## Providers

| Provider (priority) | Model | Image | Tools | Notes |
|---|---|---|---|---|
| **nvidia** (primary) | `nvidia/nemotron-3.5-super-vl-120b-a12b` | ✅ | ✅ | Reasoning model: needs `chat_template_kwargs.enable_thinking=false`, otherwise it spends the whole token budget thinking and returns empty content. No rate-limit headers. |
| **openrouter** | `nvidia/nemotron-3.5-super-vl:free` | ✅ | ✅ | **Same model** as primary (identical token counts on the same prompt), so failover keeps the model constant. Needs `reasoning.enabled=false`. 20 RPM, 50/day (free, no credits). |
| **gemini** | `gemini-3.8-flash` | ✅ | ✅ | Last resort because it changes the serving model. Thinking can't be disabled on Gemini 3: a tool call took 22 s and 4.2k output tokens. Free limits are only visible in AI Studio; config has **placeholders** (10 RPM / 250 RPD). |

Rejected on 2026-10-18:

| Model | Reason |
|---|---|
| `gemini-2.5-flash` | 404 "no longer available to new users" |
| `google/gemma-4-31b-it:free` (OpenRouter) | 429 "rate-limited upstream" |
| `thinkingmachines/inkling:free` | 403, "agentic harnesses only" |
| `moonshotai/kimi-k2.6` (NVIDIA) | 404 for this account |
| `meta/llama-3.2-90b-vision-instruct` | Vision call timed out |
| `google/gemma-4-31b-it` (NVIDIA) | Works, but 60–90 s per call |

`scripts/smoke_llm.py` (one vision and one tool call per provider) passes for all three.

## Per decision (10 tickers, primary model)

| Metric | Value |
|---|---|
| Parsed decisions | **10 / 10** (LONG 5, SHORT 5, NONE 0) |
| LLM calls per decision | mean **5.8**, min 5, max 8. Extra calls come from transient errors and QuantHarness's own retries. |
| Images per decision | 2, or more when a vision call was retried |
| Tokens per decision | ~29.0k in, ~5.0k out |
| Wall time per decision | mean **68 s**, median ~52 s, max 167 s (one 120 s timeout followed by QuantHarness's internal retry) |
| One full iteration (10 tickers, sequential) | ~11.5 min. Fits in the 60-minute cadence even at 2× worst case. |

Per call type:

| Call | Calls per decision | Median latency | Mean in / out tokens |
|---|---|---|---|
| Indicator, tool-call step | 1 | 23.6 s | 4.1k / **3.5k** |
| Indicator report and Decision (text) | 2 | 2.5 s | 8.4k / 0.3k |
| Pattern and Trend (vision) | 2 | 4.7 s | 1.9k / 0.3k |

The Indicator tool-call step dominates latency and output. QuantHarness's system prompt tells the model to pass `kline_data` as a tool argument, so it echoes all 45 bars into each of its 5 tool calls. QuantHarness then discards those arguments and injects the real data itself.

I tried hiding `kline_data` from the tool schema with LangChain's `InjectedToolArg`. It saved only about 300 input tokens, because the prompt text still asks for the argument. It was reverted to stay faithful to upstream. The only real fix is to edit QuantHarness's prompt; not done.

## Projected daily load against free limits

- **Load:** 5.8 calls × 10 tickers × 7 iterations ≈ **406 calls/day**. That is about 2.0M input and 0.35M output tokens a day.
- **Rate:** ~5 calls/min on average while an iteration runs. Calls are sequential, so peak rate is bounded by latency.

| Provider | Free limit | Load vs limit |
|---|---|---|
| nvidia | ~40 RPM, no daily cap. This comes from NVIDIA staff on the forums, not an official page; config uses 35 RPM. | ✅ **Covers the full load alone** if the policy holds. Peak ≈ 5–8 RPM. |
| openrouter | 20 RPM, **50/day** | Fallback for about 8 decisions a day |
| gemini | Unknown (AI Studio only); placeholder 250/day | Fallback for about 40 decisions a day, if the placeholder is right |

**Conclusion:** free tiers are enough for 10 tickers hourly as long as NVIDIA's trial access stays open. The fallbacks can absorb an outage of about one iteration a day, not a full day. The prefilter (Section 9, mitigation 1) stays off for now and is the lever if NVIDIA tightens.

## Reliability observed

Across two full 10-ticker runs and one SPY-only run (115 calls), the only errors came in one run:
- 7 NVIDIA HTTP 500s ("Failed to generate completions"),
- 1 NVIDIA 120 s timeout.

What happened:
- The router retried with 2 s and 4 s backoff.
- One vision call failed over to Gemini. That MSFT decision is tagged `mixed:gemini-3.8-flash,nvidia/...`.
- Afterwards OpenRouter's copy of the same model was moved ahead of Gemini, so the next failover keeps the model constant.
- No decision was lost.

Errors stack. QuantHarness's Pattern and Trend agents retry 3× on any exception (V8/A3), and each of those goes through the router's own up-to-3 attempts per provider. The worst case for one vision call is long, about 6 minutes with timeouts. It stays inside the cadence, and the Phase 2 iteration deadline (skip remaining tickers and alert) caps it.

## Output format seen

All 10 raw outputs were a fenced JSON block with `decision`, `justification`, `risk_reward_ratio` and `forecast_horizon`. Every `risk_reward_ratio` was 1.5 (the parser clamps to [1.2, 1.8]). The parser in `src/lab/decision.py` handles the QuantHarness quirks (fence, trailing comma, rr as a string). Its tests in `tests/test_decision.py` cover 14 malformed or partial outputs, all of which yield `NONE`.

## Open items

- Read the **Gemini free limits in AI Studio** and replace the placeholders in `config.yaml`.
- NVIDIA rate and daily limits are unofficial; watch for 429s in Phase 4 and 5. No rate-limit headers are returned, so the router relies on its own counts.
- Consistency (5 re-runs on the same windows) is a Phase 6 test, but all 10 tickers getting rr = 1.5 already shows how little the model varies that field.

## Thinking on vs off (operator question, 2026-10-18)

The harness is `scripts/eval_thinking.py`. Both arms used identical Friday bar windows, NVIDIA only (no fallback), with 3 repeats per ticker. The ON arm was stopped at 9/15 decisions because NVIDIA kept failing on its long generations.

| | OFF (shipped) | ON (max_tokens 16k) |
|---|---|---|
| Usable decisions | **15/15** | 6/9; 3 lost to NVIDIA 500s and timeouts |
| Median seconds per decision | **84** | 258 |
| Output tokens per decision | ~5.1k | ~10.9k |
| Indicator report quotes the true RSI(14) within 1.0 | **14/15** | 3/6 (3 cited no value) |
| Trend report direction matches the drawn trendlines' slope | 10/15 | 5/6 (only SPY, QQQ and AAPL reached) |
| Self-consistency (same call across repeats) | 87% | 78% |

**Decision: keep thinking off.** ON shows no measurable quality gain:
- Its trend number covers only the three easiest, mostly downtrending names.
- OFF's 5 trend misses were AAPL and JPM, where it called a mild uptrend "sideways".

ON also costs about 3× the time, which puts 10 tickers at ~40 min against the 50-min iteration deadline, and it is markedly less reliable on NVIDIA's free endpoint. Re-run the harness if the primary model changes.

## 2026-10-22: OpenAI gpt-5.4-mini test (WITHDRAWN: the key may not be used; NVIDIA stays primary)

Tested after NVIDIA failed 30-50% of calls on Oct 22 (3 rounds hit the 50-min deadline).
`scripts/smoke_qh.py --provider openai` on live bars, all 10 tickers, OpenAI only (no fallback):

| | gpt-5.4-mini-2026-03-17 (reasoning none) | NVIDIA nemotron (Oct 19-22) |
|---|---|---|
| parsed | 10/10, 0 errors | ~25% of calls failed |
| seconds/decision | 21.7 | ~2-12 min on degraded hours |
| tokens/decision | 18.1K in / 3.0K out | 27K in / 5K out |
| cost/decision | ~$0.027 | $0 |

Projected: ~70 decisions/day = ~$1.90/day, ~$40/month. Caps: `daily_cap_usd: 5`, `monthly_cap_usd: 100`,
counted from the journal across iterations; past a cap the router uses the free fallbacks and alerts `budget_cap`.
