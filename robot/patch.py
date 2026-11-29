import robot as R, json
for eid in ['6b0aee125c2687b7a3d34d8f','6b0af0c049219efd13317b83','6b0ac48849219efd13302426']:
    s,d=R.api('GET','/events/'+eid); a=d['data']['attributes']
    print('PRIJE', eid, a.get('name'), a.get('status'), 'isTest=',a.get('isTest'), a.get('permission'), a.get('clubId'))
    s,d=R.api('PATCH','/events/'+eid,{'isTest':True})
    print('PATCH', eid, s, str(d)[:300] if s>=300 else '')
    s,d=R.api('GET','/events/'+eid); print('POSLIJE', eid, 'isTest=', d['data']['attributes'].get('isTest'))
