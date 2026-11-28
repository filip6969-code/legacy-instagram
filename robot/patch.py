import robot as R, json
s,d=R.api('GET','/events/6b0b3e8b49219efd133442cf'); a=d['data']['attributes']
print('NEW', a['status'], json.dumps(a.get('urls')), json.dumps(a.get('thumbnails'))[:300])
