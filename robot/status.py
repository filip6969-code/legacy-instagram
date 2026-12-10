"""Samo čitanje: status i video URL-ovi eventa. python status.py id,id (zadano stari primjer)."""
import json, sys
import robot as R
ids = (sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else '6b0a11f22c4e84aed7480c93').split(',')
for eid in ids:
    s, d = R.api('GET', f'/events/{eid.strip()}'); a = d['data']['attributes']
    print('STATUS', eid, a['name'], a['startDateTime'], a['endDateTime'], a['status'], a.get('streamType'),
          {k: a.get(k) for k in ('systemStatus','productionStatus','streamStatus','liveStatus') if a.get(k) is not None})
    print('URLS', eid, json.dumps(a.get('urls'))[:3000])
# detalji (10.12.): sve osim urls, plus imena kategorija
if len(sys.argv) > 2 and sys.argv[2] == 'detalji':
    s, d = R.api('GET', '/categories?limit=1000')
    imena = {c['id']: (c.get('attributes') or c).get('name') for c in (d.get('data') or [])}
    for eid in ids:
        s, d = R.api('GET', f'/events/{eid.strip()}'); a = d['data']['attributes']
        a.pop('urls', None)
        print('DETALJI', eid, json.dumps(a, ensure_ascii=False)[:6000])
        for b in a.get('categories') or []:
            print('KAT', eid, imena.get(b.get('main')), [imena.get(x) for x in b.get('sub') or []])
