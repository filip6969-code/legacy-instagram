import robot as R, json
CL={}
s,d=R.api('GET','/clubs?limit=200')
for c in d.get('data',[]): CL[c['id']]=c['attributes'].get('name')
out=[]
for off in range(0,600,100):
    s,d=R.api('GET',f'/events?limit=100&offset={off}&sort=-startDateTime&status=vod')
    rows=d.get('data',[])
    for e in rows:
        a=e['attributes']
        if a.get('startDateTime','')<'2026-11-21': continue
        g=a.get('gameInfo',{}); th=a.get('thumbnails') or {}
        out.append({'id':e['id'],'start':a.get('startDateTime'),'name':a.get('name'),'club':CL.get(a.get('clubId'),a.get('clubId')),
          'cats':a.get('categories'),'t1':g.get('team1Id'),'t2':g.get('team2Id'),
          'thumb':(th.get('hd') or {}).get('url') if isinstance(th.get('hd'),dict) else th.get('hd'),'sys':a.get('system',{}).get('name')})
    if not rows or rows[-1]['attributes'].get('startDateTime','')<'2026-11-21': break
print('N', len(out))
for o in out: print('EV', json.dumps(o, ensure_ascii=False))
