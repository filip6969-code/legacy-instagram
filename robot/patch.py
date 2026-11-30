import json, robot as R
s,d=R.api('GET','/categories/6b0da97ef6d34768b62f8419'); print('REL',s,json.dumps(d['data']['attributes'].get('relations')))
