#!/usr/bin/env python3
"""Builds ticker.svg: a "stock ticker" card for your GitHub profile.

price  = your contributions in the last 30 days
candle = one week (open/close = price at start/end of week)
volume = contributions per week

No dependencies. Usage:
  GH_USER=you GH_TOKEN=ghp_xxx python generate_ticker.py
  python generate_ticker.py --demo        # fake data, no token needed
"""
import base64, json, os, random, re, sys, urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape

USER = os.environ.get("GH_USER", "")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
DEMO = "--demo" in sys.argv
OUT = "preview.svg" if DEMO else "ticker.svg"
WEEKS = 26

# Languages that always appear in SECTOR ALLOCATION, even with no recent commits.
# Format: "Language": "#color". Real activity in these languages still counts.
EXTRA_SECTORS = {"Java": "#b07219"}

W, M = 800, 32
GREEN, RED, GREY = "#6fdc4a", "#f0553a", "#8b96a8"
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono',monospace"

QUERY = """
query($login:String!,$from:DateTime!,$to:DateTime!){
  user(login:$login){
    name login bio avatarUrl
    followers{totalCount}
    repositories(ownerAffiliations:OWNER,privacy:PUBLIC,first:100){
      totalCount nodes{stargazerCount}
    }
    contributionsCollection(from:$from,to:$to){
      contributionCalendar{weeks{contributionDays{date contributionCount}}}
      commitContributionsByRepository(maxRepositories:10){
        repository{name stargazerCount primaryLanguage{name color}}
        contributions{totalCount}
      }
    }
  }
}"""


# ---------- data ----------
def fetch(login):
    now = datetime.now(timezone.utc)
    body = {"query": QUERY, "variables": {
        "login": login,
        "from": (now - timedelta(days=WEEKS * 7 + 40)).isoformat(),
        "to": now.isoformat()}}
    req = urllib.request.Request(
        "https://api.github.com/graphql", json.dumps(body).encode(),
        {"Authorization": f"bearer {TOKEN}", "User-Agent": "gh-ticker"})
    with urllib.request.urlopen(req, timeout=30) as r:
        out = json.load(r)
    if out.get("errors"):
        sys.exit(f"GitHub API error: {out['errors']}")
    u = out["data"]["user"]
    cc = u["contributionsCollection"]
    weeks = [[(date.fromisoformat(d["date"]), d["contributionCount"])
              for d in w["contributionDays"]]
             for w in cc["contributionCalendar"]["weeks"]]
    repos = []
    for c in cc["commitContributionsByRepository"]:
        r = c["repository"]
        if r["name"].lower() == login.lower():
            continue  # skip the profile repo itself (it only holds this script)
        lang = r["primaryLanguage"] or {}
        repos.append(dict(name=r["name"], stars=r["stargazerCount"],
                          lang=lang.get("name", "Other"),
                          color=lang.get("color") or "#8b96a8",
                          vol=c["contributions"]["totalCount"]))
    repos.sort(key=lambda r: -r["vol"])
    avatar = None
    try:
        with urllib.request.urlopen(u["avatarUrl"] + "&s=160", timeout=30) as r:
            avatar = "data:image/png;base64," + base64.b64encode(r.read()).decode()
    except Exception:
        pass
    return dict(login=u["login"], name=u["name"] or u["login"],
                bio=u["bio"] or "", followers=u["followers"]["totalCount"],
                nrepos=u["repositories"]["totalCount"],
                stars=sum(n["stargazerCount"] for n in u["repositories"]["nodes"]),
                avatar=avatar, weeks=weeks, repos=repos)


def demo():
    random.seed(7)
    end = date.today()
    start = end - timedelta(days=(WEEKS + 8) * 7)
    start -= timedelta(days=(start.weekday() + 1) % 7)  # back to a Sunday
    weeks, d = [], start
    while d <= end:
        wk = []
        for _ in range(7):
            if d <= end:
                recent = (end - d).days < 40
                wk.append((d, random.choice([0, 1, 2, 3, 5, 8]) if recent and random.random() < .6 else 0))
                d += timedelta(days=1)
        weeks.append(wk)
    repos = [dict(name="asteroids", stars=3, lang="Python", color="#3572A5", vol=21),
             dict(name="webflyx", stars=1, lang="TypeScript", color="#3178c6", vol=11),
             dict(name="bookbot", stars=0, lang="Python", color="#3572A5", vol=6)]
    return dict(login="octocat", name="Octo Cat", bio="Python developer. Working on asteroids right now.",
                followers=12, nrepos=9, stars=4, avatar=None, weeks=weeks, repos=repos)


# ---------- helpers ----------
def esc(s):
    return escape(str(s), quote=True)


def tick(s, n=5):
    return re.sub(r"[^A-Za-z0-9]", "", s)[:n].upper() or "REPO"


def text(x, y, s, size=12, fill="#e6edf3", weight=400