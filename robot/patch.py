"""Dobermann VOD-ovi (snimke 28./29.11. koje je sredio fix_vods + Tonijeva 2 s kamere 82): novi thumbnail izvan zone Pixellot datuma.
Mijenja SAMO thumbnails.hd. CIJELI PRIJENOSI i 6 snimki 21.11. (vec prepravljeno run #76) se ne diraju.
MODE=list : samo popis kandidata (JSON redovi CAND|...), nista se ne salje
MODE=dry  : popis + postoji li nova slika u docs/thumbs/dobermann-vod/<id>.jpg
MODE=apply: upload nove slike + PATCH thumbnails.hd; staro stanje u /tmp/out/thumbs_dobermann_vod_old.jsonl"""
import os, json, glob, datetime as dt, urllib.request, robot as R
MODE = os.environ.get('MODE', 'list')
IMG = '../docs/thumbs/dobermann-vod/'
CIJELI_SUB = '6b0da97ef6d34768b62f8419'
DONE6 = {'6b01b75d94c8de7d4e3e839a','6b01bc40bb3fa43b164ac401','6b01c4a54dcb524dbfab791a','6b01cc3e94c8de7d4e3f8036','6b01d51eed7fe6b50452f070','6b01db0b94c8de7d4e402a61'}
L7 = {'6b0165086b9d6b74e6454e3a','6b0a11f22c4e84aed7480c93','6b0a11f35c2687b7a3cd195e','6b0a1165a315a70ed74b4087','6b0b5308239a96040b59272f','6b0b5309239a96040b592744','6b0c673d5c2687b7a3de9035'}
CLUB = '6b012effa0008c882924d9cd'
os.makedirs('/tmp/out', exist_ok=True)

def url_of(v):
    if isinstance(v, str) and v.startswith('http'): return v
    if isinstance(v, dict):
        for k in ('url', 'hd', 'original', 'src', 'location'):
            u = url_of(v.get(k))
            if u: return u
        for x in v.values():
            u = url_of(x)
            if u: return u
    if isinstance(v, list):
        for x in v:
            u = url_of(x)
            if u: return u
    return None
_t = {}
def team(tid):
    if tid and tid not in _t:
        s, d = R.api('GET', '/teams/' + tid); a = (d.get('data', d).get('attributes', d.get('data', d))) if s < 300 else {}
        _t[tid] = (a.get('name'), url_of(a.get('images') or a.get('logo')))
    return _t.get(tid, (None, None))

def upload(path):
    s, d = R.http('GET', R.API + '/files/signedUrl/temporary?contentType=image/jpeg', None, {'X-Authorization': 'Bearer ' + R.login()})
    dd = d.get('data', d); dd = dd.get('attributes', dd)
    req = urllib.request.Request(dd['url'], data=open(path, 'rb').read(), method='PUT', headers={'Content-Type': 'image/jpeg'})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.status >= 300: raise RuntimeError(f'PUT {r.status}')
    return dd['fileKey']

# 1. skupi sve VOD-ove kluba Dobermann (stranicenje offsetom, najnoviji prvi)
seen, evs, off = set(), [], 0
while off < 3000:
    s, d = R.api('GET', f'/events?limit=100&offset={off}&sort=-createdAt&status=vod')
    rows = d.get('data', []) if s < 300 else []
    new = [e for e in rows if e['id'] not in seen]
    if not new: break
    for e in new: seen.add(e['id']); evs.append(e)
    if len(rows) < 100 or min((e['attributes'].get('createdAt') or '') for e in rows) < '2026-11-15': break
    off += 100
print(f'VOD-ova pregledano: {len(evs)}', flush=True)

cands, skipped = [], []
for e in evs:
    a = e['attributes']
    if a.get('clubId') != CLUB: continue
    cats = a.get('categories') or []
    subs = [x for c in cats for x in (c.get('sub') or [])]
    th = a.get('thumbnails') or {}; hd = th.get('hd') or ''
    name = a.get('name') or ''
    why = None
    if e['id'] in DONE6: why = 'vec prepravljen (run #76)'
    elif e['id'] in L7 or CIJELI_SUB in subs or name.upper().startswith('CIJELI') or 'CIJELI PRIJENOS' in name.upper(): why = 'CIJELI PRIJENOSI'
    elif name.upper().startswith('TEST'): why = 'TEST'
    elif not ('/thumbnails/' in hd and 'd36t7' in hd): why = 'nije custom thumbnail (slika s kamere)'
    if why: skipped.append((e['id'], name, why)); continue
    gi = a.get('gameInfo') or {}
    n1, l1 = team(gi.get('team1Id')); n2, l2 = team(gi.get('team2Id'))
    n1 = n1 or gi.get('team1'); n2 = n2 or gi.get('team2')
    l1 = gi.get('team1Logo') or l1; l2 = gi.get('team2Logo') or l2
    cands.append(dict(id=e['id'], name=name, start=a.get('startDateTime'), end=a.get('endDateTime'), t1=n1, t2=n2, l1=l1, l2=l2, hd=hd.split('/events/')[-1], old=th))

for c in cands:
    have = os.path.exists(IMG + c['id'] + '.jpg')
    print('CAND|' + json.dumps({k: c[k] for k in ('id', 'name', 'start', 't1', 't2', 'l1', 'l2', 'hd')}, ensure_ascii=False) + ('|slika' if have else '|bez_slike'), flush=True)
for i, n, w in skipped: print(f'SKIP {i} {n} :: {w}', flush=True)
print(f'UKUPNO kandidata {len(cands)}, preskoceno {len(skipped)}', flush=True)
json.dump({'cands': cands, 'skipped': skipped}, open('/tmp/out/popis_vod.json', 'w'), ensure_ascii=False, indent=1)

if MODE == 'apply':
    oldf = open('/tmp/out/thumbs_dobermann_vod_old.jsonl', 'a', encoding='utf-8')
    ok = bad = 0
    for c in cands:
        p = IMG + c['id'] + '.jpg'
        if not os.path.exists(p): print('APPLY preskacem (nema slike)', c['id'], flush=True); continue
        oldf.write(json.dumps({'t': dt.datetime.now(dt.timezone.utc).isoformat(), 'id': c['id'], 'name': c['name'], 'old_thumbnails': c['old']}, ensure_ascii=False) + '\n'); oldf.flush()
        key = upload(p); s2, d2 = R.api('PATCH', '/events/' + c['id'], {'thumbnails': {'hd': key}})
        print('APPLY', c['id'], c['name'], 'PATCH', s2, '' if s2 < 300 else str(d2)[:200], flush=True)
        ok += s2 < 300; bad += s2 >= 300
    print(f'APPLY gotovo: {ok} ok, {bad} greska', flush=True)
