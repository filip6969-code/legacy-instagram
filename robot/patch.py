import robot as R, json
for eid in ('6b0b42b65c2687b7a3d636db',):
    s,d=R.api('GET','/events/'+eid); a=d['data']['attributes']
    print('ST', eid, a['status'], a.get('streamType'), a.get('type'), json.dumps(a.get('urls'))[:300], json.dumps(a.get('metaData'))[:300], a.get('updatedAt'))
