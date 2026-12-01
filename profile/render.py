#!/usr/bin/env python3
"""Render the profile's visual cards. Standard-library only; live stats are optional."""
import html, json, os, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CFG=json.loads((ROOT/"profile/config.json").read_text())
OUT=ROOT/"profile/cards"; OUT.mkdir(parents=True,exist_ok=True)
USER=CFG["username"]; TOKEN=os.getenv("GITHUB_TOKEN") or os.getenv("PROFILE_TOKEN")
def esc(v): return html.escape(str(v),quote=True)
def api():
 if not TOKEN:return {}
 q='query($login:String!){user(login:$login){repositories(privacy:PUBLIC,first:100,ownerAffiliations:OWNER){totalCount nodes{stargazerCount primaryLanguage{name}}} followers{totalCount} contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{contributionCount}}}}}}'
 req=urllib.request.Request("https://api.github.com/graphql",data=json.dumps({"query":q,"variables":{"login":USER}}).encode(),headers={"Authorization":"Bearer "+TOKEN,"Content-Type":"application/json","User-Agent":"profile-readme"})
 try:
  with urllib.request.urlopen(req,timeout=15) as r:return json.loads(r.read()).get("data",{}).get("user") or {}
 except Exception as e: print("GitHub API fallback:",e); return {}
DATA=api(); REPOS=DATA.get("repositories",{}).get("nodes",[])
TOTAL=DATA.get("repositories",{}).get("totalCount",0); STARS=sum(x.get("stargazerCount",0) for x in REPOS)
FOLLOWERS=DATA.get("followers",{}).get("totalCount",0)
CAL=DATA.get("contributionsCollection",{}).get("contributionCalendar",{})
CONTRIB=CAL.get("totalContributions",0); DAYS=[d for w in CAL.get("weeks",[]) for d in w.get("contributionDays",[])]
def svg(title,body,h=210):
 return f"""<svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 1000 {h}" role="img"><title>{esc(title)}</title><defs>
 <linearGradient id="bg"><stop stop-color="#0b1020"/><stop offset="1" stop-color="#18223b"/></linearGradient><linearGradient id="a"><stop stop-color="#22d3ee"/><stop offset="1" stop-color="#c084fc"/></linearGradient><pattern id="g" width="30" height="30" patternUnits="userSpaceOnUse"><path d="M30 0H0V30" fill="none" stroke="#64748b" stroke-opacity=".12"/></pattern>
 <style>.t{{font:700 27px 'Segoe UI';fill:#f1f5f9}}.b{{font:500 16px 'Segoe UI';fill:#dbeafe}}.m{{font:400 13px 'Segoe UI';fill:#94a3b8}}.e{{font:700 11px 'Segoe UI';letter-spacing:2px;fill:#67e8f9}}@media(prefers-reduced-motion:reduce){{.motion{{animation:none!important}}}}</style></defs>
 <rect x="1" y="1" width="998" height="{h-2}" rx="23" fill="url(#bg)" stroke="#334155"/><rect x="1" y="1" width="998" height="{h-2}" rx="23" fill="url(#g)"/><rect x="2" y="2" width="996" height="3" rx="2" fill="url(#a)"/>{body}</svg>"""
def t(x,y,s,c="b"): return f'<text x="{x}" y="{y}" class="{c}">{esc(s)}</text>'
def save(name,title,body,h=210):(OUT/name).write_text(svg(title,body,h),encoding="utf-8")
# Header
save("01-header.svg","Tasnia Sharin",f'<circle cx="870" cy="100" r="100" fill="#818cf8" opacity=".09"><animate attributeName="r" values="85;120;85" dur="8s" repeatCount="indefinite"/></circle>{t(54,54,"HELLO, I'M","e")}{t(50,112,CFG["display_name"],"t")}{t(54,151,CFG["headline"].upper(),"e")}{t(54,184,"I build useful web experiences and explore the systems behind them.","m")}{t(54,216,CFG["location"].upper()+"  ·  OPEN TO COLLABORATION","e")}',245)
# About
save("02-about.svg","About me",t(38,44,"01 / THE PERSON BEHIND THE CODE","e")+t(38,82,"A little about me","t")+f'<rect x="38" y="101" width="900" height="58" rx="16" fill="#17243d" stroke="#334155"/>'+t(58,126,CFG["about"][:100])+t(58,148,"Curious about clean APIs, data flow, and reliable systems.","m")+t(38,195,"CURRENT FOCUS","e")+t(270,195,"Go backend  ·  System design  ·  AWS  ·  SaaS"),220)
# Skills
parts=t(38,44,"02 / TOOLS I WORK WITH","e")+t(38,82,"My development toolkit","t")
y=120
for group,items in CFG["skills"].items():
 parts+=t(40,y,group.upper(),"e")+t(240,y,"  ·  ".join(items),"b"); y+=43
save("03-tech-stack.svg","Technology stack",parts,y+25)
# Stats
parts=t(38,44,"03 / LIVE FROM GITHUB","e")+t(38,82,"The numbers, not the noise","t")
for i,(label,val) in enumerate([("PUBLIC REPOS",TOTAL),("STARS EARNED",STARS),("FOLLOWERS",FOLLOWERS),("CONTRIBUTIONS",CONTRIB)]):
 x=38+i*238; parts+=f'<rect x="{x}" y="104" width="218" height="78" rx="16" fill="#111c31" stroke="#334155"/>'+t(x+18,132,label,"e")+t(x+18,166,str(val),"t")
save("04-github-stats.svg","GitHub statistics",parts+ t(40,207,"Live values populate when the workflow has API access.","m"),230)
# Languages
langs={}
for r in REPOS:
 n=(r.get("primaryLanguage") or {}).get("name")
 if n:langs[n]=langs.get(n,0)+1
parts=t(38,44,"04 / REPOSITORY LANGUAGE DATA","e")+t(38,84,"Languages I build with","t")
if langs:
 total=sum(langs.values()); x=38
 for i,(name,count) in enumerate(sorted(langs.items(),key=lambda z:-z[1])[:7]):
  w=920*count/total; color=["#22d3ee","#a78bfa","#86efac","#f9a8d4","#fbbf24"][i%5]
  parts+=f'<rect x="{x}" y="112" width="{max(2,w-3)}" height="14" rx="5" fill="{color}"/>'+t(x,153,f"{name} · {count}","b"); x+=w
else:parts+=t(38,130,"Language breakdown appears after GitHub API refresh.","b")+t(38,160,"No invented percentages; data comes from public repositories.","m")
save("05-top-languages.svg","Top languages",parts,190)
# Contributions
save("06-contribution-streak.svg","Contribution activity",t(38,44,"05 / SHOWING UP","e")+t(38,84,"Consistency over streaks","t")+f'<rect x="38" y="108" width="270" height="68" rx="15" fill="#111c31" stroke="#334155"/>'+t(58,135,"CONTRIBUTIONS THIS YEAR","e")+t(58,164,str(CONTRIB),"t")+t(355,135,"A healthy developer journey is more than a streak counter.")+t(355,161,"This metric comes directly from GitHub's contribution calendar.","m"),210)
# Contribution calendar grid
parts=t(38,42,"06 / THE CONTRIBUTION MAP","e")+t(38,66,"A year of small steps","t")
for i,d in enumerate(DAYS[-364:]):
 x=40+(i//7)*13; y=82+(i%7)*13; n=d.get("contributionCount",0)
 c="#1e293b" if n==0 else "#164e63" if n<3 else "#0e7490" if n<6 else "#22d3ee"
 parts+=f'<rect x="{x}" y="{y}" width="9" height="9" rx="2" fill="{c}"><title>{esc(d.get("date",""))}: {n} contributions</title></rect>'
if not DAYS:parts+=t(38,120,"Live contribution calendar appears after API refresh.","b")
save("07-contribution-tetris.svg","Contribution calendar",parts,205)
# Recent activity
events=[]
if TOKEN:
 try:
  req=urllib.request.Request(f"https://api.github.com/users/{USER}/events/public?per_page=5",headers={"Authorization":"Bearer "+TOKEN,"User-Agent":"profile-readme"})
  with urllib.request.urlopen(req,timeout=15) as r:events=json.loads(r.read())
 except Exception as e:print("Events unavailable:",e)
parts=t(38,44,"07 / RECENT MOVEMENT","e")+t(38,84,"What I've been up to","t")
if events:
 for i,v in enumerate(events[:5]):
  y=116+i*24; parts+=f'<circle cx="60" cy="{y-5}" r="4" fill="#22d3ee"/>'+t(82,y,v.get("type","Activity").replace("Event","")+" · "+v.get("repo",{}).get("name","")[:75])
else:
 for i,s in enumerate(["Building and improving web applications","Exploring backend architecture with Go","Learning system design and cloud fundamentals"]):parts+=f'<circle cx="60" cy="{116+i*29-5}" r="4" fill="#22d3ee"/>'+t(82,116+i*29,s)
save("08-activity-ribbon.svg","Recent activity",parts,215)
# Milestones
parts=t(38,44,"08 / MILESTONES","e")+t(38,84,"Progress worth tracking","t")
for i,s in enumerate(["Build projects that solve real problems","Understand systems beyond the UI","Keep learning in public","Ship, review, improve, repeat"]):
 x=38+(i%2)*470; y=105+(i//2)*53; parts+=f'<rect x="{x}" y="{y}" width="440" height="42" rx="12" fill="#111c31" stroke="#334155"/>'+t(x+20,y+27,"✦  "+s)
save("09-achievements.svg","Milestones",parts,225)
# Mindset
parts=t(38,44,"09 / ENGINEERING MINDSET","e")+t(38,84,"The kind of developer I'm becoming","t")
for i,s in enumerate(["Curious by default","Practical over flashy","Reliable over rushed","Always improving"]):
 x=38+i*238; parts+=f'<rect x="{x}" y="112" width="218" height="58" rx="14" fill="#111c31" stroke="#334155"/>'+t(x+16,147,"✦ "+s)
save("10-trophies.svg","Engineering mindset",parts+t(38,199,"Awards and rankings only appear when verified.","m"),220)
# Projects
parts=t(38,44,"10 / SELECTED WORK","e")+t(38,84,"Projects & direction","t")
for i,p in enumerate(CFG.get("featured_repositories",[])[:2]):
 x=38+i*470; parts+=f'<a href="https://github.com/{USER}/{esc(p["repo"])}"><rect x="{x}" y="105" width="440" height="74" rx="15" fill="#111c31" stroke="#334155"/></a>'+t(x+20,134,p["name"].upper(),"e")+t(x+20,159,p.get("description",""))
parts+=t(38,207,"Explore my GitHub repositories for source code and implementation details.","m")
save("11-projects.svg","Projects",parts,230)
# Contact
parts=t(38,44,"11 / SAY HELLO","e")+t(38,84,"Let's build something useful","t")
for i,p in enumerate(CFG.get("social",[])):
 x=38+i*290; parts+=f'<a href="{esc(p["url"])}"><rect x="{x}" y="108" width="260" height="55" rx="15" fill="#14233b" stroke="#3b82f6"/><text x="{x+22}" y="142" class="b">{esc(p["label"])} ↗</text></a>'
parts+=t(38,195,CFG["location"]+" · Thanks for stopping by.","m")
save("12-connect.svg","Connect",parts,220)
print("Rendered 12 redesigned SVG cards.")
