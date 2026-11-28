import sys, json, robot as R
plan = [
 ('6b0a11f35c2687b7a3cd195e', {'startDateTime':'2026-11-28T12:40:00.000Z','endDateTime':'2026-11-28T17:50:00.000Z'}),
 ('6b0a11f22c4e84aed7480c93', {'endDateTime':'2026-11-28T12:35:00.000Z'}),
 ('6b0a1165a315a70ed74b4087', {'startDateTime':'2026-11-28T17:55:00.000Z','endDateTime':'2026-11-28T19:40:00.000Z'}),
]
for i,(eid,body) in enumerate(plan):
    s,d = R.api('GET', f'/events/{eid}'); a=d['data']['attributes']
    print('STARO', eid, a['startDateTime'], a['endDateTime'], a['status'])
    s,d = R.api('PATCH', f'/events/{eid}', body)
    print('PATCH', eid, s, str(d)[:300])
    if i==0 and s>=300:
        print('STOP: event 2 se ne da pomaknuti, event 1 NE produzujem (preklapanje)'); 
        plan=[plan[2]]; 
        s,d = R.api('PATCH', f'/events/{plan[0][0]}', plan[0][1]); print('PATCH', plan[0][0], s, str(d)[:300]); break
