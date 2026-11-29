import robot as R, json
for q in ['TRNJE','ZAGOREC','GOŠK','GOSK','SOLIN','NERETVA','SESVETE','KUSTO','ZADAR','ADRIATIC']:
    s,d=R.api('GET','/teams?limit=30&search='+q)
    for t in d.get('data',[]):
        a=t['attributes']; lg=(a.get('images') or {}).get('logo') or {}
        print('TM', q, t['id'], a.get('name'), a.get('shortName'), (lg.get('big') or lg.get('medium') or {}).get('url'))
