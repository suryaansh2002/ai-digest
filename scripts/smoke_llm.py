"""Phase 1 smoke test: one image+text call and one tool call per configured provider.

Uses the real router path (LLMRouter restricted to one provider) and a QuantHarness-rendered
trend chart from synthetic bars, so no market data is needed. Prints latency, token usage
and any rate-limit headers the provider returns.

Usage:
    python scripts/smoke_llm.py [--provider nvidia] [--provider gemini] ...
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from langchain_core.messages import HumanMessage  # noqa: E402

from lab.config import load_config, load_env  # noqa: E402
from lab.llm_router import LLMRouter, LLMUnavailable, ProviderConfig  # noqa: E402
from lab.qh_adapter import _import_quantharness, _in_dir  # noqa: E402


def synthetic_kline(n: int = 45) -> dict:
    rng = np.random.default_rng(7)
    close = 100 + np.cumsum(rng.normal(0, 0.6, n))
    open_ = close + rng.normal(0, 0.2, n)
    idx = pd.date_range("2026-10-12 09:30", periods=n, freq="h")
    return {
        "Datetime": idx.strftime("%Y-%m-%d %H:%M:%S").tolist(),
        "Open": open_.tolist(),
        "High": (np.maximum(open_, close) + 0.3).tolist(),
        "Low": (np.minimum(open_, close) - 0.3).tolist(),
        "Close": close.tolist(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", action="append", help="limit to these provider names")
    args = parser.parse_args()

    load_env()
    cfg = load_config()
    _, graph_util, static_util = _import_quantharness()
    import tempfile

    kline = synthetic_kline()
    with _in_dir(Path(tempfile.mkdtemp(prefix="smoke_llm_"))):
        image = static_util.generate_trend_image(kline)["trend_image"]
    tools = [graph_util.TechnicalTools.compute_rsi, graph_util.TechnicalTools.compute_macd]

    configured = [ProviderConfig.from_cfg(p) for p in cfg.llm.providers]
    failures = 0
    for pc in configured:
        if args.provider and pc.name not in args.provider:
            continue
        print(f"\n== {pc.name}: {pc.model} ==")
        if not pc.api_key():
            print(f"  SKIP: {pc.api_key_env} not set")
            continue
        router = LLMRouter.from_config(cfg.llm, only=[pc.name])
        router.max_retries = 0
        checks = {
            "vision": lambda: router.invoke([HumanMessage(content=[
                {"type": "text", "text": "This candlestick chart has a blue support and a red resistance line. "
                                         "In two sentences: what is the short-term trend?"},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image}"}},
            ])]),
            "tools": lambda: router.bind_tools(tools).invoke(
                f"Here is OHLC data: {kline}. Call compute_rsi on it with period 14."
            ),
        }
        for name, run in checks.items():
            try:
                msg = run()
                rec = router.records[-1]
                ok = bool(msg.tool_calls) if name == "tools" else bool((msg.content or "").strip())
                failures += not ok
                detail = f"tool_calls={[c['name'] for c in msg.tool_calls]}" if name == "tools" else repr((msg.content or "")[:120])
                print(f"  {name:6s} {'ok  ' if ok else 'FAIL'} {rec.latency_ms / 1000:5.1f}s  in={rec.in_tok} out={rec.out_tok}  {detail}")
                if rec.rate_headers:
                    print(f"         rate headers: {rec.rate_headers}")
            except LLMUnavailable as exc:
                failures += 1
                print(f"  {name:6s} FAIL {exc}")
    print("\nRESULT:", "PASS" if not failures else f"{failures} check(s) failed")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
