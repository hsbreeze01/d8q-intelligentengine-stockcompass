"""End-of-day volume breakouts and their subsequent pullbacks; no order execution."""

import argparse
import csv
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
import gzip
from pathlib import Path
from statistics import mean


@dataclass(frozen=True)
class Bar:
    day: str
    opening: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int


def read_bars(path, *, through=None):
    stocks = {}
    names = {}
    latest_name = {}
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            code, day = row["code"], row["date"]
            if through is not None and day > through:
                continue
            if not code.startswith(("00", "30", "60", "68")):
                continue
            prices = [Decimal(row[k]) for k in ("open", "high", "low", "close")]
            bar = Bar(day, *prices, int(row["volume"]))
            if not (
                bar.volume > 0
                and 0
                < bar.low
                <= min(bar.opening, bar.close)
                <= max(bar.opening, bar.close)
                <= bar.high
            ):
                continue
            dates = stocks.setdefault(code, {})
            if day in dates and dates[day] != bar:
                raise ValueError(f"Conflicting daily bars for {code} on {day}")
            dates[day] = bar
            if day >= latest_name.get(code, ""):
                latest_name[code] = day
                names[code] = row["name"]
    return stocks, names


@dataclass
class Signal:
    code: str
    name: str
    day: str
    breakout: Decimal
    close: Decimal
    volume_ratio: Decimal
    close_location: Decimal
    status: str = "观察中"
    resolution_day: str = ""
    confirm_low: str = ""
    confirm_close: str = ""
    prior_range_20: Decimal | None = None
    amplitude_ratio_5_to_15: Decimal | None = None
    discovery_profile: str = ""


def breakout_profile(previous, level):
    """Classify the 20 completed bars before discovery, using unrounded inputs."""
    width = level / min(bar.low for bar in previous) - 1
    amplitudes = [(bar.high - bar.low) / bar.close for bar in previous]
    baseline = mean(amplitudes[:15])
    ratio = mean(amplitudes[15:]) / baseline if baseline else None
    if width > Decimal("0.15"):
        profile = "普通突破"
    elif ratio is not None and ratio <= 1:
        profile = "窄幅且波动收敛"
    else:
        profile = "窄幅整理"
    return width, ratio, profile


def scan(stocks, names, sessions, start, end):
    """Evaluate every discovery day independently; stop the follow-up at the cutoff."""
    calendar = [day for day in sorted(set(sessions)) if day <= end]
    index = {day: i for i, day in enumerate(calendar)}
    signals = []
    for code, dates in stocks.items():
        bars = sorted((b for b in dates.values() if b.day <= end), key=lambda b: b.day)
        for i in range(20, len(bars)):
            bar = bars[i]
            if bar.day < start or bar.high == bar.low:
                continue
            previous = bars[i - 20 : i]
            level = max(b.high for b in previous)
            volume_sum = sum(b.volume for b in previous)
            if (
                bar.close <= level
                or 40 * bar.volume < 3 * volume_sum
                or 3 * (bar.close - bar.low) < 2 * (bar.high - bar.low)
            ):
                continue
            width, amplitude_ratio, profile = breakout_profile(previous, level)
            signal = Signal(
                code,
                names[code],
                bar.day,
                level,
                bar.close,
                Decimal(20 * bar.volume) / volume_sum,
                (bar.close - bar.low) / (bar.high - bar.low),
                prior_range_20=width,
                amplitude_ratio_5_to_15=amplitude_ratio,
                discovery_profile=profile,
            )
            j = index[bar.day]
            window = calendar[j + 1 : j + 4]
            for day in window:
                candidate = dates.get(day)
                if candidate is None:
                    signal.status = "后续日线缺失"
                    signal.resolution_day = day
                    break
                if candidate.close < level:
                    signal.status = "收盘跌破突破位"
                    signal.resolution_day = day
                    break
                if (
                    98 * level <= 100 * candidate.low <= 102 * level
                    and candidate.volume < bar.volume
                ):
                    signal.status = "回踩已确认"
                    signal.resolution_day = day
                    signal.confirm_low = str(candidate.low)
                    signal.confirm_close = str(candidate.close)
                    break
            else:
                if len(window) == 3:
                    signal.status = "到期未确认"
                    signal.resolution_day = window[-1]
            signals.append(signal)
    return sorted(signals, key=lambda s: (s.day, s.code))


def write_results(path, signals):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=Signal.__dataclass_fields__)
        writer.writeheader()
        for signal in signals:
            row = asdict(signal)
            row["volume_ratio"] = round(signal.volume_ratio, 4)
            row["close_location"] = round(signal.close_location, 4)
            writer.writerow(row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bars", type=Path)
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.start > args.end:
        parser.error("start must be on or before end")
    stocks, names = read_bars(args.bars)
    sessions = {day for dates in stocks.values() for day in dates}
    write_results(
        args.output, scan(stocks, names, sessions, str(args.start), str(args.end))
    )
