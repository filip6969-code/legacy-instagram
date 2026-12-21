"""Samo čitanje (grana kamere-20-12): svi eventi 19./20.12. s kamerom, statusom i ima li video."""
import json
import robot as R
s, v = R.api('GET', '/venues?limit=100')
print('VEN', s, json.dumps(v)[:300])
ven = {}
for x in (v.get('data') or []) if isinstance(v, dict) else []:
    a = x.get('attributes') or {}
    ven[x.get('id')] = a.get('name') or a.get('serialNumber') or a.get('systemSerial')
seen = set()
for off in (0, 100, 200):
    s, d = R.api('GET', f'/events?sort=-createdAt&limit=100&offset={off}')
    print('PAGE', off, s)
    for e in (d.get('data') or []) if isinstance(d, dict) else []:
        a = e.get('attributes') or {}
        st = a.get('startDateTime') or ''
        if not (st.startswith(('2026-12-19', '2026-12-20')) or (a.get('createdAt') or '') >= '2026-12-21') or e['id'] in seen: continue
        seen.add(e['id'])
        sy = a.get('system'); sid = sy.get('id') if isinstance(sy, dict) else sy
        u = a.get('urls') or {}
        print('EV', e['id'], st, a.get('createdAt'), a.get('endDateTime'), a.get('status'), a.get('streamType'), 'test' if a.get('isTest') else '-',
              'SYS', sid, ven.get(sid), 'URLS', sorted(u.keys()) if isinstance(u, dict) else u, '|', a.get('name'))
