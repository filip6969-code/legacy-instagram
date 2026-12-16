"""SAMO ČITANJE: istraživanje prima li Pixellot panoramu uz VOD upload. Samo GET-ovi."""
import json, re, sys, urllib.request
import robot as R

def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60) as r:
            return r.status, r.read().decode(errors='replace')
    except Exception as x:
        return getattr(x, 'code', 0), str(x)

def skrati(v):
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) < 1500 else s[:1500] + '...'

# 1. pune atribute triju vrsta evenata
for eid, opis in [] and [('6b1ee83755cfd35945d17f4d', 'UPLOAD S KAMERE'), ('6b1deb0c68e5d1fd1f8168ee', 'NAS REZ'),
                  ('6b1c1e0b2baf69591962fa13', 'DUGI LIVE')]:
    s, d = R.api('GET', f'/events/{eid}')
    a = d.get('data', {}).get('attributes', {})
    print('=' * 20, opis, eid, s)
    for k in sorted(a):
        if re.search(r'pano|mp4|url|file|video|upload|stream|media|local|venue|cloud|produc|ext|plugin', k, re.I):
            print('  ', k, '=', skrati(a[k]))
    print('   SVI KLJUCEVI:', ','.join(sorted(a)))

# 2. admin JS: sve chunkove pretraži
s, html = get('https://club.pixellot.tv/')
print('INDEX', s, len(html))
js = set(re.findall(r'(?:src|href)="([^"]+\.js)"', html))
seen, queue, hits = set(), [], []
base = 'https://club.pixellot.tv/'
for j in js:
    queue.append(j if j.startswith('http') else base + j.lstrip('/'))
while queue and len(seen) < 400:
    u = queue.pop()
    if u in seen:
        continue
    seen.add(u)
    s, t = get(u)
    if s != 200:
        continue
    # webpack chunk mapa: "347":"hash" ili n+".js"
    for c in set(re.findall(r'["\']?(\d{1,4})["\']?:"([0-9a-f]{8,20})"', t)):
        pass
    for m in re.finditer(r'.{0,160}(mp4FileInfo|panoMp4|panoFile|panoramaMp4|panoMP4|pano_?[Ff]ile|uploadPano|panoUrl|"pano"|\.pano\b|panoDisabler).{0,160}', t):
        hits.append(u.rsplit('/', 1)[-1] + ' :: ' + m.group(0).replace('\n', ' '))
    for n in re.findall(r'["\'](/?(?:static/js/)?[\w.\-]+\.(?:chunk\.)?js)["\']', t):
        queue.append(base + n.lstrip('/'))
dirs = sorted({u.rsplit('/', 1)[0] for u in seen})
print('DIRS', dirs)
for d in dirs:
    for n in range(0, 1200):
        u = f'{d}/{n}.js'
        if u in seen:
            continue
        s2, t = get(u)
        if s2 != 200 or '<html' in t[:200].lower():
            continue
        seen.add(u)
        for m in re.finditer(r'.{0,200}(FileInfo|multipart|panoMp4|panoFile|uploadVideo|videoUpload|upload-id).{0,200}', t):
            hits.append(u.rsplit('/', 1)[-1] + ' :: ' + m.group(0).replace('\n', ' '))
print('JS pregledano', len(seen))
for h in list(dict.fromkeys(hits))[:150]:
    print('HIT', h)
