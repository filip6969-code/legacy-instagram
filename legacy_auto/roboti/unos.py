"""Unos: dugi live eventi iz Tonijevog rasporeda (Zimska liga Dobermann), s provjerom PRIJE unosa.

  python -m legacy_auto unos --raspored <fajl.csv|.txt|.docx> [--godina 2026] [--kamera 82] [--najvise N] [--upisi] [--stranica] [--mode apply]
  python -m legacy_auto unos --popis-ekipa      (samo čitanje: ekipe iz Pixellota kojih nema u našem popisu)

Raspored -> tekme (UTC, skupina, ekipe, ID-evi) -> provjera po retku -> plan dugih evenata -> provjera u Pixellotu
(samo GET) -> tek u apply i bez ijedne GREŠKE px.stvori_event. Bez --raspored radi dry prolaz na primjeru 28./29.11.
Event koji na kameri već postoji s istim startom i krajem se ne stvara ponovno, uzima se njegov ID (ponovljeni run je bezopasan).
Izlaz u dnevnik: unos_raspored.json, unos_robot.json, unos_live.json, unos_plan.json, unos_zadnji.md.
Uz --upisi (samo apply, i samo kad SVI planirani eventi imaju ID) robot sam spoji robot/raspored.json i robot/robot.json:
dani iz novog rasporeda se zamijene, ostali ostaju.
Uz --stranica (isti uvjeti) upiše i javnu stranicu rasporeda: tekme u docs/raspored/index.html (samo ovaj raspored) i linkove
na live u docs/raspored/live.json (dani iz ovog rasporeda zamijenjeni, stari linkovi ostaju). Bez --stranica je ne dira.
"""
import argparse, csv, datetime as dt, html, json, os, re, unicodedata, zipfile, zoneinfo

from .. import dnevnik, javni, postavke
from ..pixellot import atributi

TZ = zoneinfo.ZoneInfo('Europe/Zagreb')
UTC = dt.timezone.utc
PRIMJER = 'legacy_auto/podaci/raspored-dobermann-28-29-11.csv'
EVENT_URL = 'https://www.legacysports.app/events/{}/'
PREFIKSI = {'NK', 'HNK', 'GNK', 'ZNK', 'HSK', 'NS', 'OS', 'MSN', 'SNK', 'RNK'}  # već bez dijakritika, isti popis kao legacy/fetch_events.py
STATUSI = ('upcoming', 'initializing', 'live')
DANI = ['PON', 'UTO', 'SRI', 'ČET', 'PET', 'SUB', 'NED']


# ---------- čitanje rasporeda: svaki format daje iste sirove redove ----------
def _vrijeme(s):
    m = re.fullmatch(r'(\d{1,2})[:.,](\d{2})', (s or '').strip())
    return dt.time(int(m[1]), int(m[2])) if m and int(m[1]) < 24 and int(m[2]) < 60 else None


def _datum(s):
    m = re.fullmatch(r'(\d{1,2})\.(\d{1,2})\.(\d{4})\.?', (s or '').strip())
    return dt.date(int(m[3]), int(m[2]), int(m[1])) if m else None


def _par(utakmica):
    """'ŽNK DINAMO – ZELENGAJ B' -> (domaći, gosti, greške). Obična crtica razdvaja samo s razmacima (imena je mogu imati)."""
    d = [x.strip() for x in re.split(r'\s*[–—]\s*|\s+-\s+', (utakmica or '').strip())]
    return (d[0], d[1], []) if len(d) == 2 and all(d) else ('', '', [f'utakmica "{utakmica}" nije u obliku "domaći - gosti"'])


def citaj_csv(put):
    with open(put, encoding='utf-8-sig', newline='') as f:
        return [dict(izvor=f'red {n}', datum=_datum(r.get('datum')), pocetak=_vrijeme(r.get('pocetak')), kraj=_vrijeme(r.get('kraj')),
                     skupina=r.get('skupina'), domaci=r.get('domaci'), gosti=r.get('gosti'),
                     dmc=(r.get('domaci_dmc'), r.get('gosti_dmc')), stari_id=r.get('pixellot_event_id'))
                for n, r in enumerate(csv.DictReader(f, delimiter=';'), 2)]


def citaj_txt(put):
    out, datum = [], None
    with open(put, encoding='utf-8-sig') as f:
        for n, l in enumerate(f, 1):
            l = l.strip()
            dan = re.fullmatch(r'\S+\s+(\d{1,2}\.\d{1,2}\.\d{4}\.?)', l)
            if dan:
                datum = _datum(dan[1])
            elif l:
                m = re.fullmatch(r'(\d{1,2}[:.,]\d{2})\s*-\s*(\d{1,2}[:.,]\d{2})\s+([^:]+):\s*(.+)', l)
                d, g, gr = _par(m[4]) if m else ('', '', [f'red nije prepoznat: "{l}"'])
                out.append(dict(izvor=f'red {n}', datum=datum, pocetak=_vrijeme(m[1]) if m else None, kraj=_vrijeme(m[2]) if m else None,
                                skupina=m[3] if m else '', domaci=d, gosti=g, greske=gr))
    return out


def _tekst(xml):
    return ''.join(html.unescape(t) for t in re.findall(r'<w:t(?: [^>]*)?>([^<]*)</w:t>', xml)).strip()


def citaj_docx(put, godina):
    """Tonijev Word: jedna tablica, svaki stupac SATI je jedan dan, datumi su u odlomku iznad tablice (bez godine)."""
    with zipfile.ZipFile(put) as z:
        x = z.read('word/document.xml').decode('utf-8')
    tbl = re.search(r'<w:tbl[ >].*?</w:tbl>', x, re.S)
    if not tbl:
        raise ValueError('docx nema tablicu')
    s_datumom = [o for o in map(_tekst, re.findall(r'<w:p[ >].*?</w:p>', x[:tbl.start()], re.S)) if re.search(r'\d{1,2}\.\s?\d{1,2}\.', o)]
    datumi = [dt.date(godina, int(m), int(d)) for d, m in re.findall(r'(\d{1,2})\.\s?(\d{1,2})\.', s_datumom[-1])] if s_datumom else []
    redovi = [[_tekst(c) for c in re.findall(r'<w:tc[ >].*?</w:tc>', tr, re.S)] for tr in re.findall(r'<w:tr[ >].*?</w:tr>', tbl[0], re.S)]
    zagl = next((i for i, r in enumerate(redovi) if 'SATI' in r), None)
    stupci = [i for i, c in enumerate(redovi[zagl]) if c == 'SATI'] if zagl is not None else []
    if not stupci or len(stupci) != len(datumi):
        raise ValueError(f'docx: {len(stupci)} stupaca SATI u tablici, a {len(datumi)} datuma u odlomku iznad nje')
    out = []
    for datum, s in zip(datumi, stupci):
        zadnji = None
        for n, r in enumerate(redovi[zagl + 1:], zagl + 2):
            sat, god, utak = (r[s:s + 3] + ['', '', ''])[:3]
            izvor, v = f'{datum:%d.%m.} red {n}', _vrijeme(sat)
            if not (sat or god or utak):
                continue
            if not (god or utak):  # samo vrijeme na dnu stupca = kraj zadnje tekme; daljnji prazni termini se ne gledaju
                if v and zadnji:
                    zadnji['kraj'] = zadnji['kraj'] or v
                else:
                    out.append(dict(izvor=izvor, greske=[f'red nije prepoznat: "{sat}"']))
                continue
            d, g, gr = _par(utak)
            zadnji = dict(izvor=izvor, datum=datum, pocetak=v, kraj=None, skupina=god, domaci=d, gosti=g, greske=gr)
            out.append(zadnji)
    return out


def citaj(put, godina):
    nastavak = os.path.splitext(put)[1].lower()
    if nastavak == '.csv':
        return citaj_csv(put)
    if nastavak == '.txt':
        return citaj_txt(put)
    if nastavak == '.docx':
        return citaj_docx(put, godina)
    raise ValueError(f'nepoznat nastavak "{nastavak}" (podržano: .csv, .txt, .docx)')


# ---------- ekipe i skupine ----------
def _norm(s):
    s = unicodedata.normalize('NFKD', (s or '').upper().replace('Đ', 'D'))  # Đ se ne rastavlja sam
    return re.sub(r'[^A-Z0-9]+', ' ', ''.join(c for c in s if not unicodedata.combining(c))).strip()


def kljuc(ime):
    """Ime ekipe za usporedbu: bez prefiksa kluba, dijakritika, zagrada i velikih/malih slova."""
    r = _norm(ime).split()
    return ' '.join(r[1:] if len(r) > 1 and r[0] in PREFIKSI else r)


def ucitaj_ekipe(put):
    with open(put, encoding='utf-8-sig', newline='') as f:
        return [dict(short=r['short_name'], ime=r['ekipa'], id=r['team_id']) for r in csv.DictReader(f, delimiter=';')]


def nadji_ekipu(ime, ekipe):
    """(ekipa, None) samo kad točno jedna ekipa ima isti ključ. Inače (None, greška s kandidatima); nikad pogađanje."""
    k = kljuc(ime)
    isti = [e for e in ekipe if kljuc(e['ime']) == k]
    if len(isti) == 1:
        return isti[0], None
    rijeci = {r for r in k.split() if len(r) > 1}
    kand = (isti or [e for e in ekipe if k and kljuc(e['ime']).startswith(k + ' ')]
            or [e for e in ekipe if rijeci & set(kljuc(e['ime']).split())])
    return None, (f'{"dvoznačna" if len(kand) > 1 else "nepoznata"} ekipa "{ime}"'
                  + (', kandidati: ' + ', '.join(e['ime'] for e in kand) if kand else ''))


def referenca(put):
    """{id ekipe: skupine u kojima je igrala} iz robot/raspored.json (prošlo kolo)."""
    ref = {}
    if os.path.exists(put):
        with open(put, encoding='utf-8') as f:
            for m in json.load(f):
                for tid in (m.get('homeId'), m.get('awayId')):
                    ref.setdefault(tid, set()).add(m.get('group'))
    return ref


def nadji_skupinu(tekst, skupine, ref, home_id, away_id):
    """(skupina, je li iz reference, greška). '19B2' -> '2019 B2'. Samo godište ('20') se razrješava po ekipama iz reference."""
    m = re.fullmatch(r'(?:20)?(\d\d)\s*([A-Z]\d?)?', (tekst or '').strip().upper())
    s = f'20{m[1]}' + (f' {m[2]}' if m[2] else '') if m else (tekst or '').strip()
    if s in skupine:
        return s, False, None
    kand = [k for k in skupine if k.split()[0] == s]
    if not kand:
        return None, False, f'nepoznata skupina "{tekst}"'
    moguce = kand if len(kand) == 1 else [k for k in kand if k in ref.get(home_id, ()) and k in ref.get(away_id, ())]
    if len(moguce) == 1:
        return moguce[0], len(kand) > 1, None
    return None, False, f'skupina "{tekst}" je dvoznačna ({", ".join(kand)}), po ekipama iz prošlih kola se ne može odrediti'


# ---------- provjera bez API-ja ----------
def _utc(datum, vrijeme):
    return dt.datetime.combine(datum, vrijeme, TZ).astimezone(UTC)


def _dan(t):
    return t.astimezone(TZ).date()


def _hm(t):
    return t.astimezone(TZ).strftime('%H:%M') if t else '?'


def _min(u, k, zadano):
    return dt.timedelta(minutes=u.get(k, zadano))


def status(x):
    return 'GREŠKA' if x['greske'] else 'UPOZORENJE' if x['upozorenja'] else 'OK'


def sredi(redovi, ekipe, skupine, ref, u, sada=None):
    """Sirovi redovi -> tekme: start i end u UTC, skupina, službena imena i ID-evi ekipa, greske i upozorenja po retku."""
    tekme = []
    # točno ime kako ga piše Toni -> ime s popisa; samo ono što je Filip potvrdio (postavke unos.zamjene_imena)
    zamjene = {_norm(k): v for k, v in (u.get('zamjene_imena') or {}).items()}
    for r in redovi:
        t = dict(izvor=r['izvor'], start=None, end=None, skupina=None, god=r.get('skupina') or '', po_ref=False, zamjene=[],
                 domaci=r.get('domaci') or '', gosti=r.get('gosti') or '', homeId=None, awayId=None,
                 stari_id=r.get('stari_id') or None, greske=list(r.get('greske') or []), upozorenja=[])
        tekme.append(t)
        if t['greske']:
            continue
        if r.get('datum') and r.get('pocetak'):
            t['start'] = _utc(r['datum'], r['pocetak'])
            if r.get('kraj'):
                t['end'] = _utc(r['datum'], r['kraj'])
                if t['end'] <= t['start']:
                    t['end'] = None
                    t['greske'].append('kraj nije nakon početka')
            if sada and t['start'] < sada:
                t['upozorenja'].append('start je u prošlosti')
        else:
            t['greske'].append('datum ili vrijeme nije prepoznato')
        for strana, kid, i in (('domaci', 'homeId', 0), ('gosti', 'awayId', 1)):
            if _norm(t[strana]) in zamjene:
                t['zamjene'].append(f'"{t[strana]}" čitano kao "{zamjene[_norm(t[strana])]}"')
                t[strana] = zamjene[_norm(t[strana])]
            e, g = nadji_ekipu(t[strana], ekipe)
            if g:
                t['greske'].append(g)
                continue
            t[strana], t[kid] = e['ime'], e['id']
            kod = (r.get('dmc') or ('', ''))[i]
            if kod and kod != e['short']:
                t['greske'].append(f'DMC kod {kod} ne odgovara ekipi {e["ime"]} ({e["short"]})')
        if t['homeId'] and t['homeId'] == t['awayId']:
            t['greske'].append('ista ekipa dvaput u tekmi')
        t['skupina'], t['po_ref'], g = nadji_skupinu(t['god'], skupine, ref, t['homeId'], t['awayId'])
        if g:
            t['greske'].append(g)

    pret, vidjeni = None, set()
    for t in (t for t in tekme if t['start']):  # redom kako piše u rasporedu
        k = (t['start'], t['domaci'], t['gosti'])
        if k in vidjeni:
            t['greske'].append('dupli red')
        vidjeni.add(k)
        if pret and t['start'] < pret['start']:
            t['greske'].append('nije po vremenu: počinje prije prethodnog reda')
        pret = t

    najmanje, najvise = u.get('razmak_upozorenje_min', [20, 120])
    po_redu = sorted((t for t in tekme if t['start']), key=lambda t: t['start'])
    for a, b in zip(po_redu, po_redu[1:] + [None]):
        isti_dan = b is not None and _dan(a['start']) == _dan(b['start'])
        if not a['end']:  # tekma traje do početka iduće, zadnja u danu zadano trajanje
            a['end'] = b['start'] if isti_dan and b['start'] > a['start'] else a['start'] + _min(u, 'trajanje_tekme_min', 35)
        if isti_dan:
            razmak = int((b['start'] - a['start']).total_seconds() // 60)
            if b['start'] < a['end']:
                b['greske'].append(f'u isto vrijeme na istoj kameri kao tekma u {_hm(a["start"])}')
            elif not najmanje <= razmak <= najvise:
                b['upozorenja'].append(f'razmak od prethodne tekme {razmak} min')
    return tekme


# ---------- plan dugih evenata ----------
def plan_evenata(tekme, u):
    """Dugi eventi po danu: [{'start', 'end', 'tekme'}]. Rez pada na početak tekme, a prethodni event završi
    razmak_evenata_min ranije, jer eventi jedan za drugim bez razmaka ne krenu (test 27.11.)."""
    maks, razmak = _min(u, 'max_event_min', 330), _min(u, 'razmak_evenata_min', 5)
    po_danu = {}
    for t in sorted(tekme, key=lambda t: t['start']):
        po_danu.setdefault(_dan(t['start']), []).append(t)
    eventi = []
    for dan in po_danu.values():
        start = dan[0]['start'] - _min(u, 'prije_prve_min', 20)
        while True:
            kraj = max(t['end'] for t in dan)
            if kraj - start <= maks:
                # 28./29.11. je plan bio bez rezerve, a oba dana je zadnji live trebalo produžiti (10 i 20 min)
                eventi.append(dict(start=start, end=min(kraj + _min(u, 'rezerva_kraja_min', 20), start + maks), tekme=dan))
                break
            rez = [i for i, t in enumerate(dan) if i and t['start'] - razmak - start <= maks]
            if not rez:
                raise ValueError(f'tekma u {_hm(dan[0]["start"])} ne stane u event od {u.get("max_event_min", 330)} min')
            eventi.append(dict(start=start, end=dan[rez[-1]]['start'] - razmak, tekme=dan[:rez[-1]]))
            start, dan = dan[rez[-1]]['start'], dan[rez[-1]:]
    return eventi


def _iso(t, ms=''):
    return t.astimezone(UTC).strftime(f'%Y-%m-%dT%H:%M:%S{ms}Z')


def tijelo(ev, dob, system_id):
    """Tijelo POST /events za upcoming event. Oblik je potvrđen: povijest robot/patch.py (24dc8e3, 200b220, ee0a1e8;
    ee0a1e8 je 29.11. dao 201 baš s ovim poljima) i snimke starih evenata u docs/LOG_IZMJENA.md (permission club,
    gameInfo soccer/game/8x8/male/auto-camera). Naziv, ekipe i skupinu robot za ekipe ionako prepiše prvom tekmom.
    NEPROVJERENO: commerceType i vodCommerceType u POST-u (dosad su mijenjani samo PATCH-om). Ako ih Pixellot
    odbije, apply stane na prvom eventu i ništa nije stvoreno."""
    t = ev['tekme'][0]
    naplata = 'premium' if _dan(ev['start']).isoformat() >= dob['premium_od'] else 'members'
    return {
        'name': f"{t['skupina']} · {t['domaci']} vs {t['gosti']}",
        'clubId': dob['klub'], 'permission': 'club', 'system': {'id': system_id},
        'startDateTime': _iso(ev['start'], '.000'), 'endDateTime': _iso(ev['end'], '.000'),
        'gameInfo': {'name': 'soccer', 'type': 'game', 'team1Id': t['homeId'], 'team2Id': t['awayId'],
                     'team1Color': '#000000', 'team2Color': '#000000', 'autoProduction': 'true',
                     'cameraAutoProduction': 'auto-camera', 'numberOfPlayers': '8x8', 'gender': 'male'},
        'categories': [{'main': dob['main'], 'sub': [dob['sezona'], dob['skupine'][t['skupina']]]}],
        'location': {'name': ''},
        'commerceType': naplata, 'vodCommerceType': naplata,
    }


# ---------- provjera u Pixellotu (samo GET) ----------
def provjeri_online(px, tekme, eventi, system_id, razmak):
    """Dopiše greske i upozorenja u tekme i evente: ekipa ne postoji, preklapanje (Pixellot bi vratio 409), duplikat."""
    for tid in sorted({t[k] for t in tekme for k in ('homeId', 'awayId')}):
        s, _ = px.api('GET', f'/teams/{tid}')
        if s >= 300:
            for t in tekme:
                if tid in (t['homeId'], t['awayId']):
                    t['greske'].append(f'ekipa {tid} u Pixellotu: GET {s}' + (' (ne postoji)' if s == 404 else ''))
    for e in (e for st in STATUSI for e in px.eventi(status=st)):
        a = atributi(e)
        if (a.get('system') or {}).get('id') != system_id or not (a.get('startDateTime') and a.get('endDateTime')):
            continue
        s0, e0 = (dt.datetime.fromisoformat(a[k].replace('Z', '+00:00')) for k in ('startDateTime', 'endDateTime'))
        opis = f'{e["id"]} "{a.get("name")}" ({a.get("status")}, {_hm(s0)} do {_hm(e0)})'
        for ev in eventi:
            if s0 == ev['start'] and e0 == ev['end']:
                ev['id'], ev['postoji'] = e['id'], True  # isti termin na istoj kameri: već unesen, uzima se njegov ID
            elif s0 == ev['start']:
                ev['greske'].append(f'duplikat: na kameri već postoji event s istim startom, a drugim krajem, {opis}; ne stvarati ponovno')
            elif s0 < ev['end'] and ev['start'] < e0:
                ev['greske'].append(f'preklapa se s postojećim eventom na kameri (Pixellot bi vratio 409): {opis}')
            elif s0 < ev['end'] + razmak and ev['start'] - razmak < e0:
                ev['upozorenja'].append(f'postojeći event je bliže od {int(razmak.total_seconds() // 60)} min, kamera možda ne krene: {opis}')


def ekipe_izvan_popisa(px, ekipe):
    """Ekipe iz Pixellota kojih nema u našem popisu (ekipe_csv): [(ime, kratko ime, id)]. Samo GET."""
    nase = {e['id'] for e in ekipe}
    van = [(atributi(t), t['id']) for t in px.sve('/teams') if t['id'] not in nase]
    return sorted((str(a.get('name') or ''), str(a.get('shortName') or a.get('short_name') or ''), tid) for a, tid in van)


def javni_url(ev, javni_popis):
    """URL javne stranice eventa (javni ID nije admin ID): isti start i iste ekipe u javnom API-ju, inače ''."""
    t = ev['tekme'][0]
    isti = [e for e in javni_popis if javni.start(e) == ev['start'] and javni.ekipe(e) == (t['domaci'], t['gosti'])]
    return EVENT_URL.format(isti[0]['_id']) if len(isti) == 1 else ''


# ---------- živi fajlovi robota za ekipe ----------
def _dan_iso(iso):
    return _dan(dt.datetime.fromisoformat(iso.replace('Z', '+00:00')))


def spoji_zivo(stari_raspored, stari_robot, novi_raspored, novi_eventi, sada):
    """(raspored, robot) za robot/raspored.json i robot/robot.json. Dani iz novog rasporeda se zamijene u cijelosti,
    svi ostali ostaju: stari robot gleda samo današnje tekme, a fix_vods i provjera skupina trebaju prošla kola.
    delay_min (workflow "kasnimo") ostaje samo dok neki zadržani event još nije završio, inače se vraća na 0."""
    dani = {_dan_iso(m['start']) for m in novi_raspored}
    raspored = sorted([m for m in stari_raspored if _dan_iso(m['start']) not in dani] + novi_raspored, key=lambda m: m['start'])
    ostaju = [e for e in stari_robot.get('events', []) if _dan_iso(e['start']) not in dani]
    u_tijeku = any(dt.datetime.fromisoformat(e['end'].replace('Z', '+00:00')) > sada for e in ostaju)
    robot = dict(stari_robot, events=sorted(ostaju + novi_eventi, key=lambda e: e['start']),
                 offset_min=stari_robot.get('offset_min', 5), delay_min=stari_robot.get('delay_min', 0) if u_tijeku else 0)
    return raspored, robot


def stranica_html(tekst, tekme, grbovi, zadani):
    """Popis tekmi (const M=[...]) u stranici rasporeda zamijeni tekmama iz ovog rasporeda. Vraća (novi tekst, ekipe bez grba)."""
    mm = re.search(r'const M=(\[.*?\]);', tekst, re.S)
    if not mm:
        raise ValueError('u stranici rasporeda nema popisa tekmi (const M=[...];)')
    po_redu = sorted(tekme, key=lambda t: t['start'])
    M = [dict(t=_iso(t['start']), g=t['skupina'], h=t['domaci'], a=t['gosti'],
              hl=grbovi.get(t['domaci'], zadani), al=grbovi.get(t['gosti'], zadani)) for t in po_redu]
    bez = sorted({t[s] for t in po_redu for s in ('domaci', 'gosti') if t[s] not in grbovi})
    return tekst[:mm.start(1)] + json.dumps(M, ensure_ascii=False) + tekst[mm.end(1):], bez


def spoji_live(stari, eventi):
    """live.json stranice: linkovi dana iz novog rasporeda se zamijene, ostali ostaju. Event kojem javni URL još nije
    nađen zadrži stari link istog termina; ako ga nema, izostavi se (stranica tada vodi na kategoriju lige)."""
    dani = {_dan(ev['start']) for ev in eventi}
    prije = [e for e in stari.get('events', []) if e.get('start') and e.get('url')]
    stari_url = {(e['start'], e.get('end')): e['url'] for e in prije}
    novi = [dict(start=_iso(ev['start']), end=_iso(ev['end']), url=ev['url'] or stari_url.get((_iso(ev['start']), _iso(ev['end'])), ''))
            for ev in eventi]
    ostaju = [e for e in prije if _dan_iso(e['start']) not in dani]
    return dict(stari, events=sorted(ostaju + [e for e in novi if e['url']], key=lambda e: e['start'])), sum(not e['url'] for e in novi)


def _citaj_json(put, zadano):
    if not os.path.exists(put):
        return zadano
    with open(put, encoding='utf-8') as f:
        return json.load(f)


def _pisi_json(put, podaci):
    with open(put, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(podaci, f, ensure_ascii=False, indent=1)
        f.write('\n')


def citaj_s_godinom(put, godina, danas):
    """U Tonijevom Wordu nema godine. Bez --godina: tekuća, a ako bi svi datumi bili više od 30 dana u prošlosti, iduća
    (raspored za siječanj poslan u prosincu)."""
    redovi = citaj(put, godina or danas.year)
    datumi = [r['datum'] for r in redovi if r.get('datum')]
    if not godina and put.lower().endswith('.docx') and datumi and max(datumi) < danas - dt.timedelta(days=30):
        redovi = citaj(put, danas.year + 1)
    return redovi


# ---------- glavni tok ----------
def _tablica(zaglavlje, redovi):
    return (['| ' + ' | '.join(zaglavlje) + ' |', '|' + '---|' * len(zaglavlje)]
            + ['| ' + ' | '.join(str(c) for c in r) + ' |' for r in redovi])


def _json(dn, ime, podaci):
    with open(dn.put(ime), 'w', encoding='utf-8') as f:
        json.dump(podaci, f, ensure_ascii=False, indent=1)
        f.write('\n')


def pokreni(px, dn, cfg, argv, javni_eventi=javni.eventi):
    ap = argparse.ArgumentParser(prog='python -m legacy_auto unos')
    ap.add_argument('--raspored', help='Tonijev raspored: .csv, .txt ili .docx')
    ap.add_argument('--godina', type=int, help='samo za .docx (u njemu nema godine); zadano tekuća, oko Nove godine iduća')
    ap.add_argument('--kamera', help='broj kamere iz postavki (zadano unos.kamera)')
    ap.add_argument('--najvise', type=int, help='stvori najviše N novih evenata u ovom runu (prva proba: 1); ostali idući put')
    ap.add_argument('--popis-ekipa', action='store_true',
                    help='samo čitanje: ekipe iz Pixellota kojih nema u našem popisu (za dopunu popisa kad raspored ima novu ekipu)')
    ap.add_argument('--stranica', action='store_true',
                    help='apply: kad svi eventi imaju ID, upiši i javnu stranicu rasporeda (docs/raspored/index.html i live.json)')
    ap.add_argument('--upisi', action='store_true',
                    help='apply: kad svi eventi imaju ID, spoji robot/raspored.json i robot/robot.json (inače ostaju samo prijedlozi u dnevniku)')
    a = ap.parse_args(argv)
    if a.najvise is not None and a.najvise < 1:
        ap.error('--najvise mora biti 1 ili više')
    u, dob = cfg['unos'], cfg['dobermann']
    primjer = not a.raspored
    L = [f'# unos ({px.mode})', '']
    if a.popis_ekipa:
        try:
            px.login()
            nase = ucitaj_ekipe(postavke.put(u['ekipe_csv']))
            van = ekipe_izvan_popisa(px, nase)
        except (OSError, RuntimeError, KeyError) as x:
            dn.izvjestaj(L + [f'GREŠKA: popis ekipa nije dohvaćen: {x}'])
            return 1
        dn.izvjestaj(L + [f'## Ekipe u Pixellotu kojih nema u popisu {u["ekipe_csv"]}: {len(van)} (u popisu ih je {len(nase)})', '']
                     + _tablica(['ime', 'kratko ime', 'id'], van) + ['', 'Samo čitanje, ništa nije poslano.'])
        return 0
    if primjer and px.mode == 'apply':
        dn.izvjestaj(L + ['ODBIJENO: apply bez --raspored. Bez rasporeda robot radi samo dry prolaz na primjeru. Ništa nije stvoreno.'])
        return 1
    put = a.raspored or postavke.put(u.get('primjer', PRIMJER))
    kamera = str(a.kamera or u.get('kamera'))
    system_id = (cfg['kamere'].get(kamera) or {}).get('system_id')
    L += [f'Raspored: {put}', f'Kamera: {kamera} ({system_id})', '']
    if primjer:
        L += ['**OVO JE PRIMJER (raspored 28./29.11.2026.), samoprovjera robota, NE pravi unos.** Provjera "start u prošlosti" je zato preskočena.', '']
    try:
        if not system_id:
            raise ValueError(f'kamera {kamera} nema system_id u postavkama')
        redovi = citaj_s_godinom(put, a.godina, dnevnik.sada().astimezone(TZ).date())
        if not redovi:
            raise ValueError('u rasporedu nema nijedne tekme')
        tekme = sredi(redovi, ucitaj_ekipe(postavke.put(u['ekipe_csv'])), dob['skupine'],
                      referenca(postavke.put(u.get('referenca_json', 'robot/raspored.json'))), u,
                      None if primjer else dnevnik.sada())
        dobre = [t for t in tekme if not t['greske']]
        eventi = plan_evenata(dobre, u)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as x:
        dn.izvjestaj(L + [f'GREŠKA: {x}. Ništa nije stvoreno.'])
        return 1
    for ev in eventi:
        ev.update(id=None, postoji=False, url='', greske=[], upozorenja=[], body=tijelo(ev, dob, system_id))

    online = True
    try:
        px.login()
    except RuntimeError:
        online = False
    if online:
        provjeri_online(px, dobre, eventi, system_id, _min(u, 'razmak_evenata_min', 5))
    for ev in eventi:  # već uneseni event smije biti u tijeku (ponovljeni run na dan lige)
        if not primjer and not ev['postoji'] and ev['start'] <= dnevnik.sada():
            ev['greske'].append('event počinje u prošlosti')

    ima_gresaka = any(x['greske'] for x in tekme + eventi)
    smije = px.mode == 'apply' and online and not ima_gresaka
    pao = False
    novi = [ev for ev in eventi if not ev['postoji']]
    if smije or px.mode != 'apply':
        for ev in novi[:a.najvise]:
            opis = f"unos: dugi live, {len(ev['tekme'])} tekmi, kamera {kamera}" + (' (BLOKIRANO greškama)' if ima_gresaka else '')
            ev['id'], s, d = px.stvori_event(ev['body'], opis)
            if smije:
                dn.plan({'id': ev['id'], 'name': ev['body']['name'], 'start': ev['body']['startDateTime'], 'opis': opis, 'post': s, 'novo': ev['body']})
                if not ev['id']:  # ne nastavljaj: idući eventi bi ostali bez prethodnog
                    ev['greske'].append(f'POST {s} {str(d)[:200]}')
                    pao = True
                    break
        if smije and not pao:
            # javni API novi event pokaže tek nakon nekoliko sekundi; za stranicu rasporeda se čeka da se pojave svi
            for pokusaj in range(u.get('javni_pokusaja', 8) if a.stranica else 1):
                if pokusaj:
                    px.cekaj(u.get('javni_pauza_s', 15))
                try:
                    popis = javni_eventi('upcoming')
                except Exception:
                    popis = []
                for ev in eventi:
                    ev['url'] = ev['url'] or javni_url(ev, popis)
                if all(ev['url'] for ev in eventi):
                    break

    novi_raspored = [dict(start=_iso(t['start']), group=t['skupina'], home=t['domaci'], away=t['gosti'],
                          homeId=t['homeId'], awayId=t['awayId'], oldEventId=t['stari_id']) for t in dobre]
    novi_eventi = [dict(id=ev['id'], start=_iso(ev['start']), end=_iso(ev['end'])) for ev in eventi]
    _json(dn, 'unos_raspored.json', novi_raspored)
    _json(dn, 'unos_robot.json', {'events': novi_eventi, 'offset_min': 5, 'delay_min': 0})
    _json(dn, 'unos_live.json', {'events': [dict(start=_iso(ev['start']), end=_iso(ev['end']), url=ev['url']) for ev in eventi]})

    broj = {s: sum(status(t) == s for t in tekme) for s in ('OK', 'UPOZORENJE', 'GREŠKA')}
    L += [f"## Tekme: {len(tekme)} ({broj['OK']} OK, {broj['UPOZORENJE']} UPOZORENJE, {broj['GREŠKA']} GREŠKA)", '']
    L += _tablica(['red', 'dan', 'početak', 'kraj', 'skupina', 'domaći', 'gosti', 'status', 'napomena'],
                  [[t['izvor'], f"{DANI[_dan(t['start']).weekday()]} {_dan(t['start']):%d.%m.}" if t['start'] else '?', _hm(t['start']), _hm(t['end']),
                    (t['skupina'] or f"?{t['god']}") + ('*' if t['po_ref'] else ''), t['domaci'], t['gosti'], status(t),
                    '; '.join(t['greske'] + t['upozorenja'] + t['zamjene'])] for t in tekme])
    if any(t['po_ref'] for t in tekme):
        L += ['', '\\* u rasporedu piše samo godište, skupina je određena po ekipama iz prošlog kola (robot/raspored.json).']
    L += ['', f'## Dugi eventi: {len(eventi)}', '']
    L += _tablica(['dan', 'start', 'kraj', 'min', 'tekmi', 'naziv (prva tekma)', 'naplata', 'id', 'status', 'napomena'],
                  [[f"{DANI[_dan(ev['start']).weekday()]} {_dan(ev['start']):%d.%m.}", _hm(ev['start']), _hm(ev['end']),
                    int((ev['end'] - ev['start']).total_seconds() // 60), len(ev['tekme']), ev['body']['name'], ev['body']['commerceType'],
                    ev['id'] or '', status(ev), '; '.join((['već unesen, ne stvara se ponovno'] if ev['postoji'] else []) + ev['greske'] + ev['upozorenja'])] for ev in eventi])
    L += ['', 'Online provjera (ekipe postoje, preklapanje i duplikati na kameri): '
          + ('napravljena.' if online else 'online provjera nije rađena (nema logina).'), '']
    stvoreno = sum(bool(ev['id']) for ev in novi)
    vec = len(eventi) - len(novi)
    vec_txt = f' Već uneseno ranije (isti start i kraj na kameri): {vec}.' if vec else ''
    svi = all(ev['id'] for ev in eventi)
    if px.mode != 'apply':
        L.append('DRY: ništa nije poslano. ' + ('Ima GREŠAKA, apply bi bio odbijen.' if ima_gresaka
                                                 else f'Apply bi stvorio {len(novi[:a.najvise])} evenata.') + vec_txt)
    elif not smije:
        L.append('APPLY ODBIJEN, ništa nije stvoreno: ' + ('ima GREŠAKA.' if ima_gresaka else 'online provjera nije rađena.'))
    elif pao:
        L.append(f'APPLY STAO na grešci: stvoreno {stvoreno} od {len(novi)} evenata. Stvoreni se NE brišu sami, ID-evi su u unos_robot.json.')
    else:
        L.append(f'APPLY: stvoreno {stvoreno} evenata.' + vec_txt + ' ID-evi su u unos_robot.json'
                 + ('.' if all(ev['url'] for ev in eventi) else ', a URL javne stranice u unos_live.json treba dopisati ručno (javni API ih još ne vidi).'))
        if not svi:
            L.append(f'Zbog --najvise još {sum(not ev["id"] for ev in eventi)} evenata čeka idući run (isti raspored, bez --najvise).')

    upisano = False
    if a.upisi and smije and not pao and svi:
        p_ras, p_rob = (postavke.put(cfg['ekipe_live'][k]) for k in ('raspored_json', 'robot_json'))
        raspored, robot = spoji_zivo(_citaj_json(p_ras, []), _citaj_json(p_rob, {}), novi_raspored, novi_eventi, dnevnik.sada())
        _pisi_json(p_ras, raspored)
        _pisi_json(p_rob, robot)
        upisano = True
        dn.log_izmjena(f'unos: robot/raspored.json ({len(novi_raspored)} tekmi) i robot/robot.json ({len(novi_eventi)} evenata) upisani iz {os.path.basename(put)}')
    if a.stranica:
        try:
            p_html, p_live = postavke.put(u['stranica_html']), postavke.put(u['stranica_live'])
            grbovi = _citaj_json(postavke.put(u['grbovi_json']), {})
            with open(p_html, encoding='utf-8', newline='') as f:
                html_novi, bez_grba = stranica_html(f.read(), dobre, grbovi, u.get('zadani_grb', ''))
            live, bez_linka = spoji_live(_citaj_json(p_live, {}), eventi)
            L.append('')
            if smije and not pao and svi:
                with open(p_html, 'w', encoding='utf-8', newline='') as f:
                    f.write(html_novi)
                _pisi_json(p_live, live)
                dn.log_izmjena(f'unos: stranica rasporeda ({u["stranica_html"]}, {u["stranica_live"]}) upisana iz {os.path.basename(put)}: {len(dobre)} tekmi')
                L.append(f'STRANICA: upisano {len(dobre)} tekmi u {u["stranica_html"]} i linkovi na live u {u["stranica_live"]}.')
                if bez_linka:
                    L.append(f'Stranica: {bez_linka} evenata još nema javni link, te tekme vode na kategoriju lige. Isti unos još jednom (ništa se ne stvara ponovno) ih dopuni.')
            else:
                L.append('STRANICA NIJE UPISANA: ' + ('ovo je dry' if px.mode != 'apply' else 'nemaju svi planirani eventi ID ili ima grešaka')
                         + f'. Upis bi stavio {len(dobre)} tekmi u {u["stranica_html"]}.')
            if bez_grba:
                L.append(f'Stranica: bez grba u {u["grbovi_json"]} ({len(bez_grba)}), dobivaju znak lige: ' + ', '.join(bez_grba))
        except (OSError, ValueError, KeyError) as x:
            L += ['', f'STRANICA NIJE UPISANA, greška: {x}. Eventi i fajlovi robota nisu zbog toga dirani.']
    L += ['', f'Izlaz u {dn.out}: unos_raspored.json, unos_robot.json, unos_live.json, unos_plan.json.']
    if upisano:
        L.append('UPISANO: robot/raspored.json i robot/robot.json (dani iz ovog rasporeda zamijenjeni, ostali ostali).')
    elif a.upisi:
        L.append('NIJE UPISANO u robot/raspored.json ni robot/robot.json: ' + ('ovo je dry.' if px.mode != 'apply' else 'nemaju svi planirani eventi ID.'))
    else:
        L.append('robot/raspored.json i robot/robot.json nisu dirani (nema --upisi).')
    dn.izvjestaj(L)
    return 1 if ima_gresaka or pao or (px.mode == 'apply' and not smije) else 0
