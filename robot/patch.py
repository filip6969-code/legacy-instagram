"""Cijela liga: prodaja od odmah."""
import os, json
import robot as R
sid='6b0d96f45c2687b7a3e68b9e'
s,d=R.api('GET',f'/subscriptions/{sid}'); a=d['data']['attributes']; print('OLD',a.get('offerStartDate'),a.get('offerEndDate'))
s,d=R.api('PATCH',f'/subscriptions/{sid}',{'offerStartDate':'2026-11-30T15:40:00.000Z','offerEndDate':'2027-01-31T23:00:00.000Z'})
a=d.get('data',{}).get('attributes',{}); print('PATCH',s,a.get('offerStartDate'),a.get('offerEndDate'),'' if s==200 else json.dumps(d)[:300])
