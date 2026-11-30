import os, re, json, urllib.request
os.environ['MODE']='apply'; os.environ['ONLY']='6b0d6eed5c2687b7a3e51e43'
exec(open('fix_vods.py').read())
s,d=R.api('GET','/events/6b0d6eed5c2687b7a3e51e43'); a=d['data']['attributes']; u=(a.get('urls') or {}).get('hd') or ''
try:
    m=urllib.request.urlopen(u,timeout=20).read().decode(); sub=[l for l in m.splitlines() if l and not l.startswith('#')]
    if '#EXTINF' not in m: m=urllib.request.urlopen(u.rsplit('/',1)[0]+'/'+sub[0],timeout=20).read().decode()
    dur=sum(float(x) for x in re.findall(r'#EXTINF:([\d.]+)',m))/60
except Exception as ex: dur=str(ex)
print('AFTER', a.get('name'), json.dumps(a.get('categories')), json.dumps((a.get('thumbnails') or {}).get('hd'))[:150], 'video min', dur)
