import robot as R, json, datetime as dt
EID='6b0c673d5c2687b7a3de9035'
end=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=1)).strftime('%Y-%m-%dT%H:%M:%S.000Z')
s,d=R.api('PATCH','/events/'+EID,{'endDateTime':end}); print('PATCH', end, s, json.dumps(d)[:300] if s>=300 else 'OK')
s,d=R.api('GET','/events/'+EID); a=d['data']['attributes']; print('POSLIJE', a['status'], a['endDateTime'])
