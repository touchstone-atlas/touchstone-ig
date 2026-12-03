# touchstone-ig

Automatic Instagram posting for @touch.stone.atlas.

- `posts.json`: the queue, posted top to bottom, one per day. Optional `"date": "YYYY-MM-DD"` holds a post until that day. Every post needs a `caption`; quotes need a source text in `texts/` (`check` on quote cards, `checks` on anything else).
- `render.py`: turns posts into `out/*.jpg` from `templates/` (1080x1350, dark). Refuses any quote not found word for word in its source text.
- `check.py`: validates the queue (captions, Instagram's limits, quotes).
- `publish.py`: posts the next card via Meta's Instagram API. Works with a unified-login token (EAA..., graph.facebook.com, never expires, needs `ig_user_id` in config.json) or an older Instagram-login token (IGAA..., refreshed weekly). Keeps the token encrypted in `token.enc` and checks it works on every run, even paused.
- `.github/workflows/publish.yml`: daily at 21:17 UTC. `render.yml`: renders images whenever the queue changes.
- `config.json`: `"paused": true` stops posting (the token is still checked); `ig_user_id` is the Instagram account's ID.
- `posted.json`: log of what went up.

Secrets: `IG_TOKEN` (from the Meta app dashboard, unified login), `TOKEN_KEY` (random, encrypts token.enc), `DISCORD_WEBHOOK` (failure alerts and low-queue notes).
