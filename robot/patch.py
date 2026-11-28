import robot as R, json
for eid in ['6b0a11f22c4e84aed7480c93','6b0a11f35c2687b7a3cd195e','6b0a1165a315a70ed74b4087']:
    s,d=R.api('GET',f'/events/{eid}')
    if s!=200: print('ST', eid, 'HTTP', s, str(d)[:200]); continue
    a=d['data']['attributes']; print('ST', eid, a.get('status'), a.get('startDateTime'), a.get('endDateTime'), a.get('name'))
s,d=R.api('GET','/events?tenant=legacysports&limit=50&sort=-startDateTime')
for e in d.get('data',[]):
    a=e['attributes']
    if a.get('startDateTime','').startswith('2026-11-28') and a.get('system',{}).get('name','').endswith('82'):
        print('EV', e['id'], a.get('status'), a.get('startDateTime'), a.get('endDateTime'), a.get('name'))
