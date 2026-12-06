"""Render actual public, owned-repository default-branch commit activity.

Uses linked GitHub author identity and commit committer timestamps. No private
repository queries. No fabricated points or contribution-graph equivalence.
"""
import json
import os
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

IST = timezone(timedelta(hours=5, minutes=30))
API = "https://api.github.com"
MAX_PAGES = 100
HOURS = 24


def get_pages(path, params, token):
    for page in range(1, MAX_PAGES + 1):
        query = urlencode(dict(params, per_page=100, page=page))
        request = Request(API + path + "?" + query, headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + token,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "public-hourly-activity",
        })
        with urlopen(request, timeout=30) as response:
            rows = json.load(response)
        if not isinstance(rows, list):
            raise ValueError("Unexpected API response")
        yield from rows
        if len(rows) < 100:
            return
    raise RuntimeError("Pagination bound reached; refusing partial chart")


def collect(owner, start, end, token):
    repos = get_pages("/users/" + owner + "/repos",
                      {"type": "owner", "sort": "full_name"}, token)
    seen = set()
    stamps = []
    repo_count = 0
    for repo in repos:
        if repo.get("private") or repo.get("fork") or repo.get("owner", {}).get("login", "").lower() != owner.lower():
            continue
        if not repo.get("default_branch") or repo.get("size", 0) == 0:
            continue
        repo_count += 1
        params = {"sha": repo["default_branch"], "author": owner,
                  "since": start.isoformat(), "until": end.isoformat()}
        for item in get_pages("/repos/" + repo["full_name"] + "/commits", params, token):
            author = item.get("author") or {}
            if author.get("login", "").lower() != owner.lower():
                continue
            sha = item["sha"]
            if sha in seen:
                continue
            stamp = datetime.fromisoformat(item["commit"]["committer"]["date"].replace("Z", "+00:00"))
            if start <= stamp < end:
                seen.add(sha)
                stamps.append(stamp)
    return stamps, repo_count


def bins(stamps):
    counts = Counter(stamp.astimezone(IST).hour for stamp in stamps)
    return [counts[hour] for hour in range(HOURS)]


def render(counts, start, end, repo_count):
    if len(counts) != HOURS or any(type(x) is not int or x < 0 for x in counts):
        raise ValueError("Expected 24 nonnegative hourly counts")
    maximum = max(counts, default=0)
    total = sum(counts)
    peak = ", ".join(f"{i:02d}:00" for i,v in enumerate(counts) if v == maximum) if maximum else "None"
    if maximum and sum(v == maximum for v in counts) > 3:
        peak = f"{sum(v == maximum for v in counts)} tied hours"
    start_label = start.astimezone(IST).strftime("%d %b %Y %H:%M")
    end_label = end.astimezone(IST).strftime("%d %b %Y %H:%M")
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="320" viewBox="0 0 800 320" role="img" aria-labelledby="title desc">',
        '<title id="title">Public commit activity by hour in IST</title>',
        '<desc id="desc">' + escape(f"{total} commits across {repo_count} scanned repositories; hourly counts: {counts}") + '</desc>',
        '<rect width="800" height="320" rx="14" fill="#10121c"/>',
        '<g font-family="system-ui, sans-serif">',
        '<text x="28" y="34" fill="#f1f0ff" font-size="19" font-weight="700">Hourly development activity</text>',
        f'<text x="28" y="56" fill="#a5a3c0" font-size="12">{escape(start_label)} to {escape(end_label)} IST</text>',
        f'<text x="28" y="80" fill="#c4b5fd" font-size="13">{total} commits · Peak hour: {escape(peak)}</text>',
    ]
    left, top, width, height = 48, 100, 722, 150
    scale = max(1, maximum)
    ticks = sorted(set([0, scale // 2, scale]))
    for tick in ticks:
        y = top + height - height * tick / scale
        parts.append(f'<path d="M{left} {y:.1f}H{left+width}" stroke="#303044" stroke-width="1"/>')
        parts.append(f'<text x="40" y="{y+4:.1f}" text-anchor="end" font-size="10" fill="#a5a3c0">{tick}</text>')
    step = width / HOURS
    for hour, value in enumerate(counts):
        x = left + hour * step + 4
        h = height * value / scale
        y = top + height - h
        if value:
            color = "#a78bfa" if value == maximum else "#6366f1"
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{step-8:.1f}" height="{h:.1f}" rx="3" fill="{color}"><title>{hour:02d}:00 IST: {value} commits</title></rect>')
        else:
            parts.append(f'<circle cx="{x+(step-8)/2:.1f}" cy="{top+height-2}" r="2" fill="#45445d"><title>{hour:02d}:00 IST: 0 commits</title></circle>')
        if hour % 2 == 0:
            parts.append(f'<text x="{left+(hour+.5)*step:.1f}" y="270" text-anchor="middle" font-size="10" fill="#b0aec8">{hour:02d}:00</text>')
    parts.append('<text x="28" y="300" fill="#a5a3c0" font-size="11">Public owned non-fork repositories · Default branches · Commit timestamps · IST (UTC+05:30)</text>')
    parts.append('</g></svg>')
    return "\n".join(parts) + "\n"


def main():
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    token = os.environ["GITHUB_TOKEN"]
    end = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    # Align to IST hour boundaries instead of UTC hour boundaries.
    end = datetime.now(IST).replace(minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    start = end - timedelta(days=7)
    stamps, repo_count = collect(owner, start, end, token)
    target = Path("assets/hourly-activity.svg")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(bins(stamps), start, end, repo_count), encoding="utf-8")
    print(f"Rendered {len(stamps)} public commits across {repo_count} repositories")


if __name__ == "__main__":
    main()
