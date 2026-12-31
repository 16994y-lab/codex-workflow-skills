"""Summarize a local UTF-8 handle log without emitting paths, IDs or raw rows."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
from itertools import groupby
import json
import math
from pathlib import Path
import re


class InputError(Exception):
    def __init__(self, code, row=None):
        self.details = {"error": code}
        if row is not None:
            self.details["row"] = row


def timestamp(text, row):
    # Keep parsing identical across Python 3.9+ (including fractional seconds).
    match = re.fullmatch(
        r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,6}))?"
        r"(Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)", text, re.ASCII
    )
    if not match:
        raise InputError("expected_iso_timestamp_with_timezone", row)
    base, fraction, zone = match.groups()
    stamp = base + "." + (fraction or "").ljust(6, "0") + zone.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(stamp).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise InputError("invalid_timestamp", row) from None


def points(reader, header):
    previous = None
    for fields in reader:
        row = reader.line_num
        if len(fields) != len(header):
            raise InputError("wrong_column_count", row)
        values = dict(zip(header, (value.strip() for value in fields)))
        at = timestamp(values["utc"], row)
        if previous is not None and at <= previous:
            raise InputError("duplicate_time" if at == previous else "out_of_order", row)
        previous = at
        boot = values.get("boot_id")
        if boot == "":
            raise InputError("missing_boot_id", row)
        count = values["system_handles"]
        if not re.fullmatch(r"[0-9]{1,20}", count):
            raise InputError("invalid_system_handles", row)
        metrics = {"system_handles": int(count)}
        if "nonpaged_MiB" in values:
            pool = values["nonpaged_MiB"]
            if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", pool) or not math.isfinite(float(pool)):
                raise InputError("invalid_nonpaged_MiB", row)
            metrics["nonpaged_MiB"] = float(pool)
        yield boot, at, metrics


def utc_label(at):
    return at.isoformat().replace("+00:00", "Z")


def segment(samples, threshold):
    observed = largest = timedelta()
    gaps = count = 0
    stats = {}
    for _, at, metrics in samples:
        adjacent = False
        if not count:
            first = at
        else:
            interval = at - previous
            largest = max(largest, interval)
            if interval.total_seconds() > threshold:
                gaps += 1
            else:
                adjacent = True
                observed += interval
        count += 1
        for name, value in metrics.items():
            if name not in stats:
                stats[name] = {"first": value, "min": value, "max": value,
                               "peak_utc": utc_label(at), "largest_rise": None}
            s = stats[name]
            s["min"] = min(s["min"], value)
            if value > s["max"]:
                s["max"] = value
                s["peak_utc"] = utc_label(at)
            if adjacent:
                rise = round(value - s["last"], 6)
                best = s["largest_rise"]
                if rise > 0 and (best is None or rise > best["amount"]):
                    s["largest_rise"] = {"amount": rise, "from_utc": utc_label(previous),
                                         "to_utc": utc_label(at), "seconds": interval.total_seconds()}
            s["last"] = value
            s["delta"] = round(value - s["first"], 6)
        previous = at
    return {
        "valid_samples": count,
        "first_utc": utc_label(first),
        "last_utc": utc_label(previous),
        "span_seconds": (previous - first).total_seconds(),
        "observed_seconds": observed.total_seconds(),
        "largest_gap_seconds": largest.total_seconds(),
        "gap_count": gaps,
        **stats,
    }


def summarize(stream, max_gap_seconds=90):
    if max_gap_seconds <= 0:
        raise InputError("expected_positive_gap_threshold")
    reader = csv.reader(stream, strict=True)
    try:
        header = [s.strip() for s in next(reader, [])]
        if not {"utc", "system_handles"}.issubset(header) or "" in header or len(set(header)) != len(header):
            raise InputError("invalid_header", 1)
        seen, segments = set(), []
        for boot, samples in groupby(points(reader, header), key=lambda item: item[0]):
            if boot in seen:
                raise InputError("noncontiguous_boot_id", reader.line_num)
            seen.add(boot)
            segments.append(segment(samples, max_gap_seconds))
    except csv.Error:
        raise InputError("malformed_csv", reader.line_num) from None
    if not segments:
        raise InputError("no_samples")
    return {
        "boot_id_present": "boot_id" in header,
        "gap_threshold_seconds": max_gap_seconds,
        "valid_samples": sum(part["valid_samples"] for part in segments),
        "segments": segments,
    }


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError("invalid_arguments")


def main(argv=None):
    parser = Parser(prog="handle_trend.py", description=__doc__, allow_abbrev=False)
    parser.add_argument("csv_file", help="local CSV with utc,system_handles[,nonpaged_MiB,boot_id]")
    parser.add_argument("--max-gap-seconds", type=int, default=90,
                        help="exclude longer intervals from observed time (default 90)")
    try:
        args = parser.parse_args(argv)
        name = args.csv_file.replace("\\", "/")
        if name.startswith("//") or "://" in name:
            raise InputError("local_file_required")
        path = Path(args.csv_file)
        if not path.is_file():
            raise InputError("local_file_required")
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            result = summarize(stream, args.max_gap_seconds)
    except InputError as exc:
        print(json.dumps(exc.details))
        return 2
    except (OSError, UnicodeError, ValueError):
        print(json.dumps({"error": "unreadable_file_or_encoding"}))
        return 2
    print(json.dumps(result, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
