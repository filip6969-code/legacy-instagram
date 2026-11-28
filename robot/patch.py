import robot as R, json
for eid in ['6b0a11f22c4e84aed7480c93','6b0a11f35c2687b7a3cd195e']:
    s,d=R.api('GET',f'/events/{eid}'); a=d['data']['attributes']
    print('ST', eid, a.get('status'), a.get('startDateTime'), a.get('endDateTime'), json.dumps({k:v for k,v in a.items() if any(x in k.lower() for x in ('status','stream','error','state','system'))})[:600])
