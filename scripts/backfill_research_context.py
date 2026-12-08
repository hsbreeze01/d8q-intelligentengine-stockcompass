"""Capture CSI 300 daily bars and company events to a dated local research archive."""

import argparse
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import time


def events_on(day):
    import requests

    rows = []
    page = 1
    while True:
        response = requests.get(
            "https://datacenter-web.eastmoney.com/api/data/v1/get",
            params=dict(
                sortColumns="SECURITY_CODE",
                sortTypes="1",
                pageSize=5000,
                pageNumber=page,
                columns="SECURITY_CODE,SECURITY_NAME_ABBR,EVENT_TYPE,EVENT_CONTENT,TRADE_DATE",
                source="WEB",
                client="WEB",
                reportName="RPT_ORGOP_ALL",
                filter=f"(TRADE_DATE='{day}')",
            ),
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        if (
            page == 1
            and payload.get("code") == 9201
            and payload.get("message") == "返回数据为空"
        ):
            return []
        if not payload.get("success"):
            raise ValueError("Event provider rejected query")
        result = payload["result"]
        for r in result["data"]:
            if r["TRADE_DATE"][:10] != str(day):
                raise ValueError("Provider returned events for a different date")
            rows.append(
                dict(
                    stock_code=r["SECURITY_CODE"],
                    stock_name=r["SECURITY_NAME_ABBR"],
                    event_type=r["EVENT_TYPE"],
                    event_detail=r["EVENT_CONTENT"],
                    date=str(day),
                )
            )
        if page >= result["pages"]:
            if len(rows) != result["count"]:
                raise ValueError("Incomplete event series")
            return rows
        page += 1


def capture(start, end, root):
    import akshare as ak
    from compass.multistrategy.replay import publish

    observed = datetime.now(timezone.utc).isoformat()
    ids = {}
    errors = {}
    try:
        series = ak.index_zh_daily_tx(
            symbol="sh000300",
            start_date=start.strftime("%Y%m%d"),
            end_date=end.strftime("%Y%m%d"),
        )
        data = [
            r
            for r in series.to_dict("records")
            if str(start) <= str(r.get("date", r.get("日期")))[:10] <= str(end)
        ]
        if not data:
            raise ValueError("CSI 300 series has no dates in requested range")
        ids["index"] = publish(
            root, "index", dict(observed_at=observed, code="000300", bars=data)
        )
    except Exception as exc:
        errors["index"] = type(exc).__name__
    day = start
    while day <= end:
        try:
            rows = events_on(day)
            ids[str(day)] = publish(
                root, "events", dict(date=str(day), observed_at=observed, rows=rows)
            )
        except Exception as exc:
            errors[str(day)] = type(exc).__name__

        day += timedelta(days=1)
        time.sleep(0.25)
    return publish(
        root, "coverage", dict(start=start, end=end, completed=ids, errors=errors)
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("start", type=date.fromisoformat)
    p.add_argument("end", type=date.fromisoformat)
    p.add_argument("root", type=Path)
    args = p.parse_args()
    print(capture(args.start, args.end, args.root))
