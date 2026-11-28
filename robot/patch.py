import robot as R, json
for q in ['/events?limit=50&sort=-startDateTime&search=Doberman','/events?limit=50&sort=-startDateTime&search=Zimska','/events?limit=100&sort=-startDateTime&status=vod,moving-to-vod']:
    s,d=R.api('GET',q); print('Q', q, s, len(d.get('data',[])) if isinstance(d,dict) else d)
    for e in d.get('data',[]):
        x=e['attributes']
        if '2026-11-28T1' in x.get('startDateTime','') : print('EV', e['id'], x.get('status'), x.get('startDateTime'), x.get('endDateTime'), x.get('name'), x.get('system',{}).get('name'), json.dumps(x.get('urls'))[:160])
s,d=R.api('GET','/events/6b0b3e8b49219efd133442cf'); a=d['data']['attributes']; print('NEW', a['status'], json.dumps(a.get('urls')))
