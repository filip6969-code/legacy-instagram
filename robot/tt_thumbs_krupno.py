"""Samo čitanje: složi krupne TT thumbove (grb vs grb) za sve izrezane TT VOD-ove zadanih dana (u klupskim potkategorijama). Slike u /tmp/out/tt, popis + stari thumb u /tmp/out/tt/popis.json."""
import base64, datetime as dt, io, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault('LEGACY_OUT', '/tmp/out')
from legacy_auto import postavke, dnevnik
from legacy_auto.pixellot import Pixellot, atributi
from legacy_auto.roboti import thumb_slika as G
from legacy_auto.roboti.thumbs import Ekipe, cat_logo, find_url
from PIL import Image
DANI = sys.argv[1].split(',')
TT_MAIN = '6b1aeb1fb1241644304e4696'
px = Pixellot('dry', dnevnik.Dnevnik('tt_thumbs_novi', 'dry', '/tmp/out'))
cfg = postavke.ucitaj()
cats = {c['id']: atributi(c) for c in px.sve('/categories')}
mains = [v for v in cats.values() if (v.get('type') or '') == 'main']
ek = Ekipe(px, mains, ['ŽNK'], print)
tt_main = cats[TT_MAIN]
ras = json.load(open(os.path.join(ROOT, 'robot', 'raspored.json'), encoding='utf-8'))
slot = {}
def walk(o):
    if isinstance(o, dict):
        if o.get('homeId') and o.get('start', '')[:10] in DANI:
            slot[(o['homeId'], o['awayId'])] = o['start']
        for v in o.values(): walk(v)
    elif isinstance(o, list):
        for v in o: walk(v)
walk(ras)
os.makedirs('/tmp/out/tt', exist_ok=True)
popis = []
for e in px.sve('/events?sort=-createdAt', 1500):
    a = atributi(e)
    if (a.get('startDateTime') or '')[:10] not in DANI or a.get('isTest') or a.get('streamType') != 'vod' or not (a.get('name') or '').startswith('TIKA TAKA'):
        continue
    g = a.get('gameInfo') or {}
    if not (g.get('team1Id') and g.get('team2Id')) or 'CIJELI' in (g.get('team2') or '').upper() or 'cijeli prijenos' in a['name']:
        continue
    dijelovi = a['name'].split(' · ')
    god = dijelovi[2] if len(dijelovi) > 3 else ''
    st = slot.get((g.get('team1Id'), g.get('team2Id')))
    start = dt.datetime.fromisoformat((st or a['startDateTime']).replace('Z', '+00:00'))
    if not st: start += dt.timedelta(minutes=3)
    l = []
    for tid in (g.get('team1Id'), g.get('team2Id')):
        tm = ek.by_id(tid)
        l.append(find_url((tm or {}).get('images') or (tm or {}).get('logo')) if tm else None)
    ev = dict(main=G.clean(tt_main.get('name')), label='GODIŠTE ' + god if god else '', team1=g.get('team1'), team2=g.get('team2'),
              logo1=l[0], logo2=l[1], logo_kategorije=cat_logo(tt_main), start=start)
    out = f"/tmp/out/tt/{e['id']}.jpg"
    G.napravi(ev, out, cfg)
    popis.append(dict(id=e['id'], name=a['name'], staro=(a.get('thumbnails') or {}).get('hd'), grb1=bool(l[0]), grb2=bool(l[1])))
    print('THUMB', e['id'], 'slot' if st else 'start+3', a['name'], 'grb1=' + ('da' if l[0] else 'INICIJALI'), 'grb2=' + ('da' if l[1] else 'INICIJALI'), flush=True)
json.dump(popis, open('/tmp/out/tt/popis.json', 'w'), ensure_ascii=False, indent=1)
print('UKUPNO', len(popis))
