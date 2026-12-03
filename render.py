"""Render Instagram cards from posts.json into out/<name>.jpg.

python render.py            -> render every post whose images are missing
python render.py --all      -> re-render everything
python render.py <id> ...   -> render only these posts
Every quote is checked word for word against its source text first; a failed check stops the run.
"""
import json, html, re, sys, os, pathlib
ROOT = pathlib.Path(__file__).parent
OUT = ROOT / 'out'
LAUNCH = {'executable_path': os.environ['CHROME']} if os.environ.get('CHROME') else {}
norm = lambda s: re.sub(r'\s+', ' ', s.replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"')).strip()
E = html.escape


def quote_checks(p):
    """Every (quote, source file) pair a post claims. Quote cards must have one."""
    pairs = [(c['quote'], c['text']) for c in p.get('checks', [])]
    if p['layout'] == 'quote':
        if 'check' not in p: sys.exit(f"{p['id']}: quote card has no source text to check against.")
        pairs.append((p['quote'], p['check']['text']))
    return pairs


def check_quotes(p):
    for q, path in quote_checks(p):
        src = norm((ROOT / path).read_text(encoding='utf-8', errors='replace'))
        if norm(q) not in src:
            sys.exit(f"{p['id']}: quote NOT found word for word in {path}: {q!r}")


RAW = {'content', 'swipe'}   # pre-built HTML; every other field is escaped
def fill(tpl, p):
    return re.sub(r'\{\{(\w+)\}\}', lambda m: str(p.get(m.group(1), '')) if m.group(1) in RAW else E(str(p.get(m.group(1), ''))), tpl)


def slide_html(s):
    """Inside of one carousel slide. Types: cover, text, list, close."""
    t = s['type']
    if t == 'cover':
        return f'<div class="name">{E(s["title"])}</div><div class="rule"></div><div class="sub">{E(s["text"])}</div>'
    if t == 'text':
        return f'<div class="h">{E(s["title"])}</div><div class="rule"></div>' + ''.join(f'<div class="p">{E(x)}</div>' for x in s['paras'])
    if t == 'list':
        return f'<div class="h">{E(s["title"])}</div><div class="rule"></div>' + ''.join(
            f'<div class="item"><div class="t">{E(a)}</div><div class="s">{E(b)}</div></div>' for a, b in s['items'])
    if t == 'close':
        return f'<div class="h">{E(s["title"])}</div><div class="rule"></div><div class="p">{E(s["text"])}</div><div class="cta">{E(s["link"])}</div>'
    sys.exit(f'unknown slide type {t}')


def jobs(p):
    """One post -> list of (image name, layout, fields). A carousel is one image per slide."""
    if p['layout'] != 'carousel':
        return [(p['id'], p['layout'], p)]
    n = len(p['slides'])
    return [(f"{p['id']}-{i}", 'carousel', {'theme': p.get('theme', ''), 'kicker': s.get('kicker', p.get('kicker', '')), 'count': f'{i} / {n}',
             'content': slide_html(s), 'swipe': '<div class="swipe">Swipe &rarr;</div>' if i == 1 else ''})
            for i, s in enumerate(p['slides'], 1)]


def image_names(p):
    return [name for name, _, _ in jobs(p)]


FIT = """() => {
  const w=document.querySelector('.word'); if (w) { let fs=150; while (w.scrollWidth > w.parentElement.clientWidth && fs > 60) { fs -= 4; w.style.fontSize = fs + 'px'; } }
  const box=document.querySelector('.body'), f=document.querySelector('.fit'); let z=1;
  while (f.getBoundingClientRect().height > box.clientHeight - 40 && z > 0.55) { z -= 0.02; f.style.zoom = z; }
  return z; }"""


def render(posts):
    from playwright.sync_api import sync_playwright
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        b = pw.chromium.launch(**LAUNCH)
        pg = b.new_page(viewport={'width': 1080, 'height': 1350})
        for p in posts:
            check_quotes(p)
            for name, layout, fields in jobs(p):
                tmp = ROOT / 'templates' / f"_{name}.html"
                tmp.write_text(fill((ROOT / 'templates' / f"{layout}.html").read_text(encoding='utf-8'), fields), encoding='utf-8')
                pg.goto(tmp.as_uri()); pg.evaluate('document.fonts.ready')
                z = pg.evaluate(FIT)
                pg.screenshot(path=str(OUT / f"{name}.jpg"), type='jpeg', quality=92)
                tmp.unlink()
                print(name, 'fits' if z >= 1 else f'shrunk to {z:.2f}')
        b.close()


if __name__ == '__main__':
    posts = json.loads((ROOT / 'posts.json').read_text(encoding='utf-8'))
    args = sys.argv[1:]
    if args == ['--all']: todo = posts
    elif args: todo = [p for p in posts if p['id'] in args]
    else: todo = [p for p in posts if not all((OUT / f'{n}.jpg').exists() for n in image_names(p))]
    render(todo)
    print(f'rendered {len(todo)} post(s)')
