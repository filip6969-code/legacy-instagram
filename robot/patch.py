import robot as R, json
body = {"name": "TEST REZ 2 · 2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B", "clubId": "6b012effa0008c882924d9cd", "status": "vod", "permission": "club",
 "streamType": "vod", "location": {"name": ""},
 "streamConfig": {"hd": {"target": "app"}, "pano": {"target": "app"}},
 "system": {"id": "69961836d23a5a0499c55b35"},
 "startDateTime": "2026-11-28T07:18:00.000Z", "endDateTime": "2026-11-28T07:53:00.000Z",
 "gameInfo": {"name": "soccer", "type": "game", "team1Id": "6b0607355c2687b7a3b16a93", "team2Id": "6b0607340c8e9b9501ec0937", "team1Color": "#000000", "team2Color": "#000000", "autoProduction": "true", "cameraAutoProduction": "auto-camera", "numberOfPlayers": "8x8", "gender": "male"},
 "categories": [{"main": "6b09f832efeb8f2557544744", "sub": ["6b09f845b9ee9e5c814401db"]}],
 "mp4FileInfo": {"key": "temporary-video-upload/$5e820e41984045348b9a1b3d6a6fd8cd", "location": "https://pixellot-gl-prod.s3.amazonaws.com/temporary-video-upload%2F%245e820e41984045348b9a1b3d6a6fd8cd", "duration": 2100.002}}
for it in range(10):
    s,d=R.api('POST','/events',body); print('TRY', it, s, json.dumps(d)[:700])
    if s<300: 
        a=d['data']['attributes']; print('CREATED', d['data']['id'], a.get('type'), a.get('streamType'), a.get('status'), json.dumps(a.get('urls'))); break
    errs=[e for x in d.get('errors',[]) for e in x.get('schemaErrors',[]) if e['schemaPath'].startswith('#/oneOf/0/')]
    if not errs: break
    e=errs[0]
    if e['keyword']=='additionalProperties':
        obj=body
        for part in [x for x in e['dataPath'].split('.') if x]: obj=obj[part]
        obj.pop(e['params']['additionalProperty']); continue
    print('STOP', e); break
