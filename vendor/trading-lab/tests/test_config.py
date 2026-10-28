from types import SimpleNamespace

import pytest

from lab.config import (
    PAPER_TRADING_URL,
    LiveTradingRefused,
    assert_paper_client,
    load_config,
    paper_trading_client,
    require_paper_env,
)


@pytest.fixture
def paper_env(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "PKTEST")
    monkeypatch.setenv("ALPACA_API_SECRET", "secret")
    monkeypatch.setenv("ALPACA_IS_PAPER", "true")


@pytest.mark.parametrize("flag", [None, "", "false", "False", "1", "yes"])
def test_paper_flag_must_be_exactly_true(paper_env, monkeypatch, flag):
    if flag is None:
        monkeypatch.delenv("ALPACA_IS_PAPER")
    else:
        monkeypatch.setenv("ALPACA_IS_PAPER", flag)
    with pytest.raises(LiveTradingRefused):
        require_paper_env()


def test_paper_client_targets_paper_endpoint(paper_env):
    client = paper_trading_client()  # constructs only; no network call
    assert_paper_client(client)
    assert client._base_url.value == PAPER_TRADING_URL


@pytest.mark.parametrize("url", ["https://api.alpaca.markets", "", None, "https://paper-api.alpaca.markets.evil"])
def test_non_paper_endpoint_rejected(url):
    with pytest.raises(LiveTradingRefused):
        assert_paper_client(SimpleNamespace(_base_url=url))


def test_config_loads():
    cfg = load_config()
    assert cfg.run.timezone == "America/New_York"
    assert len(cfg.watchlist) == 10
    assert len(cfg.qh.repo_commit) == 40
    assert cfg.risk.allow_short is False


def test_with_http_timeout_gives_every_request_a_timeout():
    from lab.config import HTTP_TIMEOUT_S, with_http_timeout

    seen = {}

    class Session:
        def request(self, method, url, **kw):
            seen.update(kw)

    class Client:
        _session = Session()

    client = with_http_timeout(Client())
    client._session.request("GET", "http://x")
    assert seen["timeout"] == HTTP_TIMEOUT_S
