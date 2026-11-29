import robot as R, json
s,d=R.api('GET','/events?limit=20&sort=-startDateTime&search=USKOK')
for e in d.get('data',[]):
    a=e['attributes']
    if not a.get('startDateTime','').startswith('2026-11-28'): continue
    keys={k:a.get(k) for k in a if k not in ('graphics','sponsorsBanners','plugins','ppvTickets','urls','thumbnails','gameInfo','streamConfig','metaData','vidSwap')}
    print('UK', e['id'], json.dumps(keys,ensure_ascii=False)[:1800])
