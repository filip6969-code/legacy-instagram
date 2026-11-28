import robot as R, json, re
eid='6b0a11f22c4e84aed7480c93'
s,d=R.api('GET',f'/events/{eid}'); a=d['data']['attributes']
print('KEYS', sorted(a.keys()))
def walk(o,p=''):
    if isinstance(o,dict):
        for k,v in o.items(): walk(v,p+'.'+k)
    elif isinstance(o,list):
        for i,v in enumerate(o[:5]): walk(v,p+f'[{i}]')
    elif isinstance(o,str) and ('http' in o or o.endswith(('.mp4','.m3u8'))):
        print('URL', p, o[:300])
walk(a)
for k in ('vod','vods','media','mp4FileInfo','urls','video','assets','production'):
    if k in a: print('FIELD', k, json.dumps(a[k])[:800])
