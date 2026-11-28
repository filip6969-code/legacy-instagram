"""Pomakne start jednog eventa. python robot/pomak.py <eventId> <novi start ISO Z>"""
import sys, robot as R
eid, start = sys.argv[1], sys.argv[2]
s, d = R.api('GET', f'/events/{eid}')
a = d['data']['attributes']; print('STARO', a['name'], a['startDateTime'], a['endDateTime'], a['status'])
s, d = R.api('PATCH', f'/events/{eid}', {'startDateTime': start})
print('PATCH', s, str(d)[:400])
s, d = R.api('GET', f'/events/{eid}')
a = d['data']['attributes']; print('NOVO', a['startDateTime'], a['endDateTime'], a['status'])
