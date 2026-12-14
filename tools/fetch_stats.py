"""Fetch GitHub statistics and contribution calendar into cache/.

Outputs:
    cache/stats.json     -- Contributions, This year, Followers, Since, updated timestamp
    cache/calendar.json  -- 53-week contribution calendar for the Pac-Man board

Uses only the Python standard library so GitHub Actions needs no extra packages.

Usage:
    GITHUB_TOKEN=... python tools/fetch_stats.py
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache"
STATS_OUT = CACHE / "stats.json"
CALENDAR_OUT = CACHE / "calendar.json"

LOGIN = os.environ.get("GH_LOGIN", "Syenzzz")
ENDPOINT = "https://api.github.com/graphql"
TOKEN = os.environ.get("GITHUB_TOKEN")

LEVELS = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}


def graphql(query: str, variables: dict | None = None, attempt: int = 0) -> dict:
    """POST a GraphQL query with retry on rate limit."""
    payload = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT,
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": f"{LOGIN}-profile-card",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429) and attempt < 3:
            wait = int(exc.headers.get("Retry-After", 60))
            print(f"  rate limited ({exc.code}), sleeping {wait}s", file=sys.stderr)
            time.sleep(wait)
            return graphql(query, variables, attempt + 1)
        raise

    if "errors" in body:
        raise SystemExit(f"GraphQL error: {json.dumps(body['errors'], indent=2)}")
    return body["data"]


META_Q = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            weekday
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""


def fetch_all() -> tuple[dict, dict]:
    meta_user = graphql(META_Q, {"login": LOGIN})["user"]
    created_at = meta_user["createdAt"]
    first_year = int(created_at[:4])

    cal_raw = meta_user["contributionsCollection"]["contributionCalendar"]
    weeks = []
    latest_date = None
    for week in cal_raw["weeks"]:
        slots: list[dict | None] = [None] * 7
        for day in week["contributionDays"]:
            slots[day["weekday"]] = {
                "date": day["date"],
                "count": day["contributionCount"],
                "level": LEVELS[day["contributionLevel"]],
            }
            latest_date = day["date"]
        weeks.append(slots)

    # Anchor current year to GitHub's own calendar date (guards against local clock skew).
    current_year = int(latest_date[:4]) if latest_date else dt.datetime.now(dt.timezone.utc).year

    year_fields = []
    for year in range(first_year, current_year + 1):
        year_fields.append(
            f'y{year}: contributionsCollection('
            f'from: "{year}-01-01T00:00:00Z", to: "{year}-12-31T23:59:59Z") '
            f"{{ contributionCalendar {{ totalContributions }} }}"
        )
    years_q = f'query($login: String!) {{ user(login: $login) {{ {" ".join(year_fields)} }} }}'
    years_data = graphql(years_q, {"login": LOGIN})["user"]
    per_year = {
        int(k[1:]): v["contributionCalendar"]["totalContributions"]
        for k, v in years_data.items()
    }

    since = dt.datetime.strptime(created_at[:10], "%Y-%m-%d").strftime("%b %Y")
    stats = {
        "login": LOGIN,
        "contributions": sum(per_year.values()),
        "this_year": per_year.get(current_year, 0),
        "followers": meta_user["followers"]["totalCount"],
        "since": since,
        "created_date": created_at[:10],
        "as_of": latest_date or dt.date.today().isoformat(),
        "updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    calendar = {
        "total": cal_raw["totalContributions"],
        "weeks": weeks,
    }
    return stats, calendar


def main() -> None:
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN is not set")

    print(f"fetching stats for {LOGIN}...")
    stats, calendar = fetch_all()
    CACHE.mkdir(parents=True, exist_ok=True)
    STATS_OUT.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    CALENDAR_OUT.write_text(json.dumps(calendar, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(stats, indent=2))
    print(f"calendar: {len(calendar['weeks'])} weeks, {calendar['total']} contributions")


if __name__ == "__main__":
    main()
