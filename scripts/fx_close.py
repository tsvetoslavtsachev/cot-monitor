"""Истинското дневно затваряне на двойките Yahoo ``=X`` (EUR/USD, GBP/USD).

Дефектът (намерен на 20.12.2026). От 04.08.2010 дневната свещ на Yahoo за ``=X`` носи в Close
цената от НАЧАЛОТО на деня: Close(t) ~ Open(t) ~ истинското затваряне на t-1. Open, High и Low
са верни. Докато денят тече, полето носи живата цена, затова върхът изглежда верен.

Вторият капан. Свещта е с час полунощ в Лондон: през лятото това е 23:00 UTC на ПРЕДНИЯ ден, а
derive_metrics и cta_model взимат датата по UTC. Лете двете грешки се гасят (вторник получава
свещта на сряда, тоест затварянето на вторник), зиме остава само първата. Затова тук се
поправят заедно: поправи ли се само затварянето, лятото се разваля.

Правилото (същото като collectors/price/fx_close.py): затварянето е последната часова цена от
лондонския ден; преди часовата история (около 730 дни) е отварянето на следващата делнична
свещ. Съботният остатък отпада. timestamp е полунощ UTC на лондонската дата.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Tuple
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")


def is_fx(symbol: str) -> bool:
    return symbol.upper().endswith("=X")


def _bars(payload: Any, field: str) -> List[Tuple[date, float]]:
    """[(лондонска дата, стойност)] по ред, само делници и само налични стойности."""
    result = payload["chart"]["result"][0]
    values = result["indicators"]["quote"][0].get(field) or []
    out = []
    for ts, value in zip(result.get("timestamp") or [], values):
        day = datetime.fromtimestamp(ts, timezone.utc).astimezone(LONDON).date()
        if value is not None and day.weekday() < 5:
            out.append((day, value))
    return out


def true_closes(daily: Any, hourly: Any) -> List[Dict[str, Any]]:
    """[{timestamp, close}] с истинските затваряния, във формата на fetch_price_series.

    ``hourly`` може да е None (Yahoo не я е дал): тогава цялата история идва от отварянето на
    следващия ден и последният ден отпада, защото още няма следващо отваряне."""
    closes: Dict[date, float] = {}
    if hourly is not None:
        for day, price in _bars(hourly, "close"):
            closes[day] = price                       # по ред: остава последният час
    first_hourly = min(closes, default=date.max)
    opens = _bars(daily, "open")
    for (day, _), (_, next_open) in zip(opens, opens[1:]):
        if day < first_hourly:
            closes[day] = next_open
    return [{"timestamp": int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()),
             "close": closes[d]} for d in sorted(closes)]
