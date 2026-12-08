"""Capture unadjusted daily OHLC and dated forward adjustment factors for reconciliation."""

import argparse
from datetime import date, datetime, timezone
from pathlib import Path

from compass.multistrategy.replay import publish


def capture(root, codes, start, end):
    import akshare as ak

    ids, errors = {}, {}
    for code in codes:
        symbol = ("sh" if code.startswith("6") else "sz") + code
        for kind, adjustment in [("raw_prices", ""), ("qfq_factors", "qfq-factor")]:
            try:
                frame = ak.stock_zh_a_hist_sina(
                    symbol=symbol,
                    start_date=start.strftime("%Y%m%d"),
                    end_date=end.strftime("%Y%m%d"),
                    adjust=adjustment,
                )
                records = frame.to_dict("records")
                if not records or any("date" not in r for r in records):
                    raise ValueError("Missing dated observations")
                records = [
                    r
                    for r in records
                    if str(r["date"])[:10] <= end.isoformat()
                    and (
                        kind == "qfq_factors"
                        or str(r["date"])[:10] >= start.isoformat()
                    )
                ]
                if not records:
                    raise ValueError("No observations in range")
                ids[code, kind] = publish(
                    root,
                    kind,
                    dict(
                        code=code,
                        observed_at=datetime.now(timezone.utc).isoformat(),
                        source="sina",
                        adjust=adjustment,
                        observations=records,
                    ),
                )
            except Exception as exc:
                errors[code + ":" + kind] = type(exc).__name__ + ": " + str(exc)[:150]
    return publish(
        root,
        "price_coverage",
        dict(completed={":".join(k): v for k, v in ids.items()}, errors=errors),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("start", type=date.fromisoformat)
    p.add_argument("end", type=date.fromisoformat)
    p.add_argument("codes", nargs="+")
    a = p.parse_args()
    print(capture(a.root, a.codes, a.start, a.end))
