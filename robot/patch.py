import robot as R, json
EID='6b0c673d5c2687b7a3de9035'
s,d=R.api('GET','/events/'+EID); a=d['data']['attributes']; print('PRIJE', a['status'], a['startDateTime'], a['endDateTime'])
s,d=R.api('PATCH','/events/'+EID,{'endDateTime':'2026-11-29T19:15:00.000Z'}); print('PATCH', s, json.dumps(d)[:300] if s>=300 else 'OK')
s,d=R.api('GET','/events/'+EID); a=d['data']['attributes']; print('POSLIJE', a['status'], a['startDateTime'], a['endDateTime'])
