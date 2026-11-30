"""Svi Dobermann eventi: stanje naplate. MODE=apply -> VOD premium -> members (staro se ispisuje)."""
import os, json, robot as R
MODE=os.environ.get('MODE','dry'); CLUB='6b012effa0008c882924d9cd'
seen={}
for st in ['vod','']:
    for off in range(0,1000,100):
        q=f'/events?limit=100&offset={off}&sort=-createdAt'+(f'&status={st}' if st else '')
        s,d=R.api('GET',q); rows=d.get('data',[]) if isinstance(d,dict) else []
        if s!=200: print('ERR',q,s,str(d)[:200]); break
        for e in rows:
            a=e['attributes']
            if a.get('clubId')==CLUB: seen[e['id']]=a
        if len(rows)<100 or (rows and rows[-1]['attributes'].get('createdAt','')<'2026-11-15'): break
print('UKUPNO',len(seen))
for i,a in sorted(seen.items(), key=lambda x:x[1].get('startDateTime','')):
    hd=((a.get('thumbnails') or {}).get('hd') or '')
    print('EV',i,a.get('status'),a.get('commerceType'),a.get('vodCommerceType'),a.get('isTest'),a.get('startDateTime','')[:16],a.get('endDateTime','')[11:16],'|',(a.get('name') or '')[:50],'| th:', 'custom' if 'thumbnails/' in hd else ('cam' if hd else 'NONE'))
    if MODE=='apply' and a.get('status') in ('vod','moving-to-vod') and a.get('vodCommerceType')=='premium' and not (a.get('name') or '').startswith('TEST'):
        s2,d2=R.api('PATCH','/events/'+i,{'vodCommerceType':'members'}); print('MEMBERS',i,'staro=premium',s2, '' if s2==200 else str(d2)[:200])
