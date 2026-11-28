import robot as R, json
body = {"name": "TEST REZ · 2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B", "clubId": "6b012effa0008c882924d9cd", "status": "vod", "permission": "club",
 "system": "69961836d23a5a0499c55b35",
 "startDateTime": "2026-11-28T07:18:00.000Z", "endDateTime": "2026-11-28T07:53:00.000Z",
 "gameInfo": {"team1Id": "6b0607355c2687b7a3b16a93", "team2Id": "6b0607340c8e9b9501ec0937"},
 "categories": [{"main": "6b09f832efeb8f2557544744", "sub": ["6b09f845b9ee9e5c814401db"]}],
 "mp4FileInfo": {"key": "temporary-video-upload/$5e820e41984045348b9a1b3d6a6fd8cd", "location": "https://pixellot-gl-prod.s3.amazonaws.com/temporary-video-upload%2F%245e820e41984045348b9a1b3d6a6fd8cd", "duration": 2100.002}}
body['system']={"id":"69961836d23a5a0499c55b35"}
s,d=R.api('GET','/events/6b0a11f22c4e84aed7480c93'); gi=d['data']['attributes']['gameInfo']; print('GI', json.dumps(gi)[:1500])
gi=dict(gi); gi['team1Id']="6b0607355c2687b7a3b16a93"; gi['team2Id']="6b0607340c8e9b9501ec0937"
for k in list(gi):
    if k.endswith('Logo') or k in ('team1Name','team2Name','team1Score','team2Score','score'): gi.pop(k)
body['gameInfo']=gi
gi.pop('team1','');gi.pop('team2','')
for k in ('team1Short','team2Short','team1Players','team2Players','score1','score2'): gi.pop(k,None)
body['gameInfo']=gi
for it in range(12):
    s,d=R.api('POST','/events',body); print('TRY', it, s, json.dumps(d)[:600])
    if s<300: print('CREATED', json.dumps(d)[:1500]); break
    errs=[e for x in d.get('errors',[]) for e in x.get('schemaErrors',[]) if e['schemaPath'].startswith('#/oneOf/0/')]
    if not errs: break
    e=errs[0]
    if e['keyword']=='additionalProperties':
        obj=body
        for part in [x for x in e['dataPath'].split('.') if x]: obj=obj[part]
        obj.pop(e['params']['additionalProperty']); continue
    print('STOP', e); break
