#!/usr/bin/env python3
"""Validate a normalized bus timetable JSON and optionally compute next departures.

Usage:
  validate_timetable.py FILE
  validate_timetable.py FILE --next ROUTE_ID STOP_ID --at 2026-12-02T00:30 [--holidays 2026-12-25,...]

Exit code 0 = valid, 1 = validation errors, 2 = usage / file errors.
Standard library only (Python 3.9+).
"""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

SERVICES = {"weekday", "saturday", "holiday"}
TIME_RE = re.compile(r"^(\d{2}):([0-5]\d)(?::([0-5]\d))?$")
MAX_HOUR = 47  # GTFS allows times past midnight of the service day


def parse_time(value):
    """'25:10' -> seconds since start of service day, or None if invalid."""
    if not isinstance(value, str):
        return None
    m = TIME_RE.match(value)
    if not m:
        return None
    h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if h > MAX_HOUR:
        return None
    return h * 3600 + mi * 60 + s


def validate(data):
    errors, warnings = [], []
    if not isinstance(data, dict):
        return ["top-level value must be an object"], warnings

    tz = data.get("timezone")
    if not tz:
        errors.append("missing 'timezone' (e.g. 'Asia/Seoul')")
    elif ZoneInfo is not None:
        try:
            ZoneInfo(tz)
        except Exception:
            errors.append(f"unknown timezone: {tz!r}")

    stop_ids, route_ids = set(), set()
    for i, stop in enumerate(data.get("stops") or []):
        sid = stop.get("stop_id")
        if not sid:
            errors.append(f"stops[{i}]: missing stop_id")
            continue
        if sid in stop_ids:
            errors.append(f"stops[{i}]: duplicate stop_id {sid!r}")
        stop_ids.add(sid)
        if not stop.get("name"):
            errors.append(f"stops[{i}] ({sid}): missing name")
        lat, lon = stop.get("lat"), stop.get("lon")
        if lat is not None and not (-90 <= lat <= 90):
            errors.append(f"stops[{i}] ({sid}): lat out of range: {lat} (lat/lon swapped?)")
        if lon is not None and not (-180 <= lon <= 180):
            errors.append(f"stops[{i}] ({sid}): lon out of range: {lon}")

    for i, route in enumerate(data.get("routes") or []):
        rid = route.get("route_id")
        if not rid:
            errors.append(f"routes[{i}]: missing route_id")
            continue
        if rid in route_ids:
            errors.append(f"routes[{i}]: duplicate route_id {rid!r}")
        route_ids.add(rid)
        if not route.get("route_name"):
            errors.append(f"routes[{i}] ({rid}): missing route_name")

    seen_keys = set()
    for i, tt in enumerate(data.get("timetables") or []):
        label = f"timetables[{i}]"
        rid, sid, svc = tt.get("route_id"), tt.get("stop_id"), tt.get("service")
        if rid not in route_ids:
            errors.append(f"{label}: route_id {rid!r} not in routes")
        if sid not in stop_ids:
            errors.append(f"{label}: stop_id {sid!r} not in stops")
        if svc not in SERVICES:
            errors.append(f"{label}: service must be one of {sorted(SERVICES)}, got {svc!r}")
        key = (rid, sid, svc)
        if key in seen_keys:
            errors.append(f"{label}: duplicate timetable for {key}")
        seen_keys.add(key)
        if not isinstance(tt.get("estimated"), bool):
            errors.append(f"{label}: 'estimated' must be true/false")

        deps = tt.get("departures")
        if not isinstance(deps, list) or not deps:
            errors.append(f"{label}: departures must be a non-empty list")
            continue
        prev = None
        for j, raw in enumerate(deps):
            sec = parse_time(raw)
            if sec is None:
                errors.append(f"{label}.departures[{j}]: invalid time {raw!r} (HH:MM[:SS], hour 00-{MAX_HOUR})")
                continue
            if prev is not None and sec < prev:
                errors.append(
                    f"{label}.departures[{j}]: {raw} is earlier than previous entry "
                    "(times after midnight must be written as 24:xx, 25:xx ...)"
                )
            elif prev is not None and sec == prev:
                warnings.append(f"{label}.departures[{j}]: duplicate time {raw}")
            prev = sec

    if not data.get("timetables"):
        warnings.append("no timetables present (ok only if the app is realtime-only)")
    return errors, warnings


def service_for(day, holidays):
    if day in holidays or day.weekday() == 6:
        return "holiday"
    if day.weekday() == 5:
        return "saturday"
    return "weekday"


def next_departures(data, route_id, stop_id, now, holidays=frozenset(), limit=3):
    """Reference implementation over yesterday's, today's and tomorrow's service days.

    Yesterday catches after-midnight trips (24:xx), tomorrow supplies the next first
    departure once today's service has ended. Returns a list of (datetime, raw_time,
    estimated). If the first result is the first departure of its service day, we are
    between the last and first bus: callers should flag 'service ended'.
    """
    tables = {
        tt["service"]: tt
        for tt in data.get("timetables", [])
        if tt.get("route_id") == route_id and tt.get("stop_id") == stop_id
    }
    results = []
    for offset in (-1, 0, 1):
        service_day = now.date() + timedelta(days=offset)
        tt = tables.get(service_for(service_day, holidays))
        if not tt:
            continue
        day_start = datetime.combine(service_day, datetime.min.time(), tzinfo=now.tzinfo)
        for raw in tt["departures"]:
            sec = parse_time(raw)
            if sec is None:
                continue
            when = day_start + timedelta(seconds=sec)
            if when >= now:
                results.append((when, raw, tt.get("estimated", False)))
    results.sort(key=lambda r: r[0])
    return results[:limit]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file")
    p.add_argument("--next", nargs=2, metavar=("ROUTE_ID", "STOP_ID"))
    p.add_argument("--at", help="local time in the file's timezone, e.g. 2026-12-02T00:30")
    p.add_argument("--holidays", default="", help="comma-separated YYYY-MM-DD")
    p.add_argument("--limit", type=int, default=3)
    args = p.parse_args(argv)

    try:
        with open(args.file, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"ERROR: cannot read {args.file}: {e}", file=sys.stderr)
        return 2

    errors, warnings = validate(data)
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    print(f"{'FAIL' if errors else 'OK'}: {len(errors)} error(s), {len(warnings)} warning(s)")

    if args.next:
        if errors:
            print("skip --next: fix validation errors first")
            return 1
        if ZoneInfo is None:
            print("ERROR: zoneinfo unavailable (need Python 3.9+)", file=sys.stderr)
            return 2
        tz = ZoneInfo(data["timezone"])
        now = datetime.fromisoformat(args.at).replace(tzinfo=tz) if args.at else datetime.now(tz)
        holidays = {date.fromisoformat(d) for d in args.holidays.split(",") if d.strip()}
        deps = next_departures(data, args.next[0], args.next[1], now, holidays, args.limit)
        print(f"next departures after {now.isoformat()} ({service_for(now.date(), holidays)}):")
        if not deps:
            print("  (service ended)")
        for when, raw, est in deps:
            print(f"  {when.strftime('%Y-%m-%d %H:%M')}  [{raw}]{'  (estimated)' if est else ''}")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
