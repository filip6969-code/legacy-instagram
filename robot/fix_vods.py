"""Uploadane Dobermann tekme: kategorija skupine, ime, ekipe, thumbnail.
MODE=dry|apply, ONLY=eventId,eventId (opcionalno)"""
import os, json, datetime as dt, requests
import robot as R
MODE=os.environ.get('MODE','dry'); ONLY=[x for x in os.environ.get('ONLY','').split(',') if x]
FORCE=dict(x.split('=') for x in os.environ.get('FORCE','').split(',') if x)  # adminId=oldEventId (ručno mapiranje)
M=json.load(open('raspored.json'))
P=lambda s: dt.datetime.fromisoformat(s.replace('Z','+00:00'))
s,d=R.api('GET','/events?limit=100&sort=-createdAt&status=vod')
for e in d.get('data',[]):
    a=e['attributes']
    if a.get('clubId')!='6b012effa0008c882924d9cd' or a.get('createdAt','')<'2026-11-28T21' : continue
    if ONLY and e['id'] not in ONLY: continue
    st,en=P(a['startDateTime']),P(a['endDateTime']); mins=(en-st).total_seconds()/60
    if e['id'] not in FORCE and (mins>50 or (a.get('name') or '').startswith('TEST')): continue
    if e['id'] in FORCE:
        m=next(x for x in M if x['oldEventId']==FORCE[e['id']])
    else:
        cand=[m for m in M if st-dt.timedelta(minutes=10)<=P(m['start'])<=en]
        if not cand: print('NEMA', e['id'], a['startDateTime'], a.get('name')); continue
        m=min(cand,key=lambda m:abs((P(m['start'])-st).total_seconds()-300))
    name=f"{m['group']} · {m['home']} vs {m['away']}"
    gi=dict(a.get('gameInfo') or {}); gi['team1Id']=m['homeId']; gi['team2Id']=m['awayId']
    body={'name':name,'categories':[{'main':R.MAIN_CAT,'sub':[R.SEASON,R.GROUPS[m['group']]]}],'gameInfo':{'team1Id':m['homeId'],'team2Id':m['awayId']}}
    th=f"../docs/thumbs/dobermann-28-29-11/{m['oldEventId']}.jpg"
    print('PLAN', e['id'], a['startDateTime'][5:16], f'{mins:.0f}min', '|', a.get('name'), '->', name, '| thumb', os.path.exists(th))
    if MODE!='apply': continue
    print('OLD', e['id'], json.dumps({'name':a.get('name'),'categories':a.get('categories'),'thumbnails':a.get('thumbnails'),'gameInfo':a.get('gameInfo')},ensure_ascii=False)[:600])
    s2,d2=R.api('PATCH','/events/'+e['id'],body); print('PATCH', e['id'], s2, str(d2)[:200] if s2>=300 else '')
    if a.get('vodCommerceType')!='members':
        s5,d5=R.api('PATCH','/events/'+e['id'],{'vodCommerceType':'members'}); print('MEMBERS', e['id'], s5)
    if os.path.exists(th) and not ((a.get('thumbnails') or {}).get('hd') or '').count('thumbnails/'):
        s3,d3=R.http('GET',R.API+'/files/signedUrl/temporary?contentType=image/jpeg',None,{'X-Authorization':'Bearer '+R.login()})
        dd=d3.get('data',d3); dd=dd.get('attributes',dd)
        r=requests.put(dd['url'],data=open(th,'rb').read(),headers={'Content-Type':'image/jpeg'})
        s4,d4=R.api('PATCH','/events/'+e['id'],{'thumbnails':{'hd':dd['fileKey']}}); print('THUMB', e['id'], r.status_code, s4)
