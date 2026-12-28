"""Freeze dated benchmark bars and verifiable exchange-status exceptions for all strategies."""

import argparse
from datetime import date, datetime, time
import json
import math
import os
from pathlib import Path
import tempfile
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Shanghai")


def optional_date(value):
    raw = str(value)[:10]
    return None if raw in ("", "None", "NaT", "nan", "--", "-") else date.fromisoformat(raw).isoformat()


def collect(day):
    import akshare as ak

    frame = ak.stock_zh_index_daily(symbol="sh000300")
    bars = []
    for row in frame.sort_values("date").tail(110).to_dict("records"):
        stamp = optional_date(row["date"])
        op, hi, lo, cl, vol = (float(row[k]) for k in ("open", "high", "low", "close", "volume"))
        if not all(math.isfinite(v) for v in (op, hi, lo, cl, vol)) or not (
            0 < lo <= min(op, cl) <= max(op, cl) <= hi and vol > 0
        ):
            raise ValueError("Invalid CSI 300 daily bar")
        bars.append(dict(day=stamp, open=op, high=hi, low=lo, close=cl, volume=vol))
    days = [r["day"] for r in bars]
    if len(days) < 100 or days != sorted(set(days)) or days[-1] != day:
        raise ValueError("No complete benchmark history through current session")
    excluded = {}
    sources = (
        ("SSE terminated listings", ak.stock_info_sh_delist(symbol="全部"), "公司代码", "暂停上市日期"),
        ("SZSE terminated listings", ak.stock_info_sz_delist(symbol="终止上市公司"), "证券代码", "终止上市日期"),
    )
    for source, table, code_col, end_col in sources:
        if table.empty:
            raise ValueError(f"Empty {source}")
        for item in table.to_dict("records"):
            end = optional_date(item[end_col])
            if end and end <= day:
                excluded[str(item[code_col]).zfill(6)] = dict(status="delisted", effective=end, source=source)
    halts = ak.stock_tfp_em(date=day.replace("-", ""))
    for item in halts.to_dict("records"):
        start = optional_date(item["停牌时间"])
        end = optional_date(item["停牌截止时间"])
        resume = optional_date(item["预计复牌时间"])
        if (item["停牌期限"] in ("连续停牌", "停牌一天") and start and start <= day
                and (not end or day <= end) and (not resume or day < resume)):
            excluded.setdefault(str(item["代码"]).zfill(6), dict(status="suspended", effective=start,
                                end=end, resume=resume, source="Eastmoney dated suspensions"))
    return dict(as_of=day, benchmark="SH.000300", benchmark_source="Sina daily index via AkShare",
                bars=bars, excluded=excluded, observed_at=datetime.now(ZONE).isoformat())


def exclusion(reference, code, latest_trade):
    """A listing that traded after the event cannot be excluded using that event."""
    event = reference["excluded"].get(code)
    if event and latest_trade and latest_trade <= event["effective"]:
        return event
    return None


def read(root, day):
    data = json.loads((root / (day + ".json")).read_text())
    if data["as_of"] != day or data["benchmark"] != "SH.000300" or data["bars"][-1]["day"] != day:
        raise ValueError("Market session file has the wrong date or benchmark")
    return data


def publish(root):
    now = datetime.now(ZONE)
    if now.time() < time(15) or now.weekday() >= 5:
        raise ValueError("A completed market session is required")
    day = now.date().isoformat()
    root.mkdir(parents=True, exist_ok=True)
    target = root / (day + ".json")
    if not target.exists():
        data = collect(day)
        with tempfile.TemporaryDirectory(dir=root) as staging:
            path = Path(staging) / "snapshot"
            path.write_text(json.dumps(data, allow_nan=False, sort_keys=True))
            try:
                os.link(path, target)
            except FileExistsError:
                pass
    read(root, day)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(publish(parser.parse_args().root))
