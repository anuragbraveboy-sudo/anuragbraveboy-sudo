"""Generate self-updating GitHub profile SVG cards inspired by Showcase,
Contribution City, Holo Card, Neon Skyline, and Code Pet.
Uses only the Python standard library.
"""

from __future__ import annotations

import base64
import collections
import datetime as dt
import html
import json
import os
import re
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "anuragbraveboy-sudo")
DISPLAY_NAME = os.environ.get("DISPLAY_NAME", "Krish Kumar")
TAGLINE = os.environ.get(
    "PROFILE_TAGLINE",
    "Full-Stack & Open Source Developer · GSSoC #51 · GSoC 2027 Aspirant",
)
OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

LANG_COLORS = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Java": "#b07219",
    "Jupyter Notebook": "#DA5B0B",
    "Shell": "#89e051",
}


def _request(url: str, headers: dict[str, str] | None = None, data: bytes | None = None) -> bytes:
    req_headers = {"User-Agent": "profile-skins-generator"}
    if token := os.environ.get("GITHUB_TOKEN"):
        req_headers["Authorization"] = f"Bearer {token}"
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers, data=data)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def _get_json(url: str) -> dict | list:
    return json.loads(_request(url, {"Accept": "application/vnd.github+json"}).decode("utf-8"))


def fetch_avatar_data_uri(avatar_url: str) -> str:
    if not avatar_url:
        return ""
    sep = "&" if "?" in avatar_url else "?"
    raw = _request(f"{avatar_url}{sep}s=160")
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/png;base64,{b64}"


def fetch_contributions_graphql(username: str) -> tuple[int, list[tuple[str, int, int]]]:
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    level_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    resp = json.loads(
        _request(
            "https://api.github.com/graphql",
            {"Content-Type": "application/json"},
            data=payload,
        ).decode("utf-8")
    )
    cal = resp["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days: list[tuple[str, int, int]] = []
    for week in cal["weeks"]:
        for d in week["contributionDays"]:
            days.append(
                (d["date"], int(d["contributionCount"]), level_map.get(d["contributionLevel"], 0))
            )
    return int(cal["totalContributions"]), days


def fetch_contributions_public(username: str) -> tuple[int, list[tuple[str, int, int]]]:
    page = _request(
        f"https://github.com/users/{username}/contributions",
        {"User-Agent": "Mozilla/5.0"},
    ).decode("utf-8", errors="replace")
    tot_match = re.search(r"([\d,]+)\s+contributions?\s+in", page)
    total = int(tot_match.group(1).replace(",", "")) if tot_match else 0

    # Parse cells: id="contribution-day-component-..." data-date="YYYY-MM-DD" data-level="N"
    cell_matches = re.findall(
        r'id="(contribution-day-component-[^"]+)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"'
        r'|data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-[^"]+)"[^>]*data-level="(\d)"',
        page,
    )
    tooltip_counts: dict[str, int] = {}
    for tid, txt in re.findall(
        r'for="(contribution-day-component-[^"]+)"[^>]*>([^<]+)<', page
    ):
        m = re.match(r"(\d+)\s+contribution", txt.strip())
        tooltip_counts[tid] = int(m.group(1)) if m else 0

    days_map: dict[str, tuple[int, int]] = {}
    level_fallback = {0: 0, 1: 2, 2: 5, 3: 10, 4: 16}
    for m in cell_matches:
        if m[0]:
            tid, date_s, lvl = m[0], m[1], int(m[2])
        else:
            date_s, tid, lvl = m[3], m[4], int(m[5])
        cnt = tooltip_counts.get(tid, level_fallback.get(lvl, 0))
        days_map[date_s] = (cnt, lvl)

    if not days_map:
        for date_s, lvl in re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"', page):
            l_int = int(lvl)
            days_map[date_s] = (level_fallback.get(l_int, 0), l_int)

    days = [(d, *days_map[d]) for d in sorted(days_map)]
    return total, days


def compute_stats(username: str) -> dict:
    user = _get_json(f"https://api.github.com/users/{username}")
    repos = _get_json(f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated")
    pr_search = _get_json(f"https://api.github.com/search/issues?q=author:{username}+is:pr+is:merged")
    try:
        issue_search = _get_json(f"https://api.github.com/search/issues?q=author:{username}+is:issue")
        total_issues = int(issue_search.get("total_count", 0))
    except Exception:
        total_issues = 0

    lang_counts = collections.Counter()
    total_stars = 0
    for r in repos:
        total_stars += int(r.get("stargazers_count", 0))
        if r.get("language"):
            lang_counts[r["language"]] += 1

    # Ensure core stack shows nicely even if some repos are forks
    top_langs = lang_counts.most_common(4)
    if not top_langs:
        top_langs = [("Python", 10), ("JavaScript", 8), ("HTML", 6), ("CSS", 5)]
    total_lang_repos = sum(c for _, c in top_langs) or 1
    lang_pcts = [(name, round(c * 100 / total_lang_repos)) for name, c in top_langs]

    if os.environ.get("GITHUB_TOKEN"):
        try:
            total_contribs, days = fetch_contributions_graphql(username)
        except Exception:
            total_contribs, days = fetch_contributions_public(username)
    else:
        total_contribs, days = fetch_contributions_public(username)

    active_days = sum(1 for _, c, lvl in days if c > 0 or lvl > 0)
    busiest = max((c for _, c, _ in days), default=0)

    # Current streak (walk backwards from today or yesterday)
    streak = 0
    for _, c, lvl in reversed(days):
        if c > 0 or lvl > 0:
            streak += 1
        elif streak > 0:
            break

    # Weekly buckets (last 52 weeks)
    weeks: list[int] = []
    for i in range(0, len(days), 7):
        weeks.append(sum(c for _, c, _ in days[i : i + 7]))
    if len(weeks) > 52:
        weeks = weeks[-52:]

    created_year = (user.get("created_at") or "2026")[:4]
    avatar_uri = fetch_avatar_data_uri(user.get("avatar_url", ""))

    return {
        "username": username,
        "name": DISPLAY_NAME,
        "tagline": TAGLINE,
        "avatar_uri": avatar_uri,
        "followers": int(user.get("followers", 0)),
        "public_repos": int(user.get("public_repos", 0)),
        "stars": total_stars,
        "merged_prs": int(pr_search.get("total_count", 0)),
        "issues": total_issues,
        "total_contribs": total_contribs,
        "active_days": active_days,
        "busiest_day": busiest,
        "streak": streak,
        "days": days,
        "weeks": weeks,
        "top_langs": lang_pcts,
        "since": created_year,
        "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def render_showcase(s: dict) -> str:
    pills = ""
    x = 188
    for lang, _ in s["top_langs"][:4]:
        color = LANG_COLORS.get(lang, "#00f2fe")
        w = max(72, len(lang) * 8 + 28)
        pills += (
            f'<rect x="{x}" y="138" width="{w}" height="26" rx="13" fill="#0d262b" stroke="{color}" stroke-opacity="0.55" stroke-width="1"/>'
            f'<circle cx="{x + 14}" cy="151" r="4" fill="{color}"/>'
            f'<text x="{x + 24}" y="155" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="600" fill="#e2f8f9">{html.escape(lang)}</text>'
        )
        x += w + 10

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="210" viewBox="0 0 880 210">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#051318"/>
      <stop offset="55%" stop-color="#0a2429"/>
      <stop offset="100%" stop-color="#06181c"/>
    </linearGradient>
    <linearGradient id="borderGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#00f2fe" stop-opacity="0.8"/>
      <stop offset="50%" stop-color="#2dd4bf" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#00f2fe" stop-opacity="0.8"/>
    </linearGradient>
    <radialGradient id="glow" cx="75%" cy="30%" r="55%">
      <stop offset="0%" stop-color="#00f2fe" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="#00f2fe" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="avatarClip">
      <circle cx="102" cy="105" r="54"/>
    </clipPath>
  </defs>

  <rect x="6" y="6" width="868" height="198" rx="18" fill="url(#bg)" stroke="url(#borderGrad)" stroke-width="1.5"/>
  <rect x="6" y="6" width="868" height="198" rx="18" fill="url(#glow)"/>

  <circle cx="102" cy="105" r="58" fill="none" stroke="#00f2fe" stroke-opacity="0.5" stroke-width="2"/>
  <image href="{s['avatar_uri']}" x="48" y="51" width="108" height="108" clip-path="url(#avatarClip)"/>

  <text x="188" y="58" font-family="Consolas, monospace" font-size="13" fill="#5eead4">@{html.escape(s['username'])}</text>
  <text x="188" y="92" font-family="Segoe UI, Arial, sans-serif" font-size="32" font-weight="800" fill="#ffffff">{html.escape(s['name'])}</text>
  <text x="188" y="118" font-family="Segoe UI, Arial, sans-serif" font-size="14" fill="#a7d7d9">{html.escape(s['tagline'])}</text>

  {pills}

  <line x1="655" y1="36" x2="655" y2="174" stroke="#1e494f" stroke-width="1"/>
  <text x="762" y="88" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="44" font-weight="800" fill="#2dd4bf">{s['merged_prs']}+</text>
  <text x="762" y="112" text-anchor="middle" font-family="Consolas, monospace" font-size="11" letter-spacing="2" fill="#7dd3ce">MERGED PULL REQUESTS</text>
  <text x="762" y="148" text-anchor="middle" font-family="Consolas, monospace" font-size="12" fill="#99f6e4">{s['total_contribs']} contribs · {s['public_repos']} repos</text>
  <text x="762" y="172" text-anchor="middle" font-family="Consolas, monospace" font-size="10" fill="#4f8387">UPDATED {s['updated']}</text>
</svg>
"""


def render_contribution_city(s: dict) -> str:
    # Build 52 weeks x 7 days isometric grid on the right side
    days = s["days"][-364:] if len(s["days"]) >= 364 else s["days"]
    # Group into weeks of 7
    weeks = [days[i : i + 7] for i in range(0, len(days), 7)]
    num_weeks = len(weeks) or 1

    # Isometric projection helpers
    ox, oy = 315, 165
    dx_w, dy_w = 9.2, 4.6
    dx_d, dy_d = -7.5, 4.3
    bw = 6.4

    buildings = []
    for wi, week in enumerate(weeks):
        for di, (_, cnt, lvl) in enumerate(week):
            h = 3 + (lvl * 11) + min(cnt, 12) * 1.2
            bx = ox + wi * dx_w + di * dx_d
            by = oy + wi * dy_w + di * dy_d
            if lvl == 0:
                top_c, left_c, right_c = "#103136", "#0b2428", "#081b1e"
            elif lvl == 1:
                top_c, left_c, right_c = "#1d6f72", "#155558", "#0f3f42"
            elif lvl == 2:
                top_c, left_c, right_c = "#2dd4bf", "#1f9d8f", "#15756b"
            elif lvl == 3:
                top_c, left_c, right_c = "#5eead4", "#2dd4bf", "#1ea896"
            else:
                top_c, left_c, right_c = "#a7fff3", "#4ff7e0", "#22c4b0"

            # Top diamond
            tx, ty = bx, by - h
            p_top = f"{tx:.1f},{ty:.1f} {tx+bw:.1f},{ty+bw*0.5:.1f} {tx:.1f},{ty+bw:.1f} {tx-bw:.1f},{ty+bw*0.5:.1f}"
            # Left face
            p_left = f"{tx-bw:.1f},{ty+bw*0.5:.1f} {tx:.1f},{ty+bw:.1f} {tx:.1f},{by+bw:.1f} {tx-bw:.1f},{by+bw*0.5:.1f}"
            # Right face
            p_right = f"{tx:.1f},{ty+bw:.1f} {tx+bw:.1f},{ty+bw*0.5:.1f} {tx+bw:.1f},{by+bw*0.5:.1f} {tx:.1f},{by+bw:.1f}"

            buildings.append(
                f'<polygon points="{p_left}" fill="{left_c}"/>'
                f'<polygon points="{p_right}" fill="{right_c}"/>'
                f'<polygon points="{p_top}" fill="{top_c}"/>'
            )

    city_svg = "\n  ".join(buildings)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="360" viewBox="0 0 880 360">
  <defs>
    <linearGradient id="cityBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#051317"/>
      <stop offset="100%" stop-color="#0b282b"/>
    </linearGradient>
    <radialGradient id="cityGlow" cx="65%" cy="55%" r="55%">
      <stop offset="0%" stop-color="#2dd4bf" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#2dd4bf" stop-opacity="0"/>
    </radialGradient>
  </defs>

  <rect x="6" y="6" width="868" height="348" rx="18" fill="url(#cityBg)" stroke="#164e54" stroke-width="1.5"/>
  <rect x="6" y="6" width="868" height="348" rx="18" fill="url(#cityGlow)"/>

  <text x="38" y="48" font-family="Consolas, monospace" font-size="12" letter-spacing="2.5" fill="#5eead4">CONTRIBUTION CITY</text>
  <text x="38" y="96" font-family="Segoe UI, Arial, sans-serif" font-size="44" font-weight="800" fill="#ffffff">{s['total_contribs']:,}</text>
  <text x="38" y="120" font-family="Segoe UI, Arial, sans-serif" font-size="14" fill="#99d5d8">contributions in the last year</text>

  <text x="38" y="156" font-family="Consolas, monospace" font-size="13" fill="#5eead4">{s['active_days']} active days</text>
  <text x="38" y="178" font-family="Consolas, monospace" font-size="13" fill="#5eead4">Busiest day: {s['busiest_day']} commits</text>
  <text x="38" y="200" font-family="Consolas, monospace" font-size="13" fill="#5eead4">Current streak: {s['streak']} days</text>

  <text x="38" y="324" font-family="Consolas, monospace" font-size="11" fill="#4f8387">@{html.escape(s['username'])} · {num_weeks} weeks rendered</text>

  <g>
  {city_svg}
  </g>
</svg>
"""


def render_holo_card(s: dict) -> str:
    lang_rows = ""
    y = 266
    for lang, pct in s["top_langs"][:3]:
        color = LANG_COLORS.get(lang, "#00f2fe")
        bar_w = max(12, int(pct * 1.15))
        lang_rows += (
            f'<circle cx="48" cy="{y}" r="4.5" fill="{color}"/>'
            f'<text x="60" y="{y + 4}" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#e2e8f0">{html.escape(lang)}</text>'
            f'<rect x="150" y="{y - 5}" width="115" height="6" rx="3" fill="#1e1b3a"/>'
            f'<rect x="150" y="{y - 5}" width="{bar_w}" height="6" rx="3" fill="{color}"/>'
            f'<text x="295" y="{y + 4}" text-anchor="end" font-family="Consolas, monospace" font-size="11" fill="#a5b4fc">{pct}%</text>'
        )
        y += 24

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="360" viewBox="0 0 880 360">
  <defs>
    <linearGradient id="holoBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#070812"/>
      <stop offset="100%" stop-color="#0e1024"/>
    </linearGradient>
    <linearGradient id="holoBorder" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#00f2fe"/>
      <stop offset="50%" stop-color="#a855f7"/>
      <stop offset="100%" stop-color="#ec4899"/>
    </linearGradient>
    <clipPath id="holoAvatar">
      <rect x="46" y="66" width="248" height="148" rx="12"/>
    </clipPath>
  </defs>

  <rect x="6" y="6" width="868" height="348" rx="18" fill="url(#holoBg)" stroke="#1e2246" stroke-width="1.5"/>

  <!-- Collector Card -->
  <rect x="28" y="24" width="284" height="312" rx="16" fill="#0d0f21" stroke="url(#holoBorder)" stroke-width="2.5"/>
  <text x="46" y="50" font-family="Segoe UI, Arial, sans-serif" font-size="16" font-weight="800" fill="#ffffff">{html.escape(s['name'])}</text>
  <text x="294" y="50" text-anchor="end" font-family="Consolas, monospace" font-size="12" font-weight="700" fill="#5eead4">#{s['merged_prs']} PRs</text>

  <rect x="46" y="66" width="248" height="148" rx="12" fill="#131733"/>
  <image href="{s['avatar_uri']}" x="96" y="68" width="148" height="144" clip-path="url(#holoAvatar)"/>

  <text x="46" y="236" font-family="Consolas, monospace" font-size="10.5" letter-spacing="1.2" fill="#c084fc">GSSoC #51 · {s['public_repos']} REPOS · SINCE {s['since']}</text>
  <line x1="46" y1="246" x2="294" y2="246" stroke="#232854" stroke-width="1"/>
  {lang_rows}

  <!-- Right Panel -->
  <text x="352" y="54" font-family="Consolas, monospace" font-size="11" letter-spacing="2" fill="#818cf8">COLLECTOR'S EDITION · {s['updated'][:4]}</text>
  <text x="352" y="92" font-family="Segoe UI, Arial, sans-serif" font-size="30" font-weight="800" fill="#ffffff">@{html.escape(s['username'])}</text>
  <text x="352" y="118" font-family="Segoe UI, Arial, sans-serif" font-size="14" fill="#94a3b8">{html.escape(s['tagline'])}</text>

  <!-- 4 Stat Boxes -->
  <rect x="352" y="148" width="232" height="80" rx="12" fill="#11152c" stroke="#252b54"/>
  <text x="372" y="186" font-family="Segoe UI, Arial, sans-serif" font-size="28" font-weight="800" fill="#00f2fe">{s['merged_prs']}</text>
  <text x="372" y="208" font-family="Consolas, monospace" font-size="11" fill="#94a3b8">MERGED PULL REQUESTS</text>

  <rect x="604" y="148" width="232" height="80" rx="12" fill="#11152c" stroke="#252b54"/>
  <text x="624" y="186" font-family="Segoe UI, Arial, sans-serif" font-size="28" font-weight="800" fill="#c084fc">{s['total_contribs']:,}</text>
  <text x="624" y="208" font-family="Consolas, monospace" font-size="11" fill="#94a3b8">YEAR CONTRIBUTIONS</text>

  <rect x="352" y="244" width="232" height="80" rx="12" fill="#11152c" stroke="#252b54"/>
  <text x="372" y="282" font-family="Segoe UI, Arial, sans-serif" font-size="28" font-weight="800" fill="#5eead4">{s['public_repos']}</text>
  <text x="372" y="304" font-family="Consolas, monospace" font-size="11" fill="#94a3b8">PUBLIC REPOSITORIES</text>

  <rect x="604" y="244" width="232" height="80" rx="12" fill="#11152c" stroke="#252b54"/>
  <text x="624" y="282" font-family="Segoe UI, Arial, sans-serif" font-size="28" font-weight="800" fill="#f472b6">{s['streak']}d</text>
  <text x="624" y="304" font-family="Consolas, monospace" font-size="11" fill="#94a3b8">ACTIVE STREAK · {s['followers']} FOLLOWERS</text>
</svg>
"""


def render_neon_skyline(s: dict) -> str:
    weeks = s["weeks"][-40:] if len(s["weeks"]) > 40 else s["weeks"]
    if not weeks:
        weeks = [2, 4, 8, 5, 12, 10, 6, 15, 9, 14] * 4
    max_w = max(weeks) or 1
    bar_step = 820 / max(len(weeks), 1)
    bar_w = max(8.0, bar_step - 4.0)

    towers = []
    for idx, val in enumerate(weeks):
        h = 18 + (val / max_w) * 120
        x = 30 + idx * bar_step
        y = 318 - h
        hue_c = "#00f2fe" if idx % 3 == 0 else ("#a855f7" if idx % 3 == 1 else "#ec4899")
        towers.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" rx="2" fill="#120b29" stroke="{hue_c}" stroke-opacity="0.75" stroke-width="1"/>'
        )
        # Tiny lit windows
        wy = y + 8
        while wy < 310:
            towers.append(
                f'<rect x="{x + 3:.1f}" y="{wy:.1f}" width="{max(2, bar_w - 6):.1f}" height="3" fill="{hue_c}" fill-opacity="0.45"/>'
            )
            wy += 11

    stars = "".join(
        f'<circle cx="{(i * 73 + 40) % 850 + 15}" cy="{(i * 41 + 20) % 140 + 18}" r="{1 + (i % 2) * 0.7}" fill="#e2e8f0" fill-opacity="0.55"/>'
        for i in range(28)
    )

    badges = ""
    bx = 165
    for lang, pct in s["top_langs"][:3]:
        c = LANG_COLORS.get(lang, "#00f2fe")
        badges += (
            f'<rect x="{bx}" y="128" width="150" height="32" rx="8" fill="#140c2e" stroke="{c}" stroke-width="1.2"/>'
            f'<text x="{bx + 75}" y="148" text-anchor="middle" font-family="Consolas, monospace" font-size="12" fill="#ffffff">{html.escape(lang)} · {pct}%</text>'
        )
        bx += 200

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="340" viewBox="0 0 880 340">
  <defs>
    <linearGradient id="skyBg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#070414"/>
      <stop offset="65%" stop-color="#170a33"/>
      <stop offset="100%" stop-color="#220c3b"/>
    </linearGradient>
  </defs>

  <rect x="6" y="6" width="868" height="328" rx="18" fill="url(#skyBg)" stroke="#4c1d95" stroke-width="1.5"/>
  {stars}

  <!-- Crescent Moon -->
  <circle cx="790" cy="64" r="22" fill="#fde047" fill-opacity="0.9"/>
  <circle cx="798" cy="59" r="19" fill="#0d061f"/>

  <!-- Neon Sign -->
  <rect x="275" y="42" width="330" height="58" rx="12" fill="#160a2e" stroke="#ec4899" stroke-width="2.2"/>
  <text x="440" y="80" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="28" font-weight="800" fill="#fdf2f8">{html.escape(s['name'])}</text>

  {badges}

  <g>
  {"".join(towers)}
  </g>
  <line x1="24" y1="318" x2="856" y2="318" stroke="#ec4899" stroke-opacity="0.6" stroke-width="1.5"/>
  <text x="440" y="331" text-anchor="middle" font-family="Consolas, monospace" font-size="10.5" fill="#c4b5fd">EACH TOWER IS A WEEK OF COMMITS · {s['total_contribs']:,} CONTRIBUTIONS THIS YEAR</text>
</svg>
"""


def render_code_pet(s: dict) -> str:
    contribs = s["total_contribs"]
    if contribs >= 1000:
        stage = f"LVL 5 · COSMIC GUARDIAN"
        badge_c = "#22c55e"
    elif contribs >= 400:
        stage = f"LVL 4 · CYBER BOT"
        badge_c = "#00f2fe"
    elif contribs >= 150:
        stage = f"LVL 3 · CODE SPROUT"
        badge_c = "#38bdf8"
    else:
        stage = f"LVL 2 · HATCHLING"
        badge_c = "#a855f7"

    # 12-week bar
    recent_12 = s["weeks"][-12:] if len(s["weeks"]) >= 12 else s["weeks"]
    active_weeks = sum(1 for w in recent_12 if w > 0)
    week_boxes = ""
    for i in range(12):
        active = i < len(recent_12) and recent_12[i] > 0
        fill = "#38bdf8" if active else "#17253b"
        week_boxes += f'<rect x="{605 + i * 20}" y="274" width="14" height="10" rx="2" fill="{fill}"/>'

    pills = ""
    px = 295
    for lang, _ in s["top_langs"][:4]:
        c = LANG_COLORS.get(lang, "#38bdf8")
        w = max(72, len(lang) * 8 + 24)
        pills += (
            f'<rect x="{px}" y="216" width="{w}" height="24" rx="6" fill="#0f1f33" stroke="{c}" stroke-opacity="0.6"/>'
            f'<text x="{px + w / 2}" y="232" text-anchor="middle" font-family="Consolas, monospace" font-size="11.5" fill="#e2e8f0">{html.escape(lang)}</text>'
        )
        px += w + 8

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="310" viewBox="0 0 880 310">
  <defs>
    <linearGradient id="petBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#06101c"/>
      <stop offset="100%" stop-color="#0c1d30"/>
    </linearGradient>
    <linearGradient id="ringGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#00f2fe"/>
      <stop offset="50%" stop-color="#22c55e"/>
      <stop offset="100%" stop-color="#eab308"/>
    </linearGradient>
  </defs>

  <rect x="6" y="6" width="868" height="298" rx="18" fill="url(#petBg)" stroke="#1b3a57" stroke-width="1.5"/>

  <text x="34" y="38" font-family="Consolas, monospace" font-size="11" letter-spacing="2" fill="#7dd3fc">CODE PET · @{html.escape(s['username'])}</text>
  <rect x="660" y="22" width="192" height="24" rx="12" fill="{badge_c}" fill-opacity="0.18" stroke="{badge_c}"/>
  <text x="756" y="38" text-anchor="middle" font-family="Consolas, monospace" font-size="11" font-weight="700" fill="{badge_c}">{stage}</text>

  <!-- Orbital Ring + Cute Pet -->
  <circle cx="440" cy="126" r="64" fill="#09192b" stroke="url(#ringGrad)" stroke-width="3"/>
  <!-- Ears -->
  <polygon points="402,88 414,66 426,86" fill="#38bdf8"/>
  <polygon points="454,86 466,66 478,88" fill="#38bdf8"/>
  <!-- Body / Head -->
  <ellipse cx="440" cy="126" rx="40" ry="36" fill="#2563eb"/>
  <ellipse cx="440" cy="136" rx="26" ry="20" fill="#60a5fa"/>
  <!-- Eyes -->
  <circle cx="424" cy="118" r="8" fill="#ffffff"/>
  <circle cx="456" cy="118" r="8" fill="#ffffff"/>
  <circle cx="426" cy="118" r="4" fill="#0f172a"/>
  <circle cx="458" cy="118" r="4" fill="#0f172a"/>
  <!-- Smile -->
  <path d="M 432 134 Q 440 142 448 134" fill="none" stroke="#0f172a" stroke-width="2.5" stroke-linecap="round"/>

  {pills}

  <text x="34" y="274" font-family="Segoe UI, Arial, sans-serif" font-size="22" font-weight="800" fill="#ffffff">{s['total_contribs']:,} <tspan font-size="13" font-weight="400" fill="#94a3b8">contributions this year</tspan></text>
  <text x="34" y="292" font-family="Consolas, monospace" font-size="11" fill="#64748b">Feed it commits to evolve · {s['merged_prs']} merged PRs</text>

  <text x="605" y="264" font-family="Consolas, monospace" font-size="11" fill="#7dd3fc">STREAK {active_weeks}/12 WEEKS</text>
  {week_boxes}
</svg>
"""


def render_github_stats(s: dict) -> str:
    """Render a clean white & green GitHub Stats card matching github-readme-stats."""
    score = s["total_contribs"] + s["merged_prs"] * 3 + s["stars"] * 2
    if score >= 1000:
        grade, dash_offset = "A+", 30
    elif score >= 500:
        grade, dash_offset = "A", 55
    elif score >= 250:
        grade, dash_offset = "B+", 80
    else:
        grade, dash_offset = "B", 110

    rows = [
        ("Total Stars Earned:", f"{s['stars']:,}", "M8 .25a.75.75 0 01.673.418l1.882 3.815 4.21.612a.75.75 0 01.416 1.279l-3.046 2.97.719 4.192a.75.75 0 01-1.088.791L8 12.347l-3.766 1.98a.75.75 0 01-1.088-.79l.72-4.194L.818 6.374a.75.75 0 01.416-1.28l4.21-.611L7.327.668A.75.75 0 018 .25z"),
        ("Total Contributions:", f"{s['total_contribs']:,}", "M1.643 3.143L.427 1.927A.25.25 0 000 2.104V5.75c0 .138.112.25.25.25h3.646a.25.25 0 00.177-.427L2.715 4.215a6.5 6.5 0 11-1.18 4.458.75.75 0 10-1.493.154 8.001 8.001 0 101.6-5.684zM7.75 4a.75.75 0 01.75.75v2.992l2.028.812a.75.75 0 01-.557 1.392l-2.5-1A.75.75 0 017 8.25v-3.5A.75.75 0 017.75 4z"),
        ("Total Merged PRs:", f"{s['merged_prs']:,}", "M7.177 3.073L9.573.677A.25.25 0 0110 .854v4.792a.25.25 0 01-.427.177L7.177 3.427a.25.25 0 010-.354zM3.75 2.5a.75.75 0 100 1.5.75.75 0 000-1.5zm-2.25.75a2.25 2.25 0 113 2.122v5.256a2.251 2.251 0 11-1.5 0V5.372A2.25 2.25 0 011.5 3.25zM11 2.5h-1V4h1a1 1 0 011 1v5.628a2.251 2.251 0 101.5 0V5A2.5 2.5 0 0011 2.5zm1 10.25a.75.75 0 111.5 0 .75.75 0 01-1.5 0zM3.75 12a.75.75 0 100 1.5.75.75 0 000-1.5z"),
        ("Total Issues:", f"{s['issues']:,}", "M8 1.5a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM0 8a8 8 0 1116 0A8 8 0 010 8zm9 3a1 1 0 11-2 0 1 1 0 012 0zm-.25-6.25a.75.75 0 00-1.5 0v3.5a.75.75 0 001.5 0v-3.5z"),
        ("Public Repositories:", f"{s['public_repos']:,}", "M2 2.5A2.5 2.5 0 014.5 0h8.75a.75.75 0 01.75.75v12.5a.75.75 0 01-.75.75h-2.5a.75.75 0 110-1.5h1.75v-2h-8a1 1 0 00-.714 1.7.75.75 0 01-1.072 1.05A2.495 2.495 0 012 11.5v-9zm10.5-1V9h-8c-.356 0-.694.074-1 .208V2.5a1 1 0 011-1h8z"),
    ]

    row_svg = ""
    for i, (label, val, path_d) in enumerate(rows):
        y = 64 + i * 25
        row_svg += f"""
  <g transform="translate(25, {y})">
    <svg x="0" y="-12" width="16" height="16" viewBox="0 0 16 16" fill="#41b883">
      <path fill-rule="evenodd" d="{path_d}"/>
    </svg>
    <text x="25" y="0" font-family="'Segoe UI', Ubuntu, Sans-Serif" font-size="14" font-weight="600" fill="#434d58">{html.escape(label)}</text>
    <text x="215" y="0" font-family="'Segoe UI', Ubuntu, Sans-Serif" font-size="14" font-weight="700" fill="#434d58">{html.escape(val)}</text>
  </g>"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="495" height="195" viewBox="0 0 495 195" fill="none">
  <rect x="0.5" y="0.5" width="494" height="194" rx="4.5" fill="#fffefe" stroke="#e4e2e2"/>
  <text x="25" y="35" font-family="'Segoe UI', Ubuntu, Sans-Serif" font-size="18" font-weight="600" fill="#41b883">{html.escape(s['name'])}'s GitHub Stats</text>
  {row_svg}
  <g transform="translate(405, 102)">
    <circle cx="0" cy="0" r="40" fill="none" stroke="#41b883" stroke-opacity="0.2" stroke-width="6"/>
    <circle cx="0" cy="0" r="40" fill="none" stroke="#41b883" stroke-width="6" stroke-dasharray="251.3" stroke-dashoffset="{dash_offset}" stroke-linecap="round" transform="rotate(-90)"/>
    <text x="0" y="9" text-anchor="middle" font-family="'Segoe UI', Ubuntu, Sans-Serif" font-size="28" font-weight="800" fill="#434d58">{grade}</text>
  </g>
</svg>
"""


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    stats = compute_stats(USERNAME)
    files = {
        "showcase.svg": render_showcase(stats),
        "github_stats.svg": render_github_stats(stats),
        "contribution_city.svg": render_contribution_city(stats),
        "holo_card.svg": render_holo_card(stats),
        "neon_skyline.svg": render_neon_skyline(stats),
        "code_pet.svg": render_code_pet(stats),
    }
    for name, content in files.items():
        path = os.path.join(OUT_DIR, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print("wrote", path)


if __name__ == "__main__":
    main()
