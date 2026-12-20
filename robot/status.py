"""Samo čitanje (grana kamere-20-12): svi eventi 19./20.12. s kamerom, statusom i ima li video."""
import json, sys
import robot as R
s, d = R.api('GET', '/events?limit=200&sort=-startDateTime')
for e in d.get('data') or []:
    a = e.get('attributes') or e
    st = a.get('startDateTime') or ''
    if not st.startswith(('2026-12-19', '2026-12-20')): continue
    sysf = a.get('system') or a.get('systemId')
    if isinstance(sysf, dict): sysf = sysf.get('name') or sysf.get('serialNumber') or sysf.get('id')
    u = a.get('urls') or {}
    print('EV', e.get('id') or a.get('_id'), st, a.get('endDateTime'), a.get('status'), a.get('streamType'),
          'test' if a.get('isTest') else '-', 'SYS', sysf, a.get('systemId'), 'URLS', sorted(u.keys()) if isinstance(u, dict) else u, '|', a.get('name'))
print('KEYS', sorted((d['data'][0].get('attributes') or {}).keys()))
print('SYS0', json.dumps((d['data'][0].get('attributes') or {}).get('system'))[:500])
