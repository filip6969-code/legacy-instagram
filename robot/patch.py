import json, robot as R
i='6b0c673d5c2687b7a3de9035'
s,e=R.api('GET','/events/'+i); print('OLDGI',json.dumps(e['data']['attributes'].get('gameInfo'),ensure_ascii=False)[:600])
for body in [{'gameInfo':{'team1Id':None,'team2Id':None}},{'gameInfo':{'team1Id':'','team2Id':''}}]:
    s,d=R.api('PATCH','/events/'+i,body); print('TRY',json.dumps(body),s,'' if s==200 else json.dumps(d)[:300])
    if s==200: break
s,e=R.api('GET','/events/'+i); print('NEWGI',json.dumps(e['data']['attributes'].get('gameInfo'),ensure_ascii=False)[:600])
s,d=R.api('GET','/teams?limit=5'); print('TEAMS',s,json.dumps(d,ensure_ascii=False)[:800])
