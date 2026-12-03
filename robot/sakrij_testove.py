"""Robot koji skriva testne evente: postavlja isTest: true. NIŠTA NE BRIŠE.

Jedino polje koje mijenja je isTest. Vraćanje: PATCH /events/<id> {"isTest": false}.
Radi na GitHub Actions (.github/workflows/sakrij_testove.yml), jednom dnevno.

  python robot/sakrij_testove.py            -> dry (samo popis, nijedan PATCH)
  python robot/sakrij_testove.py apply 20   -> sakrije najviše 20; ako ih je više, ne sakrije nijedan

Mod i limit mogu doći i iz okoline (MODE, LIMIT). Sve što nije točno "apply" je dry.
Postavke: robot/sakrij_testove.json. Staro stanje prije svakog PATCH-a: logs/sakrij_testove.jsonl.

Pravila (klasificiraj):
  ZADRZI   : "test zadrži" u nazivu, ili kamera + datum iz configa (zadrzi_kamere). Ima prednost pred svime.
  SAKRIJ   : završen (vod/ended/archived), kraj stariji od 24 h, nije već isTest, i
             riječ koja počinje s "test" u nazivu ILI kategorija LEGACY TEST.
  SUMNJIVO : samo popis, robot ne dira. Kratki (< 10 min), bez kategorije, ili test u nazivu a u pravoj kategoriji.
"""
import os, sys, re, json, time, unicodedata, collections, datetime as dt, urllib.request, zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CFG_PATH = os.path.join(HERE, 'sakrij_testove.json')
LOG_PATH = os.path.join(ROOT, 'logs', 'sakrij_testove.jsonl')
IZVJESTAJ_PATH = os.path.join(ROOT, 'logs', 'sakrij_testove_zadnji.md')  # izvještaj zadnjeg runa (prepisuje se)
NALOG_PATH = os.path.join(HERE, 'sakrij_testove_nalog.json')  # jednokratni nalog za apply preko pusha, vidi procitaj_nalog
NALOG_MAX_SATI = 2
NALOG_STATUSI = {'moving-to-vod'}  # jedini status koji nalog smije dodati uz vod. Nikad upcoming, initializing, live, deleted.
# deleted je probano 3.12.2026. (run #20): GET radi, PATCH vraća 404 "Event not found", pa nema smisla.
JAVNI_API = 'https://legacysports.watch.pixellot.tv/api/event/list'
TZ = zoneinfo.ZoneInfo('Europe/Zagreb')
UTC = dt.timezone.utc

ZAVRSENI = {'vod', 'ended', 'archived'}  # sve ostalo (upcoming, initializing, live, moving-to-vod, deleted) se ne dira
RE_ZADRZI = re.compile(r'test[\s.]*zadr[zž]i', re.I)
RE_TEST = re.compile(r'\btest', re.I)
RAZLOG_PRAVA = 'test u nazivu, ali u pravoj kategoriji'


def ucitaj_cfg():
    with open(CFG_PATH, encoding='utf-8') as f:
        return json.load(f)


CFG = ucitaj_cfg()


# ---------- čitanje polja eventa (bez API poziva) ----------
def atributi(e):
    return e.get('attributes') or e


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
def klasificiraj_razlog(event, cfg=None, sada=None):
    """Vrati (oznaka, razlog). Čista funkcija: bez API poziva, ne mijenja event."""
    cfg = cfg or CFG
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


def klasificiraj(event, cfg=None, sada=None):
    """ "SAKRIJ" | "ZADRZI" | "SUMNJIVO" | None """
    return klasificiraj_razlog(event, cfg, sada)[0]


def ocijeni(event, cfg=None, sada=None, i_statusi=(), i_prava=False, i_sumnjivo=False):
    """Kao klasificiraj_razlog, uz dvije jednokratne iznimke koje smije dati samo nalog (za ID-eve s popisa):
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


def procitaj_nalog(nalog, sada):
    """Nalog za apply preko pusha (robot/sakrij_testove_nalog.json). Vrati (mode, limit, skup ID-eva, i_statusi, i_prava, bez_praga, i_sumnjivo, napomena).

    Push je inače uvijek dry. Apply ide samo ako je nalog potpun: mode "apply", limit, popis ID-eva i rok
    vrijedi_do koji nije prošao i nije dalje od NALOG_MAX_SATI. Sakrivaju se samo eventi s popisa koji su i SAKRIJ.
    Neobavezno i_statusi: statusi iz NALOG_STATUSI koje nalog smije zahvatiti uz vod (jednokratna iznimka od
    pravila 4, samo za ID-eve s popisa). Neobavezno i_prava_kategorija true: test u nazivu koji stoji u pravoj
    kategoriji smije se sakriti (samo ID-evi s popisa, nakon što je Filip vidio kategorije).
    Neobavezno bez_praga true: za ID-eve s popisa ne čeka se sati_nakon_kraja (event mora biti završen).
    Neobavezno i_sumnjivo true: sumnjivi eventi s popisa (kratki, bez kategorije) smiju se sakriti.
    Sve ostalo = dry. Istekli nalog ne radi ništa."""
    dry = lambda razlog: ('dry', None, None, (), False, False, False, razlog)
    if not isinstance(nalog, dict):
        return dry('nalog nije ispravan, radim dry')
    if nalog.get('mode') != 'apply':
        return dry('nalog nije apply, radim dry')
    do = vrijeme(nalog.get('vrijedi_do'))
    if not do:
        return dry('nalog nema ispravan vrijedi_do, radim dry')
    if sada >= do:
        return dry(f"nalog je istekao ({nalog.get('vrijedi_do')}), radim dry")
    if do - sada > dt.timedelta(hours=NALOG_MAX_SATI):
        return dry(f'nalog vrijedi predugo (najviše {NALOG_MAX_SATI} h unaprijed), radim dry')
    ids, limit = nalog.get('id'), nalog.get('limit')
    if not isinstance(ids, list) or not ids or not all(isinstance(x, str) and x for x in ids):
        return dry('nalog nema popis ID-eva, radim dry')
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        return dry('nalog nema ispravan limit, radim dry')
    i_statusi = nalog.get('i_statusi', [])
    if not isinstance(i_statusi, list) or not all(isinstance(x, str) and x in NALOG_STATUSI for x in i_statusi):
        return dry(f"nalog ima nedopušten i_statusi (smije samo: {', '.join(sorted(NALOG_STATUSI))}), radim dry")
    i_prava = nalog.get('i_prava_kategorija', False)
    if not isinstance(i_prava, bool):
        return dry('nalog ima neispravan i_prava_kategorija (smije samo true ili false), radim dry')
    dodatak = f", i statusi: {', '.join(i_statusi)}" if i_statusi else ''
    bez_praga = nalog.get('bez_praga', False)
    if not isinstance(bez_praga, bool):
        return dry('nalog ima neispravan bez_praga (smije samo true ili false), radim dry')
    dodatak += ', i testovi u pravoj kategoriji' if i_prava else ''
    i_sumnjivo = nalog.get('i_sumnjivo', False)
    if not isinstance(i_sumnjivo, bool):
        return dry('nalog ima neispravan i_sumnjivo (smije samo true ili false), radim dry')
    dodatak += ', bez čekanja praga' if bez_praga else ''
    dodatak += ', i sumnjivi s popisa' if i_sumnjivo else ''
    return ('apply', limit, set(ids), tuple(i_statusi), i_prava, bez_praga, i_sumnjivo,
            f"nalog preko pusha: apply, limit {limit}, {len(set(ids))} ID-eva{dodatak}, vrijedi do {nalog.get('vrijedi_do')}")


# ---------- API (login i pozivi iz robot.py) ----------
def _R():
    sys.path.insert(0, HERE)
    import robot  # login(), api(), http()
    return robot


def redovi(d):
    x = d.get('data') if isinstance(d, dict) else d
    return x if isinstance(x, list) else []


def svi_eventi(R, napomene):
    """Svi eventi tenanta, najnoviji prvi. Straničenje offsetom, kao thumb_robot."""
    vidjeni, evs, off = set(), [], 0
    while off < 30000:
        for pokusaj in range(3):
            s, d = R.api('GET', f'/events?limit=100&offset={off}&sort=-createdAt')
            if s < 300:
                break
            time.sleep(2)
        if s >= 300:
            if off == 0:
                raise RuntimeError(f'GET /events -> {s} {str(d)[:200]}')
            napomene.append(f'POPIS NEPOTPUN: GET /events offset {off} -> {s}. Pregledano samo {len(evs)} evenata.')
            break
        rows = redovi(d)
        novi = [e for e in rows if e.get('id') and e['id'] not in vidjeni]
        for e in novi:
            vidjeni.add(e['id'])
            evs.append(e)
        if not novi or len(rows) < 100:
            break
        off += 100
    return evs


def imena_kategorija(R, napomene):
    imena, off = {}, 0
    try:
        while off < 5000:
            s, d = R.api('GET', f'/categories?limit=100&offset={off}')
            rows = redovi(d) if s < 300 else []
            novi = [c for c in rows if c.get('id') and c['id'] not in imena]
            for c in novi:
                imena[c['id']] = (atributi(c).get('name') or '').strip()
            if not novi or len(rows) < 100:
                break
            off += 100
    except Exception as x:  # imena su samo za prikaz
        napomene.append(f'Imena kategorija nisu učitana ({x}), u tablicama su ID-evi.')
    return imena


def javni_popis():
    """Svi eventi javnog popisa (upcoming, live, ended, archived), bez logina. Svaki dobije _tekst za traženje."""
    out = []
    for status in ('upcoming', 'live', 'ended', 'archived'):
        page = 0
        while page < 300:
            body = {'page': page, 'size': 50, 'next': True, 'count': False, 'filters': {'status': status}}
            req = urllib.request.Request(JAVNI_API, data=json.dumps(body).encode(), headers={'content-type': 'application/json'})
            with urllib.request.urlopen(req, timeout=30) as r:
                c = json.load(r)['content']
            for e in c.get('entries') or []:
                e['_tekst'] = json.dumps(e)
                out.append(e)
            if not c.get('nextExists'):
                break
            page += 1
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


# ---------- log ----------
def zapisi_log(red):
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, 'a', encoding='utf-8') as f:
        f.write(json.dumps(red, ensure_ascii=False) + '\n')
        f.flush()
        os.fsync(f.fileno())


def staro_stanje(eid, a):
    return {'t': dt.datetime.now(UTC).isoformat(timespec='seconds'), 'tip': 'staro stanje prije PATCH isTest:true',
            'id': eid, 'name': a.get('name'), 'isTest': a.get('isTest'), 'status': a.get('status'),
            'start': a.get('startDateTime'), 'end': a.get('endDateTime'), 'categories': a.get('categories'),
            'system': a.get('system') if isinstance(a.get('system'), str) else None, 'kamera': kamera_stringovi(a)}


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
    """Za svaki datum iz zadrzi_kamere: svi eventi tog dana i njihove kamere, da Filip potvrdi koja je kamera 82."""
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


def ispisi(linije):
    tekst = '\n'.join(linije) + '\n'
    print(tekst, flush=True)
    put = os.environ.get('GITHUB_STEP_SUMMARY')
    if put:
        with open(put, 'a', encoding='utf-8') as f:
            f.write(tekst)
        # isti tekst i u repo (summary se vidi samo prijavljenima); workflow ga commita uz log
        os.makedirs(os.path.dirname(IZVJESTAJ_PATH), exist_ok=True)
        with open(IZVJESTAJ_PATH, 'w', encoding='utf-8') as f:
            f.write(tekst)


# ---------- glavni tok ----------
def sakrij_jedan(R, e, cfg, i_statusi=(), i_prava=False, i_sumnjivo=False):
    """Jedan event: svježi GET, ponovna provjera pravila, log starog stanja, PATCH samo isTest, provjera. Vrati rezultat."""
    eid = e['id']
    s, d = R.api('GET', f'/events/{eid}')
    if s >= 300:
        return {'patch': 'nije slan', 'provjera': f'GREŠKA: GET {s}'}
    a = atributi(d.get('data') or {})
    oznaka, razlog = ocijeni({'id': eid, 'attributes': a}, cfg, None, i_statusi, i_prava, i_sumnjivo)
    if oznaka != 'SAKRIJ':
        return {'patch': 'nije slan', 'provjera': f'preskočeno, stanje se promijenilo ({oznaka}: {razlog})'}
    try:
        zapisi_log(staro_stanje(eid, a))
    except Exception as x:
        return {'patch': 'nije slan', 'provjera': f'GREŠKA: log nije zapisan ({x})'}
    s2, d2 = R.api('PATCH', f'/events/{eid}', {'isTest': True})
    rez = {'patch': s2, 'name': a.get('name'), 'start': a.get('startDateTime')}
    if s2 >= 300:
        rez['provjera'] = f'GREŠKA: PATCH {s2} {str(d2)[:150]}'
    else:
        s3, d3 = R.api('GET', f'/events/{eid}')
        sjelo = s3 < 300 and atributi(d3.get('data') or {}).get('isTest') is True
        rez['provjera'] = 'OK' if sjelo else 'NIJE SJELO'
        rez['ok'] = sjelo
        rez['t'] = dt.datetime.now(UTC)
    try:
        zapisi_log({'t': dt.datetime.now(UTC).isoformat(timespec='seconds'), 'tip': 'rezultat', 'id': eid,
                    'name': a.get('name'), 'patch': s2, 'provjera': rez['provjera']})
    except Exception as x:
        rez['provjera'] += f' (rezultat nije zapisan u log: {x})'
    return rez


def main():
    arg = sys.argv[1:]
    mode_raw = (arg[0] if arg else os.environ.get('MODE') or 'dry').strip()
    mode = 'apply' if mode_raw == 'apply' else 'dry'
    limit_raw = (arg[1] if len(arg) > 1 else os.environ.get('LIMIT') or '').strip()
    limit = int(limit_raw) if limit_raw.isdigit() else int(CFG.get('limit_cron', 20))
    cfg, sada, napomene = CFG, dt.datetime.now(UTC), []
    if mode_raw not in ('dry', 'apply'):
        napomene.append(f'Nepoznat mod "{mode_raw}", radim dry.')
    samo_id, i_statusi, i_prava, i_sumnjivo, cfg_n = None, (), False, False, CFG  # cfg_n: config za ID-eve s naloga
    if os.environ.get('OKIDAC') == 'push':  # push: dry, osim ako postoji važeći nalog
        mode, limit = 'dry', int(CFG.get('limit_cron', 20))
        if os.path.exists(NALOG_PATH):
            try:
                with open(NALOG_PATH, encoding='utf-8') as f:
                    nalog = json.load(f)
            except Exception:
                nalog = None
            m, l, ids, st, pr, bp, su, nap = procitaj_nalog(nalog, sada)
            napomene.append(nap)
            if m == 'apply':
                mode, limit, samo_id, i_statusi, i_prava, i_sumnjivo = 'apply', l, ids, st, pr, su
                if bp:
                    cfg_n = dict(CFG, sati_nakon_kraja=0)

    R = _R()
    R.login()
    imena = imena_kategorija(R, napomene)
    evs = svi_eventi(R, napomene)
    statusi = collections.Counter(atributi(e).get('status') for e in evs)

    grupe = {'SAKRIJ': [], 'SUMNJIVO': [], 'ZADRZI': []}
    for e in evs:
        oznaka, razlog = klasificiraj_razlog(e, cfg, sada)
        if oznaka:
            grupe[oznaka].append((e, razlog))
    for g in grupe.values():
        g.sort(key=lambda x: atributi(x[0]).get('endDateTime') or '', reverse=True)

    # jednokratne iznimke po nalogu, samo za ID-eve s popisa: status iz i_statusi (zaglavljeni u moving-to-vod),
    # uz i_prava test u nazivu koji stoji u pravoj kategoriji, uz bez_praga kraj mlađi od praga
    po_nalogu, po_nalogu_ne = [], []
    if samo_id and (i_statusi or i_prava or i_sumnjivo or cfg_n is not cfg):
        u_sakrij = {e['id'] for e, _ in grupe['SAKRIJ']}
        for e in evs:
            if e['id'] not in samo_id or e['id'] in u_sakrij:
                continue
            oznaka, razlog = ocijeni(e, cfg_n, sada, i_statusi, i_prava, i_sumnjivo)
            if oznaka == 'SAKRIJ':
                po_nalogu.append((e, razlog if 'po nalogu' in razlog else f'{razlog} (po nalogu, bez čekanja praga)'))
            elif atributi(e).get('status') in i_statusi or klasificiraj_razlog(e, cfg, sada)[0] == 'SUMNJIVO':
                po_nalogu_ne.append((e, razlog if oznaka is None else f'{oznaka}: {razlog}'))
        for g in (po_nalogu, po_nalogu_ne):
            g.sort(key=lambda x: atributi(x[0]).get('endDateTime') or '', reverse=True)

    rezultati, kocnica, javno_prije = None, False, None
    if mode == 'apply':
        rezultati = {}
        za_sakriti = [x for x in grupe['SAKRIJ'] if samo_id is None or x[0]['id'] in samo_id] + po_nalogu
        for e, _ in grupe['SAKRIJ']:
            if samo_id is not None and e['id'] not in samo_id:
                rezultati[e['id']] = {'patch': 'nije slan', 'provjera': 'nije u nalogu'}
        for e, _ in po_nalogu_ne:
            rezultati[e['id']] = {'patch': 'nije slan', 'provjera': 'pravila ga ne daju sakriti'}
        if len(za_sakriti) > limit:
            kocnica = True
        else:
            if za_sakriti:  # stanje javnog popisa prije skrivanja, da provjera poslije nešto znači
                try:
                    javno_prije = javni_popis()
                except Exception as x:
                    napomene.append(f'Javni popis prije skrivanja nije učitan: {x}')
            for e, _ in za_sakriti:
                try:
                    rezultati[e['id']] = sakrij_jedan(R, e, cfg_n if samo_id else cfg, i_statusi, i_prava, i_sumnjivo)
                except Exception as x:  # jedna greška ne ruši run
                    rezultati[e['id']] = {'patch': '?', 'provjera': f'GREŠKA: {x}'}
                time.sleep(cfg.get('pauza_s', 0.3))

    L = [f'## sakrij_testove: {mode.upper()}', '',
         f"- Vrijeme: {sada.strftime('%Y-%m-%d %H:%M')} UTC, limit {limit}",
         f"- Pregledano evenata: {len(evs)} ({', '.join(f'{k}: {v}' for k, v in statusi.most_common())})",
         f"- Već isTest: true: {sum(1 for e in evs if atributi(e).get('isTest'))}",
         f"- SAKRIJ: {len(grupe['SAKRIJ'])}, SUMNJIVO: {len(grupe['SUMNJIVO'])}, ZADRZI: {len(grupe['ZADRZI'])}"]
    L += [f'- NAPOMENA: {n}' for n in napomene]
    if mode == 'dry':
        L.append('- DRY: ništa nije poslano u Pixellot.')
        if len(grupe['SAKRIJ']) > limit:
            L.append(f"- Za apply bi trebao limit najmanje {len(grupe['SAKRIJ'])} (sad {limit}).")
    if kocnica:
        L.append(f"- **KOČNICA: {len(za_sakriti)} evenata za sakriti, limit je {limit}. Previše odjednom, pokreni ručno s većim limitom. Ništa nije sakriveno.**")
    L.append('')
    L += tablica('SAKRIJ', grupe['SAKRIJ'], imena, rezultati=None if kocnica else rezultati)
    if po_nalogu or po_nalogu_ne:
        L += tablica('PO NALOGU: jednokratne iznimke (status, prava kategorija, bez praga, sumnjivi s popisa)', po_nalogu + po_nalogu_ne, imena,
                     rezultati=None if kocnica else rezultati)
    L += tablica('SUMNJIVO (robot ne dira)', grupe['SUMNJIVO'], imena)
    L += tablica('ZADRZI (robot ne dira)', grupe['ZADRZI'], imena)
    L += provjera_iznimke(evs, cfg)

    greske, javni_kraj = [], None
    L += ['### Redovi za LOG_IZMJENA.md', '']
    sakriveni = [(eid, r) for eid, r in (rezultati or {}).items() if r.get('ok')]
    if sakriveni:
        L.append('```')
        for eid, r in sakriveni:
            L.append(f"- {r['t'].strftime('%Y-%m-%d %H:%M')} UTC: sakriven test (isTest false -> true): {r.get('name')} ({eid}). Vraćanje: isTest false.")
        L.append('```')
    else:
        L.append('Nema (ništa nije sakriveno).')
    L.append('')
    for eid, r in (rezultati or {}).items():
        p = str(r.get('provjera', ''))
        if p.startswith('GREŠKA') or p.startswith('NIJE SJELO'):
            greske.append(f'{eid}: {p}')

    if sakriveni:  # sakriveni ne smiju biti u javnom popisu
        L += ['### Javni popis nakon skrivanja', '']
        try:
            vidi = lambda javni: [eid for eid, r in sakriveni if javno_vidljiv(javni, eid, r.get('name'), r.get('start'))]
            if javno_prije is not None:
                L.append(f'Prije skrivanja u javnom popisu: {len(vidi(javno_prije))} od {len(sakriveni)}.')
            time.sleep(20)
            javni_kraj = javni_popis()
            ostali = vidi(javni_kraj)
            if ostali:  # javni popis zna kasniti, još jedan pokušaj
                time.sleep(40)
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
        L += tablica_javnih_testova(javni_kraj, evs, cfg, sada)
        L += tablica_javnih_test_ekipa(javni_kraj, evs, imena)
    except Exception as x:
        L += [f'Popis javno vidljivih testova nije napravljen: {x}', '']
    if greske:
        L += ['### Greške', ''] + [f'- {g}' for g in greske] + ['']
    ispisi(L)
    if greske or kocnica:
        sys.exit(1)


if __name__ == '__main__':
    main()
