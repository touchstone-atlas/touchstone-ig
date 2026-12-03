"""Check the queue before anything renders or posts. Exits non-zero on the first problem list."""
import json, re, sys, pathlib
from render import quote_checks, check_quotes, image_names, ROOT

posts = json.loads((ROOT / 'posts.json').read_text(encoding='utf-8'))
errors, seen = [], set()
for p in posts:
    pid = p.get('id', '?')
    if pid in seen: errors.append(f'{pid}: duplicate id')
    seen.add(pid)
    if not re.fullmatch(r'[a-z0-9-]+', pid): errors.append(f'{pid}: id must be lowercase letters, digits and dashes')
    if p.get('layout') not in ('word', 'quote', 'close', 'carousel'): errors.append(f'{pid}: unknown layout {p.get("layout")}')
    cap = p.get('caption', '')
    if not cap.strip(): errors.append(f'{pid}: no caption')
    if len(cap) > 2200: errors.append(f'{pid}: caption over 2200 characters')
    if len(re.findall(r'#\w', cap)) > 30: errors.append(f'{pid}: over 30 hashtags')
    if len(re.findall(r'@\w', cap)) > 20: errors.append(f'{pid}: over 20 @ tags')
    if p.get('layout') == 'carousel' and not 2 <= len(p.get('slides', [])) <= 10: errors.append(f'{pid}: a carousel needs 2 to 10 slides')
    if 'date' in p and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', p['date']): errors.append(f'{pid}: date must be YYYY-MM-DD')
    for q, path in quote_checks(p):
        if not (ROOT / path).exists(): errors.append(f'{pid}: source text {path} missing')
    try: check_quotes(p)
    except SystemExit as e: errors.append(str(e))
if errors:
    print('\n'.join(errors)); sys.exit(1)
print(f'{len(posts)} posts OK')
