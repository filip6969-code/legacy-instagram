"""Postavi HD thumbnail zadanim eventima iz docs/thumbs/dobermann-vod/<id>.jpg (samo ti id-evi, ništa drugo).
python thumb_ids.py id,id   Staro stanje (thumbnails) prije PATCH-a ide u /tmp/out/thumb_ids_old.jsonl."""
import datetime as dt, json, os, sys, urllib.request
import robot as R
IMG = '../docs/thumbs/dobermann-vod/'
os.makedirs('/tmp/out', exist_ok=True)

def upload(path):
    s, d = R.http('GET', R.API + '/files/signedUrl/temporary?contentType=image/jpeg', None, {'X-Authorization': 'Bearer ' + R.login()})
    dd = d.get('data', d); dd = dd.get('attributes', dd)
    req = urllib.request.Request(dd['url'], data=open(path, 'rb').read(), method='PUT', headers={'Content-Type': 'image/jpeg'})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.status >= 300: raise RuntimeError(f'PUT {r.status}')
    return dd['fileKey']

ok = bad = 0
with open('/tmp/out/thumb_ids_old.jsonl', 'a', encoding='utf-8') as old:
    for eid in [x.strip() for x in sys.argv[1].split(',') if x.strip()]:
        p = IMG + eid + '.jpg'
        if not os.path.exists(p): print('NEMA SLIKE', eid, flush=True); bad += 1; continue
        s, d = R.api('GET', f'/events/{eid}'); a = d['data']['attributes']
        old.write(json.dumps({'t': dt.datetime.now(dt.timezone.utc).isoformat(), 'id': eid, 'name': a.get('name'), 'old_thumbnails': a.get('thumbnails')}, ensure_ascii=False) + '\n'); old.flush()
        s2, d2 = R.api('PATCH', f'/events/{eid}', {'thumbnails': {'hd': upload(p)}})
        print('PATCH', eid, a.get('name'), s2, '' if s2 < 300 else str(d2)[:300], flush=True)
        ok += s2 < 300; bad += s2 >= 300
print(f'GOTOVO: {ok} ok, {bad} greska', flush=True)
sys.exit(1 if bad else 0)
