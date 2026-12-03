"""Post the next queued card to Instagram. Run once a day by .github/workflows/publish.yml.

Env: IG_TOKEN (token from Meta), TOKEN_KEY (encrypts token.enc), IMAGE_BASE (public URL of out/),
     IG_API (overrides the API host, for tests), DRY_RUN=1 to stop before posting, TODAY=YYYY-MM-DD for tests.
Two kinds of token work:
  - Unified login (starts EAA, apps made since late Oct 2026): graph.facebook.com, set to never expire, needs
    "ig_user_id" in config.json. Not refreshable through the API.
  - Instagram login (starts IGAA, older apps): graph.instagram.com, 60 days, refreshed here every 7 days.
The token lives encrypted in token.enc. Every run, even paused, checks the token still works.
"""
import json, os, sys, time, hashlib, subprocess, datetime, pathlib, urllib.request, urllib.parse, urllib.error
from render import image_names, ROOT

VERSION = 'v27.0'
API = API_ROOT = ''   # set in main() from the token kind
def set_api(kind):
    global API, API_ROOT
    host = os.environ.get('IG_API') or ('https://graph.facebook.com' if kind == 'unified' else 'https://graph.instagram.com')
    API_ROOT = host.rstrip('/'); API = f'{API_ROOT}/{VERSION}'
kind_of = lambda tok: 'unified' if tok.startswith('EAA') else 'iglogin'
TODAY = os.environ.get('TODAY') or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
POSTED, TOKEN_FILE, CONFIG, ERR = ROOT / 'posted.json', ROOT / 'token.enc', ROOT / 'config.json', ROOT / 'last-error.txt'
WAIT, TRIES = float(os.environ.get('POLL_SECONDS', 15)), 20          # container polling: every 15 s, up to 5 min


class Fail(Exception): pass


def call(method, url, params):
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url + ('?' + data.decode() if method == 'GET' else ''), data=None if method == 'GET' else data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors='replace')
        raise Fail(f'{method} {url.replace(API_ROOT, "")} -> HTTP {e.code}: {body[:500]}')


# ---- token ---------------------------------------------------------------
def openssl(args, data):
    r = subprocess.run(['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-a', '-A', '-pass', 'env:TOKEN_KEY'] + args,
                       input=data, capture_output=True)
    if r.returncode: raise Fail('token.enc could not be read: TOKEN_KEY wrong or file damaged')
    return r.stdout

def load_token():
    seed = os.environ.get('IG_TOKEN', '').strip()
    seed_hash = hashlib.sha256(seed.encode()).hexdigest() if seed else ''
    stored = json.loads(openssl(['-d'], TOKEN_FILE.read_bytes())) if TOKEN_FILE.exists() else None
    if stored and (not seed or stored.get('seed') == seed_hash): return stored
    if not seed: raise Fail('no Instagram token: add the IG_TOKEN secret')
    return {'token': seed, 'refreshed': TODAY, 'seed': seed_hash}     # new or replaced seed token wins

def save_token(t):
    TOKEN_FILE.write_bytes(openssl([], json.dumps(t).encode()))

def maybe_refresh(t):
    """Instagram-login tokens: refresh weekly (good for 60 days from each refresh). Unified tokens: nothing to do."""
    if kind_of(t['token']) == 'unified': return t, None
    if (datetime.date.fromisoformat(TODAY) - datetime.date.fromisoformat(t['refreshed'])).days < 7: return t, None
    try:
        r = call('GET', f'{API_ROOT}/refresh_access_token', {'grant_type': 'ig_refresh_token', 'access_token': t['token']})
        return dict(t, token=r['access_token'], refreshed=TODAY), None
    except Fail as e:
        age = (datetime.date.fromisoformat(TODAY) - datetime.date.fromisoformat(t['refreshed'])).days
        return t, f'Token refresh failed ({age} days since last refresh; it dies at 60): {e}'


# ---- posting -------------------------------------------------------------
def wait_url(url):
    for _ in range(12):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method='HEAD'), timeout=30) as r:
                if r.status == 200: return
        except urllib.error.URLError: pass
        time.sleep(10)
    raise Fail(f'image not reachable at {url}')

def wait_container(cid, tok):
    for _ in range(TRIES):
        s = call('GET', f'{API}/{cid}', {'fields': 'status_code', 'access_token': tok}).get('status_code')
        if s in ('FINISHED', 'PUBLISHED'): return s
        if s in ('ERROR', 'EXPIRED'): raise Fail(f'Instagram rejected container {cid}: {s}')
        time.sleep(WAIT)
    raise Fail(f'container {cid} still not ready after {TRIES * WAIT:.0f} s')

def whoami(tok, cfg):
    """(Instagram user id, username). Proves the token works."""
    if kind_of(tok) == 'unified':
        uid = str(cfg.get('ig_user_id', '')).strip()
        if not uid: raise Fail('unified-login token needs "ig_user_id" in config.json')
        return uid, call('GET', f'{API}/{uid}', {'fields': 'username', 'access_token': tok}).get('username', '')
    me = call('GET', f'{API}/me', {'fields': 'user_id,username', 'access_token': tok})
    return me['user_id'], me.get('username', '')

def publish(post, tok, base, uid):
    urls = [f'{base}{n}.jpg' for n in image_names(post)]
    for u in urls: wait_url(u)
    if len(urls) == 1:
        cid = call('POST', f'{API}/{uid}/media', {'image_url': urls[0], 'caption': post['caption'], 'access_token': tok})['id']
    else:
        kids = [call('POST', f'{API}/{uid}/media', {'image_url': u, 'is_carousel_item': 'true', 'access_token': tok})['id'] for u in urls]
        for k in kids: wait_container(k, tok)
        cid = call('POST', f'{API}/{uid}/media', {'media_type': 'CAROUSEL', 'children': ','.join(kids), 'caption': post['caption'], 'access_token': tok})['id']
    wait_container(cid, tok)
    try:
        mid = call('POST', f'{API}/{uid}/media_publish', {'creation_id': cid, 'access_token': tok})['id']
    except Fail:
        # a timeout can hide a success: never post twice
        if call('GET', f'{API}/{cid}', {'fields': 'status_code', 'access_token': tok}).get('status_code') == 'PUBLISHED': mid = 'unknown (published)'
        else: raise
    return mid


def main():
    posts = json.loads((ROOT / 'posts.json').read_text(encoding='utf-8'))
    posted = json.loads(POSTED.read_text()) if POSTED.exists() else []
    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    notes = []
    if not os.environ.get('IG_TOKEN', '').strip() and not TOKEN_FILE.exists():
        if cfg.get('paused'): print('paused, and no token yet'); return notes
        raise Fail('no Instagram token: add the IG_TOKEN secret')
    # the token is refreshed even on days nothing posts (paused, empty queue), so a long gap never kills it
    t = load_token()
    set_api(kind_of(t['token']))
    t, warn = maybe_refresh(t)
    save_token(t)                       # saved before posting, so a refreshed token is never lost
    if warn: notes.append(warn)
    uid, user = whoami(t['token'], cfg)  # proves the token still works, even on paused days
    print(f"token works for @{user} ({kind_of(t['token'])} login)")
    if cfg.get('paused'): print('paused in config.json; nothing posted'); return notes
    if any(x['date'] == TODAY for x in posted): print('already posted today'); return notes
    done = {x['id'] for x in posted}
    queue = [p for p in posts if p['id'] not in done]
    if not queue: print('queue is empty; nothing to post'); return notes
    post = queue[0]
    if post.get('date', TODAY) > TODAY: print(f"next post {post['id']} is held until {post['date']}"); return notes
    if os.environ.get('DRY_RUN'): print('dry run: would post', post['id'], [f'{n}.jpg' for n in image_names(post)]); return notes
    mid = publish(post, t['token'], os.environ['IMAGE_BASE'], uid)
    posted.append({'id': post['id'], 'date': TODAY, 'media_id': mid})
    POSTED.write_text(json.dumps(posted, indent=1) + '\n')
    left = len(queue) - 1
    print(f"posted {post['id']} to @{user} (media {mid}); {left} left in queue")
    if left in (7, 3, 1): notes.append(f'{left} post(s) left in the Instagram queue.')
    if left == 0: notes.append('That was the last post in the Instagram queue.')
    return notes


if __name__ == '__main__':
    ERR.unlink(missing_ok=True)
    try:
        notes = main()
    except (Fail, KeyError, ValueError) as e:
        ERR.write_text(f'{type(e).__name__}: {e}'); print(e); sys.exit(1)
    if notes: (ROOT / 'notes.txt').write_text('\n'.join(notes))
