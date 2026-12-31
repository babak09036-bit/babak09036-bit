# -*- coding: utf-8 -*-
"""Regenerates assets/telemetry.svg — the live "Event Horizon Telemetry" card.

Runs from GitHub Actions with GITHUB_TOKEN (no third-party dependencies).
"""
from __future__ import annotations

import html
import json
import os
import random
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOGIN = os.environ.get("GH_LOGIN", "babak09036-bit")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
OUT = Path(__file__).resolve().parent.parent / "assets" / "telemetry.svg"

QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    createdAt
    followers { totalCount }
    repositories(privacy: PUBLIC, ownerAffiliations: OWNER, isFork: false, first: 100) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays { date contributionCount }
        }
      }
    }
  }
}
"""

TITLE_FONT = "'Segoe UI', 'SF Pro Display', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif"
MONO_FONT = "'Cascadia Code', 'SF Mono', Consolas, 'Liberation Mono', 'Courier New', monospace"

PALETTE = ["#ffb347", "#ff7a1a", "#c084fc", "#7dd3fc", "#f472b6", "#facc15"]
TILE_COLORS = ["#ffd27a", "#ff9d2e", "#c084fc", "#7dd3fc"]


def fetch() -> dict:
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN / GH_TOKEN is required")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "event-horizon-telemetry",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if "errors" in payload:
        raise SystemExit(payload["errors"])
    return payload["data"]["user"]


def compute(user: dict) -> dict:
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in calendar["weeks"] for d in w["contributionDays"]]
    counts = [d["contributionCount"] for d in days]

    # current streak: allow today to be 0 (the day is not over yet)
    idx = len(counts) - 1
    if idx >= 0 and counts[idx] == 0:
        idx -= 1
    current = 0
    while idx >= 0 and counts[idx] > 0:
        current += 1
        idx -= 1

    longest = run = 0
    for c in counts:
        run = run + 1 if c > 0 else 0
        longest = max(longest, run)

    best_day = max(counts) if counts else 0
    best_date = ""
    for d in days:
        if d["contributionCount"] == best_day and best_day > 0:
            best_date = d["date"]
            break

    weeks = [
        [(d["date"], d["contributionCount"]) for d in w["contributionDays"]]
        for w in calendar["weeks"]
    ]

    lang_sizes: dict[str, int] = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            lang_sizes[name] = lang_sizes.get(name, 0) + edge["size"]
    total_size = sum(lang_sizes.values()) or 1
    top_langs = sorted(lang_sizes.items(), key=lambda kv: kv[1], reverse=True)[:5]

    return {
        "contributions": calendar["totalContributions"],
        "current_streak": current,
        "longest_streak": longest,
        "best_day": best_day,
        "best_date": best_date,
        "weeks": weeks,
        "repos": user["repositories"]["totalCount"],
        "followers": user["followers"]["totalCount"],
        "languages": len(lang_sizes),
        "joined": user["createdAt"][:4],
        "top_langs": [(n, s / total_size) for n, s in top_langs],
        "updated": datetime.now(timezone(timedelta(hours=3, minutes=30))).strftime("%Y-%m-%d"),
    }


CELL_COLORS = [
    (1, "#6d28d9"),
    (3, "#a855f7"),
    (5, "#ff8a1e"),
    (7, "#ffd27a"),
    (10, "#fff7dd"),
]
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def cell_color(count: int) -> str:
    for limit, color in CELL_COLORS:
        if count < limit:
            return color
    return CELL_COLORS[-1][1]


def d_index(week: list, date_str: str) -> int:
    for i, (d, _) in enumerate(week):
        if d == date_str:
            return i
    return 0


def render_constellation(st: dict) -> str:
    random.seed(23)
    stars = []
    for _ in range(34):
        x = random.uniform(14, 1266)
        y = random.uniform(14, 256)
        stars.append(
            f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{random.choice([0.5, 0.6, 0.8, 1.0])}" '
            f'fill="#ffffff" opacity="{random.uniform(0.1, 0.4):.2f}"/>'
        )

    cell, gap = 13, 4
    pitch = cell + gap
    x0, y0 = 192, 100
    today = st["updated"]

    cells = []
    month_labels = []
    seen_months = set()
    last_col = -10
    for w, week in enumerate(st["weeks"]):
        for date_str, count in week:
            if date_str > today:
                continue
            dt = datetime.strptime(date_str, "%Y-%m-%d").date()
            key = (dt.year, dt.month)
            if key not in seen_months and dt.day <= 7:
                seen_months.add(key)
                if w - last_col >= 2:
                    month_labels.append((w, MONTHS[dt.month - 1]))
                    last_col = w
            x = x0 + w * pitch
            y = y0 + d_index(week, date_str) * pitch
            if count <= 0:
                cells.append(
                    f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3" fill="#161226" stroke="#221a3b" stroke-width="1"/>'
                )
            else:
                color = cell_color(count)
                glow = ' filter="url(#cglow)"' if count >= 5 else ""
                cells.append(
                    f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3" fill="{color}"{glow}/>'
                )
            if date_str == today:
                cells.append(
                    f'<rect x="{x - 1.5}" y="{y - 1.5}" width="{cell + 3}" height="{cell + 3}" rx="4.5" fill="none" stroke="#ffffff" stroke-opacity="0.85" stroke-width="1.4"/>'
                )

    labels = []
    for w, name in month_labels:
        labels.append(
            f'<text x="{x0 + w * pitch}" y="{y0 - 9}" font-family="{TITLE_FONT}" font-size="10.5" font-weight="600" letter-spacing="1.2" fill="#7f7b9c">{name}</text>'
        )
    for row, name in [(1, "MON"), (3, "WED"), (5, "FRI")]:
        labels.append(
            f'<text x="{x0 - 12}" y="{y0 + row * pitch + 10.5}" text-anchor="end" font-family="{TITLE_FONT}" font-size="9.5" font-weight="600" letter-spacing="1" fill="#6b6887">{name}</text>'
        )

    legend_colors = ["#161226", "#6d28d9", "#a855f7", "#ff8a1e", "#ffd27a"]
    legend = []
    lx = 1044
    legend.append(
        f'<text x="{lx - 10}" y="238" text-anchor="end" font-family="{TITLE_FONT}" font-size="9.5" font-weight="600" letter-spacing="1.3" fill="#6b6887">LESS</text>'
    )
    for i, color in enumerate(legend_colors):
        legend.append(
            f'<rect x="{lx + i * 20}" y="227" width="13" height="13" rx="3" fill="{color}" stroke="#221a3b" stroke-width="1"/>'
        )
    legend.append(
        f'<text x="{lx + len(legend_colors) * 20 + 8}" y="238" font-family="{TITLE_FONT}" font-size="9.5" font-weight="600" letter-spacing="1.3" fill="#6b6887">MORE</text>'
    )

    peak = f"PEAK DAY · {st['best_day']} CONTRIBUTIONS ON {st['best_date']}" if st["best_day"] else "NO GRAVITY SPIKES YET"
    grid_width = len(st["weeks"]) * pitch - gap
    grid_right = x0 + grid_width

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="270" viewBox="0 0 1280 270" role="img" aria-label="Gravity map — 365 days of contributions for {LOGIN}">
  <title>Gravity Map — {LOGIN}</title>
  <defs>
    <clipPath id="gframe"><rect width="1280" height="270" rx="24"/></clipPath>
    <linearGradient id="gbg" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="1280" y2="270">
      <stop offset="0" stop-color="#070511"/>
      <stop offset="0.55" stop-color="#080613"/>
      <stop offset="1" stop-color="#0d081d"/>
    </linearGradient>
    <radialGradient id="gneb1" gradientUnits="userSpaceOnUse" cx="1180" cy="0" r="300">
      <stop offset="0" stop-color="#7c3aed" stop-opacity="0.2"/>
      <stop offset="1" stop-color="#7c3aed" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="gneb2" gradientUnits="userSpaceOnUse" cx="30" cy="270" r="300">
      <stop offset="0" stop-color="#ff6a00" stop-opacity="0.14"/>
      <stop offset="1" stop-color="#ff6a00" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="gedge" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="1280" y2="270">
      <stop offset="0" stop-color="#ff8a1e" stop-opacity="0.7"/>
      <stop offset="0.5" stop-color="#7c3aed" stop-opacity="0.38"/>
      <stop offset="1" stop-color="#38bdf8" stop-opacity="0.5"/>
    </linearGradient>
    <linearGradient id="gring" gradientUnits="userSpaceOnUse" x1="0" y1="36" x2="0" y2="68">
      <stop offset="0" stop-color="#fff3cf"/>
      <stop offset="0.5" stop-color="#ff7a1a"/>
      <stop offset="1" stop-color="#38bdf8"/>
    </linearGradient>
    <filter id="cglow" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="2"/></filter>
    <filter id="gsoft" x="-120%" y="-120%" width="340%" height="340%"><feGaussianBlur stdDeviation="3"/></filter>
  </defs>

  <g clip-path="url(#gframe)">
    <rect width="1280" height="270" fill="url(#gbg)"/>
    <rect width="1280" height="270" fill="url(#gneb1)"/>
    <rect width="1280" height="270" fill="url(#gneb2)"/>
    {''.join(stars)}

    <g transform="translate(66,52)">
      <circle r="19" fill="#ff8a1e" opacity="0.2" filter="url(#gsoft)"/>
      <ellipse rx="24" ry="6.5" fill="none" stroke="#ff8a1e" stroke-width="2.6" transform="rotate(-16)"/>
      <circle r="10.5" fill="#000000"/>
      <circle r="14" fill="none" stroke="url(#gring)" stroke-width="2.8"/>
      <circle cx="19" cy="-12" r="1.4" fill="#9fe8ff"/>
    </g>
    <text x="106" y="49" font-family="{TITLE_FONT}" font-size="18" font-weight="800" letter-spacing="3" fill="#ffe2ad">GRAVITY MAP</text>
    <text x="106" y="69" font-family="{TITLE_FONT}" font-size="11.5" font-weight="500" letter-spacing="0.4" fill="#8f8cab">365 days of code bending spacetime · brighter stars = heavier commits</text>
    <text x="1224" y="49" text-anchor="end" font-family="{TITLE_FONT}" font-size="13" font-weight="700" letter-spacing="2" fill="#ffb347">{st["contributions"]} CONTRIBUTIONS</text>
    <text x="1224" y="68" text-anchor="end" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="1.4" fill="#6b6887">LAST 365 DAYS · @{LOGIN}</text>

    {''.join(labels)}
    {''.join(cells)}

    <text x="56" y="240" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="1.4" fill="#6b6887">{html.escape(peak)}</text>
    {''.join(legend)}

    <rect x="1" y="1" width="1278" height="268" rx="23" fill="none" stroke="url(#gedge)" stroke-width="1.6"/>
  </g>
</svg>
'''


def render(st: dict) -> str:
    random.seed(11)
    stars = []
    for _ in range(46):
        x = random.uniform(14, 1266)
        y = random.uniform(14, 426)
        r = random.choice([0.5, 0.6, 0.8, 1.0, 1.2])
        op = round(random.uniform(0.12, 0.5), 2)
        stars.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="#ffffff" opacity="{op}"/>')

    tiles = [
        ("CONTRIBUTIONS · LAST YEAR", st["contributions"], TILE_COLORS[0]),
        ("CURRENT STREAK · DAYS", st["current_streak"], TILE_COLORS[1]),
        ("LONGEST STREAK · DAYS", st["longest_streak"], TILE_COLORS[2]),
        ("BEST DAY · CONTRIBUTIONS", st["best_day"], TILE_COLORS[3]),
    ]
    tile_svg = []
    tile_x = [56, 351, 646, 941]
    for i, (label, value, color) in enumerate(tiles):
        x = tile_x[i]
        tile_svg.append(
            f'<g>'
            f'<rect x="{x}" y="104" width="283" height="106" rx="16" fill="#0d0a1c" stroke="#2a2044" stroke-width="1.2"/>'
            f'<rect x="{x + 20}" y="124" width="4" height="14" rx="2" fill="{color}"/>'
            f'<text x="{x + 34}" y="136" font-family="{TITLE_FONT}" font-size="11" font-weight="600" letter-spacing="2" fill="#8f8cab">{html.escape(label)}</text>'
            f'<text x="{x + 22}" y="184" font-family="{TITLE_FONT}" font-size="42" font-weight="800" fill="{color}">{value}</text>'
            f'<rect x="{x + 22}" y="197" width="239" height="2" rx="1" fill="{color}" opacity="0.22"/>'
            f'</g>'
        )

    bar_svg = []
    bar_y = 270
    for i, (name, ratio) in enumerate(st["top_langs"]):
        color = PALETTE[i % len(PALETTE)]
        pct = ratio * 100
        width = max(ratio * 642, 6)
        y = bar_y + i * 24
        bar_svg.append(
            f'<text x="80" y="{y + 11}" font-family="{TITLE_FONT}" font-size="13.5" font-weight="600" fill="#ece8ff">{html.escape(name)}</text>'
            f'<text x="722" y="{y + 11}" text-anchor="end" font-family="{MONO_FONT}" font-size="11.5" fill="#9aa0b4">{pct:.1f}%</text>'
            f'<rect x="80" y="{y + 15}" width="642" height="7" rx="3.5" fill="#1b1530"/>'
            f'<rect x="80" y="{y + 15}" width="0" height="7" rx="3.5" fill="{color}">'
            f'<animate attributeName="width" from="0" to="{width:.1f}" dur="1.1s" begin="{0.1 + i * 0.12:.2f}s" fill="freeze" calcMode="spline" keySplines="0.2 0.7 0.2 1" keyTimes="0;1"/>'
            f'</rect>'
        )

    facts = [
        ("PUBLIC REPOS", st["repos"], "#ffd27a"),
        ("FOLLOWERS", st["followers"], "#c084fc"),
        ("LANGUAGES", st["languages"], "#7dd3fc"),
        ("MEMBER SINCE", st["joined"], "#ff9d2e"),
    ]
    fact_svg = []
    fx = [786, 1012, 786, 1012]
    fy = [294, 294, 352, 352]
    for i, (label, value, color) in enumerate(facts):
        x, y = fx[i], fy[i]
        fact_svg.append(
            f'<text x="{x}" y="{y}" font-family="{TITLE_FONT}" font-size="25" font-weight="800" fill="{color}">{value}</text>'
            f'<text x="{x}" y="{y + 17}" font-family="{TITLE_FONT}" font-size="10.5" font-weight="600" letter-spacing="1.6" fill="#8f8cab">{label}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="440" viewBox="0 0 1280 440" role="img" aria-label="Event Horizon telemetry for {LOGIN}">
  <title>Event Horizon Telemetry — {LOGIN}</title>
  <defs>
    <clipPath id="frame"><rect width="1280" height="440" rx="24"/></clipPath>
    <linearGradient id="bg" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="1280" y2="440">
      <stop offset="0" stop-color="#070511"/>
      <stop offset="0.55" stop-color="#080613"/>
      <stop offset="1" stop-color="#0d081d"/>
    </linearGradient>
    <radialGradient id="neb1" gradientUnits="userSpaceOnUse" cx="1180" cy="10" r="330">
      <stop offset="0" stop-color="#7c3aed" stop-opacity="0.22"/>
      <stop offset="1" stop-color="#7c3aed" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="neb2" gradientUnits="userSpaceOnUse" cx="30" cy="440" r="330">
      <stop offset="0" stop-color="#ff6a00" stop-opacity="0.16"/>
      <stop offset="1" stop-color="#ff6a00" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="edge" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="1280" y2="440">
      <stop offset="0" stop-color="#ff8a1e" stop-opacity="0.7"/>
      <stop offset="0.5" stop-color="#7c3aed" stop-opacity="0.38"/>
      <stop offset="1" stop-color="#38bdf8" stop-opacity="0.5"/>
    </linearGradient>
    <linearGradient id="ring" gradientUnits="userSpaceOnUse" x1="0" y1="38" x2="0" y2="78">
      <stop offset="0" stop-color="#fff3cf"/>
      <stop offset="0.5" stop-color="#ff7a1a"/>
      <stop offset="1" stop-color="#38bdf8"/>
    </linearGradient>
    <filter id="soft" x="-120%" y="-120%" width="340%" height="340%"><feGaussianBlur stdDeviation="3"/></filter>
  </defs>

  <g clip-path="url(#frame)">
    <rect width="1280" height="440" fill="url(#bg)"/>
    <rect width="1280" height="440" fill="url(#neb1)"/>
    <rect width="1280" height="440" fill="url(#neb2)"/>
    {''.join(stars)}

    <!-- header emblem: mini black hole -->
    <g transform="translate(66,58)">
      <circle r="24" fill="#ff8a1e" opacity="0.2" filter="url(#soft)"/>
      <ellipse rx="30" ry="8" fill="none" stroke="#ff8a1e" stroke-width="3" transform="rotate(-16)"/>
      <circle r="13" fill="#000000"/>
      <circle r="17.5" fill="none" stroke="url(#ring)" stroke-width="3.2"/>
      <circle cx="24" cy="-14" r="1.6" fill="#9fe8ff"/>
    </g>
    <text x="108" y="54" font-family="{TITLE_FONT}" font-size="20" font-weight="800" letter-spacing="3.2" fill="#ffe2ad">EVENT HORIZON TELEMETRY</text>
    <text x="108" y="76" font-family="{TITLE_FONT}" font-size="12.5" font-weight="500" letter-spacing="0.4" fill="#8f8cab">live gravity readings from the singularity · regenerated daily by GitHub Actions</text>
    <text x="1224" y="54" text-anchor="end" font-family="{MONO_FONT}" font-size="11.5" letter-spacing="1.4" fill="#77748f">UPDATED {st["updated"]}</text>
    <text x="1224" y="74" text-anchor="end" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="1.4" fill="#55526b">@{LOGIN}</text>

    {''.join(tile_svg)}

    <!-- top languages -->
    <rect x="56" y="226" width="690" height="166" rx="18" fill="#0a0817" fill-opacity="0.82" stroke="#241b3d" stroke-width="1.2"/>
    <rect x="80" y="246" width="4" height="13" rx="2" fill="#ffb347"/>
    <text x="94" y="257" font-family="{TITLE_FONT}" font-size="12" font-weight="700" letter-spacing="2.4" fill="#ffb347">TOP LANGUAGES</text>
    <text x="722" y="257" text-anchor="end" font-family="{TITLE_FONT}" font-size="10.5" font-weight="600" letter-spacing="1.6" fill="#6b6987">BY CODE SIZE</text>
    {''.join(bar_svg)}

    <!-- orbit facts -->
    <rect x="762" y="226" width="462" height="166" rx="18" fill="#0a0817" fill-opacity="0.82" stroke="#241b3d" stroke-width="1.2"/>
    <rect x="786" y="246" width="4" height="13" rx="2" fill="#c084fc"/>
    <text x="800" y="257" font-family="{TITLE_FONT}" font-size="12" font-weight="700" letter-spacing="2.4" fill="#c084fc">ORBIT FACTS</text>
    {''.join(fact_svg)}

    <text x="56" y="420" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="1.6" fill="#5f5c78">GENERATED AT THE EVENT HORIZON · SIGNAL AUTO-REFRESHED EVERY 24H</text>
    <text x="1224" y="420" text-anchor="end" font-family="{MONO_FONT}" font-size="10.5" letter-spacing="1.6" fill="#5f5c78">ESCAPE VELOCITY: ∞</text>

    <rect x="1" y="1" width="1278" height="438" rx="23" fill="none" stroke="url(#edge)" stroke-width="1.6"/>
  </g>
</svg>
'''


def main() -> None:
    user = fetch()
    stats = compute(user)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(stats), encoding="utf-8")
    map_out = OUT.parent / "constellation.svg"
    map_out.write_text(render_constellation(stats), encoding="utf-8")
    print(f"telemetry written: {OUT.name}, {map_out.name} — {stats['contributions']} contributions, streak {stats['current_streak']}/{stats['longest_streak']}, langs {stats['top_langs'][:3]}")


if __name__ == "__main__":
    main()
