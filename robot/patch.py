"""Opisi Dobermann pretplata: dodani highlighti. Staro stanje se ispisuje."""
import os, json
import robot as R
NEW={
 '6b0d96f45c2687b7a3e68b9e':"Sve utakmice Zimske lige Dobermann uživo i na snimci, do kraja lige\nSva godišta i svi tereni, svaki vikend\nIzradi highlighte i sačuvaj najbolje trenutke\nJedna uplata, bez automatske obnove, vrijedi do 23.3.2027.",
 '6b0d96f4b5146de96f03e511':"Sve utakmice ovog vikenda uživo i na snimci\nUz to otključane i sve dosadašnje snimke lige\nIzradi highlighte i sačuvaj najbolje trenutke\nVrijedi 4 dana od kupnje, bez automatske obnove",
}
for sid,desc in NEW.items():
    s,d=R.api('GET',f'/subscriptions/{sid}'); print('OLD',sid,json.dumps(d['data']['attributes'].get('description'),ensure_ascii=False))
    if os.environ.get('MODE')!='apply': continue
    s,d=R.api('PATCH',f'/subscriptions/{sid}',{'description':desc}); print('PATCH',sid,s,json.dumps(d,ensure_ascii=False)[:300])
