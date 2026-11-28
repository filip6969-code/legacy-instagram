import robot as R, json
s,d=R.api('GET','/events/6b0b3e8b49219efd133442cf'); a=d['data']['attributes']
print('NEW', a['status'], json.dumps(a.get('urls')), json.dumps(a.get('thumbnails'))[:200], json.dumps(a.get('mp4FileInfo'))[:300])
s,d=R.api('GET','/events?limit=30&sort=-startDateTime&clubId=6b012effa0008c882924d9cd')
for e in d.get('data',[]):
    x=e['attributes']
    if x.get('startDateTime','')>='2026-11-28T13': print('EV', e['id'], x.get('status'), x.get('startDateTime'), x.get('endDateTime'), x.get('name'), x.get('system',{}).get('name'), bool(x.get('urls')))
s,d=R.api('GET','/events?limit=40&sort=-startDateTime')
for e in d.get('data',[]):
    x=e['attributes']
    if x.get('startDateTime','')>='2026-11-28T13' and x.get('system',{}).get('name','').endswith('82'): print('EV82', e['id'], x.get('status'), x.get('startDateTime'), x.get('endDateTime'), x.get('name'), x.get('clubId'), json.dumps(x.get('urls'))[:200])
