"""Ekipe 'ZIMSKA LIGA DOBERMANN' i 'CIJELI PRIJENOS' za kartice dugih snimaka."""
import json, requests, robot as R
L7=['6b0165086b9d6b74e6454e3a','6b0a11f22c4e84aed7480c93','6b0a11f35c2687b7a3cd195e','6b0a1165a315a70ed74b4087','6b0b5308239a96040b59272f','6b0b5309239a96040b592744','6b0c673d5c2687b7a3de9035']
def up(path):
    s3,d3=R.http('GET',R.API+'/files/signedUrl/temporary?contentType=image/png',None,{'X-Authorization':'Bearer '+R.login()})
    dd=d3.get('data',d3); dd=dd.get('attributes',dd)
    r=requests.put(dd['url'],data=open(path,'rb').read(),headers={'Content-Type':'image/png'}); print('UP',path,r.status_code); return dd['fileKey']
ids=[]
for name,short,logo in [('ZIMSKA LIGA DOBERMANN','DOBERMANN','../docs/thumbs/cijeli/dobermann.png'),('CIJELI PRIJENOS','CIJELI','../docs/thumbs/cijeli/legacy.png')]:
    s,d=R.api('GET','/teams?limit=20&search='+requests.utils.quote(name))
    ex=[t for t in d.get('data',[]) if t['attributes'].get('name')==name]
    if ex: tid=ex[0]['id']; print('POSTOJI',name,tid)
    else:
        s,d=R.api('POST','/teams',{'name':name,'shortName':short,'color':'#000000','tenant':R.TENANT,'sportType':'soccer','gender':'male','categories':[R.MAIN_CAT]})
        print('CREATE',name,s,json.dumps(d,ensure_ascii=False)[:300]); tid=d['data']['id']
        s,d=R.api('PATCH','/teams/'+tid,{'logo':up(logo)}); print('LOGO',name,s,'' if s==200 else str(d)[:200])
    ids.append(tid)
for i in L7:
    s,e=R.api('GET','/events/'+i); gi=e['data']['attributes'].get('gameInfo') or {}
    print('OLD',i,gi.get('team1Id'),gi.get('team2Id'),gi.get('team1'),gi.get('team2'))
    s,d=R.api('PATCH','/events/'+i,{'gameInfo':{'team1Id':ids[0],'team2Id':ids[1]}}); print('TEAMS',i,s,'' if s==200 else str(d)[:200])
