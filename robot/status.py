"""Samo čitanje: status i video URL-ovi eventa. python status.py id,id (zadano stari primjer)."""
import json, sys
import robot as R
ids = (sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else '6b0a11f22c4e84aed7480c93').split(',')
for eid in ids:
    s, d = R.api('GET', f'/events/{eid.strip()}'); a = d['data']['attributes']
    print('STATUS', eid, a['name'], a['startDateTime'], a['endDateTime'], a['status'], a.get('streamType'),
          {k: a.get(k) for k in ('systemStatus','productionStatus','streamStatus','liveStatus') if a.get(k) is not None})
    print('URLS', eid, json.dumps(a.get('urls'))[:3000])
