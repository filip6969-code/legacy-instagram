"""ekipe_live: u jednom dugom live eventu mijenja ekipe, naziv i skupinu po satnici.

Odluke (trenutna_tekma, aktivni_event, naslov, tijelo) su iste kao u robot/robot.py; test ekvivalencije ih
uspoređuje minutu po minutu. Ulazi su isti fajlovi (robot/robot.json i robot/raspored.json), jer ih mijenja
workflow "kasnimo" i jer stari i novi robot usporedno moraju čitati isto.

  python -m legacy_auto ekipe_live                      jedan krug: što bi sada napravio
  ... --petlja [--workflow ime.yml]                     vrti se dok raspored ne završi; nakon max_run_s pokrene sam sebe
  ... --provjera                                        provjera rasporeda prije vikenda, ništa ne mijenja
  ... --simuliraj 2026-11-28 [--kasnimo 10]             bez mreže: kad bi što prebacio taj dan
"""
import argparse, datetime as dt, json, os, re, tempfile, zoneinfo

from .. import dnevnik, postavke
from ..pixellot import http

TZ = zoneinfo.ZoneInfo('Europe/Zagreb')
STATUSI = ['upcoming', 'initializing', 'live']


def log(sada, *a):
    print(sada.astimezone(TZ).strftime('%H:%M:%S'), *a, flush=True)


def iso(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))


def dan(t):
    return t.astimezone(TZ).date().isoformat()


def citaj(rel):
    with open(postavke.put(rel), encoding='utf-8') as f:
        return json.load(f)


# ---------- odluke (bez API-ja, iste kao stari robot) ----------
def raspored(el):
    M = citaj(el['raspored_json'])
    for m in M:
        m['t'] = iso(m['start'])
        m['day'] = dan(m['t'])
    return sorted(M, key=lambda m: m['t'])


def trenutna_tekma(M, rj, sada, offset=5):
    """(tekma koja se sada prikazuje, sve današnje). Prebacuje offset_min + delay_min nakon početka tekme."""
    pomak = dt.timedelta(minutes=rj.get('offset_min', offset) + rj.get('delay_min', 0))
    danas = [m for m in M if m['day'] == dan(sada)]
    tekma = None
    for m in danas:
        if sada >= m['t'] + pomak:
            tekma = m
    if tekma is None and danas:
        tekma = danas[0]  # prije prve utakmice odmah pokaži prvi par
    return tekma, danas


def aktivni_event(rj, sada, prije_min=20):
    """Event koji je sad u tijeku, ili prvi idući (da se ekipe postave prije starta)."""
    for e in rj.get('events', []):
        if e.get('id') and iso(e['start']) - dt.timedelta(minutes=prije_min) <= sada < iso(e['end']):
            return e
    return None


def naslov(m):
    return f"{m['group']} · {m['home']} vs {m['away']}"


def tijelo(m, dob):
    body = {'name': naslov(m), 'gameInfo': {'team1Id': m['homeId'], 'team2Id': m['awayId']}}
    if m['group'] in dob['skupine']:  # live se pojavi na stranici skupine koja trenutno igra
        body['categories'] = [{'main': dob['main'], 'sub': [dob['sezona'], dob['skupine'][m['group']]]}]
    return body


def ucitaj_rj(el, zadnji=None, mreza=True):
    """robot.json svježe s GitHuba (grana main, da "kasnimo" djeluje odmah). Ako GitHub ne odgovori, vrijedi
    zadnji uspješno pročitani, a ne kopija iz checkouta (ona može imati stari delay_min). Bez GitHuba: lokalno."""
    repo, gh = os.environ.get('GITHUB_REPOSITORY'), os.environ.get('GITHUB_TOKEN')
    if mreza and repo and gh:
        try:
            s, d = http('GET', f"https://api.github.com/repos/{repo}/contents/{el['robot_json']}?ref=main",
                        headers={'Authorization': f'Bearer {gh}', 'Accept': 'application/vnd.github.raw+json'})
            if s == 200 and isinstance(d, dict) and 'events' in d:
                return d
        except OSError:
            pass
        if zadnji:
            return zadnji
    return citaj(el['robot_json'])


# ---------- glavni tok ----------
class Robot:
    def __init__(self, px, dn, cfg, M):
        self.px, self.dn, self.M = px, dn, M
        self.el, self.dob = cfg['ekipe_live'], cfg['dobermann']
        self.primijenjeno, self.neuspjesi, self.status = {}, {}, {}  # sve po id-u eventa
        self.prebaceno, self.glasne, self.greske, self.lose = [], [], 0, False

    def glasno(self, sada, tekst):
        """Poruka koju netko mora vidjeti: odmah u log i step summary, i opet u završnom izvještaju."""
        self.glasne.append(f'{sada.astimezone(TZ):%H:%M:%S} {tekst}')
        self.dn.izvjestaj([f'**ekipe_live GLASNO: {self.glasne[-1]}**'])

    def krug(self, rj, sada):
        """Jedan krug: ako aktivni event nema ekipe trenutne tekme, postavi ih. Vrati True ako je prebacio (dry: ako bi)."""
        tekma, _ = trenutna_tekma(self.M, rj, sada, self.el.get('offset_min', 5))
        ev = aktivni_event(rj, sada, self.el.get('prije_starta_min', 20))
        if not (tekma and ev):
            return False
        eid, par = ev['id'], (tekma['homeId'], tekma['awayId'])
        if self.primijenjeno.get(eid) == par:
            return False
        vidio = {}

        def ekipe(a):
            g = a.get('gameInfo') or {}
            return (g.get('team1Id'), g.get('team2Id')) == par

        def uvjet(a):
            vidio.update(status=a.get('status'), isto=ekipe(a))
            if vidio['isto']:
                return 'ekipe su već postavljene'
            return None if a.get('status') in self.el.get('statusi', STATUSI) else f"event je {a.get('status')}"

        body, ime = tijelo(tekma, self.dob), naslov(tekma)
        r = self.px.promijeni(eid, body, f'ekipe_live: {ime}', uvjet, lambda n, s: ekipe(n) and n.get('name') == ime)
        samo_ekipe = r['ok'] is False and r['patch'] != 'nije slan'
        if samo_ekipe:  # kao stari robot: ako cijeli PATCH ne prođe, barem ekipe
            log(sada, f"event {eid}: cijeli PATCH nije sjeo ({r['provjera']}), šaljem samo ekipe")
            r = self.px.promijeni(eid, {'gameInfo': body['gameInfo']}, f'ekipe_live: {ime} (samo ekipe)', uvjet,
                                  lambda n, s: ekipe(n))
        if vidio.get('isto') or r['ok'] is not False:  # dry (None) se pamti kao postavljeno, da isti par ne ide dvaput
            self.primijenjeno[eid] = par
            self.neuspjesi.pop(eid, None)
            self.status.pop(eid, None)
            if vidio.get('isto') and not samo_ekipe:
                log(sada, f'event {eid}: ekipe su već postavljene ({ime})')
                return False
            zapis = f'event {eid} -> {ime}' + (' (samo ekipe)' if samo_ekipe else '') + (' (DRY)' if r['ok'] is None else '')
            log(sada, zapis)
            self.prebaceno.append(f'{sada.astimezone(TZ):%H:%M:%S} {zapis}')
            return True
        if r.get('preskoceno'):
            if self.status.get(eid) != vidio['status']:  # jednom po statusu; stari je ovo pisao svakih 20 s (28.11.: 660 redaka)
                self.status[eid] = vidio['status']
                self.glasno(sada, f"event {eid} je {vidio['status']} - ne diram (po satnici: {ime})")
            return False
        n = self.neuspjesi[eid] = self.neuspjesi.get(eid, 0) + 1
        log(sada, f"event {eid}: {r['provjera']}, {n}. neuspjeh zaredom ({ime})")
        if n == self.el.get('max_neuspjeha', 5):
            self.lose = True
            self.glasno(sada, f"event {eid}: ekipe nisu postavljene {n} puta zaredom ({ime}): {r['provjera']}. Pokušavam dalje.")
        return False

    def vrti(self, ucitaj, sat, do):
        """Krug svakih petlja_s dok sat ne dođe do 'do'. Ista petlja za pravi rad i za simulaciju."""
        rj = None
        while True:
            sada = sat()
            try:
                rj = ucitaj(rj)
                self.krug(rj, sada)
            except Exception as x:  # robot uživo ne smije stati zbog jednog lošeg kruga (mreža, login, krivi robot.json)
                self.greske += 1
                log(sada, f'GREŠKA u krugu: {type(x).__name__}: {x}')
                if self.greske == self.el.get('max_neuspjeha', 5):
                    self.lose = True
                    self.glasno(sada, f'{self.greske} krugova je palo, zadnja greška: {type(x).__name__}: {x}')
            if sada >= do:
                return
            self.px.cekaj(self.el.get('petlja_s', 20))

    def sazetak(self):
        return ([f'- prebačeno: {len(self.prebaceno)}'] + [f'  - {p}' for p in self.prebaceno]
                + [f'- GLASNO: {g}' for g in self.glasne] + ([f'- krugova s greškom: {self.greske}'] if self.greske else []))


def ponovno_pokreni(workflow, ulazi):
    """workflow_dispatch na isti workflow (Actions job traje najviše 6 h). Vrati HTTP status ili None."""
    repo, gh = os.environ.get('GITHUB_REPOSITORY'), os.environ.get('GITHUB_TOKEN')
    if not (repo and gh):
        return None
    return http('POST', f'https://api.github.com/repos/{repo}/actions/workflows/{workflow}/dispatches',
                {'ref': os.environ.get('GITHUB_REF_NAME', 'main'), 'inputs': ulazi}, {'Authorization': f'Bearer {gh}'})[0]


# ---------- provjera rasporeda prije vikenda ----------
def red(nalazi, naziv, losi, razina='GREŠKA'):
    nalazi.extend([(razina, naziv, x) for x in losi] or [('OK', naziv, '')])


def provjera_offline(R, rj, el, dob):
    """R su redovi rasporeda kako su u fajlu. Vrati [(OK | UPOZORENJE | GREŠKA, provjera, detalj)]."""
    nalazi, M = [], []
    lose = []
    for i, m in enumerate(R, 1):
        fale = [p for p in ('start', 'group', 'home', 'away', 'homeId', 'awayId') if not m.get(p)]
        try:
            if not fale:
                M.append(dict(m, t=iso(m['start'])))
        except ValueError:
            fale = ['ispravan start']
        if fale:
            lose.append(f"red {i}: fali {', '.join(fale)}")
    red(nalazi, 'svaki red ima sva polja', lose)
    opis = lambda m: f"{m['t'].astimezone(TZ):%d.%m. %H:%M} {naslov(m)}"
    red(nalazi, 'sortirano po vremenu', [] if M == sorted(M, key=lambda m: m['t']) else ['redovi nisu po vremenu (robot ih sam sortira)'], 'UPOZORENJE')
    M.sort(key=lambda m: m['t'])
    red(nalazi, 'ista ekipa nije dvaput u tekmi', [opis(m) for m in M if m['homeId'] == m['awayId']])
    kljuc = lambda m: (m['t'], m['homeId'], m['awayId'])
    red(nalazi, 'nema duplih redova', [opis(m) for a, m in zip(M, M[1:]) if kljuc(a) == kljuc(m)])
    red(nalazi, 'skupina je Dobermann skupina', sorted({f"{m['group']}: kategorija se neće mijenjati" for m in M if m['group'] not in dob['skupine']}), 'UPOZORENJE')

    evs, lose = [], []
    for e in rj.get('events', []):
        try:
            if not e.get('id'):
                lose.append(f"{e.get('start')}: nema id, robot ga preskače")
            elif iso(e['start']) >= iso(e['end']):
                lose.append(f"{e['id']}: start nije prije kraja")
            else:
                evs.append((iso(e['start']), iso(e['end'])))
        except (KeyError, ValueError) as x:
            lose.append(f"{e.get('id')}: neispravan start ili end ({x})")
    red(nalazi, 'eventi u robot.json su ispravni', lose)
    red(nalazi, 'svaka tekma je unutar nekog eventa', [opis(m) for m in M if not any(s <= m['t'] < k for s, k in evs)])

    lo, hi = el.get('razmak_upozorenje_min', [20, 120])
    isto, razmak = [], []
    for a, m in zip(M, M[1:]):
        minuta = (m['t'] - a['t']).total_seconds() / 60
        if minuta == 0 and kljuc(a) != kljuc(m):
            isto.append(f'{opis(a)} i {naslov(m)}')
        elif dan(a['t']) == dan(m['t']) and not lo <= minuta <= hi and minuta:
            razmak.append(f'{minuta:.0f} min prije: {opis(m)}')
    red(nalazi, 'nema dvije tekme u isto vrijeme', isto)
    red(nalazi, f'razmak između tekmi {lo} do {hi} min', razmak, 'UPOZORENJE')
    return nalazi


def provjera_online(px, R, rj, el, dob):
    nalazi = []
    ekipe = {m[k + 'Id']: m.get(k) for m in R for k in ('home', 'away') if m.get(k + 'Id')}
    red(nalazi, f'ekipe postoje u Pixellotu ({len(ekipe)})', [f'{ime} ({tid})' for tid, ime in ekipe.items() if px.api('GET', f'/teams/{tid}')[0] >= 300])
    for e in rj.get('events', []):
        if not e.get('id'):
            continue
        a, s = px.event(e['id'])
        if a is None:
            red(nalazi, f"event {e['id']}", [f'ne postoji (GET {s})'])
            continue
        st = a.get('status')
        if st != 'upcoming':
            red(nalazi, f"event {e['id']}", [f'status je {st}, a ne upcoming'], 'UPOZORENJE' if st in el.get('statusi', STATUSI) else 'GREŠKA')
        upoz = [] if any(c.get('main') == dob['main'] for c in a.get('categories') or []) else ['nema Dobermann kategoriju']
        upoz += [f"{k} u Pixellotu je {a.get(p)}, u robot.json {e.get(k)}" for k, p in (('start', 'startDateTime'), ('end', 'endDateTime'))
                 if str(a.get(p))[:19] != str(e.get(k))[:19]]
        if upoz or st == 'upcoming':
            red(nalazi, f"event {e['id']}", upoz, 'UPOZORENJE')
    return nalazi


def provjera(px, dn, cfg):
    el, dob = cfg['ekipe_live'], cfg['dobermann']
    R, rj = citaj(el['raspored_json']), ucitaj_rj(el)
    nalazi, napomena = provjera_offline(R, rj, el, dob), []
    try:
        px.login()
    except RuntimeError as x:
        napomena = ['', f'nema logina, online dio preskočen ({x})']
    else:
        nalazi += provjera_online(px, R, rj, el, dob)
    broj = {r: sum(1 for n in nalazi if n[0] == r) for r in ('GREŠKA', 'UPOZORENJE', 'OK')}
    dn.izvjestaj([f"## ekipe_live: provjera rasporeda ({len(R)} tekmi, {len(rj.get('events', []))} evenata)", '',
                  ', '.join(f'{r}: {n}' for r, n in broj.items()), '', '| razina | provjera | detalj |', '|---|---|---|']
                 + [f'| {r} | {p} | {d} |' for r, p, d in nalazi] + napomena)
    return 1 if broj['GREŠKA'] else 0


# ---------- simulacija ----------
def simuliraj(cfg, datum, kasnimo=None):
    """Lažni sat kroz jedan dan i lažni Pixellot u memoriji; odluke i izmjene idu kroz isti Robot.vrti i px.promijeni."""
    from ..tests.lazni import LazniApi, klijent  # lažni API iz testova, da se ne održavaju dva
    el = cfg['ekipe_live']
    rj = ucitaj_rj(el, mreza=False)
    if kasnimo is not None:
        rj['delay_min'] = kasnimo
    evs = [e for e in rj.get('events', []) if e.get('id')]
    api = LazniApi({e['id']: {'name': 'dugi live', 'status': 'upcoming', 'gameInfo': {}} for e in evs})
    t = [dt.datetime.combine(datum, dt.time(), TZ).astimezone(dt.timezone.utc)]

    def sat():  # svaki event je live unutar svog prozora iz robot.json
        for e in evs:
            api.eventi[e['id']]['status'] = 'upcoming' if t[0] < iso(e['start']) else 'live' if t[0] < iso(e['end']) else 'vod'
        return t[0]

    print(f"simulacija {datum}: kasnimo {rj.get('delay_min', 0)} min, korak {el.get('petlja_s', 20)} s, vrijeme po Zagrebu", flush=True)
    with tempfile.TemporaryDirectory() as tmp:  # dnevnik simulacije ne smije u logs/v2
        px, dn = klijent('apply', api, tmp, 'ekipe_live_sim')
        px.pauza_provjere = 0
        px.cekaj = lambda s: t.__setitem__(0, t[0] + dt.timedelta(seconds=s))
        robot = Robot(px, dn, cfg, raspored(el))
        robot.vrti(lambda p: rj, sat, t[0] + dt.timedelta(days=1))
    print(f'prebačeno: {len(robot.prebaceno)}, PATCH-eva na lažnom API-ju: {len(api.pisanja())}', flush=True)
    return 1 if robot.lose or robot.greske else 0


# ---------- ulaz ----------
def yml(s):
    if not re.fullmatch(r'[\w.-]+\.ya?ml', s):
        raise argparse.ArgumentTypeError('ime yml fajla workflowa, npr. ekipe_live.yml')
    return s


def argumenti(argv):
    ap = argparse.ArgumentParser(prog='python -m legacy_auto ekipe_live', description='Mijenja ekipe u dugom live eventu po satnici.')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--petlja', action='store_true', help='vrti se dok raspored ne završi')
    g.add_argument('--provjera', action='store_true', help='provjera rasporeda i evenata, ništa ne mijenja')
    g.add_argument('--simuliraj', metavar='YYYY-MM-DD', type=dt.date.fromisoformat, help='bez mreže: kad bi što prebacio taj dan')
    ap.add_argument('--kasnimo', metavar='MIN', type=int, help='delay_min za --simuliraj')
    ap.add_argument('--workflow', type=yml, help='yml koji se nakon max_run_s pokrene ponovno (lanac, i u dry: to nije pisanje u Pixellot)')
    ap.add_argument('--workflow-ulazi', type=json.loads, help='inputs za to pokretanje, JSON (zadano: mode kao sada)')
    a = ap.parse_args(argv)
    if a.kasnimo is not None and not a.simuliraj:
        ap.error('--kasnimo ide samo uz --simuliraj (pravi pomak mijenja workflow "kasnimo")')
    return a


def pokreni(px, dn, cfg, argv):
    a = argumenti(argv)
    el = cfg['ekipe_live']
    if a.simuliraj:
        return simuliraj(cfg, a.simuliraj, a.kasnimo)
    if a.provjera:
        return provjera(px, dn, cfg)
    M, rj, sada = raspored(el), ucitaj_rj(el), dnevnik.sada()
    tekma, danas = trenutna_tekma(M, rj, sada, el.get('offset_min', 5))
    ev_danas = [e for e in rj.get('events', []) if e.get('id') and dan(iso(e['start'])) == dan(sada)]
    glava = (f"ekipe_live ({px.mode}), {sada.astimezone(TZ):%d.%m.%Y. %H:%M:%S}: danas {len(danas)} tekmi i {len(ev_danas)} evenata, "
             f"offset {rj.get('offset_min', el.get('offset_min', 5))} min, kasnimo {rj.get('delay_min', 0)} min")
    if not (danas and ev_danas):  # rezervni cron pali svaki vikend; bez tekmi ili evenata nema što vrtjeti
        dn.izvjestaj([glava, 'Danas nema posla, izlazim.'])
        return 0
    robot = Robot(px, dn, cfg, M)
    if not a.petlja:
        ev = aktivni_event(rj, sada, el.get('prije_starta_min', 20))
        linije = [glava, f'- tekma po satnici: {naslov(tekma)}', f"- aktivni event: {ev['id'] if ev else 'nijedan'}"]
        if ev:
            try:
                px.login()
            except RuntimeError as x:
                dn.izvjestaj(linije + [f'nema logina, online dio preskočen ({x})'])
                return 0
            robot.krug(rj, sada)
        dn.izvjestaj(linije + robot.sazetak())
        return 1 if robot.neuspjesi else 0

    px.login(force=True)
    kraj = M[-1]['t'] + dt.timedelta(minutes=60)  # kao stari: zadnja tekma u cijelom rasporedu, pa subotnji run dočeka nedjelju
    do = min(kraj, sada + dt.timedelta(seconds=el.get('max_run_s', 20400)))
    robot.vrti(lambda p: ucitaj_rj(el, p), dnevnik.sada, do)
    linije, s = [glava] + robot.sazetak(), 204
    if do == kraj:
        linije.append('raspored gotov, kraj')
    elif a.workflow:
        s = ponovno_pokreni(a.workflow, {'mode': px.mode} if a.workflow_ulazi is None else a.workflow_ulazi)
        linije.append(f"ponovno pokretanje ({a.workflow}): {s}{'' if s == 204 else ' GREŠKA: robot se NIJE pokrenuo ponovno'}")
    else:
        linije.append('max_run_s je istekao, ne pokrećem se ponovno (nema --workflow)')
    dn.izvjestaj(linije)
    return 1 if robot.lose or s != 204 else 0
