"""Generate a Spirited Away themed GitHub Creative Pulse SVG from live contributions.

Reads GITHUB_TOKEN from the environment (provided automatically in GitHub Actions)
and queries GitHub's GraphQL API for the last 31 days of contributions, then
renders a self-contained SVG chart matching the Sixth Station palette.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape


GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def fetch_contributions(username: str, token: str) -> list[tuple[str, int]]:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "HyyAnk-Profile-Pulse",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")

    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [
        (day["date"], int(day["contributionCount"]))
        for week in weeks
        for day in week["contributionDays"]
    ]
    return days[-31:]


def render_pulse_svg(username: str, days: list[tuple[str, int]]) -> str:
    width, height = 1200, 340
    pad_left, pad_right = 86, 56
    pad_top, pad_bottom = 98, 66
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom

    counts = [c for _, c in days] or [0]
    dates = [d for d, _ in days] or [datetime.now(timezone.utc).strftime("%Y-%m-%d")]
    max_count = max(max(counts), 4)
    total_30 = sum(counts)
    peak_day = max(counts)
    active_days = sum(1 for c in counts if c > 0)

    n = len(counts)
    points: list[tuple[float, float]] = []
    for i, c in enumerate(counts):
        x = pad_left + (plot_w * i / max(1, n - 1))
        y = pad_top + plot_h - (c / max_count) * plot_h
        points.append((x, y))

    # Build smooth cubic spline path using Catmull-Rom -> Bezier conversion
    line_parts = [f"M {points[0][0]:.2f} {points[0][1]:.2f}"]
    for i in range(len(points) - 1):
        p0 = points[max(0, i - 1)]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[min(len(points) - 1, i + 2)]
        c1x = p1[0] + (p2[0] - p0[0]) / 6.0
        c1y = min(pad_top + plot_h, max(pad_top, p1[1] + (p2[1] - p0[1]) / 6.0))
        c2x = p2[0] - (p3[0] - p1[0]) / 6.0
        c2y = min(pad_top + plot_h, max(pad_top, p2[1] - (p3[1] - p1[1]) / 6.0))
        line_parts.append(f"C {c1x:.2f} {c1y:.2f}, {c2x:.2f} {c2y:.2f}, {p2[0]:.2f} {p2[1]:.2f}")

    line_d = " ".join(line_parts)
    baseline_y = pad_top + plot_h
    area_d = f"{line_d} L {points[-1][0]:.2f} {baseline_y:.2f} L {points[0][0]:.2f} {baseline_y:.2f} Z"

    # Horizontal gridlines & Y-axis labels
    grid_lines: list[str] = []
    for step in range(5):
        val = round(max_count * step / 4)
        gy = baseline_y - (plot_h * step / 4)
        grid_lines.append(
            f'<line x1="{pad_left}" y1="{gy:.1f}" x2="{width - pad_right}" y2="{gy:.1f}" '
            f'stroke="#232d3b" stroke-width="1" stroke-dasharray="4 6"/>'
        )
        grid_lines.append(
            f'<text x="{pad_left - 14}" y="{gy + 4:.1f}" text-anchor="end" '
            f'class="mono" font-size="11" fill="#7d8b99">{val}</text>'
        )

    # X-axis date ticks (every 5 days)
    x_labels: list[str] = []
    for idx in range(0, n, 5):
        lx = points[idx][0]
        short_date = dates[idx][5:]
        x_labels.append(
            f'<text x="{lx:.1f}" y="{baseline_y + 24}" text-anchor="middle" '
            f'class="mono" font-size="11" fill="#7d8b99">{escape(short_date)}</text>'
        )

    # Lantern nodes for active days
    dots: list[str] = []
    for (px, py), count, date_str in zip(points, counts, dates):
        if count > 0:
            dots.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5.5" fill="#d9483b" fill-opacity="0.28"/>'
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.2" fill="#d9483b" stroke="#efe6d5" stroke-width="1.2">'
                f'<title>{escape(date_str)}: {count} contributions</title></circle>'
            )
        else:
            dots.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2" fill="#2c3849">'
                f'<title>{escape(date_str)}: 0 contributions</title></circle>'
            )

    safe_user = escape(username)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-labelledby="pulse-title pulse-desc">
  <title id="pulse-title">Sixth Station Pulse — {safe_user}</title>
  <desc id="pulse-desc">31-day GitHub contribution pulse for {safe_user}: {total_30} total contributions across {active_days} active days.</desc>
  <defs>
    <linearGradient id="pulse-bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#131924"/>
      <stop offset="0.55" stop-color="#0d1117"/>
      <stop offset="1" stop-color="#10151e"/>
    </linearGradient>
    <linearGradient id="sea-area" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#f2c572" stop-opacity="0.32"/>
      <stop offset="0.55" stop-color="#7ec8b8" stop-opacity="0.16"/>
      <stop offset="1" stop-color="#0d1117" stop-opacity="0.02"/>
    </linearGradient>
    <filter id="gold-line-glow" x="-10%" y="-30%" width="120%" height="160%">
      <feGaussianBlur stdDeviation="2.5" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <style>
    .serif {{ font-family: Georgia, "Times New Roman", serif; }}
    .mono {{ font-family: Consolas, "Courier New", monospace; }}
  </style>

  <rect width="{width}" height="{height}" fill="#0d1117"/>
  <rect x="18" y="18" width="{width - 36}" height="{height - 36}" rx="18" fill="url(#pulse-bg)" stroke="#2b3544" stroke-width="2"/>
  <path d="M46 19H270" stroke="#d9483b" stroke-width="3" stroke-linecap="round"/>
  <path d="M930 {height - 19}H1154" stroke="#7ec8b8" stroke-width="3" stroke-linecap="round"/>

  <text x="52" y="54" class="mono" font-size="11" font-weight="700" fill="#d9483b" letter-spacing="2.2">SIXTH STATION PULSE</text>
  <text x="52" y="80" class="serif" font-size="22" font-weight="700" fill="#efe6d5">{safe_user} · 31-Day Contribution Rhythm</text>

  <g text-anchor="end" class="mono" font-size="12">
    <text x="{width - 52}" y="54" fill="#8996a6">31D TOTAL <tspan fill="#f2c572" font-weight="700">{total_30}</tspan>  ·  PEAK <tspan fill="#d9483b" font-weight="700">{peak_day}</tspan>  ·  ACTIVE <tspan fill="#7ec8b8" font-weight="700">{active_days}d</tspan></text>
  </g>

  {''.join(grid_lines)}
  <path d="{area_d}" fill="url(#sea-area)"/>
  <path d="{line_d}" fill="none" stroke="#f2c572" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" filter="url(#gold-line-glow)"/>
  {''.join(dots)}
  {''.join(x_labels)}
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN or GH_TOKEN environment variable is required.")

    days = fetch_contributions(args.username, token)
    svg = render_pulse_svg(args.username, days)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} ({len(days)} days, {sum(c for _, c in days)} contributions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
