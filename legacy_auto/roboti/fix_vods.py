"""Uploadane Dobermann snimke pojedinih tekmi (klipovi s kamere): naziv, skupina, ekipe, naplata, thumbnail.

  python -m legacy_auto fix_vods [--od 2026-12-05] [--samo id,id] [--prisili idSnimke=oldEventId] [--najvise 300]

Snimka se spaja s tekmom iz rasporeda po vremenu (isto kao stari robot/fix_vods.py). Bez tekme: red NEMA, ne dira se.
--prisili spaja ručno i vrijedi i za dugu, TEST i već sređenu snimku.
"""
import argparse, collections, datetime as dt, json, os

from .. import dnevnik, postavke
from .cijeli_prijenosi import izvrsi, kategorije, naplata, postavi_thumb, sub_od, vlastiti_thumb, vrijeme


def spoji(start, kraj, raspored, tol_min, pomak_s):
    """Tekma kojoj je start između (start snimke - tolerancija) i kraja snimke, a najbliže je pomaku od starta snimke."""
    kand = [m for m in raspored if start - dt.timedelta(minutes=tol_min) <= vrijeme(m['start']) <= kraj]
    return min(kand, key=lambda m: abs((vrijeme(m['start']) - start).total_seconds() - pomak_s), default=None)


def sredjen(a, dob):
    """Naziv ima oblik "skupina · A vs B", event je u kategoriji te skupine, naplata je po datumu i ima vlastiti thumbnail.
    Snimka kojoj je pao koji korak tako ostaje kandidat (koraci koji su već takvi se ne šalju ponovno)."""
    skupina, _, ostalo = (a.get('name') or '').partition(' · ')
    return (' vs ' in ostalo and dob['skupine'].get(skupina) in sub_od(a, dob['main'])
            and a.get('vodCommerceType') == naplata(vrijeme(a['startDateTime']), dob['premium_od']) and vlastiti_thumb(a))


def razlog_preskoka(a, dob, moje, od, prisiljen=False):
    """None ako je snimka kandidat, inače zašto nije."""
    if a.get('clubId') != dob['klub']:
        return 'nije Dobermann'
    if prisiljen:
        return None
    if (a.get('createdAt') or '') < od:
        return 'starija od --od'
    if (vrijeme(a['endDateTime']) - vrijeme(a['startDateTime'])).total_seconds() / 60 > moje['max_trajanje_min']:
        return 'dulja od tekme'
    if (a.get('name') or '').upper().startswith('TEST'):
        return 'TEST'
    if dob['cijeli_sub'] in sub_od(a, dob['main']):
        return 'u CIJELI PRIJENOSI'
    return 'već sređena' if sredjen(a, dob) else None


def nadji_thumb(mape, imena):
    for mapa in mape:
        for ime in imena:
            p = os.path.join(postavke.put(mapa), f'{ime}.jpg')
            if ime and os.path.exists(p):
                return p


def pokreni(px, dn, cfg, argv):
    ap = argparse.ArgumentParser(prog='fix_vods')
    ap.add_argument('--od', default=(dnevnik.sada() - dt.timedelta(days=7)).date().isoformat(), help='snimke stvorene nakon (ISO), zadano 7 dana unatrag')
    ap.add_argument('--samo', default='', help='samo ovi ID-evi: id,id')
    ap.add_argument('--prisili', default='', help='ručno spajanje: idSnimke=oldEventId,...')
    ap.add_argument('--najvise', type=int, default=300, help='koliko zadnjih VOD-ova pregledati')
    args = ap.parse_args(argv)
    moje, dob = cfg['fix_vods'], cfg['dobermann']
    samo = [x.strip() for x in args.samo.split(',') if x.strip()]
    prisili = dict(x.strip().split('=') for x in args.prisili.split(',') if x.strip())
    with open(postavke.put(cfg['ekipe_live']['raspored_json']), encoding='utf-8') as f:
        raspored = json.load(f)

    def uvjet(x):
        return None if x.get('status') == 'vod' else f"status {x.get('status')}"

    L, greska, preskoceno, vidjeni = [f'# fix_vods ({px.mode}), snimke od {args.od}', ''], False, collections.Counter(), set()
    for e in px.eventi(args.najvise, 'vod'):
        eid, a = e['id'], e['attributes']
        vidjeni.add(eid)
        if samo and eid not in samo and eid not in prisili:
            continue
        razlog = razlog_preskoka(a, dob, moje, args.od, eid in prisili)
        if razlog:
            preskoceno[razlog] += 1
            continue
        st, kr = vrijeme(a['startDateTime']), vrijeme(a['endDateTime'])
        glava = f"{eid} {a['startDateTime'][5:16]} {(kr - st).total_seconds() / 60:.0f}min | {a.get('name')}"
        if eid in prisili:
            m = next((x for x in raspored if x.get('oldEventId') == prisili[eid]), None)
        else:
            m = spoji(st, kr, raspored, moje['tolerancija_prije_min'], moje['pomak_starta_s'])
        if not m or m['group'] not in dob['skupine']:
            L.append(f"- NEMA {glava}" + (f" (nepoznata skupina {m['group']})" if m else f' (--prisili: u rasporedu nema {prisili[eid]})' if eid in prisili else ''))
            greska |= eid in prisili or bool(m)
            continue

        ime, gi, vct = f"{m['group']} · {m['home']} vs {m['away']}", a.get('gameInfo') or {}, naplata(st, dob['premium_od'])
        sub = [dob['sezona'], dob['skupine'][m['group']]]
        slika = None if vlastiti_thumb(a) else nadji_thumb(moje['thumb_mape'], [m.get('oldEventId'), eid])
        koraci = [
            ('naziv, skupina, ekipe', {'name': ime, 'categories': kategorije(a.get('categories'), dob['main'], sub),
                                       'gameInfo': {'team1Id': m['homeId'], 'team2Id': m['awayId']}},
             (a.get('name'), sub_od(a, dob['main']), gi.get('team1Id'), gi.get('team2Id')) == (ime, sub, m['homeId'], m['awayId'])),
            ('naplata ' + vct, {'vodCommerceType': vct}, a.get('vodCommerceType') == vct),
        ]
        rez, g, nema_ga = izvrsi(px, eid, koraci, uvjet)
        if nema_ga:
            pass
        elif slika:
            tekst, g2 = postavi_thumb(px, eid, slika, uvjet)
            rez.append(tekst)
            g |= g2
        else:
            rez.append('thumbnail: ' + ('već ima vlastiti' if vlastiti_thumb(a) else 'nema slike u thumb_mape'))
        greska |= g
        L.append(f"- {glava} -> {ime}: " + '; '.join(rez))

    for eid in [x for x in dict.fromkeys(samo + list(prisili)) if x not in vidjeni]:
        L.append(f'- GREŠKA: {eid} nije među zadnjih {args.najvise} VOD-ova')
        greska = True
    L += ['', 'Preskočeno: ' + (', '.join(f'{k} {v}' for k, v in preskoceno.items()) or 'ništa')]
    dn.izvjestaj(L)
    return 1 if greska else 0
