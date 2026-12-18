"""Uploadi s kamera (Control app, CSV rez, imaju panoramu) zamjenjuju naše cloud rezove (bez panorame).

  python cut/uploadi_sredi.py --dan 2026-12-13 --kamere 82,81,74 [--od 2026-12-18] [--sakrij id,id] [--mode dry|apply]

Za svaki upload (streamType vod, bez mp4FileInfo, kreiran od --od, ima video) na zadanoj kameri:
  - nađe naš stari rez iste tekme (ista kamera, mp4FileInfo, početak unutar 10 min, najveće preklapanje),
  - uploadu prepiše naziv, kategorije, ekipe (team1Id/team2Id) i thumbnail sa starog reza
    (stari rez je već bio sređen i provjeren na stranici), plus vodCommerceType ako se razlikuje,
  - stari rez sakrije (isTest true). Ništa se ne briše.
--sakrij: dodatni eventi za isTest (npr. prazne kopije uploada bez videa).
Dry (zadano) šalje samo GET.
"""
import argparse, datetime as dt, json, os, sys, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault('LEGACY_OUT', '/tmp/out')
from legacy_auto import dnevnik
from legacy_auto.pixellot import Pixellot, atributi, thumb_sjeo

OUT = os.environ['LEGACY_OUT']; os.makedirs(OUT, exist_ok=True)
t_ = lambda s: dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
lok = lambda s: (t_(s) + dt.timedelta(hours=1)).strftime('%H:%M')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dan', required=True); ap.add_argument('--kamere', required=True)
    ap.add_argument('--od', default='2026-12-18'); ap.add_argument('--sakrij', default='')
    ap.add_argument('--mode', default='dry', choices=['dry', 'apply'])
    arg = ap.parse_args()
    dn = dnevnik.Dnevnik('uploadi_sredi', arg.mode, OUT)
    px = Pixellot(arg.mode, dn)
    kam = {k.strip() for k in arg.kamere.split(',') if k.strip()}
    evs = []
    for e in px.sve('/events?sort=-createdAt', 2000):
        a = atributi(e); a['id'] = e['id']
        if (a.get('startDateTime') or '').startswith(arg.dan) and a.get('status') != 'deleted':
            evs.append(a)
    cam = lambda a: ((a.get('system') or {}).get('name') or '')[-2:]
    hdok = lambda a: bool((a.get('urls') or {}).get('hd')) if isinstance(a.get('urls'), dict) else False
    novi = [a for a in evs if cam(a) in kam and a.get('streamType') == 'vod'
            and (a.get('createdAt') or '') >= arg.od and not a.get('isTest')]
    # naši rezovi: VOD (ne zixi dugi live) na istoj kameri, kreiran prije uploada; mp4FileInfo se u popisu ne vraća uvijek
    stari = [a for a in evs if cam(a) in kam and a.get('streamType') == 'vod' and not a.get('isTest')
             and (a.get('createdAt') or '') < arg.od]
    print('NOVI', len(novi), 'STARI REZOVI', len(stari), flush=True)
    plan, uzeti = [], set()
    for n in sorted(novi, key=lambda a: (cam(a), a['startDateTime'])):
        p = dict(id=n['id'], cam=cam(n), sat=f"{lok(n['startDateTime'])}-{lok(n['endDateTime'])}", ime_sad=n['name'], video=hdok(n),
                 pano=bool((n.get('urls') or {}).get('pano')))
        n0, n1 = t_(n['startDateTime']), t_(n['endDateTime'])
        kand = []
        for s in stari:
            if cam(s) != cam(n) or s['id'] in uzeti:
                continue
            s0, s1 = t_(s['startDateTime']), t_(s['endDateTime'])
            if abs((s0 - n0).total_seconds()) > 600:
                continue
            kand.append(((min(s1, n1) - max(s0, n0)).total_seconds(), s))
        if not p['video']:
            p['greska'] = 'upload još nema video'
        elif not kand:
            p['greska'] = 'nema starog reza za ovu tekmu'
        else:
            s = max(kand, key=lambda x: x[0])[1]; uzeti.add(s['id'])
            gi = s.get('gameInfo') or {}
            p.update(stari=s['id'], ime=s['name'], stari_sat=f"{lok(s['startDateTime'])}-{lok(s['endDateTime'])}",
                     categories=s.get('categories'), team1Id=gi.get('team1Id'), team2Id=gi.get('team2Id'),
                     thumb=(s.get('thumbnails') or {}).get('hd'), vct=s.get('vodCommerceType'), vct_sad=n.get('vodCommerceType'))
            if not (p['team1Id'] and p['team2Id']):
                p['greska'] = 'stari rez nema obje ekipe'
        plan.append(p)
    ostali = [s for s in stari if s['id'] not in uzeti]
    dodatni = [x for x in arg.sakrij.split(',') if x]

    L = [f'# Uploadi {arg.dan} kamere {sorted(kam)} ({arg.mode})', '']
    for p in plan:
        x = f"- {p['cam']} {p['sat']} {p['id']} \"{p['ime_sad']}\" pano={p['pano']}"
        if p.get('stari'):
            x += f" <- stari rez {p['stari']} {p['stari_sat']} \"{p['ime']}\" | vod {p['vct_sad']}->{p['vct']} | thumb {'da' if p['thumb'] else 'NE'}"
        if p.get('greska'):
            x += ' | GREŠKA: ' + p['greska']
        L.append(x)
    L += ['', f'Stari rezovi bez para (ostaju): {len(ostali)}'] + [f"- {s['id']} {lok(s['startDateTime'])} {s['name']}" for s in ostali]
    L += ['', f'Dodatno za sakriti: {dodatni}']
    print('\n'.join(L), flush=True)
    open(os.path.join(OUT, 'plan.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    json.dump(plan, open(os.path.join(OUT, 'plan.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if arg.mode != 'apply':
        return 0

    R = []
    def log(r):
        R.append(r); print('LOG', r, flush=True)
        open(os.path.join(OUT, 'LOG_redovi.md'), 'a', encoding='utf-8').write(r + '\n')
    for p in plan:
        if p.get('greska') or not p.get('stari'):
            continue
        eid = p['id']
        body = {'name': p['ime'], 'categories': p['categories']}
        if p['vct'] and p['vct'] != p['vct_sad']:
            body['vodCommerceType'] = p['vct']
        r1 = px.promijeni(eid, body, 'uploadi_sredi: naziv i kategorije sa starog reza')
        r2 = px.promijeni(eid, {'gameInfo': {'team1Id': p['team1Id'], 'team2Id': p['team2Id']}}, 'uploadi_sredi: ekipe',
                          provjera=lambda nn, ss: (nn.get('gameInfo') or {}).get('team1Id') == p['team1Id'] and (nn.get('gameInfo') or {}).get('team2Id') == p['team2Id'])
        r3 = {'provjera': 'nema thumba'}
        if p['thumb']:
            try:
                tmp = f"/tmp/th_{eid}.jpg"
                with urllib.request.urlopen(urllib.request.Request(p['thumb'], headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as r:
                    open(tmp, 'wb').write(r.read())
                r3 = px.promijeni(eid, {'thumbnails': {'hd': px.upload_jpg(tmp)}}, 'uploadi_sredi: thumb sa starog reza', provjera=thumb_sjeo)
            except Exception as x:
                r3 = {'provjera': f'GREŠKA thumb: {x}'}
        log(f"- SREĐEN upload {eid} (kamera {p['cam']}): staro {json.dumps(r1.get('staro'), ensure_ascii=False)[:300]}, "
            f"gameInfo staro {json.dumps((r2.get('staro') or {}).get('gameInfo'), ensure_ascii=False)[:200]}, "
            f"thumb staro {json.dumps((r3.get('staro') or {}).get('thumbnails'), ensure_ascii=False)[:160]} -> \"{p['ime']}\" | {r1.get('provjera')}/{r2.get('provjera')}/{r3.get('provjera')}")
        if r1.get('ok') and r2.get('ok'):
            r4 = px.promijeni(p['stari'], {'isTest': True}, f"uploadi_sredi: zamijenjen uploadom s panoramom {eid}",
                              uvjet=lambda a: 'već isTest' if a.get('isTest') else None)
            log(f"- SAKRIVEN stari rez (isTest false -> true) {p['stari']} \"{p['ime']}\" | {r4.get('provjera')}")
        else:
            log(f"- stari rez {p['stari']} NIJE sakriven jer upload nije potpuno sređen")
    for sid in dodatni:
        r = px.promijeni(sid, {'isTest': True}, 'uploadi_sredi: prazna kopija uploada (bez videa)',
                         uvjet=lambda a: 'već isTest' if a.get('isTest') else ('ima video, ne diram' if (a.get('urls') or {}).get('hd') else None))
        log(f"- SAKRIVENA prazna kopija (isTest false -> true) {sid} \"{r.get('name')}\" | {r.get('provjera')}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
