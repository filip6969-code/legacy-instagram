import robot as R, json, datetime as dt, time
OLD='6b0c5b255c2687b7a3de3877'
s,d=R.api('GET','/events/'+OLD); a=d['data']['attributes']
gi={k:v for k,v in a['gameInfo'].items() if k in ('name','type','team1Id','team2Id','team1Color','team2Color','autoProduction','cameraAutoProduction','numberOfPlayers','gender')}
base={'name':a['name'],'clubId':a['clubId'],'permission':a['permission'],'system':{'id':a['system']['id']},'endDateTime':'2026-11-29T19:00:00.000Z','gameInfo':gi,'categories':a['categories'],'location':{'name':''}}
z=lambda t:t.strftime('%Y-%m-%dT%H:%M:00.000Z')
for i in range(12):
    s,d=R.api('GET','/events/'+OLD); print('OLD', d['data']['attributes']['status'] if s==200 else s)
    st=dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=2)
    s,d=R.api('POST','/events',dict(base,startDateTime=z(st)))
    print('TRY', z(st), s, json.dumps(d)[:250] if s>=300 else '')
    if s<300: x=d['data']; print('NEW', x['id'], x['attributes'].get('mainBEId'), x['attributes']['status'], x['attributes']['startDateTime']); break
    time.sleep(20)
