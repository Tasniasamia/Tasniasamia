#!/usr/bin/env python3
"""Render the animated GitHub profile: SVG cards + README.md.

* Standard library only (Python 3.9+).
* Reads  profile/config.json   (your content)
* Reads  GitHub's API          (real stats; needs GITHUB_TOKEN or PROFILE_TOKEN)
* Caches profile/data/github.json so a failed API call never wipes good data.
* Never invents numbers: with no data and no cache, cards show "-" and say so.

Usage
    python profile/render.py                  # normal run
    python profile/render.py --check          # render, then validate SVG/links
    python profile/render.py --offline        # no network, use cache only
    python profile/render.py --fixture f.json --out /tmp/cards --no-readme   # preview with test data
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "profile"
CONFIG_PATH = PROFILE / "config.json"
CACHE_PATH = PROFILE / "data" / "github.json"

W = 860  # logical card width; cards scale to 100% in the README
UI = "-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"

CYAN, BLUE, VIOLET, PURPLE = "#22d3ee", "#3b82f6", "#8b5cf6", "#c084fc"
INK, SOFT, MUTE = "#f8fafc", "#cbd5e1", "#94a3b8"
LEVELS = ["#111a30", "#0f4c63", "#0e90b3", "#22d3ee", "#a78bfa"]

SKILL_COLORS = {
    "HTML": "#f97316", "CSS": "#38bdf8", "JavaScript": "#facc15", "TypeScript": "#3b82f6",
    "React": "#22d3ee", "Next.js": "#e2e8f0", "Tailwind CSS": "#2dd4bf", "Node.js": "#4ade80",
    "Express": "#cbd5e1", "Go": "#22d3ee", "Prisma": "#a78bfa", "Socket.IO": "#e2e8f0",
    "PostgreSQL": "#60a5fa", "MongoDB": "#4ade80", "MySQL": "#38bdf8", "Redis": "#f87171",
    "Docker": "#38bdf8", "Docker Compose": "#38bdf8", "Nginx": "#4ade80", "Vercel": "#e2e8f0",
    "Render": "#c084fc", "C++": "#f472b6", "Git": "#fb923c", "GitHub": "#e2e8f0", "Postman": "#fb923c", "Puppeteer": "#4ade80",
}
FALLBACK_COLORS = [CYAN, VIOLET, BLUE, PURPLE, "#2dd4bf"]
LANG_COLORS = ["#22d3ee", "#8b5cf6", "#3b82f6", "#c084fc", "#2dd4bf", "#f472b6", "#fbbf24"]

BASE_CSS = """
.ui{font-family:%UI%}.mo{font-family:%MONO%}
.eb{font:700 12px %MONO%;letter-spacing:.16em;fill:#67e8f9}
.h{font:800 28px %UI%;fill:#f8fafc}
.p{font:400 17px %UI%;fill:#cbd5e1}
.s{font:400 14.5px %UI%;fill:#94a3b8}
.k{font:600 14.5px %UI%;fill:#e2e8f0}
.m{font:500 13px %MONO%;fill:#94a3b8}
.static{display:none}
@keyframes drift{0%{transform:translate(0,0)}100%{transform:translate(46px,26px)}}
@keyframes drift2{0%{transform:translate(0,0)}100%{transform:translate(-52px,-18px)}}
@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-9px)}}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes pulse{0%{transform:scale(.6);opacity:.7}100%{transform:scale(2.6);opacity:0}}
@keyframes blink{0%,49%{opacity:1}50%,100%{opacity:0}}
@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@keyframes sweep{0%{transform:translateX(-300px)}100%{transform:translateX(1200px)}}
@keyframes glow{0%,100%{opacity:.15}50%{opacity:.65}}
@keyframes drop{0%{transform:translateY(-80px);opacity:0}4%{opacity:1}10%{transform:translateY(0)}88%{transform:translateY(0);opacity:1}96%{opacity:0;transform:translateY(0)}100%{opacity:0;transform:translateY(-80px)}}
@keyframes wave{to{transform:translateX(-860px)}}
.drift{animation:drift 16s ease-in-out infinite alternate}
.drift2{animation:drift2 19s ease-in-out infinite alternate}
.bob{animation:bob 6s ease-in-out infinite}
.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2.2s ease-out infinite}
.blink{animation:blink 1.05s steps(1) infinite}
.rise{animation:rise .7s ease-out both}
.grow{transform-origin:0 0;animation:grow 1.2s cubic-bezier(.2,.8,.2,1) both}
.sweep{animation:sweep 7s linear infinite}
.glow{animation:glow 3.2s ease-in-out infinite}
.blk{animation:drop 14s cubic-bezier(.22,.9,.3,1) infinite both}
.wv1{animation:wave 14s linear infinite}.wv2{animation:wave 22s linear infinite}.wv3{animation:wave 34s linear infinite}
@media (prefers-reduced-motion:reduce){
 *{animation:none!important}
 .anim{display:none}.static{display:block}
}
""".replace("%UI%", UI).replace("%MONO%", MONO)


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def esc(v) -> str:
    return html.escape(str(v), quote=True)


def tw(text: str, size: float, mono: bool = False) -> float:
    """Conservative text width estimate (px)."""
    return len(text) * size * (0.6 if mono else 0.585)


def wrap(text: str, size: float, maxw: float, mono: bool = False) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if tw(trial, size, mono) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def clip(text: str, n: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def T(x, y, s, cls="p", extra="") -> str:
    return f'<text x="{x}" y="{y}" class="{cls}" {extra}>{esc(s)}</text>'


def fmt_int(n) -> str:
    return f"{int(n):,}"


def frame(title: str, desc: str, h: int, body: str, css: str = "", w: int = W, orbs: bool = True) -> str:
    orb = ""
    if orbs:
        orb = f"""<g filter="url(#bl)" opacity=".36"><circle class="drift" cx="{w*0.82:.0f}" cy="{h*0.25:.0f}" r="110" fill="{VIOLET}"/><circle class="drift2" cx="{w*0.12:.0f}" cy="{h*0.9:.0f}" r="120" fill="{BLUE}"/><circle class="drift" cx="{w*0.52:.0f}" cy="{h*1.0:.0f}" r="80" fill="{CYAN}" opacity=".6"/></g>"""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="t d"><title id="t">{esc(title)}</title><desc id="d">{esc(desc)}</desc>
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#060a16"/><stop offset=".55" stop-color="#0b1330"/><stop offset="1" stop-color="#0a0f26"/></linearGradient>
<linearGradient id="ac" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CYAN}"/><stop offset=".38" stop-color="{BLUE}"/><stop offset=".7" stop-color="{VIOLET}"/><stop offset="1" stop-color="#f472b6"/></linearGradient>
<linearGradient id="pg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".11"/><stop offset="1" stop-color="#fff" stop-opacity=".02"/></linearGradient>
<filter id="ds" x="-10%" y="-10%" width="120%" height="135%"><feDropShadow dx="0" dy="7" stdDeviation="7" flood-color="#000" flood-opacity=".55"/></filter>
<linearGradient id="edge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{CYAN}" stop-opacity=".55"/><stop offset=".5" stop-color="#334155" stop-opacity=".5"/><stop offset="1" stop-color="{VIOLET}" stop-opacity=".6"/></linearGradient>
<linearGradient id="sheen" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".07"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<pattern id="gr" width="28" height="28" patternUnits="userSpaceOnUse"><path d="M28 0H0V28" fill="none" stroke="#64748b" stroke-opacity=".16"/></pattern>
<radialGradient id="fade" cx=".5" cy=".45" r=".75"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#000"/></radialGradient>
<mask id="gm"><rect width="{w}" height="{h}" fill="url(#fade)"/></mask>
<filter id="bl" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="42"/></filter>
<filter id="sm" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3"/></filter>
<clipPath id="card"><rect width="{w}" height="{h}" rx="22"/></clipPath>
</defs>
<style>{BASE_CSS}{css}</style>
<g clip-path="url(#card)">
<rect width="{w}" height="{h}" fill="url(#bg)"/>
{orb}
<rect width="{w}" height="{h}" fill="url(#gr)" mask="url(#gm)"/>
<rect class="sweep" x="0" y="0" width="260" height="{h}" fill="url(#sheen)" transform="skewX(-18)"/>
<rect width="{w}" height="3" fill="url(#ac)"/>
{body}
</g>
<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="22" fill="none" stroke="url(#edge)"/>
</svg>
"""


def head(num: str, label: str, title: str, y0: int = 46) -> str:
    return T(36, y0, f"{num} / {label}", "eb") + T(36, y0 + 38, title, "h")


def panel(x, y, w, h, r=16, fill=".045", stroke="#94a3b8", so=".2") -> str:
    """Glass panel with depth: gradient face, drop shadow, top highlight."""
    return (f'<g filter="url(#ds)"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="url(#pg)" stroke="{stroke}" stroke-opacity="{so}"/></g>'
            f'<path d="M{x+r} {y+1.2}H{x+w-r}" stroke="#fff" stroke-opacity=".38" stroke-width="1.4" stroke-linecap="round"/>'
            f'<rect x="{x+1}" y="{y+h-3}" width="{w-2}" height="2" rx="1" fill="#000" fill-opacity=".25"/>')


def cube(cx, cy, s, top, left, right, delay=0) -> str:
    k = s * 0.866
    pts = lambda *p: " ".join(f"{a:.1f},{b:.1f}" for a, b in p)
    return (f'<g class="bob" style="animation-delay:{delay}s"><g filter="url(#ds)">'
            f'<polygon points="{pts((cx,cy-s),(cx+k,cy-s/2),(cx,cy),(cx-k,cy-s/2))}" fill="{top}"/>'
            f'<polygon points="{pts((cx-k,cy-s/2),(cx,cy),(cx,cy+s),(cx-k,cy+s/2))}" fill="{left}"/>'
            f'<polygon points="{pts((cx+k,cy-s/2),(cx,cy),(cx,cy+s),(cx+k,cy+s/2))}" fill="{right}"/>'
            f'<polyline points="{pts((cx-k,cy-s/2),(cx,cy-s),(cx+k,cy-s/2))}" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width="1"/></g></g>')


CUBES = {"cyan": ("#67e8f9", "#0e9fc0", "#0b6f93"), "violet": ("#c4b5fd", "#7c4ddb", "#4c2a9c"), "pink": ("#f9a8d4", "#d9468f", "#97266a"), "blue": ("#93c5fd", "#3b7ae0", "#2751a8")}


def cubes(*items) -> str:
    return "".join(cube(x, y, sz, *CUBES[c], delay=d) for x, y, sz, c, d in items)


def timeline(points: list[tuple[float, float]], total: float) -> tuple[str, str]:
    """(keyTimes, values) strings for a SMIL animation from (seconds, value) points."""
    pts = sorted(points)
    if pts[0][0] > 0:
        pts.insert(0, (0, pts[0][1]))
    if pts[-1][0] < total:
        pts.append((total, pts[-1][1]))
    kt, vs, last = [], [], -1.0
    for t, v in pts:
        t = max(t, last + 0.0005) if t <= last else t
        kt.append(f"{min(t / total, 1):.4f}")
        vs.append(f"{v:g}" if isinstance(v, (int, float)) else str(v))
        last = t
    kt[-1] = "1"
    return ";".join(kt), ";".join(vs)


def smil(attr: str, points, total: float) -> str:
    kt, vs = timeline(points, total)
    return f'<animate attributeName="{attr}" dur="{total}s" repeatCount="indefinite" keyTimes="{kt}" values="{vs}"/>'


# ----------------------------------------------------------------------------
# data layer
# ----------------------------------------------------------------------------
def http_json(url: str, token: str | None, payload: dict | None = None):
    headers = {"User-Agent": "profile-readme-renderer", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())


REPO_Q = """query($login:String!,$after:String){user(login:$login){createdAt followers{totalCount}
repositories(privacy:PUBLIC,ownerAffiliations:OWNER,first:100,after:$after,orderBy:{field:PUSHED_AT,direction:DESC}){
totalCount pageInfo{hasNextPage endCursor}
nodes{name isFork stargazerCount description homepageUrl pushedAt primaryLanguage{name}
languages(first:8,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}"""
CAL_Q = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{totalContributions
weeks{contributionDays{date contributionCount}}}}}}"""


def fetch_repos(user: str, token: str):
    after, nodes, meta = None, [], {}
    for _ in range(6):
        res = http_json("https://api.github.com/graphql", token, {"query": REPO_Q, "variables": {"login": user, "after": after}})
        u = (res.get("data") or {}).get("user")
        if not u:
            raise RuntimeError(f"GraphQL returned no user: {res.get('errors')}")
        repos = u["repositories"]
        nodes += repos["nodes"]
        meta = {"created": u["createdAt"][:10], "followers": u["followers"]["totalCount"], "public_repos": repos["totalCount"]}
        if not repos["pageInfo"]["hasNextPage"]:
            break
        after = repos["pageInfo"]["endCursor"]
    langs: dict[str, int] = {}
    for n in nodes:
        if n["isFork"]:
            continue
        for e in n["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    meta["stars"] = sum(n["stargazerCount"] for n in nodes)
    return {
        "user": meta,
        "languages": sorted(langs.items(), key=lambda kv: -kv[1]),
        "repos": {n["name"]: {"stars": n["stargazerCount"], "language": (n["primaryLanguage"] or {}).get("name"),
                              "homepage": n["homepageUrl"] or "", "description": n["description"] or ""} for n in nodes},
    }


def fetch_calendar(user: str, token: str):
    res = http_json("https://api.github.com/graphql", token, {"query": CAL_Q, "variables": {"login": user}})
    cal = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [[d["date"], d["contributionCount"]] for w in cal["weeks"] for d in w["contributionDays"]]
    return {"total": cal["totalContributions"], "days": days}


def simplify_events(raw: list[dict]) -> list[dict]:
    out: list[dict] = []
    for ev in raw:
        t, p, repo = ev.get("type"), ev.get("payload", {}), ev.get("repo", {}).get("name", "")
        day = (ev.get("created_at") or "")[:10]
        item = None
        if t == "PushEvent":
            commits = p.get("commits") or []
            n = p.get("size") or len(commits) or 1
            msg = commits[-1]["message"].splitlines()[0] if commits else ""
            item = {"kind": "push", "title": f"Pushed {n} commit{'s' if n != 1 else ''}", "detail": msg or ("to " + p.get("ref", "").replace("refs/heads/", "")), "n": n}
        elif t == "CreateEvent":
            rt = p.get("ref_type", "repository")
            item = {"kind": "create", "title": "Created repository" if rt == "repository" else f"Created {rt}", "detail": p.get("ref") or ""}
        elif t == "PullRequestEvent":
            pr = p.get("pull_request", {})
            act = "Merged" if pr.get("merged") else (p.get("action") or "Updated").capitalize()
            item = {"kind": "pr", "title": f"{act} pull request", "detail": pr.get("title", "")}
        elif t == "IssuesEvent":
            item = {"kind": "issue", "title": f"{(p.get('action') or 'updated').capitalize()} issue", "detail": p.get("issue", {}).get("title", "")}
        elif t == "IssueCommentEvent":
            item = {"kind": "issue", "title": "Commented on a thread", "detail": p.get("issue", {}).get("title", "")}
        elif t == "PullRequestReviewEvent":
            item = {"kind": "pr", "title": "Reviewed pull request", "detail": p.get("pull_request", {}).get("title", "")}
        elif t == "ReleaseEvent":
            item = {"kind": "create", "title": "Published a release", "detail": p.get("release", {}).get("tag_name", "")}
        elif t == "WatchEvent":
            item = {"kind": "star", "title": "Starred a repository", "detail": ""}
        elif t == "ForkEvent":
            item = {"kind": "fork", "title": "Forked a repository", "detail": ""}
        if not item:
            continue
        item.update({"repo": repo, "date": day})
        prev = out[-1] if out else None
        if prev and item["kind"] == "push" and prev["kind"] == "push" and prev["repo"] == repo and prev["date"] == day:
            prev["n"] += item["n"]
            prev["title"] = f"Pushed {prev['n']} commits"
            continue
        out.append(item)
    return out[:6]


def fetch_events(user: str, token: str | None):
    raw = http_json(f"https://api.github.com/users/{user}/events/public?per_page=40", token)
    return simplify_events(raw)


def load_cache() -> dict:
    try:
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_data(cfg: dict, args) -> dict:
    if args.fixture:
        return json.loads(Path(args.fixture).read_text(encoding="utf-8"))
    data = load_cache()
    if args.offline:
        return data
    user = cfg["username"]
    token = os.getenv("PROFILE_TOKEN") or os.getenv("GITHUB_TOKEN")
    changed = False
    for name, fn, needs_token in (("repos", fetch_repos, True), ("calendar", fetch_calendar, True), ("events", fetch_events, False)):
        if needs_token and not token:
            print(f"[data] {name}: no token, using cache")
            continue
        try:
            res = fn(user, token)
            if name == "repos":
                data.update(res)
            else:
                data[name] = res
            changed = True
            print(f"[data] {name}: ok")
        except Exception as exc:  # graceful: keep previous cache for this section
            print(f"[data] {name}: failed ({exc}); keeping cached value", file=sys.stderr)
    if changed:
        data["updated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return data


# ----------------------------------------------------------------------------
# cards
# ----------------------------------------------------------------------------
def card_hero(cfg: dict, data: dict) -> tuple[str, str]:
    h = 440
    total = 18.0
    rows = cfg["terminal"][:3]
    # terminal geometry
    tx, ty, tw_, th = 36, 282, 788, 40 + len(rows) * 30 + 14
    cw = 9.0  # mono 15px char width
    anim, static, cursor_pts_x, cursor_pts_o = "", "", [], []
    clips = ""
    for i, row in enumerate(rows):
        y = ty + 58 + i * 30
        s0 = 1.0 + i * 3.7
        cmd, out = row["cmd"], row["out"]
        cx, ox = tx + 52, tx + 52 + 17 * cw  # outputs share a column
        cmd_d, out_d = max(0.5, len(cmd) * 0.07), max(0.6, len(out) * 0.04)
        s_out = s0 + cmd_d + 0.35
        e_out = s_out + out_d
        hold_end = total - 1.2
        # prompt
        anim += (f'<text x="{tx+24}" y="{y}" font-family="{MONO}" font-size="15" font-weight="700" fill="{CYAN}" opacity="0">$'
                 + smil("opacity", [(s0 - 0.05, 0), (s0, 1), (hold_end, 1), (hold_end + 0.2, 0)], total) + "</text>")
        for kind, x, s, e, txt, fill in (("c", cx, s0, s0 + cmd_d, cmd, "#e2e8f0"), ("o", ox, s_out, e_out, out, "#a5b4fc")):
            n = len(txt)
            cid = f"t{i}{kind}"
            wfull = n * cw
            clips += (f'<clipPath id="{cid}"><rect x="{x}" y="{y-17}" width="0" height="24">'
                      + smil("width", [(s, 0), (e, wfull), (hold_end, wfull), (hold_end + 0.2, 0)], total) + "</rect></clipPath>")
            anim += (f'<text x="{x}" y="{y}" font-family="{MONO}" font-size="15" fill="{fill}" clip-path="url(#{cid})" '
                     f'textLength="{wfull:.0f}" lengthAdjust="spacingAndGlyphs">{esc(txt)}</text>')
            static += (f'<text x="{x}" y="{y}" font-family="{MONO}" font-size="15" fill="{fill}" '
                       f'textLength="{wfull:.0f}" lengthAdjust="spacingAndGlyphs">{esc(txt)}</text>')
        static += f'<text x="{tx+24}" y="{y}" font-family="{MONO}" font-size="15" font-weight="700" fill="{CYAN}">$</text>'
        cursor_pts_x += [(s0, cx), (s0 + cmd_d, cx + len(cmd) * cw), (s0 + cmd_d + 0.01, ox), (e_out, ox + len(out) * cw)]
        nxt = 1.0 + (i + 1) * 3.7 - 0.02 if i < len(rows) - 1 else hold_end + 0.2
        cursor_pts_o += [(s0 - 0.02, 0), (s0, 1), (nxt, 1), (nxt + 0.01, 0)]
    cy = [ty + 58 + i * 30 - 15 for i in range(len(rows))]
    # cursor moves per row: build y animation
    y_pts = []
    for i in range(len(rows)):
        s0 = 1.0 + i * 3.7
        y_pts += [(s0 - 0.01, cy[i]), (s0 + 3.6, cy[i])]
    cursor = (f'<g class="anim"><g><rect y="{cy[0]}" width="9" height="19" rx="1.5" fill="{CYAN}" opacity="0">'
              + smil("x", cursor_pts_x, total) + smil("y", y_pts, total) + smil("opacity", cursor_pts_o, total)
              + "</rect></g></g>")
    terminal = (panel(tx, ty, tw_, th, 14, ".05", "#94a3b8", ".25")
                + f'<path d="M{tx} {ty+34}V{ty+14}a14 14 0 0 1 14-14H{tx+tw_-14}a14 14 0 0 1 14 14V{ty+34}Z" fill="#fff" fill-opacity=".05"/>'
                + f'<circle cx="{tx+22}" cy="{ty+17}" r="5.5" fill="#f87171"/><circle cx="{tx+42}" cy="{ty+17}" r="5.5" fill="#fbbf24"/><circle cx="{tx+62}" cy="{ty+17}" r="5.5" fill="#4ade80"/>'
                + f'<text x="{tx+tw_/2}" y="{ty+22}" text-anchor="middle" class="m">~/{esc(cfg["username"].lower())} — zsh</text>'
                + f"<defs>{clips}</defs><g class=\"anim\">{anim}</g><g class=\"static\">{static}</g>{cursor}")
    floaters = cubes((792, 120, 24, "cyan", 0), (706, 262, 15, "pink", -2), (812, 210, 17, "violet", -4), (650, 70, 12, "blue", -1))
    rings = (f'<g transform="translate(722 170)" opacity=".5"><circle r="62" fill="none" stroke="url(#ac)" stroke-width="1.2" stroke-dasharray="3 9" style="animation:spin 40s linear infinite"/>'
             f'<circle r="38" fill="none" stroke="{CYAN}" stroke-opacity=".5" stroke-dasharray="1 7" style="animation:spin 26s linear infinite reverse"/></g>')
    status = cfg.get("status", "")
    pill_w = tw(status, 13, True) + 46
    body = (
        rings + floaters
        + f'<rect x="36" y="30" width="{pill_w:.0f}" height="32" rx="16" fill="#fff" fill-opacity=".05" stroke="#4ade80" stroke-opacity=".35"/>'
        + '<circle cx="56" cy="46" r="4" fill="#4ade80"/><circle class="pulse" cx="56" cy="46" r="4" fill="#4ade80"/>'
        + T(70, 51, status, "m", 'fill="#bbf7d0" style="fill:#bbf7d0"')
        + T(38, 112, "HI, I'M", "eb")
        + "".join(f'<text x="{34+i*.7:.1f}" y="{180+i*1.1:.1f}" font-family="{UI}" font-weight="800" font-size="68" letter-spacing="-1.5" fill="{c}">{esc(cfg["display_name"])}</text>' for i, c in zip(range(8, 0, -1), ["#150f3d", "#1a1248", "#201656", "#271a66", "#2e2077", "#352687", "#3d2c98", "#4632a8"]))
        + f'<text x="34" y="180" font-family="{UI}" font-weight="800" font-size="68" letter-spacing="-1.5" fill="url(#ac)" stroke="#fff" stroke-opacity=".35" stroke-width=".8">{esc(cfg["display_name"])}</text>'
        + T(38, 218, cfg["headline"], "h", 'style="font-size:22px;font-weight:600;fill:#e2e8f0"')
        + T(38, 248, cfg["tagline"], "p")
        + f'<g transform="translate(662 28)"><path d="M0 8a6 6 0 1 1 12 0c0 4.5-6 10-6 10S0 12.5 0 8z" fill="none" stroke="{CYAN}" stroke-width="1.6" transform="translate(0 3)"/><circle cx="6" cy="11" r="2" fill="{CYAN}"/></g>'
        + T(682, 50, cfg["location"], "m", 'style="fill:#cbd5e1"').replace('class="m"', 'class="m" text-anchor="start"')
        + terminal
    )
    return "01-hero.svg", frame(f"{cfg['display_name']} – {cfg['headline']}",
                                f"Animated profile header for {cfg['display_name']}, based in {cfg['location']}, with a terminal-style introduction.", h, body)


def card_about(cfg: dict, data: dict) -> tuple[str, str]:
    lines = wrap(cfg["about"], 17, 520)
    y = 134
    paras = "".join(T(36, y + i * 28, ln, "p") for i, ln in enumerate(lines))
    top = y + len(lines) * 28
    tiles = cfg["about_tiles"][:4]
    icons = [
        f'<path d="M-7-4l-5 4 5 4M7-4l5 4-5 4M2-9l-4 18" fill="none" stroke="{CYAN}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
        f'<circle r="8" fill="none" stroke="{VIOLET}" stroke-width="2"/><path d="M0-4v4l3 2" fill="none" stroke="{VIOLET}" stroke-width="2" stroke-linecap="round"/>',
        f'<path d="M-9 5l6-12 5 8 4-5 5 9z" fill="none" stroke="{BLUE}" stroke-width="2" stroke-linejoin="round"/>',
        f'<path d="M-8 8V-8l16 7-16 7" fill="none" stroke="{PURPLE}" stroke-width="2" stroke-linejoin="round"/>',
    ]
    gx0, gy0, tw_, th = 36, top + 34, 386, 84
    cells = ""
    for i, t in enumerate(tiles):
        x, yy = gx0 + (i % 2) * (tw_ + 16), gy0 + (i // 2) * (th + 16)
        tl = wrap(t["text"], 14.5, tw_ - 84)
        cells += (f'<g class="rise" style="animation-delay:{.15*i:.2f}s">' + panel(x, yy, tw_, th)
                  + f'<g transform="translate({x+38} {yy+th/2})">{icons[i % 4]}</g>'
                  + T(x + 72, yy + 30, t["label"].upper(), "eb", 'style="font-size:11px"')
                  + "".join(T(x + 72, yy + 54 + j * 19, ln, "k", 'style="font-weight:500;fill:#cbd5e1"') for j, ln in enumerate(tl[:2]))
                  + "</g>")
    h = gy0 + 2 * th + 16 + 34
    side = (f'<g transform="translate(700 140)" opacity=".9"><circle r="86" fill="none" stroke="url(#ac)" stroke-opacity=".5" stroke-dasharray="2 10" style="animation:spin 50s linear infinite"/>'
            f'<circle r="54" fill="#fff" fill-opacity=".04" stroke="{CYAN}" stroke-opacity=".4"/>'
            f'<text y="9" text-anchor="middle" font-family="{MONO}" font-size="26" font-weight="700" fill="url(#ac)">&lt;/&gt;</text></g>')
    side += cubes((596, 206, 18, "violet", -1), (800, 214, 22, "cyan", -3), (748, 70, 13, "pink", -2))
    body = head("01", "ABOUT", "Building things that work, and knowing why") + paras + side + cells
    return "02-about.svg", frame("About me", cfg["about"], h, body)


def chips(items: list[str], x0: float, y0: float, maxx: float, delay0: float = 0) -> tuple[str, float]:
    svg, x, y, i = "", x0, y0, 0
    for name in items:
        w = tw(name, 14.5) + 40
        if x + w > maxx:
            x, y = x0, y + 40
        c = SKILL_COLORS.get(name, FALLBACK_COLORS[i % len(FALLBACK_COLORS)])
        svg += (f'<g class="rise" style="animation-delay:{delay0 + i*0.05:.2f}s">'
                f'<rect x="{x:.0f}" y="{y}" width="{w:.0f}" height="30" rx="15" fill="url(#pg)" stroke="{c}" stroke-opacity=".5"/><rect x="{x+3:.0f}" y="{y+2}" width="{w-6:.0f}" height="12" rx="6" fill="#fff" fill-opacity=".07"/><rect x="{x+8:.0f}" y="{y+28}" width="{w-16:.0f}" height="2" rx="1" fill="{c}" fill-opacity=".55"/>'
                f'<circle cx="{x+16:.0f}" cy="{y+15}" r="4" fill="{c}"/>'
                f'<text x="{x+28:.0f}" y="{y+20}" class="k">{esc(name)}</text></g>')
        x += w + 10
        i += 1
    return svg, y + 30


def card_stack(cfg: dict, data: dict) -> tuple[str, str]:
    body = head("02", "TECH STACK", "The tools I reach for")
    y = 112
    for gi, (cat, items) in enumerate(cfg["skills"].items()):
        ch, bottom = chips(items, 250, y, 826, gi * 0.25)
        rowh = bottom - y
        body += (f'<line x1="36" x2="824" y1="{y-16}" y2="{y-16}" stroke="#94a3b8" stroke-opacity=".14"/>'
                 + T(36, y + 12, cat, "k", 'style="font-size:16px;font-weight:700;fill:#f1f5f9"')
                 + T(36, y + 32, f"{len(items):02d} tools", "m") + ch)
        y = bottom + 34
    h = y - 4
    return "03-stack.svg", frame("Technology stack", "Skills grouped into frontend, backend, databases, DevOps and tools: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in cfg["skills"].items()), h, body)


def stat_tile(x, y, w, label, value, sub="") -> str:
    shown = "–" if value is None else fmt_int(value)
    return (panel(x, y, w, 100) + f'<rect x="{x+18}" y="{y+18}" width="26" height="3" rx="1.5" fill="url(#ac)"/>'
            + f'<text x="{x+18}" y="{y+62}" font-family="{UI}" font-weight="800" font-size="38" fill="{INK if value is not None else "#475569"}">{shown}</text>'
            + T(x + 18, y + 86, label, "eb", 'style="font-size:11px"'))


def card_stats(cfg: dict, data: dict) -> tuple[str, str]:
    u, cal = data.get("user"), data.get("calendar")
    vals = [("PUBLIC REPOS", u and u.get("public_repos")), ("TOTAL STARS", u and u.get("stars")),
            ("FOLLOWERS", u and u.get("followers")), ("CONTRIBUTIONS · 1Y", cal and cal.get("total"))]
    gap, tilew = 14, (788 - 3 * 14) / 4
    body = head("03", "GITHUB STATS", "Real numbers, straight from GitHub")
    for i, (label, v) in enumerate(vals):
        body += f'<g class="rise" style="animation-delay:{i*.12:.2f}s">{stat_tile(36 + i*(tilew+gap), 106, tilew, label, v)}</g>'
    langs = data.get("languages") or []
    body += panel(36, 226, 788, 176)
    body += T(58, 258, "MOST-USED LANGUAGES", "eb")
    if langs:
        total = sum(b for _, b in langs)
        top = [kv for kv in langs[:6] if kv[1] / total >= 0.015]
        other = total - sum(b for _, b in top)
        segs = top + ([("Other", other)] if other > 0 else [])
        x, bar = 58, ""
        for i, (name, b) in enumerate(segs):
            wseg = 744 * b / total
            col = LANG_COLORS[i % len(LANG_COLORS)] if name != "Other" else "#475569"
            bar += f'<rect x="{x:.1f}" y="274" width="{max(wseg-2,2):.1f}" height="12" rx="4" fill="{col}"/>'
            x += wseg
        body += f'<g class="grow" style="transform-origin:58px 0">{bar}</g>'
        cols = 4
        for i, (name, b) in enumerate(segs):
            cx, cy = 58 + (i % cols) * 188, 318 + (i // cols) * 28
            col = LANG_COLORS[i % len(LANG_COLORS)] if name != "Other" else "#475569"
            body += (f'<circle cx="{cx+5}" cy="{cy-5}" r="5" fill="{col}"/>' + T(cx + 18, cy, name, "k")
                     + T(cx + 166, cy, f"{100*b/total:.0f}%", "m", 'text-anchor="end" style="font-size:12px"'))
        note = "By code size across public, non-fork repositories."
    else:
        body += f'<rect x="58" y="274" width="744" height="12" rx="6" fill="#1e293b"/>'
        body += T(58, 322, "Language breakdown appears after the first successful workflow run.", "s")
        note = "No data yet: nothing is estimated or made up."
    upd = data.get("updated")
    body += T(58, 386, note + (f"  Updated {upd}." if upd else ""), "m", 'style="font-size:12px"')
    return "04-stats.svg", frame("GitHub statistics", "Public repositories, stars, followers, yearly contributions and most-used languages for " + cfg["username"], 426, body)


def level_for(n: int, mx: int) -> int:
    if n <= 0:
        return 0
    r = n / mx
    return 1 if r <= .25 else 2 if r <= .5 else 3 if r <= .75 else 4


def streaks(days: list[list]) -> tuple[int, int]:
    longest = cur = 0
    for _, n in days:
        cur = cur + 1 if n > 0 else 0
        longest = max(longest, cur)
    tail = 0
    seq = days[:]
    if seq and seq[-1][1] == 0:
        seq = seq[:-1]  # today may not be over yet
    for _, n in reversed(seq):
        if n > 0:
            tail += 1
        else:
            break
    return tail, longest


def card_contrib(cfg: dict, data: dict) -> tuple[str, str]:
    cal = data.get("calendar")
    h = 372
    body = head("04", "CONTRIBUTION MAP", "A year of blocks, one per day")
    body += '<defs><rect id="sh" width="12" height="12" rx="3" y="1.5" fill="#000" fill-opacity=".45"/><g id="bv"><rect x="1" y="1" width="10" height="4" rx="2" fill="#fff" fill-opacity=".34"/><rect y="9" width="12" height="3" rx="1.5" fill="#000" fill-opacity=".22"/></g></defs>'
    x0, y0, pitch, size = 36, 148, 15, 12
    days = (cal or {}).get("days") or []
    cells, months, glow = "", "", ""
    if days:
        first = dt.date.fromisoformat(days[0][0])
        off = (first.weekday() + 1) % 7  # Sunday = 0
        mx = max(n for _, n in days) or 1
        last_m = None
        for idx, (d, n) in enumerate(days):
            col, row = (idx + off) // 7, (idx + off) % 7
            x, y = x0 + col * pitch, y0 + row * pitch
            date = dt.date.fromisoformat(d)
            if row == 0 and date.month != last_m and col < 51:
                months += T(x, y0 - 10, date.strftime("%b"), "m", 'style="font-size:11px"')
                last_m = date.month
            lv = level_for(n, mx)
            tip = f"<title>{d}: {n} contribution{'s' if n != 1 else ''}</title>"
            if lv == 0:
                cells += f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="3" fill="{LEVELS[0]}" stroke="#fff" stroke-opacity=".04">{tip}</rect>'
            else:
                delay = col * 0.055 + (6 - row) * 0.045
                halo = (f'<rect class="glow" x="{x-1}" y="{y-1}" width="{size+2}" height="{size+2}" rx="4" fill="{LEVELS[4]}" filter="url(#sm)" style="animation-delay:{(col%7)*.4:.1f}s"/>' if lv == 4 else "")
                cells += (f'<g class="blk" style="animation-delay:{delay:.2f}s">{halo}<use href="#sh" x="{x}" y="{y}"/>'
                          f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="3" fill="{LEVELS[lv]}">{tip}</rect><use href="#bv" x="{x}" y="{y}"/></g>')
        active = sum(1 for _, n in days if n)
        cur, longest = streaks(days)
        best = max(days, key=lambda d: d[1])
        stats = [("TOTAL · 1Y", fmt_int(cal["total"])), ("ACTIVE DAYS", fmt_int(active)), ("LONGEST STREAK", f"{longest} d"),
                 ("CURRENT STREAK", f"{cur} d"), ("BEST DAY", f"{best[1]}")]
    else:
        for col in range(53):
            for row in range(7):
                cells += f'<rect x="{x0+col*pitch}" y="{y0+row*pitch}" width="{size}" height="{size}" rx="3" fill="{LEVELS[0]}" stroke="#fff" stroke-opacity=".04"/>'
        body += T(36, 296, "Contribution data appears after the first successful workflow run. Nothing is estimated.", "s")
        stats = []
    # legend
    lg = "".join(f'<rect x="{630+i*18}" y="26" width="12" height="12" rx="3" fill="{c}"/>' for i, c in enumerate(LEVELS))
    body += T(594, 36, "Less", "m", 'style="font-size:11px"') + lg + T(728, 36, "More", "m", 'style="font-size:11px"')
    body += months + cells
    sw = 788 / max(len(stats), 1)
    for i, (lab, val) in enumerate(stats):
        x = 36 + i * sw
        body += (f'<line x1="{x}" x2="{x}" y1="280" y2="338" stroke="url(#ac)" stroke-opacity=".7" stroke-width="2"/>'
                 + f'<text x="{x+14}" y="312" font-family="{UI}" font-weight="800" font-size="28" fill="{INK}">{esc(val)}</text>'
                 + T(x + 14, 334, lab, "eb", 'style="font-size:10.5px"'))
    desc = f"Contribution calendar for the last year with {cal['total']} public contributions." if days else "Contribution calendar placeholder; data loads on the next workflow run."
    return "05-contributions.svg", frame("Contribution map", desc, h, body)


ICON = {  # kind -> color
    "push": CYAN, "create": "#4ade80", "pr": VIOLET, "issue": "#fbbf24", "star": "#fde047", "fork": BLUE,
}


def merge_events(events: list[dict]) -> list[dict]:
    """Merge same-day pushes to one repo, newest first, max 6."""
    merged: dict[tuple, dict] = {}
    for e in events:
        key = (e["kind"], e["repo"], e.get("date")) if e["kind"] == "push" else id(e)
        if key in merged:
            m = merged[key]
            m["n"] = m.get("n", 1) + e.get("n", 1)
            m["title"] = f"Pushed {m['n']} commits"
        else:
            merged[key] = dict(e)
    return sorted(merged.values(), key=lambda e: e.get("date", ""), reverse=True)[:6]


def card_activity(cfg: dict, data: dict) -> tuple[str, str]:
    events = merge_events(data.get("events") or [])
    body = head("05", "RECENT ACTIVITY", "What I have been shipping lately")
    y0, rowh = 120, 58
    if events:
        n = len(events)
        body += f'<line x1="48" x2="48" y1="{y0}" y2="{y0+(n-1)*rowh}" stroke="url(#ac)" stroke-width="2" stroke-opacity=".7"/>'
        for i, e in enumerate(events):
            y = y0 + i * rowh
            c = ICON.get(e["kind"], CYAN)
            dot = f'<circle cx="48" cy="{y}" r="6" fill="{c}"/>'
            if i == 0:
                dot += f'<circle class="pulse" cx="48" cy="{y}" r="6" fill="{c}"/>'
            repo = e["repo"].split("/", 1)[-1]
            date = dt.date.fromisoformat(e["date"]).strftime("%b %d") if e.get("date") else ""
            detail = clip(e.get("detail", ""), 70)
            body += (f'<g class="rise" style="animation-delay:{i*.12:.2f}s">{dot}'
                     + T(76, y - 2, e["title"], "k", 'style="font-size:16px;font-weight:700;fill:#f1f5f9"')
                     + T(310, y - 2, clip(repo, 38), "m", f'style="fill:{c}"')
                     + (T(76, y + 20, detail, "s") if detail else "")
                     + T(824, y - 2, date, "m", 'text-anchor="end"') + "</g>")
        h = y0 + (n - 1) * rowh + 52
    else:
        for i in range(3):
            body += f'<circle cx="48" cy="{y0+i*rowh}" r="6" fill="#1e293b"/><rect x="76" y="{y0+i*rowh-10}" width="{360-i*60}" height="10" rx="5" fill="#1e293b"/>'
        body += T(76, y0 + 3 * rowh + 6, "Public activity appears after the next workflow run. Nothing is invented.", "s")
        h = y0 + 3 * rowh + 40
    return "06-activity.svg", frame("Recent GitHub activity", "Timeline of recent public GitHub events: " + "; ".join(f"{e['title']} {e['repo']}" for e in events) if events else "Timeline of recent public GitHub events; loads on the next workflow run.", h, body)


def project_cards(cfg: dict, data: dict) -> list[tuple[str, str, dict]]:
    out = []
    repos = data.get("repos") or {}
    for i, p in enumerate(cfg["featured_projects"]):
        meta = repos.get(p["repo"], {})
        w, pad = 424, 24
        desc = p.get("description") or meta.get("description") or ""
        dl = wrap(desc, 15, w - 2 * pad)[:3]
        pl = wrap(p.get("problem", ""), 14.5, w - 2 * pad - 14)[:3]
        y = 88
        body = (f'<text x="{pad}" y="40" class="eb">{i+1:02d} / PROJECT</text>'
                + f'<text x="{pad}" y="70" font-family="{UI}" font-weight="800" font-size="22" fill="{INK}">{esc(p["name"])}</text>'
                + f'<g transform="translate({w-pad-18} 50)"><path d="M0 14L14 0M5 0h9v9" fill="none" stroke="{CYAN}" stroke-width="2" stroke-linecap="round"/></g>')
        y = 98
        for ln in dl:
            body += T(pad, y, ln, "p", 'style="font-size:15px"')
            y += 22
        y += 10
        body += f'<rect x="{pad}" y="{y-6}" width="3" height="{len(pl)*20+6}" rx="1.5" fill="url(#ac)"/>'
        body += T(pad + 14, y + 8, "SOLVES", "eb", 'style="font-size:10px;fill:#a5b4fc"')
        y += 28
        for ln in pl:
            body += T(pad + 14, y, ln, "s")
            y += 20
        y += 12
        cx, cy = pad, y
        for j, t in enumerate(p["stack"][:6]):
            cwid = tw(t, 13) + 34
            if cx + cwid > w - pad:
                cx, cy = pad, cy + 32
            c = SKILL_COLORS.get(t, FALLBACK_COLORS[j % 5])
            body += (f'<rect x="{cx:.0f}" y="{cy}" width="{cwid:.0f}" height="24" rx="12" fill="url(#pg)" stroke="{c}" stroke-opacity=".5"/><rect x="{cx+3:.0f}" y="{cy+2}" width="{cwid-6:.0f}" height="9" rx="4.5" fill="#fff" fill-opacity=".07"/><rect x="{cx+7:.0f}" y="{cy+22}" width="{cwid-14:.0f}" height="2" rx="1" fill="{c}" fill-opacity=".55"/>'
                     f'<circle cx="{cx+12:.0f}" cy="{cy+12}" r="3.5" fill="{c}"/><text x="{cx+22:.0f}" y="{cy+17}" font-family="{UI}" font-size="13" font-weight="600" fill="#e2e8f0">{esc(t)}</text>')
            cx += cwid + 8
        y = cy + 24 + 24
        foot = f"{cfg['username']}/{p['repo']}"
        body += f'<line x1="{pad}" x2="{w-pad}" y1="{y-8}" y2="{y-8}" stroke="#94a3b8" stroke-opacity=".16"/>'
        body += T(pad, y + 14, clip(foot, 40), "m", 'style="font-size:12px"')
        if meta.get("stars") is not None and "stars" in meta:
            body += T(w - pad, y + 14, f"★ {meta['stars']}", "m", 'text-anchor="end" style="font-size:12px;fill:#fde047"')
        if p.get("demo"):
            body += T(w - pad - 60, y + 14, "live demo ↗", "m", 'text-anchor="end" style="font-size:12px;fill:#4ade80"')
        h = y + 36
        out.append((f"project-{i+1}.svg", frame(p["name"], f"{p['name']}: {desc} {p.get('problem','')} Stack: {', '.join(p['stack'])}.", h, body, w=w, orbs=False), p))
    # equalise heights so the grid lines up
    hs = [int(s.split('viewBox="0 0 424 ')[1].split('"')[0]) for _, s, _ in out]
    target = max(hs) if hs else 0
    res = []
    for (name, s, p), hh in zip(out, hs):
        if hh != target:
            s = s.replace(f'viewBox="0 0 424 {hh}"', f'viewBox="0 0 424 {target}"').replace(f'height="{hh}"', f'height="{target}"', 1)
            s = s.replace(f'<rect width="424" height="{hh}"', f'<rect width="424" height="{target}"').replace(f'height="{hh-1}"', f'height="{target-1}"')
            s = s.replace(f'<clipPath id="card"><rect width="424" height="{hh}"', f'<clipPath id="card"><rect width="424" height="{target}"')
        res.append((name, s, p))
    return res


def card_journey(cfg: dict, data: dict) -> tuple[str, str]:
    j = cfg["journey"]
    body = head("07", "JOURNEY", "Where I am, where I am heading")
    ly = 150
    body += f'<line x1="70" x2="790" y1="{ly}" y2="{ly}" stroke="url(#ac)" stroke-width="2" stroke-opacity=".55" stroke-dasharray="2 8"/>'
    body += f'<circle r="5" cy="{ly}" fill="#fff" filter="url(#sm)" style="animation:sweep2 9s ease-in-out infinite"/><style>@keyframes sweep2{{0%{{transform:translateX(70px)}}100%{{transform:translateX(790px)}}}}</style>'
    cols = [("NOW", j["now"], "#4ade80", 36), ("NEXT", j["next"], CYAN, 312), ("LONG-TERM", [j["goal"]], PURPLE, 588)]
    maxy = 0
    for i, (lab, items, c, x) in enumerate(cols):
        cxn = x + 34
        body += (f'<circle cx="{cxn}" cy="{ly}" r="9" fill="#0b1330" stroke="{c}" stroke-width="2"/><circle cx="{cxn}" cy="{ly}" r="4" fill="{c}"/>'
                 + (f'<circle class="pulse" cx="{cxn}" cy="{ly}" r="9" fill="{c}"/>' if i == 0 else "")
                 + T(x, ly + 38, lab, "eb", f'style="fill:{c}"'))
        yy = ly + 62
        for it in items:
            for k, ln in enumerate(wrap(it, 15.5, 236)):
                body += T(x + (0 if k else 0), yy, ("› " if k == 0 and len(items) > 1 else "") + ln, "p", 'style="font-size:15.5px"')
                yy += 22
            yy += 4
        maxy = max(maxy, yy)
    y2 = max(maxy, 300) + 16
    # principles
    body += panel(36, y2, 380, 170) + T(58, y2 + 30, "PRINCIPLES", "eb")
    for i, pr in enumerate(j["principles"][:4]):
        x, yy = 58 + (i % 2) * 172, y2 + 52 + (i // 2) * 52
        body += (f'<rect x="{x}" y="{yy}" width="160" height="40" rx="12" fill="#fff" fill-opacity=".05" stroke="{VIOLET}" stroke-opacity=".35"/>'
                 + f'<path d="M{x+14} {yy+21}l4 4 8-9" fill="none" stroke="{VIOLET}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
                 + T(x + 36, yy + 25, pr, "k", 'style="font-size:13.5px"'))
    # milestones
    body += panel(432, y2, 392, 170) + T(454, y2 + 30, "VERIFIED IN MY REPOSITORIES", "eb")
    for i, m in enumerate(j["milestones"][:3]):
        yy = y2 + 58 + i * 36
        lines = wrap(m["text"], 13.5, 300)
        body += (f'<circle cx="462" cy="{yy-4}" r="8" fill="#4ade80" fill-opacity=".15"/><path d="M458 {yy-4}l3 3 6-6" fill="none" stroke="#4ade80" stroke-width="2" stroke-linecap="round"/>'
                 + T(482, yy, clip(m["text"], 44), "k", 'style="font-size:13.5px;font-weight:500"')
                 + T(482, yy + 15, m["repo"], "m", 'style="font-size:11.5px;fill:#67e8f9"'))
    u = data.get("user")
    h = y2 + 170 + 56
    if u and u.get("created"):
        body += T(36, h - 22, f"On GitHub since {u['created'][:4]}  ·  {fmt_int(u['public_repos'])} public repositories", "m")
    else:
        h -= 14
    return "07-journey.svg", frame("Developer journey", "Roadmap from current learning (" + ", ".join(j["now"]) + ") to the long-term goal: " + j["goal"], h, body)


def card_connect(cfg: dict, data: dict) -> tuple[str, str]:
    body = (T(36, 50, "08 / CONNECT", "eb")
            + f'<text x="34" y="104" font-family="{UI}" font-weight="800" font-size="40" fill="url(#ac)">Let\'s build something useful.</text>'
            + T(36, 140, "Happy to talk about web development, backend systems and Go.", "p"))
    body += cubes((780, 70, 22, "cyan", 0), (822, 124, 16, "pink", -2), (726, 130, 13, "violet", -1))
    return "08-connect.svg", frame("Connect with me", "Links to GitHub, LinkedIn and other professional profiles.", 176, body)


def link_button(link: dict, i: int) -> tuple[str, str]:
    w, h = 252, 72
    handle = link.get("handle") or link["url"].split("//")[-1]
    body = (f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="18" fill="#0b1330" stroke="url(#ac)" stroke-width="1.5"/>'
            + f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="18" fill="url(#sheen)" opacity=".6"/>'
            + f'<circle cx="38" cy="{h/2}" r="18" fill="#fff" fill-opacity=".06" stroke="{CYAN}" stroke-opacity=".5"/>'
            + f'<text x="38" y="{h/2+6}" text-anchor="middle" font-family="{UI}" font-weight="800" font-size="16" fill="{CYAN}">{esc(link["label"][0])}</text>'
            + T(70, 31, link["label"], "k", 'style="font-size:17px;font-weight:700;fill:#f8fafc"')
            + T(70, 52, clip(handle, 24), "m", 'style="font-size:12.5px"')
            + f'<g transform="translate({w-40} {h/2-7})"><path d="M0 14L14 0M5 0h9v9" fill="none" stroke="{CYAN}" stroke-width="2" stroke-linecap="round"/></g>')
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="t"><title id="t">{esc(link['label'])}: {esc(handle)}</title>
<defs><linearGradient id="ac" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CYAN}"/><stop offset=".5" stop-color="{VIOLET}"/><stop offset="1" stop-color="{PURPLE}"/></linearGradient>
<linearGradient id="sheen" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".07"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
<style>{BASE_CSS}</style>{body}</svg>
"""
    return f"link-{i+1}-{link['label'].lower().replace(' ', '-')}.svg", svg


def divider() -> tuple[str, str]:
    body = (f'<line x1="40" x2="820" y1="14" y2="14" stroke="url(#ac)" stroke-opacity=".5"/>'
            f'<rect x="-120" y="12" width="120" height="4" rx="2" fill="url(#ac)" class="sweep" style="animation-duration:6s" filter="url(#sm)"/>'
            f'<rect x="{W/2-5}" y="9" width="10" height="10" rx="2" transform="rotate(45 {W/2} 14)" fill="#0b1330" stroke="{CYAN}"/>')
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} 28" width="{W}" height="28" role="presentation" aria-hidden="true"><defs>
<linearGradient id="ac"><stop offset="0" stop-color="{CYAN}"/><stop offset="1" stop-color="{PURPLE}"/></linearGradient>
<filter id="sm" x="-50%" y="-300%" width="200%" height="700%"><feGaussianBlur stdDeviation="2"/></filter></defs><style>{BASE_CSS}</style>
<clipPath id="c"><rect x="40" width="780" height="28"/></clipPath><g clip-path="url(#c)">{body}</g></svg>
"""
    return "divider.svg", svg


def footer(cfg: dict, data: dict) -> tuple[str, str]:
    h = 130
    def wavepath(amp, off, period):
        pts = f"M0 {h}"
        pts_top = []
        for x in range(0, W * 2 + 1, 20):
            import math
            pts_top.append(f"L{x} {h-40-amp*math.sin((x+off)/period*2*math.pi):.1f}")
        return pts + "".join(pts_top) + f"L{W*2} {h}Z"
    body = (f'<g class="wv3" opacity=".5"><path d="{wavepath(14,0,430)}" fill="{VIOLET}" fill-opacity=".16"/></g>'
            f'<g class="wv2" opacity=".7"><path d="{wavepath(11,120,430)}" fill="{BLUE}" fill-opacity=".16"/></g>'
            f'<g class="wv1"><path d="{wavepath(8,260,430)}" fill="{CYAN}" fill-opacity=".14"/></g>')
    upd = data.get("updated")
    txt = "Thanks for stopping by." + (f"  ·  stats refreshed {upd}" if upd else "")
    body += T(W / 2, 40, txt, "m", 'text-anchor="middle" style="font-size:13px;fill:#cbd5e1"')
    return "09-footer.svg", frame("Footer", txt, h, body, orbs=False)


# ----------------------------------------------------------------------------
# README
# ----------------------------------------------------------------------------
def build_readme(cfg: dict, data: dict, projects, buttons) -> str:
    U = cfg["username"]
    base = "profile/cards"
    def img(name, alt, w="100%"):
        return f'<img src="{base}/{name}" width="{w}" alt="{esc(alt)}" />'
    div = img("divider.svg", "", "100%").replace('alt=""', 'alt="" role="presentation"')
    p = []
    p.append("<!-- AUTO-GENERATED by profile/render.py from profile/config.json. Edit the config, not this file. -->")
    p.append('<div align="center">\n')
    p.append(img("01-hero.svg", f"{cfg['display_name']}: {cfg['headline']}. {cfg['tagline']} Based in {cfg['location']}."))
    p.append(div)
    p.append(img("02-about.svg", "About me: " + cfg["about"]))
    p.append(div)
    p.append(img("03-stack.svg", "Technology stack. " + " ".join(f"{k}: {', '.join(v)}." for k, v in cfg["skills"].items())))
    p.append(div)
    stats_alt = "GitHub statistics for " + U
    u, cal = data.get("user"), data.get("calendar")
    if u:
        stats_alt += f": {u['public_repos']} public repositories, {u['stars']} stars, {u['followers']} followers"
        if cal:
            stats_alt += f", {cal['total']} contributions in the last year"
    p.append(img("04-stats.svg", stats_alt + "."))
    p.append(img("05-contributions.svg", "Contribution calendar for the last year; each block is one day, brighter means more contributions."))
    p.append(div)
    ev = data.get("events") or []
    p.append(img("06-activity.svg", "Recent public activity: " + ("; ".join(f"{e['title']} in {e['repo']}" for e in ev) if ev else "updates daily.")))
    p.append(div)
    p.append('<h2 align="center">Featured projects</h2>')
    pr_imgs = [f'<a href="https://github.com/{U}/{pj["repo"]}"><img src="{base}/{name}" width="49%" alt="{esc(pj["name"] + ": " + (pj.get("description") or "") + " " + pj.get("problem", ""))}" /></a>'
               for name, _, pj in projects]
    p.append("\n".join(pr_imgs))
    links = " · ".join(
        f'<a href="https://github.com/{U}/{pj["repo"]}">{esc(pj["name"])}</a>' + (f' (<a href="{esc(pj["demo"])}">live demo</a>)' if pj.get("demo") else "")
        for _, _, pj in projects)
    p.append(f"<sub>Source: {links}</sub>")
    p.append(div)
    p.append(img("07-journey.svg", "Developer journey. Now: " + ", ".join(cfg["journey"]["now"]) + ". Long-term: " + cfg["journey"]["goal"]))
    p.append(div)
    p.append(img("08-connect.svg", "Let's build something useful. Links below."))
    p.append("\n".join(f'<a href="{esc(l["url"])}"><img src="{base}/{fn}" height="64" alt="{esc(l["label"])}: {esc(l.get("handle", l["url"]))}" /></a>' for fn, l in buttons))
    p.append(img("09-footer.svg", "Footer wave animation"))
    p.append("\n</div>")
    return "\n\n".join(p) + "\n"


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------
def validate(out_dir: Path, readme: Path | None) -> int:
    bad = 0
    for f in sorted(out_dir.glob("*.svg")):
        try:
            root = ET.parse(f).getroot()
            if not root.tag.endswith("svg"):
                raise ValueError("root is not <svg>")
            raw = f.read_text(encoding="utf-8")
            for banned in ("<script", "<foreignObject", "href=\"http", "xlink:href=\"http", "onload="):
                if banned in raw:
                    raise ValueError(f"forbidden content: {banned}")
            if f.stat().st_size > 120_000:
                raise ValueError(f"too large ({f.stat().st_size} bytes)")
        except Exception as exc:
            print(f"[check] INVALID {f.name}: {exc}", file=sys.stderr)
            bad += 1
    if readme and readme.exists():
        import re
        txt = readme.read_text(encoding="utf-8")
        for rel in re.findall(r'src="([^"]+)"', txt):
            if not (ROOT / rel).exists():
                print(f"[check] README references missing file {rel}", file=sys.stderr)
                bad += 1
    print(f"[check] {'OK' if not bad else str(bad) + ' problem(s)'}")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--fixture")
    ap.add_argument("--out")
    ap.add_argument("--no-readme", action="store_true")
    args = ap.parse_args()

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    out = Path(args.out) if args.out else PROFILE / "cards"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.svg"):
        old.unlink()
    data = get_data(cfg, args)

    files: list[tuple[str, str]] = [card_hero(cfg, data), card_about(cfg, data), card_stack(cfg, data), card_stats(cfg, data),
                                    card_contrib(cfg, data), card_activity(cfg, data), card_journey(cfg, data), card_connect(cfg, data),
                                    footer(cfg, data), divider()]
    projects = project_cards(cfg, data)
    files += [(n, s) for n, s, _ in projects]
    buttons = []
    for i, link in enumerate(cfg["links"]):
        fn, svg = link_button(link, i)
        files.append((fn, svg))
        buttons.append((fn, link))
    for name, svg in files:
        (out / name).write_text(svg, encoding="utf-8")
    print(f"[render] wrote {len(files)} SVG files to {out}")

    readme = None
    if not args.no_readme:
        readme = ROOT / "README.md"
        readme.write_text(build_readme(cfg, data, projects, buttons), encoding="utf-8")
        print("[render] wrote README.md")
    return validate(out, readme) if args.check else 0


if __name__ == "__main__":
    sys.exit(main())
