"""READ-ONLY: imaju li današnji Dobermann VOD-ovi video."""
import json, robot as R
s,d=R.api('GET','/events?limit=100&sort=-createdAt&status=vod')
first=True
for e in d.get('data',[]):
    a=e['attributes']
    if a.get('createdAt','')<'2026-11-30' or a.get('clubId')!='6b012effa0008c882924d9cd': continue
    if first:
        print('KEYS',sorted(a.keys())); first=False
        print('SAMPLE',json.dumps({k:a.get(k) for k in a if any(x in k.lower() for x in ['vod','hls','url','mp4','dur','stream','upload','file','media','proc','ready'])},ensure_ascii=False)[:2500])
    vk={k:a.get(k) for k in a if any(x in k.lower() for x in ['hls','mp4','duration','vodstatus','processing','uploadstatus'])}
    print('V',e['id'],a.get('name')[:40],json.dumps(vk,ensure_ascii=False)[:400])
