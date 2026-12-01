# Profile renderer

This folder contains the profile configuration, renderer, and generated SVG cards.

- `config.json`: edit your bio, skill groups, featured repositories, focus areas, and social links.
- `render.py`: standard-library Python renderer; fetches public GitHub statistics through GraphQL when a token is available.
- `cards/`: generated SVG assets embedded in the root profile README.

The renderer is deliberately conservative: it does not invent language percentages, streak counts, competitive-programming ratings, or awards. If API access is unavailable, it still generates fallback cards.
