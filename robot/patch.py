import robot as R, json
s,d=R.api('GET','/events/6b0a11f35c2687b7a3cd195e'); a=d['data']['attributes']; print('E2', json.dumps(a.get('urls')))
