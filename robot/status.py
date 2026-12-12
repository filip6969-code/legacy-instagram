"""Samo čitanje (grana rez-12-12-pregled): svi eventi 12.12.2026. (Dobermann + Tika Taka) s detaljima i mjerenjem HLS-a."""
import json, sys, re, urllib.request
import robot as R
DAN = sys.argv[1] if len(sys.argv) > 1 and re.fullmatch(r'\d{4}-\d\d-\d\d', sys.argv[1] or '') else '2026-12-12'
out = []
off = 0
while off < 2000:
    s, d = R.api('GET', f'/events?limit=100&offset={off}&sort=-createdAt')
    rows = d.get('data') or []
    if not rows: break
    for e in rows:
        a = e['attributes']; a['id'] = e['id']
        if (a.get('startDateTime') or '').startswith(DAN) or (a.get('endDateTime') or '').startswith(DAN):
            out.append(a)
    if min(r['attributes'].get('createdAt', '9') for r in rows) < '2026-12-01': break
    off += 100
print('BROJ', len(out))

def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as r:
        return r.read().decode(errors='replace')

def mjeri(u):
    try:
        t = get(u)
        if '#EXT-X-STREAM-INF' in t:
            var = [l for l in t.splitlines() if l and not l.startswith('#')]
            u = urllib.parse.urljoin(u, var[0]); t = get(u)
        inf = [float(x) for x in re.findall(r'#EXTINF:([\d.]+)', t)]
        pdt = re.findall(r'#EXT-X-PROGRAM-DATE-TIME:(\S+)', t)
        return {'var': u, 'seg': len(inf), 'sek': round(sum(inf)), 'disc': t.count('DISCONTINUITY'),
                'pdt0': pdt[0] if pdt else None, 'pdt1': pdt[-1] if pdt else None, 'end': '#EXT-X-ENDLIST' in t,
                'maxseg': max(inf) if inf else 0}
    except Exception as ex:
        return {'err': str(ex)[:200]}

import urllib.parse
for a in sorted(out, key=lambda a: a['startDateTime']):
    sy = a.get('system') or {}
    urls = a.get('urls') or {}
    rec = {k: a.get(k) for k in ('id', 'name', 'startDateTime', 'endDateTime', 'status', 'streamType', 'isTest', 'clubId',
                                  'commerceType', 'vodCommerceType', 'categories', 'gameInfo', 'thumbnails', 'createdAt',
                                  'actualStartDateTime', 'actualEndDateTime', 'duration', 'mp4FileInfo')}
    rec['system'] = sy.get('id') if isinstance(sy, dict) else sy
    rec['syscam'] = (sy.get('name') or sy.get('serialNumber')) if isinstance(sy, dict) else None
    rec['vremena'] = {k: v for k, v in a.items() if isinstance(v, str) and re.match(r'\d{4}-\d\d-\d\dT', v)}
    rec['urls'] = urls
    hls = [v for v in (json.dumps(urls).split('"')) if v.startswith('http') and 'm3u8' in v]
    rec['mjere'] = {h: mjeri(h) for h in hls[:4]}
    print('EV', json.dumps(rec, ensure_ascii=False))
