import robot as R, json, re, urllib.request
s,d=R.api('GET','/events?limit=100&sort=-createdAt')
for e in d.get('data',[]):
    a=e['attributes']
    if a.get('clubId')!='6b012effa0008c882924d9cd' or not a.get('startDateTime','').startswith('2026-11-28') or a.get('status')!='vod': continue
    u=(a.get('urls') or {}).get('hd') or ''
    dur=None
    try:
        m=urllib.request.urlopen(u,timeout=20).read().decode()
        sub=[l for l in m.splitlines() if l and not l.startswith('#')]
        if sub and '#EXTINF' not in m:
            base=u.rsplit('/',1)[0]+'/'; m=urllib.request.urlopen(base+sub[0],timeout=20).read().decode()
        dur=sum(float(x) for x in re.findall(r'#EXTINF:([\d.]+)',m))
    except Exception as ex: dur=str(ex)[:40]
    print('DUR', e['id'], a['startDateTime'], a['endDateTime'], a.get('name'), dur)
    print('URL', e['id'], u)
