import robot as R
for eid in ['6b0a11f22c4e84aed7480c93']:
    s, d = R.api('GET', f'/events/{eid}'); a = d['data']['attributes']
    print('STATUS', a['name'], a['startDateTime'], a['status'], {k: a.get(k) for k in ('systemStatus','productionStatus','streamStatus','liveStatus') if a.get(k) is not None})
