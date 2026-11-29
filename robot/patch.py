import robot as R, json, requests
L=json.load(open('nl_thumbs.json')); H={'X-Authorization':'Bearer '+R.login()}
for e in L:
    blob=open(f"../docs/thumbs/2nl/{e['id']}.jpg",'rb').read()
    s,d=R.http('GET',R.API+'/files/signedUrl/temporary?contentType=image/jpeg',None,{'X-Authorization':'Bearer '+R.login()})
    dd=d.get('data',d); dd=dd.get('attributes',dd)
    r=requests.put(dd['url'],data=blob,headers={'Content-Type':'image/jpeg'})
    s,d=R.api('PATCH','/events/'+e['id'],{'thumbnails':{'hd':dd['fileKey']}})
    u=(((d.get('data') or {}).get('attributes') or {}).get('thumbnails') or {}).get('hd') if s<300 else None
    print('TH', e['id'], e['n'], r.status_code, s, (json.dumps(u) if u else str(d)[:200])[:160])
