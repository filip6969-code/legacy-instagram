import robot as R, json
for eid in ['6b0c32fdac35ab46ec4b8509','6b0d6eed5c2687b7a3e51e43','6b0a116698af0063af23d33d']:
    s,d=R.api('GET','/events/'+eid)
    if s!=200: print('ATTR', eid, s); continue
    a=d['data']['attributes']
    print('ATTR', eid, a.get('name'), 'mainBEId', a.get('mainBEId'))
    for k,v in a.items():
        if any(x in k.lower() for x in ('commerce','price','pay','premium','member','paywall','monet','package','access','ott','free','ticket','plan','tier','vidswap','extension')): print('  KEY', k, json.dumps(v)[:300])
    print('  KEYS', sorted(a.keys()))
