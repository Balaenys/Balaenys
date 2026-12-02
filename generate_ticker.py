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
      totalCount nodes{name stargazerCount primaryLanguage{name color}}
    }
    contributionsCollection(from:$from,to:$to){
      contributionCalendar{weeks{contributionDays{date contributionCount}}}
      commitContributionsByRepository(maxRepositories:100){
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
    repo_names = set()
    for c in cc["commitContributionsByRepository"]:
        r = c["repository"]
        if r["name"].lower() == login.lower():
            continue  # skip the profile repo itself (it only holds this script)
        lang = r["primaryLanguage"] or {}
        repos.append(dict(name=r["name"], stars=r["stargazerCount"],
                          lang=lang.get("name", "Other"),
                          color=lang.get("color") or "#8b96a8",
                          vol=c["contributions"]["totalCount"]))
        repo_names.add(r["name"].lower())
    for r in u["repositories"]["nodes"]:
        if (r["name"].lower() == login.lower()
                or r["name"].lower() in repo_names
                or not r["primaryLanguage"]
                or r["primaryLanguage"]["name"] != "Java"):
            continue
        repos.append(dict(name=r["name"], stars=r["stargazerCount"],
                          lang="Java", color=r["primaryLanguage"].get("color") or EXTRA_SECTORS["Java"],
                          vol=0))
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


def text(x, y, s, size=12, fill="#e6edf3", weight=400, anchor="start", extra=""):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}" {extra}>{esc(s)}</text>')


def panel(y, title, h):
    return (f'<rect x="{M}" y="{y}" width="{W-2*M}" height="{h}" rx="10" fill="#0f1623" stroke="#1f2a3a"/>'
            + text(M + 18, y + 26, "▲ " + title, 12, GREEN, 700, extra='letter-spacing="1"')
            + f'<line x1="{M}" x2="{W-M}" y1="{y+40}" y2="{y+40}" stroke="#1f2a3a"/>')


# ---------- build ----------
def build(p):
    weeks = p["weeks"]
    days = {d: c for w in weeks for d, c in w}
    last = max(days)

    def roll(d):
        return sum(days.get(d - timedelta(days=k), 0) for k in range(30))

    wk = weeks[-WEEKS:]
    candles, prev = [], roll(wk[0][0][0] - timedelta(days=1))
    for w in wk:
        ps = [roll(d) for d, _ in w]
        candles.append(dict(o=prev, c=ps[-1], h=max(ps + [prev]), l=min(ps + [prev]),
                            v=sum(n for _, n in w)))
        prev = ps[-1]
    price = candles[-1]["c"]
    then = roll(last - timedelta(days=28))
    if then:
        pct = (price - then) / then * 100
        chg = f'{"▲" if pct >= 0 else "▼"} {abs(pct):.1f}% · 4 weeks'
        up = pct >= 0
    else:
        chg, up = ("▲ new · 4 weeks" if price else "— · 4 weeks"), True

    window = [(d, n) for w in wk for d, n in w]
    best = run = 0
    for _, n in window:
        run = run + 1 if n else 0
        best = max(best, run)
    cur, seq = 0, [n for _, n in window]
    if seq and seq[-1] == 0:
        seq = seq[:-1]
    for n in reversed(seq):
        if not n:
            break
        cur += 1
    total_vol = sum(n for _, n in window)

    sect = {lang: dict(v=0, color=color) for lang, color in EXTRA_SECTORS.items()}
    for r in p["repos"]:
        s = sect.setdefault(r["lang"], dict(v=0, color=r["color"]))
        s["v"] += max(r["vol"], 0)
    sect = sorted(sect.items(), key=lambda kv: -kv[1]["v"])[:4]
    tot = sum(s["v"] for _, s in sect) or 1
    top_lang = sect[0][0] if sect else "N/A"

    sym = "$" + tick(p["login"])
    o = []
    cw = W - 2 * M

    av_inner = (f'<image href="{p["avatar"]}" width="100" height="100" clip-path="url(#circ)"/>'
                if p["avatar"] else
                f'<circle cx="50" cy="50" r="50" fill="#1f3a1a"/>'
                f'<text x="50" y="64" font-size="44" fill="{GREEN}" text-anchor="middle" font-weight="700">{esc(p["login"][:1].upper())}</text>')
    defs = (f'<defs><clipPath id="circ"><circle cx="50" cy="50" r="50"/></clipPath>'
            f'<symbol id="av" viewBox="0 0 100 100">{av_inner}</symbol>'
            f'<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0b1220"/>'
            f'<stop offset="1" stop-color="#0a0f1a"/></linearGradient>'
            f'<clipPath id="tape"><rect x="{M}" y="-18" width="{cw}" height="28"/></clipPath></defs>')
    o.append('<use href="#av" x="%d" y="34" width="52" height="52"/>' % M)
    o.append(f'<circle cx="{M+26}" cy="60" r="26" fill="none" stroke="{GREEN}" stroke-width="2"/>')
    o.append(text(M + 68, 56, sym, 28, "#ffffff", 700))
    px = M + 68 + len(sym) * 17 + 12
    pill = f"SECTOR · {top_lang.upper()}"
    pw = len(pill) * 7.4 + 22
    o.append(f'<rect x="{px}" y="38" width="{pw}" height="24" rx="12" fill="#12263f" stroke="#2b5d97"/>')
    o.append(text(px + pw / 2, 54, pill, 11, "#6cb6ff", 700, "middle"))
    o.append(text(M + 68, 80, f'{p["login"]} · GitHub · price = contributions in the last 30 days', 12, GREY))
    o.append(text(W - M, 58, f"${price:,.2f}", 32, "#ffffff", 700, "end"))
    o.append(text(W - M, 80, chg, 13, GREEN if up else RED, 600, "end"))

    top, ch = 112, 190
    maxv = max(max(c["h"] for c in candles), 1)
    ypx = lambda v: top + ch - v / maxv * ch
    for i in range(5):
        gy = top + ch * i / 4
        o.append(f'<line x1="{M}" x2="{W-M}" y1="{gy:.1f}" y2="{gy:.1f}" stroke="#1a2333"/>')
    sw = cw / WEEKS
    bw = min(14, sw * .6)
    vtop, vh = top + ch + 14, 40
    maxvol = max(max(c["v"] for c in candles), 1)
    for i, c in enumerate(candles):
        cx = M + i * sw + sw / 2
        col = GREEN if c["c"] >= c["o"] else RED
        yo, yc = ypx(c["o"]), ypx(c["c"])
        if c["h"] != c["l"]:
            o.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{ypx(c["h"]):.1f}" y2="{ypx(c["l"]):.1f}" stroke="{col}" stroke-width="1.5"/>')
        if c["o"] == c["c"]:
            o.append(f'<line x1="{cx-bw/2:.1f}" x2="{cx+bw/2:.1f}" y1="{yo:.1f}" y2="{yo:.1f}" stroke="{col}" stroke-width="2"/>')
        else:
            o.append(f'<rect x="{cx-bw/2:.1f}" y="{min(yo,yc):.1f}" width="{bw:.1f}" height="{max(abs(yo-yc),2):.1f}" fill="{col}"/>')
        if c["v"]:
            bh = max(c["v"] / maxvol * vh, 3)
            o.append(f'<rect x="{cx-bw/2:.1f}" y="{vtop+vh-bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="#6b7280" opacity=".85"/>')
    y = vtop + vh + 18
    o.append(text(M, y, f"volume = contributions per week · last {WEEKS} weeks", 11, GREY))

    y += 16
    items = [f'{tick(r["name"], 12)} ★{r["stars"]} ▲{r["vol"]}' for r in p["repos"]] or [sym]
    unit = "     ".join(items) + "     "
    uw = len(unit) * 7.2
    reps = max(1, int(cw / uw) + 1)
    unit *= reps
    uw *= reps
    o.append(f'<rect x="{M}" y="{y}" width="{cw}" height="28" fill="#111a28"/>')
    o.append(f'<g transform="translate(0,{y+18})" clip-path="url(#tape)"><g>'
             f'<animateTransform attributeName="transform" type="translate" from="0 0" to="{-uw:.0f} 0" dur="{max(12, uw/40):.0f}s" repeatCount="indefinite"/>'
             f'<text x="{M}" y="0" font-size="12" fill="#c9d4e3" xml:space="preserve">{esc(unit)}</text>'
             f'<text x="{M+uw:.0f}" y="0" font-size="12" fill="#c9d4e3" xml:space="preserve">{esc(unit)}</text>'
             f'<text x="{M+2*uw:.0f}" y="0" font-size="12" fill="#c9d4e3" xml:space="preserve">{esc(unit)}</text>'
             f'</g></g>')

    y += 28 + 28
    o.append(text(M, y, "Not financial advice: the price is my contributions in the last 30 days.", 12, "#c9d4e3"))

    y += 20
    o.append(panel(y, "COMPANY PROFILE", 150))
    o.append(text(M + 18, y + 80, p["name"].upper()[:26], 26, "#ffffff", 700))
    bio = p["bio"][:64] + ("…" if len(p["bio"]) > 64 else "")
    o.append(text(M + 18, y + 106, bio or "No bio yet", 13, "#dbe4f0"))
    o.append(text(M + 18, y + 132, f'{p["followers"]} followers · {p["nrepos"]} repositories · ★ {p["stars"]} stars', 12, GREY))
    o.append(f'<circle cx="{W-M-70}" cy="{y+95}" r="44" fill="none" stroke="{GREEN}" stroke-width="3"/>')
    o.append(f'<use href="#av" x="{W-M-70-42}" y="{y+53}" width="84" height="84"/>')
    y += 150 + 16

    rows = p["repos"][:5]
    java_repos = [r for r in p["repos"] if r["lang"] == "Java"]
    if java_repos and not any(r["lang"] == "Java" for r in rows):
        rows = rows[:4] + [java_repos[0]]
    hh = 56 + max(len(rows), 1) * 34
    o.append(panel(y, "HOLDINGS", hh))
    if not rows:
        o.append(text(M + 18, y + 72, "No commits yet. Go ship something.", 12, GREY))
    for i, r in enumerate(rows):
        ry = y + 66 + i * 34
        if i:
            o.append(f'<line x1="{M+14}" x2="{W-M-14}" y1="{ry-18}" y2="{ry-18}" stroke="#1a2333"/>')
        o.append(text(M + 18, ry, tick(r["name"]), 13, "#ffffff", 700))
        o.append(f'<circle cx="{M+108}" cy="{ry-4}" r="5" fill="{r["color"]}"/>')
        o.append(text(M + 122, ry, r["name"][:28], 13, "#dbe4f0"))
        o.append(text(W - M - 190, ry, f'vol {r["vol"]}', 12, "#c9d4e3", anchor="end"))
        o.append(text(W - M - 120, ry, f'★ {r["stars"]}', 12, "#c9d4e3", anchor="end"))
        o.append(text(W - M - 18, ry, "▲ active", 12, GREEN, anchor="end"))
    y += hh + 16

    sh = 56 + max(len(sect), 1) * 32
    o.append(panel(y, "SECTOR ALLOCATION", sh))
    for i, (lang, s) in enumerate(sect):
        ry = y + 68 + i * 32
        share = s["v"] / tot
        o.append(f'<circle cx="{M+24}" cy="{ry-4}" r="6" fill="{s["color"]}"/>')
        o.append(text(M + 40, ry, lang, 13, "#ffffff", 700))
        o.append(f'<rect x="{M+170}" y="{ry-13}" width="440" height="12" rx="6" fill="#1c2535"/>')
        o.append(f'<rect x="{M+170}" y="{ry-13}" width="{max(440*share,6):.0f}" height="12" rx="6" fill="{s["color"]}"/>')
        o.append(text(W - M - 18, ry, f"{share*100:.0f}%", 12, "#c9d4e3", anchor="end"))
    y += sh + 16

    vh2 = 40 + 7 * 16 + 40
    o.append(panel(y, f"VOLUME · {WEEKS} WEEKS", vh2))
    mx = max([n for _, n in window] + [1])
    for ci, w in enumerate(wk):
        for ri, (d, n) in enumerate(w):
            lvl = 0 if n == 0 else 1 + min(2, int(n * 3 / (mx + 1)))
            col = ["#1c2535", "#2f6b2a", "#47a032", GREEN][lvl]
            o.append(f'<rect x="{M+18+ci*16}" y="{y+58+ri*16}" width="12" height="12" rx="2" fill="{col}"/>')
    sx = M + 18 + WEEKS * 16 + 40
    for i, (lab, val) in enumerate([("UP DAYS IN A ROW", f"{cur} days"), ("BEST RUN", f"{best} days"),
                                     (f"VOLUME · {WEEKS} WEEKS", str(total_vol))]):
        o.append(text(sx, y + 66 + i * 38, lab, 11, GREY, extra='letter-spacing="1"'))
        o.append(text(sx, y + 86 + i * 38, val, 18, "#ffffff", 700))
    y += vh2 + 18

    o.append(text(M, y + 4, f'Stock Ticker · updated {last.isoformat()} · github.com/{p["login"]}', 11, GREY))
    height = y + 28

    style = f'<style>text{{font-family:{FONT}}}</style>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" viewBox="0 0 {W} {height}" '
            f'role="img" aria-label="{esc(sym)} stock ticker for {esc(p["login"])}">{style}{defs}'
            f'<rect width="{W}" height="{height}" rx="14" fill="url(#bg)"/>' + "".join(o) + "</svg>")


if __name__ == "__main__":
    if DEMO:
        data = demo()
    else:
        if not (USER and TOKEN):
            sys.exit("Set GH_USER and GH_TOKEN (or run with --demo).")
        data = fetch(USER)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(build(data))
    print("wrote", OUT)