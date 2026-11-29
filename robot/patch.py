import robot as R, json, datetime as dt
OLD='6b0c5b255c2687b7a3de3877'
s,d=R.api('GET','/events/'+OLD); a=d['data']['attributes']; print('OLD', a['status'], a['startDateTime'], a['system']['name'])
gi={k:v for k,v in a['gameInfo'].items() if k in ('name','type','team1Id','team2Id','team1Color','team2Color','autoProduction','cameraAutoProduction','numberOfPlayers','gender')}
for st in ['2026-11-29T17:54:00.000Z','2026-11-29T17:57:00.000Z','2026-11-29T18:00:00.000Z']:
    body={'name':a['name'],'clubId':a['clubId'],'permission':a['permission'],'system':{'id':a['system']['id']},'startDateTime':st,'endDateTime':'2026-11-29T19:00:00.000Z',
          'gameInfo':gi,'categories':a['categories'],'location':{'name':''}}
    s,d=R.api('POST','/events',body)
    print('TRY', st, s, json.dumps(d)[:400] if s>=300 else '')
    if s<300: x=d['data']; print('NEW', x['id'], x['attributes'].get('mainBEId'), x['attributes']['status'], x['attributes']['startDateTime']); break
