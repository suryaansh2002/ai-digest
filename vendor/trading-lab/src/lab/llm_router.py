"""Provider selection, failover, rate-limit tracking, usage and cost logging.

`LLMRouter` is a LangChain chat model, so QuantHarness's agents use it unchanged
(`SetGraph(router, router, TechnicalTools())`, verification.md A2). Each call:
  1. picks the first provider in priority order that has capacity (vision-capable if the
     messages contain an image; free only unless llm.allow_paid),
  2. waits for a free slot under that provider's per-minute limit,
  3. retries retryable errors up to `max_retries` times with exponential backoff,
  4. otherwise fails over to the next provider,
  5. records one CallRecord per HTTP attempt (sink: in-memory list; Phase 2 adds the journal).
If nothing can serve the call it raises LLMUnavailable. Underlying clients use max_retries=0:
QuantHarness's agents already retry 3x internally (A3), so we never stack SDK retries on top.
"""

from __future__ import annotations

import os
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable, Sequence

import openai
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool
from langchain_openai import ChatOpenAI
from pydantic import PrivateAttr

from lab.config import NY

RETRYABLE = (openai.RateLimitError, openai.APITimeoutError, openai.APIConnectionError, openai.InternalServerError)
_DAILY_QUOTA = re.compile(r"per[-_ ]?day|daily|PerDay|free-models-per-day", re.IGNORECASE)

MAX_RPM_WAIT_S = 90          # never block longer than this for a per-minute slot
COOLDOWN_AFTER_429_S = 60    # bench a provider for a minute after it exhausts its retries on 429


def _ny_today() -> date:
    return datetime.now(NY).date()


class LLMUnavailable(RuntimeError):
    """No provider can serve the call right now (all exhausted, rate-limited or failing)."""


@dataclass
class ProviderConfig:
    name: str
    base_url: str
    api_key_env: str
    model: str
    rpm_limit: int = 0                 # 0 = unknown / not enforced
    rpd_limit: int = 0
    supports_vision: bool = True
    usd_per_mtok_in: float = 0.0
    usd_per_mtok_out: float = 0.0
    timeout_s: float = 120.0
    max_tokens: int | None = None
    extra_body: dict | None = None
    # Rewrite earlier tool-call turns as plain text before sending. Needed for Gemini 3, which rejects
    # assistant tool calls it didn't sign ("missing a thought_signature"), i.e. any failover mid-agent.
    flatten_tool_history: bool = False

    @classmethod
    def from_cfg(cls, p: Any) -> "ProviderConfig":
        get = (lambda k, d=None: getattr(p, k, d)) if not isinstance(p, dict) else (lambda k, d=None: p.get(k, d))
        usd = get("usd_per_mtok") or {}
        usd_get = (lambda k: getattr(usd, k, 0.0)) if not isinstance(usd, dict) else (lambda k: usd.get(k, 0.0))
        extra = get("extra_body")
        if extra is not None and not isinstance(extra, dict):
            extra = _namespace_to_dict(extra)
        return cls(
            name=get("name"), base_url=get("base_url"), api_key_env=get("api_key_env"), model=get("model"),
            rpm_limit=int(get("rpm_limit", 0) or 0), rpd_limit=int(get("rpd_limit", 0) or 0),
            supports_vision=bool(get("supports_vision", True)),
            usd_per_mtok_in=float(usd_get("input") or 0.0), usd_per_mtok_out=float(usd_get("output") or 0.0),
            timeout_s=float(get("timeout_s", 120.0) or 120.0), max_tokens=get("max_tokens"), extra_body=extra,
            flatten_tool_history=bool(get("flatten_tool_history", False)),
        )

    @property
    def is_free(self) -> bool:
        return self.usd_per_mtok_in == 0 and self.usd_per_mtok_out == 0

    def api_key(self) -> str:
        return os.environ.get(self.api_key_env, "").strip()

    def make_client(self) -> ChatOpenAI:
        kwargs: dict[str, Any] = dict(
            model=self.model, base_url=self.base_url, api_key=self.api_key(), temperature=0.1,
            max_retries=0, timeout=self.timeout_s, include_response_headers=True,
        )
        if self.max_tokens:
            kwargs["max_tokens"] = self.max_tokens
        if self.extra_body:
            kwargs["extra_body"] = self.extra_body
        return ChatOpenAI(**kwargs)


def invoke_with_deadline(client: Any, messages: Any, timeout_s: float, **kwargs) -> Any:
    """client.invoke with a hard wall-clock limit.

    The SDK timeout is per socket read, and OpenRouter keeps slow requests alive by sending whitespace,
    which resets it: calls were measured taking up to 246 s against a 75 s timeout. The call runs in a
    daemon thread; on the deadline it is abandoned (it can't block process exit) and a timeout is raised,
    which the router treats like any timeout (fail over, no same-provider retry).
    """
    box: dict[str, Any] = {}

    def run() -> None:
        try:
            box["msg"] = client.invoke(messages, **kwargs)
        except BaseException as exc:  # re-raised in the caller's thread
            box["exc"] = exc

    t = threading.Thread(target=run, name="llm-call", daemon=True)
    t.start()
    t.join(timeout_s)
    if t.is_alive():
        import httpx

        raise openai.APITimeoutError(request=httpx.Request("POST", "https://llm-deadline.invalid"))
    if "exc" in box:
        raise box["exc"]
    return box["msg"]


def _namespace_to_dict(ns: Any) -> Any:
    if hasattr(ns, "__dict__"):
        return {k: _namespace_to_dict(v) for k, v in vars(ns).items()}
    if isinstance(ns, list):
        return [_namespace_to_dict(v) for v in ns]
    return ns


@dataclass
class CallRecord:
    ts: datetime
    provider: str
    model: str
    status: str                  # ok | 429 | error
    latency_ms: int
    in_tok: int = 0
    out_tok: int = 0
    images: int = 0
    usd: float = 0.0
    tool_calls: int = 0
    error: str = ""
    rate_headers: dict = field(default_factory=dict)


@dataclass
class _ProviderState:
    cfg: ProviderConfig
    client: Any
    recent: deque = field(default_factory=deque)     # monotonic timestamps of calls in the last 60 s
    day: date | None = None
    day_count: int = 0
    exhausted_day: date | None = None                # provider reported its daily quota is gone
    benched_until: float = 0.0                       # monotonic

    def roll_day(self, today: date) -> None:
        if self.day != today:
            self.day, self.day_count = today, 0

    def day_remaining(self, today: date) -> float:
        self.roll_day(today)
        if self.exhausted_day == today:
            return 0
        return float("inf") if not self.cfg.rpd_limit else self.cfg.rpd_limit - self.day_count


def flatten_tool_history(messages: Sequence[BaseMessage]) -> list[BaseMessage]:
    """Turn AI tool-call turns + ToolMessages into plain text so any provider can continue the conversation."""
    import json as _json

    from langchain_core.messages import HumanMessage, ToolMessage

    out: list[BaseMessage] = []
    for m in messages:
        if isinstance(m, AIMessage) and m.tool_calls:
            calls = ", ".join(f"{c['name']}({_json.dumps({k: v for k, v in c['args'].items() if k != 'kline_data'})})" for c in m.tool_calls)
            text = (m.content if isinstance(m.content, str) else "") or ""
            out.append(AIMessage(content=(text + "\n" if text else "") + f"[Called tools: {calls}]"))
        elif isinstance(m, ToolMessage):
            out.append(HumanMessage(content=f"[Tool result]\n{m.content}"))
        else:
            out.append(m)
    return out


def count_images(messages: Sequence[BaseMessage]) -> int:
    n = 0
    for m in messages:
        if isinstance(m.content, list):
            n += sum(1 for part in m.content if isinstance(part, dict) and part.get("type") == "image_url")
    return n


class LLMRouter(BaseChatModel):
    """Router-backed chat model. Build with LLMRouter.from_config(cfg.llm)."""

    max_retries: int = 2
    allow_paid: bool = False
    daily_cap_usd: float = 0.0         # 0 = no daily cap
    monthly_cap_usd: float = 40.0

    _providers: list = PrivateAttr(default_factory=list)
    _sink: Callable[[CallRecord], None] | None = PrivateAttr(default=None)
    _sleep: Callable[[float], None] = PrivateAttr(default_factory=lambda: time.sleep)
    _clock: Callable[[], float] = PrivateAttr(default_factory=lambda: time.monotonic)
    _today: Callable[[], date] = PrivateAttr(default_factory=lambda: _ny_today)
    _spent_usd: float = PrivateAttr(default=0.0)       # this process
    _base_today_usd: float = PrivateAttr(default=0.0)  # spent earlier today / this month by other processes (journal)
    _base_month_usd: float = PrivateAttr(default=0.0)
    _cap_hit: bool = PrivateAttr(default=False)
    _records: list = PrivateAttr(default_factory=list)

    @classmethod
    def from_config(cls, llm_cfg: Any, *, only: Sequence[str] | None = None, sink=None) -> "LLMRouter":
        providers = [ProviderConfig.from_cfg(p) for p in llm_cfg.providers]
        if only:
            providers = [p for p in providers if p.name in only]
        providers = [p for p in providers if p.api_key() and not p.model.startswith("<")]
        router = cls(
            max_retries=int(getattr(llm_cfg, "max_retries", 2)),
            allow_paid=bool(getattr(llm_cfg, "allow_paid", False)),
            daily_cap_usd=float(getattr(llm_cfg, "daily_cap_usd", 0) or 0),
            monthly_cap_usd=float(getattr(llm_cfg, "monthly_cap_usd", 40)),
        )
        router.set_providers([(p, p.make_client()) for p in providers])
        router._sink = sink
        return router

    def set_providers(self, providers: Sequence[tuple[ProviderConfig, Any]]) -> None:
        self._providers = [_ProviderState(cfg, client) for cfg, client in providers]
        self._records = []

    @property
    def records(self) -> list[CallRecord]:
        return self._records

    # ---------------------------------------------------------------- LangChain plumbing
    @property
    def _llm_type(self) -> str:
        return "lab-llm-router"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any):
        return self.bind(tools=[convert_to_openai_tool(t) for t in tools], **kwargs)

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        message = self.route(messages, stop=stop, **kwargs)
        return ChatResult(generations=[ChatGeneration(message=message)])

    # ---------------------------------------------------------------- capacity
    @property
    def provider_names(self) -> list[str]:
        return [p.cfg.name for p in self._providers]

    def set_spend_baseline(self, today_usd: float, month_usd: float) -> None:
        """What other processes already spent (from the journal), so the caps hold across iterations."""
        self._base_today_usd, self._base_month_usd = float(today_usd or 0), float(month_usd or 0)

    @property
    def cap_hit(self) -> bool:
        return self._cap_hit

    def _paid_ok(self) -> bool:
        if not self.allow_paid:
            return False
        over = (self.daily_cap_usd and self._base_today_usd + self._spent_usd >= self.daily_cap_usd) or \
               (self._base_month_usd + self._spent_usd >= self.monthly_cap_usd)
        if over:
            self._cap_hit = True
        return not over

    def _usable(self, p: _ProviderState) -> bool:
        if not p.cfg.is_free and not self._paid_ok():
            return False
        return p.day_remaining(self._today()) > 0 and self._clock() >= p.benched_until

    def has_capacity(self, calls_needed: int = 6) -> bool:
        """True if some provider can still serve roughly one full decision today."""
        today = self._today()
        for p in self._providers:
            if not p.cfg.is_free and not self._paid_ok():
                continue
            if p.day_remaining(today) >= calls_needed:
                return True
        return False

    def headroom(self) -> dict[str, dict]:
        today = self._today()
        return {
            p.cfg.name: {
                "model": p.cfg.model,
                "used_today": (p.roll_day(today), p.day_count)[1],
                "remaining_today": p.day_remaining(today),
                "benched": self._clock() < p.benched_until,
            }
            for p in self._providers
        }

    # ---------------------------------------------------------------- routing
    def route(self, messages: list[BaseMessage], **kwargs: Any) -> AIMessage:
        images = count_images(messages)
        candidates = [p for p in self._providers if (p.cfg.supports_vision or not images)]
        errors = []
        for p in candidates:
            if not self._usable(p):
                continue
            try:
                return self._call_provider(p, messages, images, **kwargs)
            except LLMUnavailable as exc:
                errors.append(f"{p.cfg.name}: {exc}")
        raise LLMUnavailable("no provider could serve the call; " + ("; ".join(errors) or "all exhausted or benched"))

    def _wait_for_rpm_slot(self, p: _ProviderState) -> None:
        if not p.cfg.rpm_limit:
            return
        now = self._clock()
        while p.recent and now - p.recent[0] >= 60:
            p.recent.popleft()
        if len(p.recent) >= p.cfg.rpm_limit:
            wait = 60 - (now - p.recent[0]) + 0.1
            if wait > MAX_RPM_WAIT_S:
                raise LLMUnavailable("per-minute limit wait too long")
            self._sleep(wait)
            self._wait_for_rpm_slot(p)

    def _call_provider(self, p: _ProviderState, messages, images: int, **kwargs) -> AIMessage:
        for attempt in range(self.max_retries + 1):
            if p.day_remaining(self._today()) <= 0:
                raise LLMUnavailable("daily limit reached")
            self._wait_for_rpm_slot(p)
            p.recent.append(self._clock())
            p.day_count += 1
            t0 = self._clock()
            try:
                send = flatten_tool_history(messages) if p.cfg.flatten_tool_history else messages
                msg = invoke_with_deadline(p.client, send, p.cfg.timeout_s, **kwargs)
            except RETRYABLE as exc:
                is_429 = isinstance(exc, openai.RateLimitError)
                self._record(p, "429" if is_429 else "error", t0, images, error=_short(exc))
                if is_429 and _DAILY_QUOTA.search(str(exc)):
                    p.exhausted_day = self._today()
                    raise LLMUnavailable("daily quota exhausted") from None
                if isinstance(exc, openai.APITimeoutError):
                    # A timeout already cost timeout_s; retrying the same provider multiplies that.
                    raise LLMUnavailable(f"timed out after {p.cfg.timeout_s:.0f}s") from None
                if attempt < self.max_retries:
                    self._sleep(2 ** (attempt + 1))
                    continue
                if is_429:
                    p.benched_until = self._clock() + COOLDOWN_AFTER_429_S
                raise LLMUnavailable(f"failed after {attempt + 1} attempts: {_short(exc)}") from None
            except Exception as exc:  # auth, bad request, unknown model: no point retrying this provider
                self._record(p, "error", t0, images, error=_short(exc))
                raise LLMUnavailable(f"non-retryable: {_short(exc)}") from None
            self._record(p, "ok", t0, images, msg=msg)
            return msg
        raise LLMUnavailable("unreachable")

    def _record(self, p: _ProviderState, status: str, t0: float, images: int, *, msg: AIMessage | None = None, error: str = ""):
        usage = (msg.usage_metadata or {}) if msg is not None else {}
        in_tok, out_tok = int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
        usd = in_tok / 1e6 * p.cfg.usd_per_mtok_in + out_tok / 1e6 * p.cfg.usd_per_mtok_out
        self._spent_usd += usd
        headers = (msg.response_metadata.get("headers") or {}) if msg is not None else {}
        rec = CallRecord(
            ts=datetime.now(NY), provider=p.cfg.name, model=p.cfg.model, status=status,
            latency_ms=int((self._clock() - t0) * 1000), in_tok=in_tok, out_tok=out_tok, images=images,
            usd=usd, tool_calls=len(getattr(msg, "tool_calls", None) or []), error=error,
            rate_headers={k: v for k, v in headers.items() if "ratelimit" in k.lower() or k.lower() == "retry-after"},
        )
        self._records.append(rec)
        if self._sink:
            self._sink(rec)


def _short(exc: Exception) -> str:
    return f"{type(exc).__name__}: {str(exc)[:200]}"
