"""Затварянето на =X е краят на лондонския ден, не началото му (scripts/fx_close.py).

Истинските свещи на Yahoo за 10 до 18.12.2026 (закръглени), без мрежа. Мярката е ЕЦБ.
"""
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import fetch_cot as fc  # noqa: E402
from cta_model import build_weekly_series  # noqa: E402
from derive_metrics import get_price_on_date  # noqa: E402

LONDON = ZoneInfo("Europe/London")
DAYS = ["2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]
# отваряне, Close от дневната свещ, последната часова цена
BARS = {
    "EURUSD=X": [(1.08903, 1.08921, 1.07631), (1.07673, 1.07619, 1.07910), (1.07860, 1.07849, 1.07458),
                 (1.07428, 1.07432, 1.07619), (1.07595, 1.07596, 1.06746), (1.06721, 1.06717, 1.07331),
                 (1.07331, 1.07307, 1.06712)],
    "GBPUSD=X": [(1.30496, 1.30504, 1.29066), (1.29126, 1.29077, 1.29179), (1.29187, 1.29172, 1.28479),
                 (1.28485, 1.28485, 1.28398), (1.28385, 1.28406, 1.27610), (1.27613, 1.27605, 1.27921),
                 (1.27912, 1.27923, 1.27701)],
}
# ЕЦБ, 11.12 и 18.12.2026: USD за EUR; за паунда кръстосаният курс USD/GBP
ECB = {"EURUSD=X": (1.0820, 1.0704), "GBPUSD=X": (1.0820 / 0.83505, 1.0704 / 0.83648)}


def chart(points, field):
    """Отговорът на Yahoo: points = [(лондонско време, стойност)]."""
    ts = [int(datetime.fromisoformat(t).replace(tzinfo=LONDON).timestamp()) for t, _ in points]
    return {"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [field(v for _, v in points)]}}]}}


def daily(days, bars):
    both = lambda vs: dict(zip(("open", "close"), map(list, zip(*vs))))  # noqa: E731
    stub = [("2026-12-19T05:34", (bars[-1][2], bars[-1][2]))] if days[-1] == "2026-12-18" else []
    return chart([(f"{d}T00:00", b[:2]) for d, b in zip(days, bars)] + stub, both)


def hourly(days, bars):
    pts = [p for d, b in zip(days, bars) for p in ((f"{d}T00:00", b[0]), (f"{d}T22:00", b[2]), (f"{d}T23:00", None))]
    return chart(pts, lambda vs: {"close": list(vs)})


def feed(monkeypatch, d, h):
    def fake(url, params=None):
        if "interval=1d" in url:
            return d
        if h is None:
            raise RuntimeError("няма")
        return h
    monkeypatch.setattr(fc, "fetch_json", fake)


def week(prices):
    a, b = (get_price_on_date(prices, d, 0) for d in ("2026-12-11", "2026-12-18"))
    return (b / a - 1) * 100


@pytest.mark.parametrize("symbol", list(BARS))
def test_week_matches_ecb(monkeypatch, symbol):
    d = daily(DAYS, BARS[symbol])
    feed(monkeypatch, d, hourly(DAYS, BARS[symbol]))
    prices = fc.fetch_price_series(symbol)
    ecb = (ECB[symbol][1] / ECB[symbol][0] - 1) * 100
    assert abs(week(prices) - ecb) < 0.15
    assert len(prices) == len(DAYS)                                  # без съботния остатък
    vendor = [{"timestamp": t, "close": c} for t, c in zip(
        d["chart"]["result"][0]["timestamp"], d["chart"]["result"][0]["indicators"]["quote"][0]["close"])]
    assert abs(week(vendor) - ecb) > 0.30                            # самият дефект


def test_without_hourly_takes_the_next_open(monkeypatch):
    bars = BARS["EURUSD=X"]
    feed(monkeypatch, daily(DAYS, bars), None)
    prices = fc.fetch_price_series("EURUSD=X")
    assert [p["close"] for p in prices] == [b[0] for b in bars[1:]]   # последният ден няма следващо отваряне


@pytest.mark.parametrize("with_hourly", [True, False])
def test_summer_tuesday_gets_tuesday(monkeypatch, with_hourly):
    """Лете полунощ в Лондон е 23:00 UTC на предния ден: вторник не бива да получи сряда."""
    days = ["2026-07-13", "2026-07-14", "2026-07-15", "2026-07-16"]
    bars = [(1.0, 1.0, 1.1), (1.1, 1.1, 1.2), (1.2, 1.2, 1.3), (1.3, 1.3, 1.4)]
    feed(monkeypatch, daily(days, bars), hourly(days, bars) if with_hourly else None)
    prices = fc.fetch_price_series("EURUSD=X")
    assert get_price_on_date(prices, "2026-07-14", 0) == 1.2
    assert build_weekly_series(prices, ["2026-07-14"]) == [("2026-07-14", 1.2)]


def test_other_symbols_keep_the_daily_close(monkeypatch):
    bars = BARS["EURUSD=X"]
    feed(monkeypatch, daily(DAYS, bars), None)
    assert [p["close"] for p in fc.fetch_price_series("DX-Y.NYB")][:-1] == [b[1] for b in bars]
