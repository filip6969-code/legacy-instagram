"""Semafor unos: 2. NL kadeti i juniori iz HNS Semafora -> jedan live event po domaćinu i danu (kao dosad).

  python -m legacy_auto semafor_unos [--od 2026-10-03] [--do 2026-10-04] [--json rasporedi/semafor/2nl.json] [--mode apply]

Ulaz je JSON koji na Filipovom kompu napravi `python -m legacy_auto.semafor` (Semafor blokira GitHub i oblak).
Bez --od/--do gleda danas + dani_unaprijed (postavke). Prošli datumi = test unatrag: robot kaže što bi napravio
i usporedi s eventima koje su klubovi stvarno imali.

Pravila (iz analize 78 dosadašnjih liveova, 17.12.2026.): kadeti i juniori istog para i dana su JEDAN event
(start = prva tekma - prije_min, kraj = zadnja + trajanje_min); ako bi bio dulji od max_event_min, svaka tekma svoj.
Kamera je iz tablice klubova u postavkama (kamere se sele, tablicu drži Filip). Klub koji nije u tablici se samo javlja.
Ne stvara se ako na kameri ili u klubu već postoji event u tom terminu (klubovi često sami stvore event na terenu).
Dry je zadano i robot NIJE u apply_dozvoljen. Ništa se ne briše.
"""
import argparse, datetime as dt, json, os, zoneinfo

from .. import postavke
from ..pixellot import atributi

TZ = zoneinfo.ZoneInfo('Europe/Zagreb')
UTC = dt.timezone.utc
STATUSI_BUDUCI = ('upcoming', 'initializing', 'live')


def _t(datum, sat):
    return dt.datetime.fromisoformat(f'{datum}T{sat}').replace(tzinfo=TZ).astimezone(UTC)


def _iso(t):
    return t.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%S.000Z')


def _hm(t):
    return t.astimezone(TZ).strftime('%H:%M')


def _uzrast(ime):
    u = ime.upper()
    return 'KADETI' if 'KADET' in u else 'JUNIORI' if 'JUNIOR' in u else ime


def tekme_u_prozoru(podaci, od, do):
    """Sve tekme s datumom u [od, do], s uzrastom iz imena natjecanja. Odgođene (bez datuma) idu posebno."""
    out, odgodjene = [], []
    for ime, n in podaci['natjecanja'].items():
        for t in n['tekme']:
            t = dict(t, natjecanje=ime, uzrast=_uzrast(ime))
            if not t.get('datum'):
                odgodjene.append(t)
            elif od <= dt.date.fromisoformat(t['datum']) <= do:
                out.append(t)
    return out, odgodjene


def plan(tekme, u, klubovi):
    """Tekme -> eventi. Jedan event po (dan, domaćin, gost); predug se dijeli po tekmama."""
    grupe = {}
    for t in sorted(tekme, key=lambda t: (t['datum'], t['sat'])):
        grupe.setdefault((t['datum'], t['domaci_id'], t['gosti_id']), []).append(t)
    prije, traje = dt.timedelta(minutes=u['prije_min']), dt.timedelta(minutes=u['trajanje_min'])
    eventi, izvan = [], []
    for (datum, hid, aid), ts in grupe.items():
        dom, gost = klubovi.get(hid), klubovi.get(aid)
        if not dom:
            izvan.append(ts)
            continue
        start, kraj = _t(datum, ts[0]['sat']) - prije, _t(datum, ts[-1]['sat']) + traje
        dijelovi = [ts] if kraj - start <= dt.timedelta(minutes=u['max_event_min']) else [[t] for t in ts]
        for d in dijelovi:
            s, k = _t(datum, d[0]['sat']) - prije, _t(datum, d[-1]['sat']) + traje
            upoz = []
            if not gost:
                upoz.append(f'gost {d[0]["gosti"]} nije u tablici klubova (bez ekipe i kategorije gosta)')
            if dom['kamera'] in u.get('kamere_legacy_lokacije', []):
                upoz.append(f"kamera {dom['kamera']} je u jesen bila kod kluba, sad je na našoj lokaciji: provjeri tablicu")
            if any(t['status'] == 'najavljeno' and t['sat'] == u['zadani_sat'].get(t['uzrast']) for t in d):
                upoz.append('sat je jednak zadanom terminu lige, možda još nije potvrđen')
            eventi.append({'datum': datum, 'start': s, 'end': k, 'dom': dom, 'gost': gost, 'tekme': d,
                           'uzrasti': ' i '.join(t['uzrast'] for t in d), 'id': None, 'postoji': None,
                           'greske': [], 'upozorenja': upoz})
    return eventi, izvan


def tijelo(ev, u):
    """POST /events. Oblik kao unos.tijelo (potvrđen 201 29.11.), ekipe i kategorije kao Marijevi 2. NL eventi."""
    dom, gost = ev['dom'], ev['gost'] or {}
    gi = {'name': 'soccer', 'type': 'game', 'team1Id': dom['ekipa'], 'team1Color': '#000000', 'team2Color': '#000000',
          'autoProduction': 'true', 'cameraAutoProduction': 'auto-camera', 'numberOfPlayers': '11x11', 'gender': 'male'}
    if gost.get('ekipa'):
        gi['team2Id'] = gost['ekipa']
    return {
        'name': f"{dom['ime']} vs {gost.get('ime') or ev['tekme'][0]['gosti'].upper()}",
        'clubId': dom['klub'], 'permission': 'club', 'system': {'id': dom['system_id']},
        'startDateTime': _iso(ev['start']), 'endDateTime': _iso(ev['end']),
        'gameInfo': gi,
        'categories': [{'main': u['main'], 'sub': [x for x in (dom['sub'], gost.get('sub')) if x]}],
        'location': {'name': ''},
        'commerceType': u['naplata'], 'vodCommerceType': u['naplata'],
    }


def provjeri(eventi, postojeci, razmak):
    """Usporedba s postojećim eventima (atributi). Ista kamera: postoji / preklapanje (409). Isti klub: duplikat."""
    for a in postojeci:
        if a.get('isTest') or a.get('status') == 'deleted' or not (a.get('startDateTime') and a.get('endDateTime')):
            continue
        s0, e0 = (dt.datetime.fromisoformat(a[k].replace('Z', '+00:00')) for k in ('startDateTime', 'endDateTime'))
        sys_id = (a.get('system') or {}).get('id')
        opis = f'"{a.get("name")}" ({a.get("status")}, {(a.get("system") or {}).get("name", "")[-3:]}, {_hm(s0)}-{_hm(e0)})'
        for ev in eventi:
            preklop = s0 < ev['end'] and ev['start'] < e0
            dom = ev['dom']
            ista_kamera = sys_id == dom['system_id']
            nas_klub = a.get('clubId') == dom['klub'] or (ista_kamera and _rijec(dom['ime']) in (a.get('name') or '').upper())
            if ista_kamera and s0 == ev['start'] and e0 == ev['end']:
                ev['id'], ev['postoji'] = a.get('_id'), 'naš (isti termin, ista kamera)'
            elif preklop and nas_klub:
                dio = '' if s0 <= ev['start'] + dt.timedelta(minutes=30) and e0 >= ev['end'] - dt.timedelta(minutes=30) else ', pokriva samo dio'
                ev['postoji'] = ev['postoji'] or f'klub ima event {opis}{dio}'
            elif preklop and ista_kamera:
                ev['greske'].append(f'kamera zauzeta: {opis}')
            elif ista_kamera and s0 < ev['end'] + razmak and ev['start'] - razmak < e0:
                ev['upozorenja'].append(f'na kameri je blizu drugi event: {opis}')


def _rijec(ime):
    """Prepoznatljiva riječ kluba za usporedbu s nazivom eventa: 'NK HRVATSKI DRAGOVOLJAC' -> 'DRAGOVOLJAC'."""
    r = [w for w in ime.upper().split() if w not in ('NK', 'HNK', 'GNK', '1919')]
    return ' '.join(r[-2:]) if r[-1:] == ['CITY'] else r[-1]


def _tablica(zaglavlje, redovi):
    return (['| ' + ' | '.join(zaglavlje) + ' |', '|' + '---|' * len(zaglavlje)]
            + ['| ' + ' | '.join(str(c) for c in r) + ' |' for r in redovi])


def pokreni(px, dn, cfg, argv, danas=None):
    u = cfg['semafor']
    ap = argparse.ArgumentParser(prog='python -m legacy_auto semafor_unos')
    ap.add_argument('--json', default=u['json'])
    ap.add_argument('--od')
    ap.add_argument('--do')
    ap.add_argument('--najvise', type=int, default=0)
    a = ap.parse_args(argv)
    danas = danas or dt.datetime.now(TZ).date()
    od = dt.date.fromisoformat(a.od) if a.od else danas
    do = dt.date.fromisoformat(a.do) if a.do else od + dt.timedelta(days=u['dani_unaprijed'])
    with open(postavke.put(a.json), encoding='utf-8') as f:
        podaci = json.load(f)
    procitano = dt.datetime.fromisoformat(podaci['procitano'])
    star_h = (dt.datetime.now(UTC) - procitano).total_seconds() / 3600
    klubovi = u['klubovi']

    tekme, odgodjene = tekme_u_prozoru(podaci, od, do)
    eventi, izvan = plan(tekme, u, klubovi)
    unatrag = do < danas
    if eventi:
        od_utc = min(e['start'] for e in eventi) - dt.timedelta(days=1)
        do_utc = max(e['end'] for e in eventi) + dt.timedelta(days=1)
        postojeci = []
        for e in (px.eventi() if unatrag else [e for st in STATUSI_BUDUCI for e in px.eventi(status=st)]):
            at = atributi(e)
            s = at.get('startDateTime') or ''
            if s and od_utc.isoformat()[:19] <= s[:19] <= do_utc.isoformat()[:19]:
                postojeci.append(dict(at, _id=e.get('id')))
        provjeri(eventi, postojeci, dt.timedelta(minutes=u['razmak_min']))

    stvoreno, greske_n = 0, 0
    for ev in eventi:
        ev['body'] = tijelo(ev, u)
        if ev['postoji'] or ev['greske'] or unatrag:
            continue
        if a.najvise and stvoreno >= a.najvise:
            ev['upozorenja'].append(f'preskočeno (--najvise {a.najvise})')
            continue
        opis = f"Semafor {ev['uzrasti']} {ev['datum']}"
        eid, s, d = px.stvori_event(ev['body'], opis)
        if px.mode == 'apply':
            if not eid:
                ev['greske'].append(f'POST {s}: {str(d)[:200]}')
                greske_n += 1
                break
            ev['id'] = eid
            stvoreno += 1
            # klupski event dobije klupski thumbnail; maknuti ga da robot thumbs složi grb vs grb (memorija 11.12.)
            px.promijeni(eid, {'thumbnails': {'hd': None}}, 'makni klupski thumbnail', provjera=lambda n, s: True)

    # ---------- izvještaj ----------
    L = [f"# Semafor unos ({px.mode}{', test unatrag' if unatrag else ''}) {od} do {do}", '',
         f"Semafor pročitan {procitano.astimezone(TZ):%d.%m. %H:%M} ({star_h:.0f} h prije)." + (' **STARO, pokreni čitanje na kompu.**' if star_h > u['max_starost_h'] and not unatrag else ''),
         f'Tekmi u prozoru: {len(tekme)}, eventa: {len(eventi)}, domaćin nije u tablici: {len(izvan)}, odgođenih u sezoni: {len(odgodjene)}.', '']
    redovi = []
    for ev in eventi:
        if ev['greske']:
            st = 'GREŠKA: ' + '; '.join(ev['greske'])
        elif ev['postoji']:
            st = 'već postoji: ' + ev['postoji']
        elif unatrag:
            st = '**nije bilo livea, robot bi ga stvorio**'
        else:
            st = f"stvoren {ev['id']}" if ev['id'] else ('bi stvorio' if px.mode != 'apply' else 'nije stvoren')
        tek = ', '.join(f"{t['uzrast'][0]} {t['sat']}" for t in ev['tekme'])
        redovi.append([ev['datum'][8:] + '.' + ev['datum'][5:7] + '.', f"{_hm(ev['start'])}-{_hm(ev['end'])}", ev['body']['name'],
                       tek, ev['dom']['kamera'], st, '; '.join(ev['upozorenja'])])
    L += _tablica(['dan', 'event', 'naziv', 'tekme', 'kamera', 'stanje', 'upozorenja'], redovi) if redovi else ['Nema tekmi naših klubova u prozoru.']
    if unatrag and eventi:
        bilo = sum(1 for e in eventi if e['postoji'])
        dio = sum(1 for e in eventi if e['postoji'] and 'samo dio' in e['postoji'])
        novi = sum(1 for e in eventi if not e['postoji'] and not e['greske'])
        L += ['', f'Test unatrag: klub je imao live za {bilo} od {len(eventi)} (od toga samo dio utakmica: {dio}); '
                  f'robot bi dodao {novi}; kamera zauzeta drugim eventom: {sum(1 for e in eventi if e["greske"] and not e["postoji"])}.']
    if izvan:
        L += ['', 'Domaćin nije u tablici klubova (ne radi se ništa): ' + '; '.join(
            f"{ts[0]['datum']} {ts[0]['domaci']} - {ts[0]['gosti']}" for ts in izvan[:20])]
    dn.izvjestaj(L)
    with open(dn.put('semafor_unos_eventi.json'), 'w', encoding='utf-8') as f:
        json.dump([dict({k: v for k, v in e.items() if k not in ('dom', 'gost')}, start=_iso(e['start']), end=_iso(e['end']))
                   for e in eventi], f, ensure_ascii=False, indent=1, default=str)
    return 1 if greske_n else 0
