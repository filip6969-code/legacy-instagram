import json, robot as R
s,d=R.api('GET','/teams/6b0607332143c4abda3489be'); print('TEAM',s,json.dumps(d,ensure_ascii=False)[:2500])
