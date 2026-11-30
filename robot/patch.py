"""Vikend pass: prodaja otvorena odmah do kraja lige (Toni). Staro stanje se ispisuje."""
import os, json
import robot as R
sid='6b0d96f4b5146de96f03e511'
s,d=R.api('GET',f'/subscriptions/{sid}'); a=d['data']['attributes']; print('OLD',a.get('offerStartDate'),a.get('offerEndDate'))
if os.environ.get('MODE')=='apply':
    s,d=R.api('PATCH',f'/subscriptions/{sid}',{'offerStartDate':'2026-11-30T15:50:00.000Z','offerEndDate':'2027-03-23T23:00:00.000Z'})
    a=d.get('data',{}).get('attributes',{}); print('PATCH',s,a.get('offerStartDate'),a.get('offerEndDate'),json.dumps(d,ensure_ascii=False)[:300] if s!=200 else '')
s,d=R.api('GET','/subscriptions/6b0d96f45c2687b7a3e68b9e'); a=d['data']['attributes']; print('LIGA',a.get('offerStartDate'),a.get('offerEndDate'),a.get('duration'))
