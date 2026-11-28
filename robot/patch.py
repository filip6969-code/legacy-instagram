import robot as R, json
s,d=R.api('GET','/events/6b0b3e8b49219efd133442cf'); a=d['data']['attributes']
print('FULL', json.dumps({k:v for k,v in a.items() if k not in ('graphics','sponsorsBanners','plugins','ppvTickets')})[:4000])
s,d=R.api('GET','/events?limit=20&sort=-createdAt&search=TEST REZ'); print('LIST', s, [ (e['id'],e['attributes'].get('status')) for e in d.get('data',[])])
