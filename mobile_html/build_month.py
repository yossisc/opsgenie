#!/usr/bin/env python3
"""Rebuild mobile_html/<year>-<Month>.html from the Opsgenie final timeline.

The page is a calendar only. Each day shows the current on-call person.
When that day has an override, the cell uses the override, not the original
rotation. AirDrop the file, or open it in Safari.

    python3 mobile_html/build_month.py
    python3 mobile_html/build_month.py --year 2027 --month 1
"""

from __future__ import annotations

import argparse
import calendar
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "rota_portal"))

from config import ROTATION_NAME, TEAM_MEMBERS  # noqa: E402
from opsgenie_client import OpsgenieError, get_schedule_timeline  # noqa: E402

TZ = ZoneInfo("Asia/Jerusalem")
HANDOVER_HOUR = 7
KNOWN_MEMBERS = frozenset(name.lower() for name in TEAM_MEMBERS)

TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="format-detection" content="telephone=no">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#f8fafc" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f172a" media="(prefers-color-scheme: dark)">
<title>@@TITLE@@</title>
<style>
  :root { color-scheme: light dark; }
  * { box-sizing: border-box; }
  html { -webkit-text-size-adjust: 100%; }
  body {
    margin: 0;
    background: #f8fafc;
    color: #0f172a;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  }
  .sheet {
    width: min(100%, 480px);
    margin: 0 auto;
    padding-bottom: calc(16px + env(safe-area-inset-bottom));
  }
  header {
    position: sticky;
    top: 0;
    z-index: 2;
    background: rgba(248, 250, 252, 0.94);
    -webkit-backdrop-filter: blur(10px);
    backdrop-filter: blur(10px);
    padding: calc(12px + env(safe-area-inset-top)) 8px 8px;
  }
  h1 { margin: 0; font-size: 28px; letter-spacing: -0.03em; }
  .cal {
    display: grid;
    grid-template-columns: repeat(7, 1fr);
    gap: 3px;
    padding: 8px;
  }
  .wd {
    text-align: center;
    font-size: 11px;
    font-weight: 700;
    color: #64748b;
    padding-bottom: 2px;
  }
  .wd.we { color: #c2410c; }
  .day {
    min-height: 52px;
    border-radius: 10px;
    padding: 4px 1px 5px;
    background: #e2e8f0;
    color: #0f172a;
  }
  .day.pad { background: transparent; }
  .day .num { display: block; font-size: 13px; font-weight: 700; }
  .day .who {
    display: block;
    margin-top: 2px;
    font-size: 9px;
    font-weight: 600;
    letter-spacing: -0.03em;
    line-height: 1.1;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .day.today { outline: 2px solid #0284c7; outline-offset: 1px; }
  [data-member="nadav"] { background: #fef3c7; }
  [data-member="dovid"] { background: #dbeafe; }
  [data-member="yossi"] { background: #fee2e2; }
  [data-member="gabi"] { background: #ede9fe; }
  [data-member="eran"] { background: #ffedd5; }
  [data-member="avraham"] { background: #cffafe; }
  [data-member="unassigned"] { background: #f3f4f6; }
  [data-member="other"] { background: #ecfdf5; }
  @media (prefers-color-scheme: dark) {
    body { background: #0f172a; color: #e2e8f0; }
    header { background: rgba(15, 23, 42, 0.94); }
    .wd { color: #94a3b8; }
    .day.pad { background: transparent; }
  }
</style>
</head>
<body>
<div class="sheet">
  <header>
    <h1>@@MONTH@@</h1>
  </header>
  <div class="cal">
    <div class="wd">Sun</div>
    <div class="wd">Mon</div>
    <div class="wd">Tue</div>
    <div class="wd">Wed</div>
    <div class="wd">Thu</div>
    <div class="wd we">Fri</div>
    <div class="wd we">Sat</div>
@@CALENDAR@@
  </div>
</div>
<script>
(function () {
  var now = new Date();
  var key = now.getFullYear() + "-"
    + String(now.getMonth() + 1).padStart(2, "0") + "-"
    + String(now.getDate()).padStart(2, "0");
  var day = document.querySelector('.day[data-date="' + key + '"]');
  if (day) day.classList.add("today");
})();
</script>
</body>
</html>
"""


@dataclass
class Period:
    start: datetime
    end: datetime
    member: str
    kind: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write the mobile on-call calendar for one month.")
    parser.add_argument("--year", type=int, help="Calendar year. Defaults to today.")
    parser.add_argument("--month", type=int, choices=range(1, 13), help="Month number 1-12. Defaults to today.")
    args = parser.parse_args()
    if (args.year is None) != (args.month is None):
        parser.error("pass both --year and --month, or neither")
    today = date.today()
    if args.year is None:
        args.year = today.year
        args.month = today.month
    return args


def parse_utc(value: str) -> datetime:
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value).astimezone(timezone.utc)


def member_name(username: str | None) -> str:
    for name, email in TEAM_MEMBERS.items():
        if email == username:
            return name
    if not username:
        return "Unassigned"
    if "@" in username:
        return username.split("@", 1)[0].split(".")[0].title()
    return username


def load_periods(year: int, month: int) -> list[Period]:
    request_date = datetime(year, month, 1, tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        payload = get_schedule_timeline(request_date, interval=1, interval_unit="months")
    except OpsgenieError as exc:
        raise SystemExit(str(exc)) from exc
    periods: list[Period] = []
    rotations = payload.get("data", {}).get("finalTimeline", {}).get("rotations", [])
    for rotation in rotations:
        if rotation.get("name") and rotation.get("name") != ROTATION_NAME:
            continue
        for raw in rotation.get("periods", []):
            try:
                start = parse_utc(raw["startDate"])
                end = parse_utc(raw["endDate"])
            except (KeyError, ValueError):
                continue
            username = (raw.get("recipient") or {}).get("name")
            periods.append(Period(start, end, member_name(username), raw.get("type") or "default"))
    if not periods:
        raise SystemExit(f"Opsgenie returned no final timeline for {calendar.month_name[month]} {year}.")
    return periods


def person_for_day(periods: list[Period], day: date) -> str | None:
    """Person on that local on-call day. An override replaces the original."""
    start = datetime(day.year, day.month, day.day, HANDOVER_HOUR, 0, tzinfo=TZ)
    end = start + timedelta(days=1)
    totals: dict[str, float] = {}
    fallback: dict[str, float] = {}
    for period in periods:
        overlap = (min(period.end, end) - max(period.start, start)).total_seconds()
        if overlap <= 0:
            continue
        bucket = totals if period.kind == "override" else fallback
        bucket[period.member] = bucket.get(period.member, 0) + overlap
    chosen = totals or fallback
    if not chosen:
        return None
    return max(chosen, key=chosen.get)


def month_people(year: int, month: int, periods: list[Period]) -> list[tuple[date, str | None]]:
    count = calendar.monthrange(year, month)[1]
    first = date(year, month, 1)
    return [(first + timedelta(days=offset), person_for_day(periods, first + timedelta(days=offset))) for offset in range(count)]


def member_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if slug in KNOWN_MEMBERS or slug == "unassigned":
        return slug
    return "other"


def render_calendar(year: int, month: int, days: list[tuple[date, str | None]]) -> str:
    first = date(year, month, 1)
    leading = (first.weekday() + 1) % 7
    count = calendar.monthrange(year, month)[1]
    cells = ['    <div class="day pad"></div>'] * leading
    for day, person in days:
        if not person:
            cells.append(f'    <div class="day" data-date="{day.isoformat()}"><span class="num">{day.day}</span></div>')
            continue
        cells.append(
            "    <div class=\"day\" data-member=\"{slug}\" data-date=\"{iso}\" data-who=\"{who}\">"
            "<span class=\"num\">{num}</span><span class=\"who\">{who}</span></div>".format(
                slug=member_slug(person),
                iso=day.isoformat(),
                who=escape(person),
                num=day.day,
            )
        )
    trailing = (7 - ((leading + count) % 7)) % 7
    cells.extend(['    <div class="day pad"></div>'] * trailing)
    return "\n".join(cells)


def output_path(year: int, month: int) -> Path:
    return OUT_DIR / f"{year}-{calendar.month_name[month]}.html"


def main() -> None:
    args = parse_args()
    periods = load_periods(args.year, args.month)
    days = month_people(args.year, args.month, periods)
    label = f"{calendar.month_name[args.month]} {args.year}"
    html = TEMPLATE.replace("@@TITLE@@", escape(f"On-call {label}"))
    html = html.replace("@@MONTH@@", escape(label))
    html = html.replace("@@CALENDAR@@", render_calendar(args.year, args.month, days))
    destination = output_path(args.year, args.month)
    destination.write_text(html, encoding="utf-8")
    filled = sum(1 for _, person in days if person)
    print(f"Wrote {destination.relative_to(ROOT)}")
    print(f"{label} · {filled} days from Opsgenie final timeline")


if __name__ == "__main__":
    main()
