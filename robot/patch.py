import json, robot as R
i='6b0c673d5c2687b7a3de9035'
for body in [{'gameInfo':{'type':'other'}},{'gameInfo':{'type':'other','team1Id':'6b0607332143c4abda3489be','team2Id':'6b0607280c8e9b9501ec084a'}}]:
    s,d=R.api('PATCH','/events/'+i,body); print('TRY',json.dumps(body),s,'' if s==200 else json.dumps(d)[:400])
    if s==200: break
s,e=R.api('GET','/events/'+i); gi=e['data']['attributes'].get('gameInfo'); print('NEWGI',gi.get('type'),gi.get('team1'),gi.get('team2'))
