import robot as R
eid='6b0a11f22c4e84aed7480c93'
s,d=R.api('PATCH',f'/events/{eid}',{'endDateTime':'2026-11-28T12:35:00.000Z'}); print('PATCH1',s,str(d)[:250])
s,d=R.api('GET',f'/events/{eid}'); a=d['data']['attributes']; print('NOVO1',a['startDateTime'],a['endDateTime'],a['status'])
