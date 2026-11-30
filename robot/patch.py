"""READ-ONLY: dump pretplata + Dobermann kategorija."""
import os, json
import robot as R
os.makedirs('/tmp/out', exist_ok=True)
s,d=R.api('GET','/subscriptions?limit=100')
print('LIST',s, type(d), (list(d.keys()) if isinstance(d,dict) else len(d)))
json.dump(d,open('/tmp/out/subs.json','w'),ensure_ascii=False,indent=1)
items=d.get('data',d) if isinstance(d,dict) else d
for x in items:
    a=x.get('attributes',x)
    print(x.get('id') or x.get('_id'), a.get('title') or a.get('name'), a.get('price'), a.get('duration'), a.get('offerStartDate'), a.get('offerEndDate'), a.get('renewable'))
for sid in ['6afc54419bf7a9c05b1496ce','6a0591a34b2fe40be79c9a53']:
    s,d=R.api('GET',f'/subscriptions/{sid}')
    print('ONE',sid,s); print(json.dumps(d,ensure_ascii=False,indent=1)[:6000])
s,d=R.api('GET','/categories?limit=200&search=DOBERMANN')
print('CATS',s); print(json.dumps(d,ensure_ascii=False)[:3000])
