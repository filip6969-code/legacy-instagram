"""READ-ONLY: Dobermann VOD-ovi kreirani danas (upload s kamere)."""
import robot as R
s,d=R.api('GET','/events?limit=100&sort=-createdAt&status=vod')
for e in d.get('data',[]):
    a=e['attributes']
    if a.get('createdAt','')<'2026-11-30' or a.get('clubId')!='6b012effa0008c882924d9cd': continue
    print('VOD',e['id'],a.get('createdAt'),a.get('startDateTime'),a.get('endDateTime'),'|',a.get('name'))
s,d=R.api('GET','/events?limit=100&sort=-createdAt')
for e in d.get('data',[]):
    a=e['attributes']
    if a.get('createdAt','')<'2026-11-30' or a.get('clubId')!='6b012effa0008c882924d9cd' or a.get('status')=='vod': continue
    print('OTHER',e['id'],a.get('status'),a.get('createdAt'),a.get('startDateTime'),'|',a.get('name'))
