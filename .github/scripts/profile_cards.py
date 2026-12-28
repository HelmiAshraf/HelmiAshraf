"""Refresh profile cards from public metrics. Never commit a provider's raw SVG."""
from hashlib import sha256
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ASSETS = Path(__file__).resolve().parents[2] / "assets"
USER = os.environ.get("GITHUB_REPOSITORY_OWNER", "HelmiAshraf")
RANK = (
    f"https://github-readme-stats-fast.vercel.app/api"
    f"?username={USER}&show=reviews&disable_animations=true&show_icons=true&rank_icon=default"
)
STREAK = (
    f"https://streak-stats.demolab.com/"
    f"?user={USER}&disable_animations=true&theme=dark&mode=daily"
)

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "inset": "#161b22",
        "border": "#30363d",
        "accent": "#34d399",
        "primary": "#f0f6fc",
        "muted": "#8b949e",
    },
    "light": {
        "bg": "#ffffff",
        "inset": "#f6f8fa",
        "border": "#d0d7de",
        "accent": "#059669",
        "primary": "#1f2328",
        "muted": "#57606a",
    },
}


def fetch(url):
    request = Request(url, headers={"User-Agent": "profile-readme-refresh"})
    with urlopen(request, timeout=20) as response:
        data = response.read(100_001)
    if len(data) > 100_000 or b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("Unexpected response")
    root = ET.fromstring(data)
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("Expected SVG")
    return root


def checked(pattern, value):
    if not re.fullmatch(pattern, value, re.ASCII):
        raise ValueError(f"Unexpected metric format: {value!r}")
    return value


def text(x, y, value, size=14, color="#f0f6fc", weight=400, anchor="start"):
    return (
        f'  <text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{value}</text>'
    )


def card(title, parts, theme):
    body = "\n".join(parts)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="420" height="196" viewBox="0 0 420 196" role="img" aria-labelledby="title">
  <title id="title">{title}</title>
  <rect x=".5" y=".5" width="419" height="195" rx="12" fill="{theme['bg']}" stroke="{theme['border']}"/>
  <g font-family="ui-sans-serif, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif">
{body}
  </g>
</svg>
"""


def render_stats(root, theme):
    nodes = {
        e.get("data-testid"): (e.text or "").strip()
        for e in root.iter()
        if e.get("data-testid")
    }
    grade = checked(r"S\+|[SABC][+-]?", nodes["level-rank-icon"])
    rows = [
        ("Commits (1y)", "commits"),
        ("Pull requests", "prs"),
        ("PR reviews (1y)", "reviews"),
        ("Issues", "issues"),
        ("Stars earned", "stars"),
        ("Repos contributed to (1y)", "contribs"),
    ]
    parts = [
        f'  <path d="M23 35v-7m6 7V18m6 17V24" fill="none" stroke="{theme["accent"]}" stroke-width="3" stroke-linecap="round"/>',
        text(48, 34, "GitHub stats", 18, theme["accent"], 700),
        f'  <circle cx="342" cy="95" r="45" fill="{theme["inset"]}" stroke="{theme["accent"]}" stroke-width="3"/>',
        text(342, 106, grade, 32, theme["primary"], 700, "middle"),
        text(342, 166, "Rank", 14, theme["muted"], 600, "middle"),
    ]
    title = [f"GitHub stats, rank {grade}"]
    for i, (label, key) in enumerate(rows):
        number = checked(r"[0-9][0-9,]*(?:\.[0-9]+)?[kKmM]?", nodes[key])
        title.append(f"{label} {number}")
        y = 59 + 23 * i
        parts.extend([
            text(22, y, label, 14, theme["muted"]),
            text(258, y, number, 15, theme["primary"], 700, "end"),
        ])
    return card(", ".join(title), parts, theme)


def render_streak(root, theme):
    values = [" ".join("".join(e.itertext()).split()) for e in root.findall(".//{*}text")]
    if len(values) != 9 or [values[i] for i in (1, 3, 7)] != [
        "Total Contributions",
        "Current Streak",
        "Longest Streak",
    ]:
        raise ValueError("Streak service layout changed")
    total, current, longest = [
        int(checked(r"[0-9]{1,9}", values[i].replace(",", ""))) for i in (0, 5, 6)
    ]
    if current > longest or longest > total:
        raise ValueError("Inconsistent streaks")
    dates = [checked(r"[A-Za-z0-9 ,.\u2013-]{0,40}", values[i]) for i in (2, 4, 8)]
    parts = [
        f'  <path d="M21 20h17v15H21zm0 5h17m-13-8v5m9-5v5" fill="none" stroke="{theme["accent"]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>',
        text(50, 34, "Total contributions", 18, theme["accent"], 700),
        text(398, 36, f"{total:,}", 26, theme["primary"], 700, "end"),
        text(22, 57, dates[0], 13, theme["muted"]),
        f'  <path d="M22 72h376" stroke="{theme["border"]}"/>',
    ]
    title = [f"{total:,} total contributions"]
    for i, (label, count) in enumerate([("Current streak", current), ("Longest streak", longest)]):
        y = 99 + 51 * i
        days = f"{count:,} day" + ("" if count == 1 else "s")
        title.append(f"{label} {days}")
        parts.extend([
            text(22, y, label, 15, theme["primary"], 600),
            text(22, y + 21, dates[i + 1], 13, theme["muted"]),
            text(398, y + 9, days, 21, theme["accent"] if not i else theme["primary"], 700, "end"),
        ])
    return card(", ".join(title), parts, theme)


def refresh():
    readme = ASSETS.parent / "README.md"
    original = readme.read_text(encoding="utf-8")
    updated = original

    for name, url, render in [("stats", RANK, render_stats), ("streak", STREAK, render_streak)]:
        paths = {mode: ASSETS / f"github-{name}-{mode}.svg" for mode in THEMES}
        try:
            root = fetch(url)
            rendered = {}
            for mode, theme in THEMES.items():
                svg = render(root, theme)
                ET.fromstring(svg)
                rendered[mode] = svg
        except (OSError, ValueError, KeyError, AttributeError, ET.ParseError) as error:
            if not all(path.exists() for path in paths.values()):
                raise
            print(f"::warning::Keeping previous {name} cards ({type(error).__name__}: {error})")
            continue

        for mode, svg in rendered.items():
            paths[mode].write_text(svg, encoding="utf-8")
            version = sha256(svg.encode("utf-8")).hexdigest()[:12]
            updated = re.sub(
                rf'assets/github-{name}-{mode}\.svg(?:\?v=[a-zA-Z0-9]+)?(?=")',
                f"assets/github-{name}-{mode}.svg?v={version}",
                updated,
            )
        print(f"Updated {name} (dark & light)")

    if original != updated:
        readme.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    refresh()
