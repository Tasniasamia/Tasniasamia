#!/usr/bin/env python3
"""Generate animated, self-contained SVG cards for a GitHub profile README.

Uses only Python's standard library. GitHub GraphQL data is optional: without a
token or network access the renderer still creates useful static SVG cards.
"""
from __future__ import annotations
import html
import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "profile/config.json").read_text(encoding="utf-8"))
OUT = ROOT / "profile/cards"
OUT.mkdir(parents=True, exist_ok=True)
USER = CONFIG["username"]
TOKEN = os.getenv("GITHUB_TOKEN") or os.getenv("PROFILE_TOKEN")
BG = "#0b1020"
PANEL = "#111a2e"
TEXT = "#e6edf3"
MUTED = "#9aa9bd"
CYAN = "#67e8f9"
PURPLE = "#a78bfa"
GREEN = "#86efac"
PINK = "#f9a8d4"

def esc(value):
    return html.escape(str(value), quote=True)

def api_data():
    if not TOKEN:
        return {}
    query = """query($login:String!){user(login:$login){name login bio location url
      repositories(privacy:PUBLIC,first:100,ownerAffiliations:OWNER){totalCount nodes{name stargazerCount primaryLanguage{name color} url description}}
      followers{totalCount} following{totalCount} contributionsCollection{
      contributionCalendar{totalContributions weeks{contributionDays{contributionCount date color}}}}}}"""
    payload = json.dumps({"query": query, "variables": {"login": USER}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=payload,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json",
                 "User-Agent": "profile-readme-renderer"})
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.loads(response.read()).get("data", {}).get("user") or {}
    except Exception as exc:
        print(f"GitHub API unavailable; using fallback cards: {exc}")
        return {}

DATA = api_data()
REPOS = DATA.get("repositories", {}).get("nodes", [])
TOTAL_REPOS = DATA.get("repositories", {}).get("totalCount", len(CONFIG.get("featured_repositories", [])))
STARS = sum(r.get("stargazerCount", 0) for r in REPOS)
FOLLOWERS = DATA.get("followers", {}).get("totalCount", 0)
CONTRIB = DATA.get("contributionsCollection", {}).get("contributionCalendar", {}).get("totalContributions", 0)
WEEKS = DATA.get("contributionsCollection", {}).get("contributionCalendar", {}).get("weeks", [])

def svg(title, body, height=180, subtitle=""):
    sub = f'<text x="34" y="66" class="muted">{esc(subtitle)}</text>' if subtitle else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 960 {height}" role="img">
<title>{esc(title)}</title><defs>
 <linearGradient id="grad" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{CYAN}"/><stop offset="1" stop-color="{PURPLE}"/></linearGradient>
 <pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse"><path d="M28 0H0V28" fill="none" stroke="#26334c" stroke-width="1"/></pattern>
 <style>
 .title{{font:700 25px 'Segoe UI',sans-serif;fill:{TEXT}}}
 .body{{font:500 16px 'Segoe UI',sans-serif;fill:{TEXT}}}
 .muted{{font:400 13px 'Segoe UI',sans-serif;fill:{MUTED}}}
 .small{{font:600 12px 'Segoe UI',sans-serif;fill:{MUTED};letter-spacing:1px}}
 .number{{font:700 28px 'Segoe UI',sans-serif;fill:{CYAN}}}
 .pill{{font:600 13px 'Segoe UI',sans-serif;fill:{TEXT}}}
 @media(prefers-reduced-motion:reduce){{.motion{{animation:none!important}}}}
 </style></defs>
<rect x="1" y="1" width="958" height="{height-2}" rx="22" fill="{BG}" stroke="#26334c"/>
<rect x="1" y="1" width="958" height="{height-2}" rx="22" fill="url(#grid)" opacity=".35"/>
{body}</svg>'''

def write(name, content):
    (OUT / name).write_text(content, encoding="utf-8")

def card(title, content, height=180, subtitle=""):
    return svg(title, content, height, subtitle)

# 01 — animated introduction
write("01-header.svg", card("Tasnia Sharin",
 f'''<circle cx="820" cy="65" r="100" fill="{PURPLE}" opacity=".10"><animate attributeName="r" values="80;115;80" dur="7s" repeatCount="indefinite"/></circle>
 <circle cx="855" cy="50" r="55" fill="{CYAN}" opacity=".10"><animate attributeName="r" values="45;65;45" dur="5s" repeatCount="indefinite"/></circle>
 <text x="42" y="67" class="small">HELLO, WORLD — I'M</text>
 <text x="40" y="112" class="title" font-size="38">{esc(CONFIG["display_name"])}</text>
 <text x="42" y="145" class="body">{esc(CONFIG["headline"])}</text>
 <rect x="42" y="160" width="8" height="8" rx="4" fill="{GREEN}"><animate attributeName="opacity" values="1;.25;1" dur="1.8s" repeatCount="indefinite"/></rect>
 <text x="60" y="169" class="muted">{esc(CONFIG["location"])} · Open to learning and collaboration</text>''', 205))

# 02 — about
focus = CONFIG.get("focus", [])
focus_text = "   ·   ".join(focus[:4])
write("02-about.svg", card("About me",
 f'''<text x="34" y="43" class="title">A little about me</text>
 <text x="34" y="82" class="body">{esc(CONFIG["about"][:110])}</text>
 <text x="34" y="108" class="body">{esc(CONFIG["about"][110:220])}</text>
 <text x="34" y="151" class="small">CURRENT FOCUS</text>
 <text x="34" y="177" class="muted">{esc(focus_text[:120])}</text>''', 205))

# 03 — skill groups
skill_parts = []
y = 48
for group, items in CONFIG["skills"].items():
    skill_parts.append(f'<text x="34" y="{y}" class="small">{esc(group.upper())}</text>')
    x = 230
    for item in items:
        width = max(66, len(item)*8+24)
        if x + width > 930:
            y += 35; x = 230
        skill_parts.append(f'<rect x="{x}" y="{y-20}" width="{width}" height="27" rx="13" fill="#1d2a43" stroke="#344563"/>')
        skill_parts.append(f'<text x="{x+width/2}" y="{y-2}" class="pill" text-anchor="middle">{esc(item)}</text>')
        x += width + 9
    y += 45
write("03-tech-stack.svg", card("Technology stack", "".join(skill_parts), max(190,y+8)))

# 04 — verified GitHub stats
stats = [("PUBLIC REPOS", TOTAL_REPOS), ("STARS", STARS), ("FOLLOWERS", FOLLOWERS), ("CONTRIBUTIONS", CONTRIB)]
parts = ['<text x="34" y="43" class="title">GitHub at a glance</text>']
for i,(label,value) in enumerate(stats):
    x = 40 + i*230
    parts += [f'<rect x="{x}" y="68" width="195" height="82" rx="14" fill="{PANEL}" stroke="#293954"/>',
              f'<text x="{x+18}" y="98" class="small">{label}</text>',
              f'<text x="{x+18}" y="132" class="number">{value:,}</text>']
if not DATA:
    parts.append('<text x="40" y="170" class="muted">Live API stats appear after the workflow runs with repository permissions.</text>')
write("04-github-stats.svg", card("GitHub statistics","".join(parts),190))

# 05 — language distribution based on public repositories only
langs = {}
for repo in REPOS:
    lang = (repo.get("primaryLanguage") or {}).get("name")
    if lang: langs[lang] = langs.get(lang,0)+1
sorted_langs = sorted(langs.items(), key=lambda item:item[1], reverse=True)[:6]
parts = ['<text x="34" y="43" class="title">Languages across public repositories</text>']
if sorted_langs:
    total = sum(v for _,v in sorted_langs) or 1
    x = 36
    palette = [CYAN,PURPLE,GREEN,PINK,"#fbbf24","#60a5fa"]
    for i,(name,count) in enumerate(sorted_langs):
        width = 875*count/total
        parts.append(f'<rect x="{x}" y="75" width="{max(width-3,2)}" height="18" rx="6" fill="{palette[i%len(palette)]}"/>')
        parts.append(f'<text x="{x}" y="123" class="body">{esc(name)} · {count}</text>')
        x += width
else:
    parts.append('<text x="36" y="90" class="body">No language data returned yet.</text>')
    parts.append('<text x="36" y="120" class="muted">This card uses repository language metadata, not guesses or self-reported percentages.</text>')
write("05-top-languages.svg", card("Top languages","".join(parts),160))

# 06 — contribution activity
parts = ['<text x="34" y="43" class="title">Contribution activity</text>',
 f'<text x="36" y="103" class="number">{CONTRIB:,}</text>',
 '<text x="36" y="128" class="muted">contributions in the current GitHub contribution year</text>',
 '<text x="520" y="92" class="body">Consistency over time matters more than a single streak.</text>',
 '<text x="520" y="120" class="muted">Activity data is supplied by GitHub.</text>']
write("06-contribution-streak.svg", card("Contribution activity","".join(parts),165))

# 07 — contribution calendar heatmap (Tetris-like block visualisation)
days = [d for w in WEEKS for d in w.get("contributionDays",[])]
parts = ['<text x="34" y="38" class="title">Contribution grid</text>']
for idx,day in enumerate(days[-364:]):
    col, row = divmod(idx,7)
    x, y = 35+col*12, 57+row*12
    count = day.get("contributionCount",0)
    color = "#172238" if count==0 else ("#164e63" if count<3 else ("#0e7490" if count<6 else "#22d3ee"))
    parts.append(f'<rect x="{x}" y="{y}" width="9" height="9" rx="2" fill="{color}"><title>{esc(day.get("date",""))}: {count} contributions</title></rect>')
if not days:
    parts.append('<text x="36" y="90" class="body">Calendar data will appear after the first successful API refresh.</text>')
write("07-contribution-tetris.svg", card("Contribution grid","".join(parts),165))

# 08 — recent public events via REST API
events = []
if TOKEN:
    try:
        req = urllib.request.Request(f"https://api.github.com/users/{USER}/events/public?per_page=6",
            headers={"Authorization":f"Bearer {TOKEN}","User-Agent":"profile-readme-renderer"})
        with urllib.request.urlopen(req,timeout=15) as response: events = json.loads(response.read())
    except Exception as exc: print(f"Events unavailable: {exc}")
parts = ['<text x="34" y="40" class="title">Recent public activity</text>']
if events:
    for i,event in enumerate(events[:5]):
        repo = event.get("repo",{}).get("name","")
        typ = event.get("type","Activity").replace("Event","")
        parts.append(f'<circle cx="45" cy="{70+i*23}" r="4" fill="{CYAN}"/>')
        parts.append(f'<text x="60" y="{75+i*23}" class="body">{esc(typ)} · {esc(repo[:85])}</text>')
else:
    parts.append('<text x="36" y="88" class="body">Recent public events will be shown when available.</text>')
    parts.append('<text x="36" y="115" class="muted">Private activity is never inferred or exposed.</text>')
write("08-activity-ribbon.svg", card("Recent activity","".join(parts),190))

# 09 — transparent, computed milestones
milestones = [
 ("PUBLIC REPOSITORIES", TOTAL_REPOS, "repository count from GitHub"),
 ("FOLLOWERS", FOLLOWERS, "people following this profile"),
 ("CONTRIBUTIONS", CONTRIB, "contribution calendar total")
]
parts = ['<text x="34" y="42" class="title">Milestones, backed by GitHub data</text>']
for i,(label,value,note) in enumerate(milestones):
    x=38+i*305
    parts += [f'<text x="{x}" y="88" class="number">{value:,}</text>',
              f'<text x="{x}" y="116" class="small">{label}</text>',
              f'<text x="{x}" y="140" class="muted">{note}</text>']
write("09-achievements.svg", card("Milestones","".join(parts),170))

# 10 — trophy-style highlights, no fabricated award badges
parts = ['<text x="34" y="43" class="title">Profile highlights</text>',
 '<text x="38" y="90" class="number">✦</text>',
 '<text x="78" y="88" class="body">Learning by building</text>',
 '<text x="38" y="132" class="number">⌘</text>',
 '<text x="78" y="130" class="body">Frontend and backend development</text>',
 '<text x="530" y="88" class="body">No unverified awards or rankings displayed.</text>',
 '<text x="530" y="116" class="muted">Add verified achievements to the config when ready.</text>']
write("10-trophies.svg", card("Profile highlights","".join(parts),170))

# 11 — featured projects and learning focus
projects = CONFIG.get("featured_repositories", [])
parts = ['<text x="34" y="40" class="title">Projects & current learning</text>']
for i,p in enumerate(projects[:3]):
    y=78+i*43
    url=f'https://github.com/{USER}/{p["repo"]}'
    parts += [f'<text x="38" y="{y}" class="body">{esc(p["name"])}</text>',
              f'<text x="270" y="{y}" class="muted">{esc(p.get("description",""))}</text>',
              f'<text x="890" y="{y}" class="small" text-anchor="end">GITHUB</text>']
if not projects: parts.append('<text x="38" y="90" class="body">Add featured repositories in profile/config.json.</text>')
focus = "  ·  ".join(CONFIG.get("focus",[])[:4])
parts.append(f'<text x="38" y="175" class="muted">Currently exploring: {esc(focus[:115])}</text>')
write("11-projects.svg", card("Projects","".join(parts),205))

# 12 — contact links
parts = ['<text x="34" y="43" class="title">Let's connect</text>']
for i,item in enumerate(CONFIG.get("social",[])):
    x=38+i*300
    parts += [f'<rect x="{x}" y="72" width="260" height="54" rx="13" fill="{PANEL}" stroke="#344563"/>',
              f'<text x="{x+18}" y="105" class="body">{esc(item["label"])}</text>',
              f'<text x="{x+240}" y="105" class="small" text-anchor="end">↗</text>']
parts.append(f'<text x="38" y="158" class="muted">{esc(CONFIG["location"])} · Thanks for visiting my profile.</text>')
write("12-connect.svg", card("Connect","".join(parts),185))

print(f"Rendered 12 SVG cards into {OUT}")
