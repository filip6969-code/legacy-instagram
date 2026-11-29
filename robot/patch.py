import robot as R, json
ids=json.load(open('nl_ids.json')); TC={}; CC={}
def team(t):
    if not t: return None
    if t not in TC:
        s,d=R.api('GET','/teams/'+t)
        if s!=200: TC[t]={'id':t,'err':s}
        else:
            a=d['data']['attributes']; lg=(a.get('images') or {}).get('logo') or {}
            TC[t]={'id':t,'name':a.get('name'),'short':a.get('shortName'),'logo':(lg.get('big') or lg.get('large') or lg.get('medium') or {}).get('url')}
    return TC[t]
def cat(c):
    if c not in CC:
        s,d=R.api('GET','/categories/'+c); CC[c]=d['data']['attributes'].get('name') if s==200 else c
    return CC[c]
for i in ids:
    s,d=R.api('GET','/events/'+i); a=d['data']['attributes']; g=a.get('gameInfo') or {}
    subs=[cat(x) for c in a.get('categories') or [] for x in c.get('sub',[])]
    th=a.get('thumbnails') or {}
    print('NLEV', json.dumps({'id':i,'name':a.get('name'),'start':a.get('startDateTime'),'t1':team(g.get('team1Id')),'t2':team(g.get('team2Id')),'subs':subs,'cats':a.get('categories'),'thumbs':th,'clubId':a.get('clubId')},ensure_ascii=False))
