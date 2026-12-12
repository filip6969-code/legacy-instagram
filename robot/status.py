"""Samo čitanje (grana rez-12-12-pregled): media sequence svih HLS-ova dana (seq*6 s od 2020-01-01 = sat?)."""
import json, sys, re, urllib.request, urllib.parse, datetime as d
import robot as R
T0 = d.datetime(2020, 1, 1)
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as r:
        return r.read().decode(errors='replace')
ids = []
off = 0
while off < 1000:
    s, dd = R.api('GET', f'/events?limit=100&offset={off}&sort=-createdAt')
    rows = dd.get('data') or []
    if not rows: break
    for e in rows:
        a = e['attributes']
        if (a.get('startDateTime') or '').startswith('2026-12-12'): ids.append((e['id'], a))
    if min(r['attributes'].get('createdAt', '9') for r in rows) < '2026-12-05': break
    off += 100
for eid, a in sorted(ids, key=lambda x: x[1]['startDateTime']):
    hls = [v for v in json.dumps(a.get('urls') or {}).split('"') if v.startswith('http') and 'm3u8' in v and 'pano' not in v]
    for h in hls[:1]:
        try:
            m = get(h)
            if '#EXT-X-STREAM-INF' in m:
                var = [l for l in m.splitlines() if l and not l.startswith('#')]
                h = urllib.parse.urljoin(h, var[-1]); m = get(h)
            seq = int(re.search(r'MEDIA-SEQUENCE:(\d+)', m).group(1)) if 'MEDIA-SEQUENCE' in m else None
            inf = [float(x) for x in re.findall(r'#EXTINF:([\d.]+)', m)]
            segs = [l for l in m.splitlines() if l and not l.startswith('#')]
            # odstupanja od uzorka: zbroj po dvojkama
            odd = [i for i in range(len(inf)) if inf[i] not in (8.0, 4.0)]
            t0 = (T0 + d.timedelta(seconds=seq * 6)).strftime('%H:%M:%S') if seq else None
            t1 = (T0 + d.timedelta(seconds=(seq + len(inf)) * 6)).strftime('%H:%M:%S') if seq else None
            print('SEQ', eid, a['startDateTime'][11:16], a['endDateTime'][11:16], a.get('streamType'), a['name'][:45], '|', seq, len(inf), round(sum(inf)), t0, t1, 'odd', len(odd), inf[:3], segs[0][-30:], segs[-1][-30:])
        except Exception as ex:
            print('SEQ', eid, 'ERR', ex)
