import robot as R, json
OLD='6b0c5b255c2687b7a3de3877'
s,d=R.api('GET','/events/'+OLD); a=d['data']['attributes']; print('OLD', a['status'])
gi={k:v for k,v in a['gameInfo'].items() if k in ('name','type','team1Id','team2Id','team1Color','team2Color','autoProduction','cameraAutoProduction','numberOfPlayers','gender')}
base={'name':a['name'],'clubId':a['clubId'],'permission':a['permission'],'system':{'id':a['system']['id']},'endDateTime':'2026-11-29T19:00:00.000Z','gameInfo':gi,'categories':a['categories'],'location':{'name':''}}
s,d=R.api('DELETE','/events/'+OLD); print('DEL', s, str(d)[:200])
for st in ['2026-11-29T17:55:00.000Z','2026-11-29T17:57:00.000Z','2026-11-29T18:00:00.000Z']:
    s,d=R.api('POST','/events',dict(base,startDateTime=st)); print('TRY', st, s, json.dumps(d)[:300] if s>=300 else '')
    if s<300: x=d['data']; print('NEW', x['id'], x['attributes'].get('mainBEId'), x['attributes']['status'], x['attributes']['startDateTime']); break
