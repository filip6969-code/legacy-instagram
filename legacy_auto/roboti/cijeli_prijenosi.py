"""Dugi live nakon kraja ide u CIJELI PRIJENOSI: naziv, kategorija, ekipe za karticu, naplata, thumbnail.

  python -m legacy_auto cijeli_prijenosi [--id a,b] [--novi-thumb]

Kandidati su dugi eventi iz robot/robot.json i --id. Svaka izmjena je zaseban PATCH (px.promijeni),
da jedna odbijena ne povuče ostale. Već sređene preskače (uz --novi-thumb im mijenja samo sliku).
"""
import argparse, datetime as dt, json, os, zoneinfo

from .. import postavke
from ..pixellot import thumb_sjeo
from . import cijeli_slika

TZ = zoneinfo.ZoneInfo('Europe/Zagreb')
DANI = ['Ponedjeljak', 'Utorak', 'Srijeda', 'Četvrtak', 'Petak', 'Subota', 'Nedjelja']


# ---------- čista logika (dijeli je i fix_vods) ----------
def vrijeme(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))


def naziv(start, kraj):
    a, b = start.astimezone(TZ), kraj.astimezone(TZ)
    return f"{DANI[a.weekday()]} {a.day}.{a.month}. · Cijeli prijenos {a:%H:%M}–{b:%H:%M}"


def sub_od(a, main):
    """Podkategorije eventa u bloku zadane main kategorije."""
    return [s for k in a.get('categories') or [] if k.get('main') == main for s in k.get('sub') or []]


def kategorije(stare, main, sub):
    """Blok maina dobije točno ove podkategorije, blokovi drugih main kategorija ostaju kakvi jesu."""
    novi, out = {'main': main, 'sub': list(sub)}, []
    for k in stare or []:
        if k.get('main') != main:
            out.append(k)
        elif novi not in out:
            out.append(novi)
    return out if novi in out else out + [novi]


def naplata(start, premium_od):
    """members do datuma premium_od (lokalni dan početka), od tog dana premium."""
    return 'premium' if start.astimezone(TZ).date().isoformat() >= premium_od else 'members'


def vlastiti_thumb(a):
    hd = (a.get('thumbnails') or {}).get('hd') or ''
    return '/thumbnails/' in hd and 'd36t7' in hd


def sredjen(a, dob):
    return 'Cijeli prijenos' in (a.get('name') or '') and sub_od(a, dob['main']) == [dob['cijeli_sub']]


# ---------- koraci ----------
def losa(r):
    return r['ok'] is False and not r.get('preskoceno')


def izvrsi(px, eid, koraci, uvjet):
    """koraci: [(opis, body, je li već tako)], svaki zaseban px.promijeni. Vrati (tekstovi, je li greška, je li event nestao)."""
    rez, greska = [], False
    for opis, body, vec_tako in koraci:
        if vec_tako:
            rez.append(f'{opis}: već tako')
            continue
        r = px.promijeni(eid, body, opis, uvjet)
        rez.append(f"{opis}: {r['provjera']}")
        greska |= losa(r)
        if r['patch'] == 404:  # obrisan event: ostali PATCH-evi bi isto dobili 404
            return rez, True, True
    return rez, greska, False


def postavi_thumb(px, eid, put, uvjet):
    """Upload (samo apply) i PATCH thumbnails.hd. Vrati (tekst, je li greška)."""
    try:
        kljuc = px.upload_jpg(put) if px.mode == 'apply' else 'dry: ' + put
    except RuntimeError as x:
        return f'thumbnail: GREŠKA: {x}', True
    r = px.promijeni(eid, {'thumbnails': {'hd': kljuc}}, 'thumbnail', uvjet, thumb_sjeo)
    return f"thumbnail: {r['provjera']}", losa(r)


def pokreni(px, dn, cfg, argv):
    ap = argparse.ArgumentParser(prog='cijeli_prijenosi')
    ap.add_argument('--id', default='', help='dodatni eventi: id,id')
    ap.add_argument('--novi-thumb', action='store_true', help='već sređenima iz --id stavi novu sliku')
    args = ap.parse_args(argv)
    moje, dob = cfg['cijeli_prijenosi'], cfg['dobermann']

    ids, put_json = [], postavke.put(cfg['ekipe_live']['robot_json'])
    if os.path.exists(put_json):
        with open(put_json, encoding='utf-8') as f:
            ids = [e['id'] for e in json.load(f).get('events') or []]
    trazeni = [x.strip() for x in args.id.split(',') if x.strip()]
    if args.novi_thumb and not trazeni:
        dn.izvjestaj(['# cijeli_prijenosi', '', 'GREŠKA: --novi-thumb radi samo uz --id (da ne zamijeni slike svim sređenima).'])
        return 1
    ids = trazeni if args.novi_thumb else list(dict.fromkeys(ids + trazeni))

    def uvjet(x):
        return None if x.get('status') in moje['statusi'] else f"status {x.get('status')}"

    L, greska = [f'# cijeli_prijenosi ({px.mode}), kandidata {len(ids)}', ''], False
    for eid in ids:
        a, s = px.event(eid)
        if a is None:
            L.append(f'- {eid}: GREŠKA: GET {s}')
            greska = True
            continue
        if uvjet(a):
            L.append(f"- {eid} {a.get('name')}: preskočen ({uvjet(a)})")
            continue
        st, kr = vrijeme(a['startDateTime']), vrijeme(a['endDateTime'])
        minuta, gotov = (kr - st).total_seconds() / 60, sredjen(a, dob)
        if minuta < moje['min_trajanje_min'] or (gotov and not args.novi_thumb):
            L.append(f"- {eid} {a.get('name')}: preskočen ({'već sređen' if gotov else f'traje {minuta:.0f} min'})")
            continue

        gi, (t1, t2), vct = a.get('gameInfo') or {}, dob['cijeli_ekipe'], naplata(st, dob['premium_od'])
        koraci = [] if gotov else [
            ('naziv', {'name': naziv(st, kr)}, a.get('name') == naziv(st, kr)),
            ('kategorija', {'categories': kategorije(a.get('categories'), dob['main'], [dob['cijeli_sub']])},
             sub_od(a, dob['main']) == [dob['cijeli_sub']]),
            ('ekipe', {'gameInfo': {'team1Id': t1, 'team2Id': t2}}, (gi.get('team1Id'), gi.get('team2Id')) == (t1, t2)),
            ('naplata ' + vct, {'vodCommerceType': vct}, a.get('vodCommerceType') == vct),
        ]
        rez, g, nema_ga = izvrsi(px, eid, koraci, uvjet)
        if nema_ga:
            pass
        else:  # dugi live obično već ima svoju "uživo" sliku: pri sređivanju se uvijek mijenja (kao ručno 29./30.11.), staro stanje je u dnevniku
            slika = cijeli_slika.slika(st.astimezone(TZ), kr.astimezone(TZ), postavke.put(cfg['thumbs']['assets']),
                                       postavke.put(moje['thumb_mapa']), cfg['zona_datuma'])
            tekst, g2 = postavi_thumb(px, eid, cijeli_slika.spremi(slika, dn.put(f'cijeli_pregled/{eid}.jpg')), uvjet)
            rez.append(tekst)
            g |= g2
        greska |= g
        L.append(f"- {eid} {a.get('name')}{'' if gotov else ' -> ' + naziv(st, kr)} ({a.get('status')}, {minuta:.0f} min): " + '; '.join(rez))

    dn.izvjestaj(L)
    return 1 if greska else 0
