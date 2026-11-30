"""Kategorija CIJELI PRIJENOSI: kreiraj, prebaci 7 dugih VOD-ova (ime + thumb), dodaj u pakete, sakrij 3 prazna eventa."""
import os, json, requests, robot as R
MODE=os.environ.get('MODE','dry')
NAME='CIJELI PRIJENOSI'
L7={'6b0165086b9d6b74e6454e3a':'Subota 21.11. · Cijeli prijenos 10:35–15:20',
 '6b0a11f22c4e84aed7480c93':'Subota 28.11. · Cijeli prijenos 07:55–13:25',
 '6b0a11f35c2687b7a3cd195e':'Subota 28.11. · Cijeli prijenos 13:30–14:41',
 '6b0a1165a315a70ed74b4087':'Subota 28.11. · Cijeli prijenos 18:55–20:40',
 '6b0b5308239a96040b59272f':'Nedjelja 29.11. · Cijeli prijenos 08:00–13:25',
 '6b0b5309239a96040b592744':'Nedjelja 29.11. · Cijeli prijenos 13:30–18:40',
 '6b0c673d5c2687b7a3de9035':'Nedjelja 29.11. · Cijeli prijenos 18:58–19:56'}
EMPTY=['6b014e1894c8de7d4e3afa68','6b0161d4e92e8299017efc03','6b0c5b255c2687b7a3de3877']
PKGS=['6b0d96f45c2687b7a3e68b9e','6b0d96f4b5146de96f03e511']
s,d=R.api('GET',f'/categories?limit=100&search={requests.utils.quote(NAME)}')
ex=[c for c in d.get('data',[]) if c['attributes'].get('name')==NAME] if s==200 else []
print('POSTOJI',[c['id'] for c in ex], s)
if ex: CAT=ex[0]['id']
elif MODE=='apply':
    s,g=R.api('GET','/categories/6b0604922143c4abda346c63'); ga=g['data']['attributes']
    def up(url,ct):
        b=requests.get(url,timeout=60).content
        s3,d3=R.http('GET',R.API+f'/files/signedUrl/temporary?contentType={ct}',None,{'X-Authorization':'Bearer '+R.login()})
        dd=d3.get('data',d3); dd=dd.get('attributes',dd)
        r=requests.put(dd['url'],data=b,headers={'Content-Type':ct}); print('UP',url[-30:],r.status_code); return dd['fileKey']
    post={k:[{'target':p.get('target','None'),'imageUrl':up(p['imageUrl'],'image/jpeg')} for p in v] for k,v in ga['posters'].items()}
    body={'name':NAME,'type':'sub','tenant':R.TENANT,'color':ga.get('color','#000000'),'logo':up(ga['logo'],'image/png'),'posters':post,'permission':'public','isHidden':False}
    s,c=R.api('POST','/categories',body); print('CREATE',s,json.dumps(c,ensure_ascii=False)[:400])
    if s>=300: raise SystemExit('kategorija nije kreirana')
    CAT=c['data']['id']
else: CAT='(novi)'
for i,name in L7.items():
    s,e=R.api('GET','/events/'+i); a=e['data']['attributes']
    print('OLD',i,a.get('status'),json.dumps({'name':a.get('name'),'categories':a.get('categories'),'thumb':(a.get('thumbnails') or {}).get('hd')},ensure_ascii=False)[:400])
    if MODE!='apply': print('PLAN',i,'->',name); continue
    s2,d2=R.api('PATCH','/events/'+i,{'name':name,'categories':[{'main':R.MAIN_CAT,'sub':[CAT]}]}); print('PATCH',i,s2,'' if s2==200 else str(d2)[:250])
    th=f'../docs/thumbs/cijeli/{i}.jpg'
    s3,d3=R.http('GET',R.API+'/files/signedUrl/temporary?contentType=image/jpeg',None,{'X-Authorization':'Bearer '+R.login()})
    dd=d3.get('data',d3); dd=dd.get('attributes',dd)
    r=requests.put(dd['url'],data=open(th,'rb').read(),headers={'Content-Type':'image/jpeg'})
    s4,d4=R.api('PATCH','/events/'+i,{'thumbnails':{'hd':dd['fileKey']}}); print('THUMB',i,r.status_code,s4,'' if s4==200 else str(d4)[:200])
for p in PKGS:
    s,d=R.api('GET','/subscriptions/'+p); acc=d['data']['attributes']['access'].get('sub',[])
    print('PKG',p,'staro',len(acc))
    if MODE=='apply' and CAT not in acc:
        s,d=R.api('PATCH','/subscriptions/'+p,{'access':{'sub':acc+[CAT]}}); print('PKGPATCH',p,s,'' if s==200 else str(d)[:250])
for i in EMPTY:
    s,e=R.api('GET','/events/'+i); a=e['data']['attributes']; print('EMPTY',i,a.get('status'),a.get('isTest'),a.get('name'))
    if MODE=='apply':
        s2,d2=R.api('PATCH','/events/'+i,{'isTest':True}); print('HIDE',i,s2,'' if s2==200 else str(d2)[:200])
print('CAT',CAT)
