from types import SimpleNamespace

from lab import broker as broker_mod
from lab.broker import PaperBroker


class FakeTrading:
    """Alpaca bracket after the entry filled: the take-profit is 'new', the stop leg is 'held' and only
    visible nested under the parent; both reserve the shares until cancelled."""

    def __init__(self):
        self.legs = {"tp": "new", "sl": "held"}
        self.cancelled, self.submitted = [], []

    def get_orders(self, req):
        if req.nested:
            legs = [SimpleNamespace(id=k, status=v) for k, v in self.legs.items()]
            return [SimpleNamespace(id="parent", status="filled", legs=legs)]
        return [SimpleNamespace(id=k, status=v) for k, v in self.legs.items() if v == "new"]

    def cancel_order_by_id(self, order_id):
        if self.legs.get(order_id) in (None, "canceled"):
            raise RuntimeError("order is not cancelable")
        self.cancelled.append(order_id)
        self.legs[order_id] = "canceled"

    def get_open_position(self, ticker):
        reserved = any(v != "canceled" for v in self.legs.values())
        return SimpleNamespace(qty="3", qty_available="0" if reserved else "3")

    def submit_order(self, order_data):
        self.submitted.append(order_data)
        return SimpleNamespace(status="accepted", id="sell-1")


def make(trading):
    b = PaperBroker.__new__(PaperBroker)
    b.trading, b.dry_run = trading, False
    return b


def test_close_cancels_held_stop_leg_before_selling():
    t = FakeTrading()
    res = make(t).close_position("IWM", 3, "lab-close-IWM-x")
    assert res.ok and sorted(t.cancelled) == ["sl", "tp"] and len(t.submitted) == 1


def test_close_does_not_sell_while_shares_reserved(monkeypatch):
    t = FakeTrading()
    t.cancel_order_by_id = lambda _id: None          # cancels never take effect
    monkeypatch.setattr(broker_mod, "CANCEL_WAIT_S", 0.6)
    res = make(t).close_position("IWM", 3, "lab-close-IWM-x")
    assert not res.ok and "may have no stop" in res.error and not t.submitted


def test_close_when_position_already_gone_is_not_an_error():
    t = FakeTrading()
    def gone(ticker):
        raise RuntimeError('{"code":40410000,"message":"position does not exist"}')
    t.get_open_position = gone
    res = make(t).close_position("IWM", 3, "lab-close-IWM-x")
    assert res.ok and res.status == "already_flat" and not t.cancelled and not t.submitted
