"""Robot koji skriva testne evente: postavlja isTest: true. NIŠTA NE BRIŠE.

Jedino polje koje mijenja je isTest. Vraćanje: PATCH /events/<id> {"isTest": false}.

  python -m legacy_auto sakrij_testove                -> dry (popis i plan, nijedan PATCH)
  python -m legacy_auto sakrij_testove --mode apply   -> sakrije najviše limit; ako ih je više, ne sakrije nijedan
  ... --id a,b,c                                      -> samo ti ID-evi; samo uz --id vrijede jednokratne iznimke:
      --i-statusi moving-to-vod  --i-prava-kategorija  --bez-praga  --i-sumnjivo

Postavke: postavke.json, "sakrij_testove" i "legacy_test".

Pravila (klasificiraj):
  ZADRZI   : "test zadrži" u nazivu, ili kamera + datum iz postavki (zadrzi_kamere). Ima prednost pred svime.
  SAKRIJ   : završen (vod/ended/archived), kraj stariji od 24 h, nije već isTest, i
             riječ koja počinje s "test" u nazivu ILI kategorija LEGACY TEST.
  SUMNJIVO : samo popis, robot ne dira. Kratki (< 10 min), bez kategorije, ili test u nazivu a u pravoj kategoriji.
"""
import argparse, collections, datetime as dt, json, re, unicodedata, zoneinfo

from .. import dnevnik, javni
from ..pixellot import atributi

NALOG_STATUSI = {'moving-to-vod'}  # jedini status koji --i-statusi smije dodati uz vod. Nikad upcoming, initializing, live, deleted.
# deleted je probano 3.12.2026.: GET radi, PATCH vraća 404 "Event not found", pa nema smisla.
TZ = zoneinfo.ZoneInfo('Europe/Zagreb')
UTC = dt.timezone.utc

ZAVRSENI = {'vod', 'ended', 'archived'}  # sve ostalo (upcoming, initializing, live, moving-to-vod, deleted) se ne dira
RE_ZADRZI = re.compile(r'test[\s.]*zadr[zž]i', re.I)
RE_TEST = re.compile(r'\btest', re.I)
RAZLOG_PRAVA = 'test u nazivu, ali u pravoj kategoriji'


def pravila(cfg):
    """Postavke iz postavke.json u obliku koji pravila čitaju (isti kao stari robot/sakrij_testove.json)."""
    return dict(cfg.get('sakrij_testove') or {}, legacy_test=cfg.get('legacy_test') or {})


# ---------- čitanje polja eventa (bez API poziva) ----------
def vrijeme(s):
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def trajanje_min(a):
    s, e = vrijeme(a.get('startDateTime')), vrijeme(a.get('endDateTime'))
    return (e - s).total_seconds() / 60 if s and e else None


def kategorije(a):
    """Vrati (glavne kategorije, sve kategorije) kao skupove ID-eva."""
    glavne, sve = set(), set()
    for b in a.get('categories') or []:
        if not isinstance(b, dict):
            continue
        if b.get('main'):
            glavne.add(b['main'])
            sve.add(b['main'])
        for s in b.get('sub') or []:
            if s:
                sve.add(s)
    return glavne, sve


def kamera_stringovi(a):
    """Kratki tekstovi iz polja system i location (ID kamere, serijski broj, ime terena). Bez URL-ova i ključeva."""
    out = []

    def hodaj(v, kljuc=''):
        if isinstance(v, str):
            if v and len(v) <= 80 and not re.search(r'key|token|secret|pass|url|stream', kljuc, re.I) and v not in out:
                out.append(v)
        elif isinstance(v, dict):
            for k, x in v.items():
                hodaj(x, k)
        elif isinstance(v, list):
            for x in v:
                hodaj(x, kljuc)

    hodaj(a.get('system'), 'system')
    hodaj(a.get('location'), 'location')
    return out


def iznimka_kamere(a, cfg, eid=None):
    """Tekst razloga ako event pada pod zadrzi_kamere (kamera + datum starta po Zagrebu), inače None.
    ID-evi u osim_id bloka nisu pod iznimkom (Filip ih je pojedinačno pustio)."""
    start = vrijeme(a.get('startDateTime'))
    if not start:
        return None
    dan = start.astimezone(TZ).date().isoformat()
    moje = [s.lower() for s in kamera_stringovi(a)]
    for blok in cfg.get('zadrzi_kamere') or []:
        if dan not in (blok.get('datumi') or []):
            continue
        if eid and eid in (blok.get('osim_id') or []):
            continue
        for k in blok.get('kamere') or []:
            if k and any(k.lower() in s for s in moje):
                return f'iznimka iz configa: kamera {k}, start {dan}'
    return None


# ---------- pravila ----------
def klasificiraj_razlog(event, cfg, sada=None):
    """Vrati (oznaka, razlog). Čista funkcija: bez API poziva, ne mijenja event. cfg je pravila(postavke)."""
    sada = sada or dt.datetime.now(UTC)
    a = atributi(event)
    naziv = unicodedata.normalize('NFC', str(a.get('name') or ''))

    if RE_ZADRZI.search(naziv):
        return 'ZADRZI', '"test zadrži" u nazivu'
    iz = iznimka_kamere(a, cfg, event.get('id'))
    if iz:
        return 'ZADRZI', iz

    if a.get('isTest'):
        return None, 'već isTest: true'
    if a.get('status') not in ZAVRSENI:
        return None, f"status {a.get('status')} se ne dira"
    kraj = vrijeme(a.get('endDateTime'))
    if not kraj:
        return None, 'nema kraja'
    if sada - kraj < dt.timedelta(hours=cfg.get('sati_nakon_kraja', 24)):
        return None, 'kraj je mlađi od praga'

    lt = cfg.get('legacy_test') or {}
    test_glavne, test_pod = set(lt.get('main') or []), set(lt.get('sub') or [])
    glavne, sve = kategorije(a)
    u_legacy_test = bool(glavne & test_glavne) or bool(sve & test_pod)
    u_pravoj = bool(glavne - test_glavne)
    test_u_nazivu = bool(RE_TEST.search(naziv))

    if u_legacy_test and u_pravoj:
        return 'SUMNJIVO', 'u LEGACY TEST, ali i u pravoj kategoriji'
    if u_legacy_test:
        return 'SAKRIJ', 'kategorija LEGACY TEST'
    if test_u_nazivu and u_pravoj:
        return 'SUMNJIVO', RAZLOG_PRAVA
    if test_u_nazivu:
        return 'SAKRIJ', 'test u nazivu'

    razlozi = []
    minute = trajanje_min(a)
    if minute is not None and minute < cfg.get('max_kratko_min', 10):
        razlozi.append(f"kraći od {cfg.get('max_kratko_min', 10)} min")
    if not sve:
        razlozi.append('bez kategorije')
    if razlozi:
        return 'SUMNJIVO', ', '.join(razlozi)
    return None, ''


def klasificiraj(event, cfg, sada=None):
    """ "SAKRIJ" | "ZADRZI" | "SUMNJIVO" | None """
    return klasificiraj_razlog(event, cfg, sada)[0]


def ocijeni(event, cfg, sada=None, i_statusi=(), i_prava=False, i_sumnjivo=False):
    """Kao klasificiraj_razlog, uz jednokratne iznimke koje vrijede samo za ID-eve s popisa --id ("po nalogu"):
    - i_statusi: event u statusu iz NALOG_STATUSI gleda se kao da je vod (iznimka od pravila 4),
    - i_prava: "test u nazivu, ali u pravoj kategoriji" postaje SAKRIJ (Filip je pregledao popis s kategorijama),
    - i_sumnjivo: svaki SUMNJIVO s popisa postaje SAKRIJ (npr. kratki event s test ekipom; Filip potvrdio svaki ID).
    Sva ostala pravila ostaju: ZADRZI, već isTest, kraj stariji od praga, test u nazivu ili LEGACY TEST.
    Bez i_sumnjivo ostalo sumnjivo (kratki, bez kategorije, LEGACY TEST uz pravu kategoriju) ne skriva se ni po nalogu.
    Event koji pravila uopće ne vide kao test ni kao sumnjiv (obična utakmica) ne skriva se nikad."""
    a = atributi(event)
    status = a.get('status')
    po_statusu = status in i_statusi and status in NALOG_STATUSI
    if not po_statusu and not i_prava and not i_sumnjivo:
        return klasificiraj_razlog(event, cfg, sada)
    gledaj = {'id': event.get('id'), 'attributes': dict(a, status='vod')} if po_statusu else event
    oznaka, razlog = klasificiraj_razlog(gledaj, cfg, sada)
    zaglavljen = (f', zaglavljen u {status}' if status == 'moving-to-vod' else f', admin status {status}') if po_statusu else ''
    if oznaka == 'SAKRIJ':
        return oznaka, (f'{razlog}{zaglavljen} (po nalogu)' if po_statusu else razlog)
    if oznaka == 'SUMNJIVO' and razlog == RAZLOG_PRAVA and i_prava:
        return 'SAKRIJ', f'{razlog}{zaglavljen} (po nalogu)'
    if oznaka == 'SUMNJIVO' and i_sumnjivo:
        return 'SAKRIJ', f'{razlog}{zaglavljen} (po nalogu, Filip potvrdio da je test)'
    if po_statusu:
        if oznaka is None and razlog:
            return None, razlog
        if oznaka == 'SUMNJIVO':
            return None, f'{razlog} (sumnjivo, ne skriva se ni po nalogu)'
    return klasificiraj_razlog(event, cfg, sada)


def argumenti(argv, limit):
    """Vrati (args, greške). Iznimke vrijede samo uz --id. Uz ijednu grešku popis i iznimke se odbacuju
    (robot tada radi obični prolaz u dry)."""
    ap = argparse.ArgumentParser(prog='python -m legacy_auto sakrij_testove')
    ap.add_argument('--id', help='samo ovi admin ID-evi, odvojeni zarezom')
    ap.add_argument('--i-statusi', default='', help='uz --id: i eventi u ovom statusu (smije samo moving-to-vod)')
    ap.add_argument('--i-prava-kategorija', action='store_true', help='uz --id: i test u nazivu koji stoji u pravoj kategoriji')
    ap.add_argument('--bez-praga', action='store_true', help='uz --id: ne čeka sati_nakon_kraja')
    ap.add_argument('--i-sumnjivo', action='store_true', help='uz --id: i sumnjivi s popisa (kratki, bez kategorije)')
    ap.add_argument('--limit', type=int, default=limit, help='kočnica: ako bi sakrio više, ne sakrije nijedan')
    a = ap.parse_args(argv)
    ids = {x.strip() for x in (a.id or '').split(',') if x.strip()}
    a.i_statusi = tuple(x.strip() for x in a.i_statusi.split(',') if x.strip())
    greske = []
    if a.id is not None and not ids:  # prazan --id (npr. prazna varijabla u workflowu) ne smije značiti "svi"
        greske.append('--id je prazan.')
    if not ids and (a.i_statusi or a.i_prava_kategorija or a.bez_praga or a.i_sumnjivo):
        greske.append('Iznimke (--i-statusi, --i-prava-kategorija, --bez-praga, --i-sumnjivo) vrijede samo uz --id.')
    if any(s not in NALOG_STATUSI for s in a.i_statusi):
        greske.append(f"--i-statusi smije samo: {', '.join(sorted(NALOG_STATUSI))}.")
    a.id = ids or None
    if greske:
        a.id, a.i_statusi, a.i_prava_kategorija, a.bez_praga, a.i_sumnjivo = None, (), False, False, False
    return a, greske


# ---------- javni popis ----------
def javni_popis():
    """Svi eventi javnog popisa (upcoming, live, ended, archived), bez logina. Svaki dobije _tekst za traženje."""
    out = []
    for status in javni.STATUSI:
        for e in javni.eventi(status):
            e['_tekst'] = json.dumps(e)
            out.append(e)
    return out


def javno_vidljiv(javni, eid, naziv, start):
    """Je li admin event u javnom popisu. Javni popis nema admin ID kao polje (reference_id je neki drugi ID),
    pa se traži: admin ID bilo gdje u zapisu (npr. u URL-u slike) ILI isti naslov i isti start (do 2 min razlike)."""
    naziv, t = (naziv or '').strip(), vrijeme(start)
    for e in javni:
        if eid and eid in (e.get('_tekst') or ''):
            return True
        if t and naziv and (e.get('title') or '').strip() == naziv:
            for k in ('event_date', 'gameStartDate'):
                v = e.get(k)
                if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v / 1000 - t.timestamp()) <= 120:
                    return True
    return False


def _id_sek(x):
    """Vrijeme nastanka iz ID-a (prvih 8 heksa znamenki = sekunde)."""
    try:
        return int(str(x)[:8], 16)
    except ValueError:
        return None


def test_ekipe(j):
    """Imena ekipa javnog zapisa koja izgledaju kao test (ime s riječi koja počinje s "test" ili "test" u kratici)."""
    out = []
    t = j.get('eventTeams') if isinstance(j.get('eventTeams'), dict) else {}
    for k in ('homeTeam', 'awayTeam'):
        x = t.get(k) if isinstance(t.get(k), dict) else {}
        ime, kratica = str(x.get('name') or ''), str(x.get('shortName') or '')
        if RE_TEST.search(unicodedata.normalize('NFC', ime)) or 'test' in kratica.lower():
            out.append(ime or kratica)
    return out


def javni_testovi(javni, evs, po_ekipi=False):
    """Javno vidljivi eventi s riječi koja počinje s "test" u naslovu, svaki sa svojim admin parom (ako ga ima).
    Vrati listu (javni zapis, [admin eventi]), najnoviji prvi. Par: admin ID u zapisu ili isti naslov i start.
    po_ekipi=True: umjesto toga eventi kojima naslov NEMA test, ali im je ekipa test (OTT ih prikazuje kao "A vs test")."""
    po_id = {e['id']: e for e in evs if e.get('id')}
    po_nazivu = collections.defaultdict(list)
    for e in evs:
        po_nazivu[(atributi(e).get('name') or '').strip()].append(e)
    out = []
    for j in javni:
        naslov = (j.get('title') or '').strip()
        u_naslovu = bool(RE_TEST.search(unicodedata.normalize('NFC', naslov)))
        if (u_naslovu or not test_ekipe(j)) if po_ekipi else not u_naslovu:
            continue
        parovi = {}
        for hexid in set(re.findall(r'[0-9a-f]{24}', j.get('_tekst') or '')):
            if hexid in po_id:
                parovi[hexid] = po_id[hexid]
        for e in po_nazivu.get(naslov, []):
            t = vrijeme(atributi(e).get('startDateTime'))
            for k in ('event_date', 'gameStartDate'):
                v = j.get(k)
                if t and isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v / 1000 - t.timestamp()) <= 120:
                    parovi[e['id']] = e
        if len(parovi) > 1:  # blizanci (isti naslov i minuta): javni i admin ID nastaju u istoj sekundi, uzmi te
            js = _id_sek(j.get('_id'))
            blizu = {k: e for k, e in parovi.items() if js is not None and _id_sek(k) is not None and abs(_id_sek(k) - js) <= 5}
            if blizu:
                parovi = blizu
        out.append((j, list(parovi.values())))
    out.sort(key=lambda x: x[0].get('event_date') or x[0].get('gameStartDate') or 0, reverse=True)
    return out


def tablica_javnih_testova(javni, evs, cfg, sada):
    stavke = javni_testovi(javni, evs)
    po_statusu = collections.Counter(j.get('status') for j, _ in stavke)
    L = [f'### Javno vidljivi s "test" u naslovu ({len(stavke)})', '',
         'Iz javnog popisa (bez logina). Robot dira samo ono što je u tablici SAKRIJ; ovo je popis za ručnu odluku.',
         'Po javnom statusu: ' + (', '.join(f'{k}: {v}' for k, v in po_statusu.most_common()) or 'nema') + '.', '']
    if not stavke:
        return L
    L += ['| javni status | naslov | start (Zagreb) | javni ID | admin ID | admin status | isTest | robot |', '|---|---|---|---|---|---|---|---|']
    for j, parovi in stavke:
        v = j.get('event_date') or j.get('gameStartDate')
        start = dt.datetime.fromtimestamp(v / 1000, TZ).strftime('%d.%m.%Y. %H:%M') if isinstance(v, (int, float)) else ''
        if not parovi:
            L.append('| ' + ' | '.join(md(x) for x in [j.get('status'), j.get('title'), start, j.get('_id'), '', '', '', 'nema para u adminu']) + ' |')
        for e in parovi:
            a = atributi(e)
            oznaka, razlog = klasificiraj_razlog(e, cfg, sada)
            L.append('| ' + ' | '.join(md(x) for x in [j.get('status'), j.get('title'), start, j.get('_id'), e['id'], a.get('status'),
                                                       'true' if a.get('isTest') else 'false', f"{oznaka or 'ne dira'}: {razlog}"]) + ' |')
    return L + ['']


def tablica_javnih_test_ekipa(javni, evs, imena):
    """Samo popis: javni eventi kojima naslov nije test, ali igra test ekipa. Robot ih ne dira (nisu po pravilu test)."""
    stavke = javni_testovi(javni, evs, po_ekipi=True)
    L = [f'### Javno vidljivi s test ekipom, a bez "test" u naslovu ({len(stavke)})', '',
         'OTT ih prikazuje po ekipama ("A vs test"). Robot ih ne dira, ovo je popis za ručnu odluku.', '']
    if not stavke:
        return L
    L += ['| javni status | prikaz na OTT-u | naslov eventa | start (Zagreb) | javni ID | admin ID | admin status | trajanje | kategorije | isTest |',
          '|---|---|---|---|---|---|---|---|---|---|']
    for j, parovi in stavke:
        v = j.get('event_date') or j.get('gameStartDate')
        start = dt.datetime.fromtimestamp(v / 1000, TZ).strftime('%d.%m.%Y. %H:%M') if isinstance(v, (int, float)) else ''
        t = j.get('eventTeams') if isinstance(j.get('eventTeams'), dict) else {}
        prikaz = ' vs '.join(str((t.get(k) or {}).get('name') or '?') for k in ('homeTeam', 'awayTeam'))
        if not parovi:
            L.append('| ' + ' | '.join(md(x) for x in [j.get('status'), prikaz, j.get('title'), start, j.get('_id'), 'nema para u adminu', '', '', '', '']) + ' |')
        for e in parovi:
            a = atributi(e)
            L.append('| ' + ' | '.join(md(x) for x in [j.get('status'), prikaz, j.get('title'), start, j.get('_id'), e['id'], a.get('status'),
                                                       trajanje_tekst(a), kategorije_tekst(a, imena), 'true' if a.get('isTest') else 'false']) + ' |')
    return L + ['']


# ---------- prikaz ----------
def md(s):
    return str('' if s is None else s).replace('|', '\\|').replace('\r', ' ').replace('\n', ' ').strip()


def zg(s, fmt='%d.%m.%Y. %H:%M'):
    t = vrijeme(s)
    return t.astimezone(TZ).strftime(fmt) if t else ''


def trajanje_tekst(a):
    m = trajanje_min(a)
    if m is None:
        return ''
    m = round(m)
    return f'{m} min' if m < 60 else f'{m // 60} h {m % 60:02d} min'


def kategorije_tekst(a, imena):
    out = []
    for b in a.get('categories') or []:
        if not isinstance(b, dict):
            continue
        dio = [imena.get(x) or x for x in [b.get('main')] + list(b.get('sub') or []) if x]
        if dio:
            out.append(' > '.join(dio))
    return '; '.join(out)


def tablica(naslov, stavke, imena, stupac_razlog=True, rezultati=None):
    L = [f'### {naslov} ({len(stavke)})', '']
    if not stavke:
        return L + ['Nema.', '']
    glava = ['admin ID', 'naziv', 'status', 'kraj (Zagreb)', 'kamera', 'kategorije', 'trajanje']
    if stupac_razlog:
        glava.append('napomena')
    if rezultati is not None:
        glava += ['PATCH', 'provjera']
    L.append('| ' + ' | '.join(glava) + ' |')
    L.append('|' + '---|' * len(glava))
    for e, razlog in stavke:
        a = atributi(e)
        red = [e['id'], a.get('name'), a.get('status'), zg(a.get('endDateTime')), ' / '.join(kamera_stringovi(a)[:3]),
               kategorije_tekst(a, imena), trajanje_tekst(a)]
        if stupac_razlog:
            red.append(razlog + (' (već isTest: true)' if a.get('isTest') else ''))
        if rezultati is not None:
            r = rezultati.get(e['id']) or {}
            red += [r.get('patch', ''), r.get('provjera', '')]
        L.append('| ' + ' | '.join(md(x) for x in red) + ' |')
    return L + ['']


def provjera_iznimke(evs, cfg):
    """Za svaki datum iz zadrzi_kamere: svi eventi tog dana i njihove kamere, da Filip potvrdi koja je kamera."""
    L = []
    for blok in cfg.get('zadrzi_kamere') or []:
        for dan in blok.get('datumi') or []:
            L += [f"### Provjera iznimke: eventi sa startom {dan} (Zagreb)", '',
                  f"Config: {md(blok.get('opis'))} Kamere u configu: {', '.join(blok.get('kamere') or [])}", '']
            toga_dana = []
            for e in evs:
                a = atributi(e)
                t = vrijeme(a.get('startDateTime'))
                if t and t.astimezone(TZ).date().isoformat() == dan:
                    toga_dana.append(e)
            if not toga_dana:
                L += ['Nema evenata tog dana.', '']
                continue
            L += ['| admin ID | naziv | status | start (Zagreb) | trajanje | isTest | system / location | pod iznimkom |', '|---|---|---|---|---|---|---|---|']
            for e in sorted(toga_dana, key=lambda e: atributi(e).get('startDateTime') or ''):
                a = atributi(e)
                red = [e['id'], a.get('name'), a.get('status'), zg(a.get('startDateTime'), '%H:%M'), trajanje_tekst(a),
                       'true' if a.get('isTest') else 'false', ' / '.join(kamera_stringovi(a)), 'DA' if iznimka_kamere(a, cfg, e['id']) else 'ne']
                L.append('| ' + ' | '.join(md(x) for x in red) + ' |')
            L.append('')
    return L


# ---------- glavni tok ----------
def pokreni(px, dn, cfg, argv):
    prav = pravila(cfg)
    arg, krivo = argumenti(argv, int(prav.get('limit', 20)))
    mode = 'dry' if krivo else px.mode  # s krivim argumentima ništa ne ide ni u plan ni u Pixellot
    sada = dnevnik.sada()
    napomene = [f'KRIVI ARGUMENTI: {k} Radim obični prolaz u dry.' for k in krivo]
    samo_id, iznimke = arg.id, (arg.i_statusi, arg.i_prava_kategorija, arg.i_sumnjivo)
    prav_n = dict(prav, sati_nakon_kraja=0) if arg.bez_praga else prav  # pravila za ID-eve s popisa
    if samo_id:
        napomene.append(f"Samo {len(samo_id)} ID-eva s popisa (--id)" + (f", i statusi: {', '.join(arg.i_statusi)}" if arg.i_statusi else '')
                        + (', i testovi u pravoj kategoriji' if arg.i_prava_kategorija else '') + (', bez čekanja praga' if arg.bez_praga else '')
                        + (', i sumnjivi s popisa' if arg.i_sumnjivo else '') + '.')

    try:
        imena = {c['id']: (atributi(c).get('name') or '').strip() for c in px.sve('/categories')}
    except Exception as x:  # imena su samo za prikaz
        imena = {}
        napomene.append(f'Imena kategorija nisu učitana ({x}), u tablicama su ID-evi.')
    evs = px.eventi()
    statusi = collections.Counter(atributi(e).get('status') for e in evs)
    po_kraju = lambda x: atributi(x[0]).get('endDateTime') or ''

    grupe = {'SAKRIJ': [], 'SUMNJIVO': [], 'ZADRZI': []}
    for e in evs:
        oznaka, razlog = klasificiraj_razlog(e, prav, sada)
        if oznaka:
            grupe[oznaka].append((e, razlog))
    for g in grupe.values():
        g.sort(key=po_kraju, reverse=True)

    # ID-evi s popisa koje obična pravila ne skrivaju: s iznimkama ili se skrivaju ili piše zašto ne
    po_nalogu, po_nalogu_ne = [], []
    if samo_id:
        u_sakrij = {e['id'] for e, _ in grupe['SAKRIJ']}
        for e in evs:
            if e['id'] not in samo_id or e['id'] in u_sakrij:
                continue
            oznaka, razlog = ocijeni(e, prav_n, sada, *iznimke)
            if oznaka == 'SAKRIJ':
                po_nalogu.append((e, razlog if 'po nalogu' in razlog else f'{razlog} (po nalogu, bez čekanja praga)'))
            else:
                po_nalogu_ne.append((e, f'{oznaka}: {razlog}' if oznaka else razlog or 'nije test po pravilima'))
        po_nalogu.sort(key=po_kraju, reverse=True)
        po_nalogu_ne.sort(key=po_kraju, reverse=True)
        nema = sorted(samo_id - {e['id'] for e in evs})
        if nema:
            napomene.append('ID-evi s popisa kojih nema među eventima: ' + ', '.join(nema))

    def uvjet(a, eid):  # ista pravila na svježem stanju, neposredno prije PATCH-a
        oznaka, razlog = ocijeni({'id': eid, 'attributes': a}, prav_n, None, *iznimke)
        return None if oznaka == 'SAKRIJ' else f'stanje se promijenilo ({oznaka}: {razlog})'

    za_sakriti = [x for x in grupe['SAKRIJ'] if samo_id is None or x[0]['id'] in samo_id] + po_nalogu
    rezultati = {e['id']: {'patch': 'nije slan', 'provjera': 'nije na popisu --id'}
                 for e, _ in grupe['SAKRIJ'] if samo_id is not None and e['id'] not in samo_id}
    rezultati.update({e['id']: {'patch': 'nije slan', 'provjera': 'pravila ga ne daju sakriti'} for e, _ in po_nalogu_ne})
    kocnica, javno_prije = len(za_sakriti) > arg.limit, None
    if not krivo and not kocnica:
        if mode == 'apply' and za_sakriti:  # stanje javnog popisa prije skrivanja, da provjera poslije nešto znači
            try:
                javno_prije = javni_popis()
            except Exception as x:
                napomene.append(f'Javni popis prije skrivanja nije učitan: {x}')
        for e, razlog in za_sakriti:
            try:
                rezultati[e['id']] = px.promijeni(e['id'], {'isTest': True}, f'sakriven test (isTest true), {razlog}; vraćanje: isTest false',
                                                  uvjet=lambda a, eid=e['id']: uvjet(a, eid))
            except Exception as x:  # jedna greška ne ruši run
                rezultati[e['id']] = {'ok': False, 'patch': '?', 'provjera': f'GREŠKA: {x}'}
            px.cekaj(prav.get('pauza_s', 0.3))
    sakriveni = [(eid, r) for eid, r in rezultati.items() if r.get('ok')]
    greske = [f"{eid}: {r.get('provjera')}" for eid, r in rezultati.items() if r.get('ok') is False and not r.get('preskoceno')]

    L = [f'## sakrij_testove: {mode.upper()}', '',
         f"- Vrijeme: {sada.strftime('%Y-%m-%d %H:%M')} UTC, limit {arg.limit}",
         f"- Pregledano evenata: {len(evs)} ({', '.join(f'{k}: {v}' for k, v in statusi.most_common())})",
         f"- Već isTest: true: {sum(1 for e in evs if atributi(e).get('isTest'))}",
         f"- SAKRIJ: {len(grupe['SAKRIJ'])}, SUMNJIVO: {len(grupe['SUMNJIVO'])}, ZADRZI: {len(grupe['ZADRZI'])}"]
    L += [f'- NAPOMENA: {n}' for n in napomene]
    if mode == 'dry':
        L.append('- DRY: ništa nije poslano u Pixellot.')
        if kocnica:
            L.append(f'- Za apply bi trebao limit najmanje {len(za_sakriti)} (sad {arg.limit}).')
    elif kocnica:
        L.append(f'- **KOČNICA: {len(za_sakriti)} evenata za sakriti, limit je {arg.limit}. Previše odjednom, pokreni ručno s većim limitom. Ništa nije sakriveno.**')
    else:
        L.append(f'- Sakriveno: {len(sakriveni)}. Redove za docs/LOG_IZMJENA.md jezgra dopisuje u LOG_IZMJENA_redovi.md.')
    L.append('')
    rez = None if krivo or kocnica else rezultati
    L += tablica('SAKRIJ', grupe['SAKRIJ'], imena, rezultati=rez)
    if po_nalogu or po_nalogu_ne:
        L += tablica('PO NALOGU (--id): jednokratne iznimke (status, prava kategorija, bez praga, sumnjivi s popisa)', po_nalogu + po_nalogu_ne, imena, rezultati=rez)
    L += tablica('SUMNJIVO (robot ne dira)', grupe['SUMNJIVO'], imena)
    L += tablica('ZADRZI (robot ne dira)', grupe['ZADRZI'], imena)
    L += provjera_iznimke(evs, prav)

    javni_kraj = None
    if sakriveni:  # sakriveni ne smiju biti u javnom popisu
        L += ['### Javni popis nakon skrivanja', '']
        try:
            vidi = lambda popis: [eid for eid, r in sakriveni if javno_vidljiv(popis, eid, r.get('name'), r.get('start'))]
            if javno_prije is not None:
                L.append(f'Prije skrivanja u javnom popisu: {len(vidi(javno_prije))} od {len(sakriveni)}.')
            px.cekaj(20)
            javni_kraj = javni_popis()
            ostali = vidi(javni_kraj)
            if ostali:  # javni popis zna kasniti, još jedan pokušaj
                px.cekaj(40)
                javni_kraj = javni_popis()
                ostali = vidi(javni_kraj)
            if ostali:
                L.append('JOŠ SE VIDE na javnom popisu (moguć keš, provjeriti kasnije): ' + ', '.join(ostali))
                greske += [f'{eid}: još u javnom popisu' for eid in ostali]
            else:
                L.append(f'Nakon skrivanja: nijedan od {len(sakriveni)} nije u javnom popisu (upcoming, live, ended, archived).')
            L.append('Poklapanje: admin ID u zapisu ili isti naslov i start. Javni popis nema admin ID kao polje.')
        except Exception as x:
            L.append(f'Javni popis nije provjeren: {x}')
        L.append('')
    try:  # samo čitanje: što se od testova još vidi javno
        if javni_kraj is None:
            javni_kraj = javni_popis()
        L += tablica_javnih_testova(javni_kraj, evs, prav, sada)
        L += tablica_javnih_test_ekipa(javni_kraj, evs, imena)
    except Exception as x:
        L += [f'Popis javno vidljivih testova nije napravljen: {x}', '']
    if greske:
        L += ['### Greške', ''] + [f'- {g}' for g in greske] + ['']
    dn.izvjestaj(L)
    return 1 if greske or krivo or (kocnica and mode == 'apply') else 0
