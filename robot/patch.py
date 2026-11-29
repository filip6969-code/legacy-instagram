import robot as R, json
s,d=R.api('GET','/events?limit=100&sort=-createdAt')
for e in d.get('data',[]):
    a=e['attributes']
    if a.get('createdAt','')>='2026-11-28T21' and a.get('clubId')=='6b012effa0008c882924d9cd':
        g=a.get('gameInfo',{})
        print('EV', e['id'], a.get('createdAt'), a.get('status'), a.get('startDateTime'), a.get('endDateTime'), a.get('name'), a.get('system',{}).get('name'), g.get('team1Id'), g.get('team2Id'), bool(a.get('urls')), json.dumps(a.get('categories')))
