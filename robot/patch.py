import robot as R, json, datetime as dt
P=lambda s: dt.datetime.fromisoformat(s.replace('Z','+00:00'))
s,d=R.api('GET','/events?limit=100&sort=-createdAt&status=vod')
n=0
for e in d.get('data',[]):
    a=e['attributes']
    if a.get('clubId')!='6b012effa0008c882924d9cd' or a.get('createdAt','')<'2026-11-28T21' or (a.get('name') or '').startswith('TEST'): continue
    if (P(a['endDateTime'])-P(a['startDateTime'])).total_seconds()>50*60: continue
    old=(a.get('commerceType'),a.get('vodCommerceType'))
    s2,d2=R.api('PATCH','/events/'+e['id'],{'commerceType':'members','vodCommerceType':'members'})
    s3,d3=R.api('GET','/events/'+e['id']); b=d3['data']['attributes']
    print('COM', e['id'], a['startDateTime'][5:16], (a.get('name') or '')[:45], old, '->', s2, (b.get('commerceType'),b.get('vodCommerceType')), str(d2)[:150] if s2>=300 else '')
    n+=1
print('UKUPNO', n)
