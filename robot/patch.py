"""Prepravak Dobermann thumbnaila (zona Pixellot datuma, 1.12.2026.). Mijenja SAMO thumbnails.hd.
MODE=dry: samo popis (id, ime, trenutni thumbnail), nista se ne salje.
MODE=apply: za evente koji sada imaju Dobermann custom thumbnail (d36t7.../thumbnails/) upload nove slike + PATCH.
Staro stanje: /tmp/out/thumbs_dobermann_old.jsonl (artifact). CIJELI PRIJENOSI (L7) se ne diraju."""
import os, json, glob, datetime as dt, urllib.request, robot as R
MODE = os.environ.get('MODE', 'dry')
IMG = '../docs/thumbs/dobermann-zona/'
L7 = {'6b0165086b9d6b74e6454e3a','6b0a11f22c4e84aed7480c93','6b0a11f35c2687b7a3cd195e','6b0a1165a315a70ed74b4087','6b0b5308239a96040b59272f','6b0b5309239a96040b592744','6b0c673d5c2687b7a3de9035'}
os.makedirs('/tmp/out', exist_ok=True)
def upload(path):
    s, d = R.http('GET', R.API + '/files/signedUrl/temporary?contentType=image/jpeg', None, {'X-Authorization': 'Bearer ' + R.login()})
    dd = d.get('data', d); dd = dd.get('attributes', dd)
    req = urllib.request.Request(dd['url'], data=open(path, 'rb').read(), method='PUT', headers={'Content-Type': 'image/jpeg'})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.status >= 300: raise RuntimeError(f'PUT {r.status}')
    return dd['fileKey']
rows = []; oldf = open('/tmp/out/thumbs_dobermann_old.jsonl', 'a', encoding='utf-8')
for p in sorted(glob.glob(IMG + '*.jpg')):
    eid = os.path.basename(p)[:-4]
    if eid in L7: rows.append((eid, '-', 'PRESKOCEN (cijeli prijenos)')); continue
    s, d = R.api('GET', '/events/' + eid)
    if s >= 300: rows.append((eid, '-', f'GET {s}')); continue
    a = d['data']['attributes']; th = a.get('thumbnails') or {}; hd = th.get('hd') or ''
    custom = '/thumbnails/' in hd and 'd36t7' in hd
    status = 'custom Dobermann' if custom else 'NIJE custom Dobermann, preskacem'
    # thumbnails.user Pixellot sam popuni kopijom hd nakon PATCH-a, zato ne znaci 'tudji' thumbnail
    if MODE == 'apply' and custom:
        oldf.write(json.dumps({'t': dt.datetime.now(dt.timezone.utc).isoformat(), 'id': eid, 'name': a.get('name'), 'old_thumbnails': th}, ensure_ascii=False) + '\n'); oldf.flush()
        key = upload(p); s2, d2 = R.api('PATCH', '/events/' + eid, {'thumbnails': {'hd': key}})
        status = f'PATCH {s2} ' + ('' if s2 < 300 else str(d2)[:200]) + f' key={key}'
    rows.append((eid, a.get('name'), status + ' | stari: ' + hd[-70:]))
for r in rows: print(MODE, *r, flush=True)
print(f'UKUPNO {len(rows)} evenata, za prepravak (custom hd): {sum(1 for r in rows if r[2].startswith("custom") or "PATCH 200" in r[2])}', flush=True)
json.dump(rows, open('/tmp/out/popis.json', 'w'), ensure_ascii=False, indent=1)
