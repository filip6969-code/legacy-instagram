import robot as R, json, datetime as dt
P=lambda s: dt.datetime.fromisoformat(s.replace('Z','+00:00'))
s,d=R.api('GET','/events?limit=100&sort=-createdAt&status=vod')
first=True
for e in d.get('data',[]):
    a=e['attributes']
    if a.get('clubId')!='6b012effa0008c882924d9cd' or a.get('createdAt','')<'2026-11-28T21' or (a.get('name') or '').startswith('TEST'): continue
    if (P(a['endDateTime'])-P(a['startDateTime'])).total_seconds()>50*60 or a.get('vodCommerceType')=='members': continue
    s2,d2=R.api('PATCH','/events/'+e['id'],{'vodCommerceType':'members'})
    if first and s2>=300: print('ERRFULL', json.dumps(d2)); first=False
    s3,d3=R.api('GET','/events/'+e['id']); print('VOD', e['id'], (a.get('name') or '')[:45], '->', s2, d3['data']['attributes'].get('vodCommerceType'))
