"""Dobermann pretplate. MODE=dry|apply"""
import os, json
import robot as R
MODE=os.environ.get('MODE','dry')
os.makedirs('/tmp/out', exist_ok=True)
s,d=R.api('GET',f'/categories/{R.MAIN_CAT}')
a=d.get('data',{}).get('attributes',{}) if isinstance(d,dict) else {}
print('MAIN',s,a.get('name'),json.dumps(a.get('relations'),ensure_ascii=False)[:1500])
subs=[R.SEASON]+list(R.GROUPS.values())
for c in subs:
    s,d=R.api('GET',f'/categories/{c}'); a=d.get('data',{}).get('attributes',{}) if isinstance(d,dict) else {}
    print('SUB',c,s,a.get('name'),a.get('type'),a.get('isHidden'))
CONTENT={"clip":{"player":True,"game":True,"playerAdvanced":True},"statistics":{"game":True,"team":True},"event":True}
GEO={"enabled":False,"type":"","countries":[],"regions":[]}
PKGS=[
 {"title":"ZIMSKA LIGA DOBERMANN-CIJELA LIGA","price":39.99,"currency":"EUR",
  "description":"Sve utakmice Zimske lige Dobermann uživo i na snimci, do kraja lige\nSva godišta i svi tereni, svaki vikend\nPropustio si tekmu? Snimka te čeka kad god stigneš\nJedna uplata, bez automatske obnove, vrijedi do 23.3.2027.",
  "duration":{"type":"fixedEndDate","contractEndDate":"2027-03-23T23:00:00.000Z"},
  "offerStartDate":"2026-11-30T16:00:00.000Z","offerEndDate":"2027-01-31T23:00:00.000Z"},
 {"title":"ZIMSKA LIGA DOBERMANN-VIKEND PASS","price":8,"currency":"EUR",
  "description":"Sve utakmice ovog vikenda uživo i na snimci\nUz to otključane i sve dosadašnje snimke lige\nVrijedi 4 dana od kupnje\nJednokratna uplata, bez automatske obnove",
  "duration":{"type":"period","length":4,"unit":"days"},
  "offerStartDate":"2026-12-03T23:00:00.000Z","offerEndDate":"2026-12-06T23:00:00.000Z"},
]
s,d=R.api('GET','/subscriptions?limit=100')
have={x['attributes']['title']:x['id'] for x in d.get('data',[])}
for p in PKGS:
    body=dict(p,access={"sub":subs},isRenewed=False,content=CONTENT,geoBlocking=GEO)
    print('PLAN',json.dumps(body,ensure_ascii=False))
    if p['title'] in have: print('VEC POSTOJI',have[p['title']]); continue
    if MODE!='apply': continue
    s,r=R.api('POST','/subscriptions',body); print('CREATE',s,json.dumps(r,ensure_ascii=False)[:1500])
