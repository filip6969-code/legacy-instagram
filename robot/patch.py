import robot as R, json, datetime as dt
OLD='6b0c5b255c2687b7a3de3877'
now=dt.datetime.now(dt.timezone.utc)
z=lambda t:t.strftime('%Y-%m-%dT%H:%M:%S.000Z')
s,d=R.api('GET','/events/'+OLD); a=d['data']['attributes']; print('OLD', a['status'], a['startDateTime'], a['endDateTime'])
for body in [{'endDateTime':z(now+dt.timedelta(minutes=1))},{'startDateTime':a['startDateTime'],'endDateTime':z(now+dt.timedelta(minutes=1))},{'status':'vod'}]:
    s,d=R.api('PATCH','/events/'+OLD,body); print('TRY', json.dumps(body), s, json.dumps(d)[:300] if s>=300 else 'OK')
    if s<300: break
s,d=R.api('GET','/events/'+OLD); a=d['data']['attributes']; print('NOW', a['status'], a['startDateTime'], a['endDateTime'])
