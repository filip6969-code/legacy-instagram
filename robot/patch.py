import json, robot as R
s,d=R.api('GET','/categories/6b0604922143c4abda346c63'); print('SUB',s,json.dumps(d,ensure_ascii=False)[:3000])
s,d=R.api('GET','/categories/6b012f9b6b9d6b74e643af15/sub?limit=50'); print('SUBS',s,json.dumps([(x['id'],x['attributes'].get('name'),x['attributes'].get('order')) for x in d.get('data',[])],ensure_ascii=False) if s==200 else str(d)[:300])
