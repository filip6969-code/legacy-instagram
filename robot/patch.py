import robot as R, json
s,d=R.api('GET','/events?limit=100&sort=-createdAt')
for e in d.get('data',[]):
    a=e['attributes']
    if a.get('createdAt','')<'2026-11-30T12:00': continue
    print('E65', e['id'], a.get('createdAt')[11:19], a.get('status'), a['startDateTime'][5:16], a['endDateTime'][11:16], (a.get('system') or {}).get('name'), a.get('name'), bool((a.get('urls') or {}).get('hd')))
