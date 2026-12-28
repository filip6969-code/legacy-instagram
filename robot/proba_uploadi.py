"""Samo čitanje: provjera vezanja na već ručno sređenim uploadima (stari nazivi iz loga)."""
import json, os, re, sys
sys.path.insert(0, os.getcwd())
from legacy_auto import postavke, dnevnik
from legacy_auto.pixellot import Pixellot
from legacy_auto.roboti import uploadi as U
cfg = postavke.ucitaj(); c = cfg['uploadi']
px = Pixellot('dry', dnevnik.Dnevnik('proba', 'dry', '/tmp/out'))
kam = lambda a: ((a.get('system') or {}).get('name') or '')[-2:]
E = []
for i, (stari, novi) in json.load(open('robot/truth.json')).items():
    a, s = px.event(i)
    if not a: print('NEMA', i, s); continue
    E.append((dict(a, id=i), stari, novi))
R = U.ucitaj_raspored(px, cfg, [(a, 1) for a, _, _ in E], c, kam)
ok = krivo = ne = 0
jed = lambda x: re.sub(r'[^A-Z0-9]', '', U._ascii(U.G.clean(re.sub(r'\(\d\. poluvrijeme\)', '', x))))
for a, stari, novi in E:
    tt = a['clubId'] == cfg['tika_taka']['klub']
    t, kako = U.povezi(dict(od=U.vrijeme(a['startDateTime']), naziv=stari, kamera=kam(a)), [x for x in R if x['tt'] == tt], c)
    ime = t and (t.get('name') or f"{t['grupa']} · {t['home']} vs {t['away']}")
    if t and jed(ime) == jed(novi): ok += 1; continue
    if t: krivo += 1
    else: ne += 1
    print('KRIVO' if t else 'NE VEŽE', a['startDateTime'][5:16], 'kam', kam(a), '|', stari, '| treba', novi, '| dobio', ime, kako)
print('REZULTAT točno', ok, 'krivo', krivo, 'ne veže', ne, 'od', len(E))
