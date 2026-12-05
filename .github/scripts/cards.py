#!/usr/bin/env python3
"""Render profile stat cards from GitHub's own GraphQL API.

No third-party stats service is involved, so the numbers are exactly what
GitHub reports. Token: STATS_TOKEN (a personal token, which also counts
private contributions) or GITHUB_TOKEN (public data only).

Usage: cards.py <username> <out_dir>      (CARDS_MOCK=file.json to render
from saved data instead of calling the API)
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from html import escape

API = "https://api.github.com/graphql"


def gql(query, **variables):
    token = os.environ.get("STATS_TOKEN") or os.environ["GITHUB_TOKEN"]
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]


def collect(login):
    base = gql(
        """query($login:String!){ user(login:$login){
          createdAt
          followers{totalCount}
          pullRequests{totalCount}
          issues{totalCount}
          publicRepos: repositories(ownerAffiliations:OWNER, privacy:PUBLIC){totalCount}
          repositoriesContributedTo(includeUserRepositories:false,
            contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY]){totalCount}
        }}""",
        login=login,
    )["user"]

    # Stars and languages across every repo the user owns (forks excluded for languages).
    stars, langs, cursor = 0, {}, None
    while True:
        page = gql(
            """query($login:String!,$cursor:String){ user(login:$login){
              repositories(ownerAffiliations:OWNER, first:100, after:$cursor){
                pageInfo{hasNextPage endCursor}
                nodes{ isFork stargazerCount
                  languages(first:20, orderBy:{field:SIZE, direction:DESC}){
                    edges{size node{name color}} } } } }}""",
            login=login, cursor=cursor,
        )["user"]["repositories"]
        for repo in page["nodes"]:
            stars += repo["stargazerCount"]
            if repo["isFork"]:
                continue
            for e in repo["languages"]["edges"]:
                name = e["node"]["name"]
                size, color = langs.get(name, (0, None))
                langs[name] = (size + e["size"], e["node"]["color"] or "#8b949e")
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    # All-time contributions, one calendar year per query.
    start = dt.datetime.fromisoformat(base["createdAt"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    year_start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    commits, days = 0, {}
    while year_start < now:
        year_end = min(year_start + dt.timedelta(days=365, seconds=-1), now)
        c = gql(
            """query($login:String!,$from:DateTime!,$to:DateTime!){ user(login:$login){
              contributionsCollection(from:$from, to:$to){
                totalCommitContributions restrictedContributionsCount
                contributionCalendar{ weeks{ contributionDays{date contributionCount} } } } }}""",
            login=login, **{"from": year_start.isoformat(), "to": year_end.isoformat()},
        )["user"]["contributionsCollection"]
        commits += c["totalCommitContributions"]
        for w in c["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
        year_start = year_end + dt.timedelta(seconds=1)

    return {
        "stars": stars,
        "commits": commits,
        "prs": base["pullRequests"]["totalCount"],
        "issues": base["issues"]["totalCount"],
        "public_repos": base["publicRepos"]["totalCount"],
        "contributed_to": base["repositoriesContributedTo"]["totalCount"],
        "followers": base["followers"]["totalCount"],
        "languages": langs,
        "days": days,
        "today": now.date().isoformat(),
    }


def streaks(days, today):
    dates = sorted(d for d in days if d <= today)
    total = sum(days[d] for d in dates)
    longest = (0, None, None)
    run, run_start = 0, None
    for d in dates:
        if days[d] > 0:
            run_start = run_start if run else d
            run += 1
            if run > longest[0]:
                longest = (run, run_start, d)
        else:
            run = 0
    # Current streak: today may still be empty without breaking it.
    cur, i = 0, len(dates) - 1
    if i >= 0 and days[dates[i]] == 0:
        i -= 1
    end = dates[i] if i >= 0 else None
    while i >= 0 and days[dates[i]] > 0:
        cur += 1
        i -= 1
    cur_range = (dates[i + 1], end) if cur else (None, None)
    return total, (cur, *cur_range), longest, (dates[0] if dates else today)


# ---------------------------------------------------------------- rendering

THEMES = {
    "dark": dict(bg="#0d1117", border="#30363d", text="#e6edf3", muted="#8b949e",
                 accent="#58a6ff", track="#21262d"),
    "light": dict(bg="#ffffff", border="#d0d7de", text="#1f2328", muted="#59636e",
                  accent="#0969da", track="#eaeef2"),
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


def frame(w, h, t, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'font-family="{FONT}">'
        f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="10" fill="{t["bg"]}" stroke="{t["border"]}"/>'
        f"{body}</svg>\n"
    )


def title(t, text, x=24, y=36):
    return f'<text x="{x}" y="{y}" font-size="15" font-weight="600" fill="{t["accent"]}">{escape(text)}</text>'


def n(v):
    return f"{v:,}"


def stats_card(d, t):
    rows = [
        ("Total stars", d["stars"]),
        ("Commits", d["commits"]),
        ("Pull requests", d["prs"]),
        ("Issues", d["issues"]),
        ("Public repos", d["public_repos"]),
        ("Contributed to", d["contributed_to"]),
    ]
    body = title(t, "GitHub Stats")
    for i, (label, value) in enumerate(rows):
        y = 70 + i * 24
        body += (
            f'<text x="24" y="{y}" font-size="13" fill="{t["muted"]}">{label}</text>'
            f'<text x="376" y="{y}" font-size="13" font-weight="600" fill="{t["text"]}" '
            f'text-anchor="end">{n(value)}</text>'
        )
    return frame(400, 210, t, body)


def langs_card(d, t, top=6):
    items = sorted(d["languages"].items(), key=lambda kv: -kv[1][0])
    total = sum(s for s, _ in d["languages"].values()) or 1
    shown = items[:top]
    body = title(t, "Top Languages")
    # stacked bar
    x, bar_w = 24.0, 352
    body += f'<clipPath id="bar"><rect x="24" y="52" width="{bar_w}" height="8" rx="4"/></clipPath>'
    body += f'<rect x="24" y="52" width="{bar_w}" height="8" rx="4" fill="{t["track"]}"/><g clip-path="url(#bar)">'
    for name, (size, color) in shown:
        w = bar_w * size / total
        body += f'<rect x="{x:.2f}" y="52" width="{w + .5:.2f}" height="8" fill="{color}"/>'
        x += w
    body += "</g>"
    for i, (name, (size, color)) in enumerate(shown):
        col, row = i % 2, i // 2
        cx, cy = 24 + col * 180, 92 + row * 30
        body += (
            f'<circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{color}"/>'
            f'<text x="{cx + 16}" y="{cy}" font-size="13" fill="{t["text"]}">{escape(name)}'
            f'<tspan fill="{t["muted"]}"> {100 * size / total:.1f}%</tspan></text>'
        )
    return frame(400, 210, t, body)


def fmt(date):
    return dt.date.fromisoformat(date).strftime("%b %-d, %Y") if date else ""


def streak_card(d, t):
    total, (cur, cs, ce), (lng, ls, le), first = streaks(d["days"], d["today"])
    cols = [
        ("Total contributions", n(total), f"{fmt(first)} – Present"),
        ("Current streak", f"{cur} day{'s' * (cur != 1)}", f"{fmt(cs)} – {fmt(ce)}" if cur else "—"),
        ("Longest streak", f"{lng} day{'s' * (lng != 1)}", f"{fmt(ls)} – {fmt(le)}" if lng else "—"),
    ]
    w, body = 600, ""
    for i, (label, value, sub) in enumerate(cols):
        cx = w / 6 * (2 * i + 1)
        color = t["accent"] if i == 1 else t["text"]
        body += (
            f'<text x="{cx}" y="68" font-size="26" font-weight="600" fill="{color}" text-anchor="middle">{value}</text>'
            f'<text x="{cx}" y="96" font-size="13" fill="{t["text"]}" text-anchor="middle">{label}</text>'
            f'<text x="{cx}" y="118" font-size="11" fill="{t["muted"]}" text-anchor="middle">{sub}</text>'
        )
        if i:
            body += f'<line x1="{w / 3 * i}" y1="34" x2="{w / 3 * i}" y2="122" stroke="{t["border"]}"/>'
    return frame(w, 150, t, body)


def main():
    login, out = sys.argv[1], sys.argv[2]
    mock = os.environ.get("CARDS_MOCK")
    data = json.load(open(mock)) if mock else collect(login)
    os.makedirs(out, exist_ok=True)
    for mode, t in THEMES.items():
        for name, fn in (("stats", stats_card), ("langs", langs_card), ("streak", streak_card)):
            with open(os.path.join(out, f"{name}-{mode}.svg"), "w") as f:
                f.write(fn(data, t))
    print(f"commits={data['commits']} repos={data['public_repos']} stars={data['stars']}")


if __name__ == "__main__":
    main()
