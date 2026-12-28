"""Samo čitanje: sličice s početka i kraja snimki 19./20.12."""
import base64, concurrent.futures as cf, datetime as dt, io, os, re, subprocess, sys
sys.path.insert(0, '.'); sys.path.insert(0, 'cut')
import rez_dan as R
from legacy_auto import dnevnik
from legacy_auto.pixellot import Pixellot, atributi
from PIL import Image, ImageDraw
os.makedirs('/tmp/out', exist_ok=True)
px = Pixellot('dry', dnevnik.Dnevnik('proba', 'dry', '/tmp/out'))
W, H = 250, 141
ev = [dict(atributi(x), id=x['id']) for x in px.sve('/events?sort=-createdAt', 1500)]
ev = [e for e in ev if '2026-12-19T05' < e['startDateTime'] < '2026-12-20T22' and ' vs ' in (e.get('name') or '') and 'cijeli prijenos' not in e['name'] and not e.get('isTest')]
seen = {}; [seen.setdefault(e['id'], e) for e in ev]; ev = sorted(seen.values(), key=lambda e: e['startDateTime'])
print('PREG evenata', len(ev), flush=True)
def frame(u, s):
    try:
        o = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(max(0, s)), '-i', u, '-frames:v', '1', '-vf', f'scale={W}:{H}', '-f', 'image2pipe', '-c:v', 'mjpeg', '-q:v', '5', '-'], capture_output=True, timeout=60).stdout
        return Image.open(io.BytesIO(o)).convert('RGB')
    except Exception: return None
def jedan(e):
    h = R.hls_info(e) or {}
    if not h.get('dur'): return e, None, h
    D = h['dur']
    t = [0, 60, 120, 180, 240, 360] + [D - x for x in (300, 180, 120, 60, 30, 6)]
    return e, [(x, frame(h['url'], int(x))) for x in t], h
with cf.ThreadPoolExecutor(8) as ex: out = list(ex.map(jedan, ev))
red = []
for i, (e, f, h) in enumerate(out):
    kind = 'REZ' if e.get('mp4FileInfo') else 'UPLOAD'
    print('PREG', i, e['id'], R.lok(R.t_(e['startDateTime'])), kind, round((h.get('dur') or 0) / 60, 1), e['name'], [k for k in ('mp4FileInfo', 'streamType', 'status') if e.get(k)], str(h.get('url'))[-50:], flush=True)
    if not f: continue
    im = Image.new('RGB', (W * 6, 16 + 2 * H), 'white'); d = ImageDraw.Draw(im)
    d.text((3, 2), f"#{i} {R.t_(e['startDateTime']).astimezone(dt.timezone(dt.timedelta(hours=1))):%d. %H:%M} {kind} {h['dur']/60:.0f} min " + e['name'].encode('ascii', 'replace').decode(), fill='black')
    for k, (x, g) in enumerate(f):
        if g: im.paste(g, ((k % 6) * W, 16 + (k // 6) * H)); d.text(((k % 6) * W + 3, 18 + (k // 6) * H), f'{int(x)//60}:{int(x)%60:02d}', fill='yellow')
    red.append(im)
for n in range(0, len(red), 5):
    g = red[n:n + 5]; s = Image.new('RGB', (W * 6, sum(x.height for x in g))); y = 0
    for x in g: s.paste(x, (0, y)); y += x.height
    b = io.BytesIO(); s.save(b, 'JPEG', quality=60); b = base64.b64encode(b.getvalue()).decode()
    for j in range(0, len(b), 30000): print(f'SHEET {n//5} {j//30000} {b[j:j+30000]}')
