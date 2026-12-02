# Profile generator

`README.md` at the repo root and everything in `profile/cards/` are **generated**. Edit the config, not the output.

```
profile/
  config.json      your content (name, bio, skills, projects, links)
  render.py        renderer, standard library only
  data/github.json cached GitHub data, written by the workflow
  cards/*.svg      generated animated cards
```

## Update your profile

1. Edit `profile/config.json`.
2. Run `python profile/render.py --check` (or push, and the workflow does it).

| I want to... | Change |
| --- | --- |
| Change bio, headline, status, terminal lines | `about`, `headline`, `status`, `terminal` |
| Add or remove skills | `skills` (five groups; unknown names get a neutral colour, known ones are in `SKILL_COLORS` in `render.py`) |
| Add a project | append to `featured_projects` (`repo` must exist under your account; `demo` is optional) |
| Add a portfolio or other link | append to `links`: `{"label": "Portfolio", "url": "https://...", "handle": "your-domain"}` |

## Real data only

The renderer asks GitHub for repositories, stars, followers, languages (by code size), the contribution calendar and public events. Rules:

- No token or API failure: the last good `profile/data/github.json` is used.
- No cache either: cards show placeholders and say so. Nothing is estimated.
- Contribution counts from the default `GITHUB_TOKEN` cover public activity. For private-contribution totals, add a read-only fine-grained token as the repository secret `PROFILE_TOKEN`.

## Workflow

`.github/workflows/update-profile.yml` runs daily, on manual dispatch, and when `config.json`, `render.py` or the workflow changes. It has `contents: write` only, uses the built-in token, and cannot trigger itself (bot commits with `GITHUB_TOKEN` do not start new runs, and generated files are outside the push filter). To run it now: Actions tab, "Update profile", "Run workflow".

## Local commands

```bash
python profile/render.py --check      # fetch (if token set), render, validate SVGs and README links
python profile/render.py --offline    # cache only, no network
python profile/render.py --fixture data.json --out /tmp/cards --no-readme   # preview with test data
```

## How the cards work (and their limits)

- GitHub shows SVGs through `<img>`, so CSS and SMIL animation run, but **links inside an SVG are not clickable**. Project cards and link buttons are therefore wrapped in Markdown/HTML anchors in `README.md`.
- Animation: CSS keyframes (glow, drift, pulse, falling contribution blocks) and SMIL (terminal typing). With `prefers-reduced-motion`, animation stops and the terminal shows its final text.
- Cards are 860 px wide and scale to the README width. They are crisp on desktop; on narrow phones the text scales down with them.
- Text inside SVGs cannot be selected, so every image carries descriptive `alt` text generated from the same data.
- Each file stays under 120 KB (the check enforces it), and no SVG loads external fonts, images or scripts.
