import robot as R, json
OLD='6b0b5309fd936291673b63ad'; SYS82='69961836d23a5a0499c55b35'
s,d=R.api('GET','/events/'+OLD); a=d['data']['attributes']
print('SNAP', OLD, json.dumps({k:a.get(k) for k in ('name','startDateTime','endDateTime','status','clubId','categories','permission','system')},ensure_ascii=False))
if a['status']!='upcoming': print('STOP status', a['status']); raise SystemExit
gi={k:v for k,v in a['gameInfo'].items() if k in ('name','type','team1Id','team2Id','team1Color','team2Color','autoProduction','cameraAutoProduction','numberOfPlayers','gender')}
body={'name':a['name'],'clubId':a['clubId'],'permission':a['permission'],'system':{'id':SYS82},'startDateTime':a['startDateTime'],'endDateTime':a['endDateTime'],
      'gameInfo':gi,'categories':a['categories'],'streamConfig':a.get('streamConfig'),'location':a.get('location') or {'name':''}}
new=None
for it in range(8):
    s,d=R.api('POST','/events',body)
    if s<300: x=d['data']; new=x['id']; print('NEW', new, x['attributes'].get('mainBEId'), x['attributes']['system']['name'], x['attributes']['startDateTime'], x['attributes']['clubId']); break
    print('ERR', s, json.dumps(d)[:400])
    errs=[e for z in d.get('errors',[]) for e in z.get('schemaErrors',[]) if e['keyword']=='additionalProperties' and '/oneOf/0/' in e['schemaPath']]
    if not errs: break
    o=body
    for p in [q for q in errs[0]['dataPath'].split('.') if q]: o=o[p]
    o.pop(errs[0]['params']['additionalProperty'])
if new:
    s,d=R.api('DELETE','/events/'+OLD); print('DEL', OLD, s)
