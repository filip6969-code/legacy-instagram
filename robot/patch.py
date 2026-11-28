import robot as R, json
OLD=['6b0a117aace26aed9b9d0d5c','6b0a117b5c2687b7a3cd17c6','6b0a117b2c4e84aed7480af4']
TIMES=[('2026-11-29T07:00:00.000Z','2026-11-29T12:25:00.000Z'),('2026-11-29T12:30:00.000Z','2026-11-29T17:40:00.000Z'),('2026-11-29T17:45:00.000Z','2026-11-29T18:55:00.000Z')]
s,d=R.api('GET','/events/6b0a10ff5c2687b7a3cd14e0'); sys65=d['data']['attributes']['system']; print('SYS65', json.dumps(sys65), d['data']['attributes'].get('clubId'))
new=[]
for eid,(st,en) in zip(OLD,TIMES):
    s,d=R.api('GET','/events/'+eid); a=d['data']['attributes']
    print('SNAP', eid, json.dumps({k:a.get(k) for k in ('name','startDateTime','endDateTime','status','clubId','categories','gameInfo','permission','system')}))
    if a['status']!='upcoming': print('SKIP nije upcoming', eid); new.append(None); continue
    gi={k:v for k,v in a['gameInfo'].items() if k in ('name','type','team1Id','team2Id','team1Color','team2Color','autoProduction','cameraAutoProduction','numberOfPlayers','gender')}
    body={'name':a['name'],'clubId':a['clubId'],'permission':a['permission'],'system':{'id':sys65['id']},
          'startDateTime':st,'endDateTime':en,'gameInfo':gi,'categories':a['categories'],
          'streamConfig':a.get('streamConfig'),'location':a.get('location') or {'name':''}}
    for it in range(8):
        s,d=R.api('POST','/events',body)
        if s<300:
            x=d['data']; print('NEW', eid, '->', x['id'], x['attributes'].get('mainBEId'), x['attributes'].get('clubId'), x['attributes']['system']['name'], x['attributes']['startDateTime']); new.append(x['id']); break
        print('ERR', s, json.dumps(d)[:500])
        errs=[e for z in d.get('errors',[]) for e in z.get('schemaErrors',[]) if e['keyword']=='additionalProperties' and '/oneOf/0/' in e['schemaPath']]
        if not errs: new.append(None); break
        o=body
        for p in [q for q in errs[0]['dataPath'].split('.') if q]: o=o[p]
        o.pop(errs[0]['params']['additionalProperty'])
for eid,n in zip(OLD,new):
    if n:
        s,d=R.api('DELETE','/events/'+eid); print('DEL', eid, s)
    else: print('NE BRISEM', eid)
