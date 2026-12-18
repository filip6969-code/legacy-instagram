"""Samo čitanje (grana provjera-upload-18-12): eventi kreirani od 18.12. (uploadi s kamera iz Control appa)."""
import json, sys
import robot as R
evs = []
for off in range(0, 1000, 100):
    s, d = R.api('GET', f'/events?limit=100&offset={off}&sort=-createdAt')
    if s != 200: print('GRESKA', off, s); break
    rows = d.get('data') or []
    evs += rows
    if not rows or (rows[-1]['attributes'].get('createdAt') or '') < '2026-12-18': break
for e in evs:
    a = e['attributes']
    if (a.get('createdAt') or '') < '2026-12-18': continue
    sysn = (a.get('system') or {}).get('name')
    u = a.get('urls') or {}
    print('EV', e['id'], '|', a.get('createdAt'), '|', sysn, '|', a.get('startDateTime'), a.get('endDateTime'), '|', a['name'], '|',
          a.get('status'), a.get('streamType'), a.get('isTest'), '|', json.dumps(a.get('categories'))[:120], '| urls', sorted(k for k, v in u.items() if v) if isinstance(u, dict) else u)
print('UKUPNO pregledano', len(evs))
