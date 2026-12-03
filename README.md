# touchstone-ig

Automatic Instagram posting for @touch.stone.atlas.

- `posts.json`: the queue, posted top to bottom, one per day. Optional `"date": "YYYY-MM-DD"` holds a post until that day. Every post needs a `caption`; quotes need a source text in `texts/` (`check` on quote cards, `checks` on anything else).
- `render.py`: turns posts into `out/*.jpg` from `templates/` (1080x1350, dark). Refuses any quote not found word for word in its source text.
- `check.py`: validates the queue (captions, Instagram's limits, quotes).
- `publish.py`: posts the next card via the Instagram API with Instagram Login. Keeps the token encrypted in `token.enc` and refreshes it weekly.
- `.github/workflows/publish.yml`: daily at 21:17 UTC. `render.yml`: renders images whenever the queue changes.
- `config.json`: `"paused": true` stops posting (the token still refreshes).
- `posted.json`: log of what went up.

Secrets: `IG_TOKEN` (from the Meta app dashboard), `TOKEN_KEY` (random, encrypts token.enc), `DISCORD_WEBHOOK` (failure alerts and low-queue notes).
