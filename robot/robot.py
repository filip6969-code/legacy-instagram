"""Robot za Pixellot: u jednom dugom live eventu mijenja ekipe po rasporedu.

Radi na GitHub Actions (bez ičijeg računala). Login ide preko tajni PIXELLOT_EMAIL i PIXELLOT_PASSWORD.

Načini:
  python robot/robot.py check   -> samo login + ispiše evente iz robot.json i trenutne ekipe
  python robot/robot.py run     -> vrti se i mijenja ekipe po satnici (do ~5h40m, onda pokrene sam sebe ponovno)

Postavke su u robot/robot.json:
  events      : [{"id": "<pixellot event id>", "start": "ISO", "end": "ISO"}, ...]  (dugi eventi, do 3 po danu)
  offset_min  : koliko minuta NAKON početka utakmice mijenja ekipe (stream kasni nekoliko minuta)
  delay_min   : kašnjenje terena u odnosu na raspored (mijenja se workflowom "kasnimo")
"""
import json, os, sys, time, datetime as dt, urllib.request, urllib.error, zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
API = 'https://abe.pixellot.tv/api/v3'
TENANT = 'legacysports'
TZ = zoneinfo.ZoneInfo('Europe/Zagreb')
MAX_RUN = 5 * 3600 + 40 * 60

_token = {'v': None, 't': 0}


def log(*a):
    print(dt.datetime.now(TZ).strftime('%H:%M:%S'), *a, flush=True)


def http(method, url, body=None, headers=None):
    h = {'Content-Type': 'application/json', 'Accept': 'application/json'}
    h.update(headers or {})
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            txt = r.read().decode()
            return r.status, (json.loads(txt) if txt else {})
    except urllib.error.HTTPError as e:
        txt = e.read().decode(errors='replace')
        try:
            return e.code, json.loads(txt)
        except Exception:
            return e.code, {'raw': txt[:300]}
    except Exception as e:  # mreža, timeout, loš JSON: robot ne smije pasti, vrati grešku kao HTTP 599
        return 599, {'raw': f'{type(e).__name__}: {e}'[:300]}


def find_token(obj):
    """Nađe token u odgovoru logina bez obzira na točan oblik."""
    if isinstance(obj, dict):
        for k in ('token', 'accessToken', 'access_token', 'idToken', 'jwt'):
            if isinstance(obj.get(k), str) and len(obj[k]) > 20:
                return obj[k]
        for v in obj.values():
            t = find_token(v)
            if t:
                return t
    return None


def login(force=False):
    if _token['v'] and not force and time.time() - _token['t'] < 40 * 60:
        return _token['v']
    email, pw = os.environ.get('PIXELLOT_EMAIL'), os.environ.get('PIXELLOT_PASSWORD')
    if not email or not pw:
        sys.exit('Nema PIXELLOT_EMAIL / PIXELLOT_PASSWORD tajni.')
    # Pixellot admin koristi Firebase login (isti javni ključ kao club.pixellot.tv), token ide kao Bearer
    fb = 'https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=AIzaSyD2D07zEVw1XhbnAqaz8zkQLFz4txVbahs'
    s, d = http('POST', fb, {'email': email, 'password': pw, 'returnSecureToken': True},
                {'Referer': 'https://club.pixellot.tv/', 'Origin': 'https://club.pixellot.tv'})
    tok = d.get('idToken') if s < 300 and isinstance(d, dict) else None
    if not tok:
        err = (d.get('error') or {}).get('message') if isinstance(d, dict) else d
        sys.exit(f'Login nije uspio: HTTP {s} {err}')
    _token.update(v=tok, t=time.time())
    log('login ok')
    return tok


def api(method, path, body=None):
    for attempt in range(2):
        tok = login(force=attempt == 1)
        s, d = http(method, f'{API}{path}{"&" if "?" in path else "?"}tenant={TENANT}', body,
                    {'X-Authorization': f'Bearer {tok}'})
        if s != 401:
            return s, d
    return s, d


REF = os.environ.get('GITHUB_REF_NAME') or 'main'  # grana s koje je robot pokrenut (robot.json i ponovno pokretanje)


def load_cfg():
    """robot.json čita svježe s GitHuba (da 'kasnimo' djeluje odmah), a ako ne ide, lokalno."""
    repo, gh = os.environ.get('GITHUB_REPOSITORY'), os.environ.get('GITHUB_TOKEN')
    if repo and gh:
        s, d = http('GET', f'https://api.github.com/repos/{repo}/contents/robot/robot.json?ref={REF}',
                    headers={'Authorization': f'Bearer {gh}', 'Accept': 'application/vnd.github.raw+json'})
        if s == 200 and isinstance(d, dict) and 'events' in d:
            return d
    return json.load(open(os.path.join(HERE, 'robot.json'), encoding='utf-8'))


def schedule():
    M = json.load(open(os.path.join(HERE, 'raspored.json'), encoding='utf-8'))
    for m in M:
        m['t'] = dt.datetime.fromisoformat(m['start'].replace('Z', '+00:00'))
        m['day'] = m['t'].astimezone(TZ).date().isoformat()
    return sorted(M, key=lambda m: m['t'])


def current_match(M, cfg, now, eid=None):
    """Trenutna tekma. Tekme s 'eventId' idu samo na svoj event (više lokacija u isto vrijeme);
    ako danas nijedna tekma nema eventId, sve idu na jedini aktivni event (stari način, Dobermann)."""
    shift = dt.timedelta(minutes=cfg.get('offset_min', 5) + cfg.get('delay_min', 0))
    day = now.astimezone(TZ).date().isoformat()
    todays = [m for m in M if m['day'] == day]
    if any(m.get('eventId') for m in todays):
        todays = [m for m in todays if m.get('eventId') == eid]
    cur = None
    for m in todays:
        if now >= m['t'] + shift:
            cur = m
    if cur is None and todays:
        cur = todays[0]  # prije prve utakmice odmah pokaži prvi par
    return cur, todays


def active_events(cfg, now):
    """Eventi koji su sad u tijeku (ili kreću za 20 min). Može ih biti više (više kamera/lokacija)."""
    evs = [e for e in cfg.get('events', []) if e.get('id')]
    out = []
    for e in evs:
        e['_s'] = dt.datetime.fromisoformat(e['start'].replace('Z', '+00:00'))
        e['_e'] = dt.datetime.fromisoformat(e['end'].replace('Z', '+00:00'))
        if e['_s'] - dt.timedelta(minutes=20) <= now < e['_e']:
            out.append(e)
    return out


def event_state(eid):
    """(atributi ili None, HTTP status)."""
    s, d = api('GET', f'/events/{eid}')
    try:
        return (d['data']['attributes'] if s < 300 else None), s
    except (KeyError, TypeError):
        return None, 599


def teams_of(a):
    g = (a or {}).get('gameInfo') or {}
    return g.get('team1Id'), g.get('team2Id')


STARO = os.path.join(HERE, 'stanje_prije.jsonl')  # ide u artefakt runa (robot.yml)


def zapisi_staro(eid, a, m):
    """Staro stanje eventa prije PATCH-a: u log runa i u jsonl. Ako zapis ne uspije, PATCH se ne šalje."""
    g = a.get('gameInfo') or {}
    red = {'t': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), 'id': eid, 'status': a.get('status'),
           'name': a.get('name'), 'team1Id': g.get('team1Id'), 'team2Id': g.get('team2Id'),
           'team1': g.get('team1'), 'team2': g.get('team2'), 'categories': a.get('categories'), 'novo': title(m)}
    line = json.dumps(red, ensure_ascii=False, default=str)
    log('STARO', line)
    with open(STARO, 'a', encoding='utf-8') as f:
        f.write(line + '\n')
        f.flush()
        os.fsync(f.fileno())


MAIN_CAT = '6b012f9b6b9d6b74e643af15'
SEASON = '6b012f6c94c8de7d4e3a1eb5'
GROUPS = {'2017 B1': '6b0604922143c4abda346c63', '2017 B2': '6b0604936b3807bf16c0ee3b', '2018 A': '6b0604945c2687b7a3b14e89',
          '2018 B1': '6b0604960c8e9b9501ebe62e', '2018 B2': '6b0604975c2687b7a3b14e92', '2018 B3': '6b0604982143c4abda346cb5',
          '2019 A': '6b0604992143c4abda346cbe', '2019 B1': '6b06049b5c2687b7a3b14ed4', '2019 B2': '6b06049c6b3807bf16c0ee6d',
          '2020 A': '6b06049d5c2687b7a3b14ee6', '2020 B': '6b06049e6b3807bf16c0ee83'}


# Nakon kraja livea (Filip 13.12.): dugi live postaje "cijeli prijenos" i ide SAMO u kategoriju cijelih prijenosa,
# s ekipama "<liga> vs CIJELI PRIJENOS". U klubove/skupine idu samo izrezane tekme (rez_dan).
DOB_CLUB, TT_CLUB = '6b012effa0008c882924d9cd', '6b1aebf7b1241644304e4e5a'
TEAM_CIJELI = '6b0dab1c5c2687b7a3e7c996'
CIJELI = {
    DOB_CLUB: {'prefix': 'DOBERMANN', 'main': MAIN_CAT, 'sub': '6b0da97ef6d34768b62f8419', 'team1': '6b0dab19f6d34768b62f9911'},
    TT_CLUB: {'prefix': 'TIKA TAKA', 'main': '6b1aeb1fb1241644304e4696', 'sub': '6b1ee84e18cdaf9a961c2220', 'team1': '6b1ee85b3135fea17fac4d4a'},
}
DANI = ['PON', 'UTO', 'SRI', 'ČET', 'PET', 'SUB', 'NED']


def _t(x):
    return dt.datetime.fromisoformat(x.replace('Z', '+00:00')).astimezone(TZ)


def cijeli_naziv(a, c):
    """'TIKA TAKA · TRNJE · NED 13.12. · cijeli prijenos 08:50-12:54' (lokacija iz naslova, ako je ima)."""
    s, e = _t(a['startDateTime']), _t(a['endDateTime'])
    dio = (a.get('name') or '').split(' · ')
    lok = dio[1] if c['prefix'] == 'TIKA TAKA' and len(dio) > 2 and dio[0] == 'TIKA TAKA' else None
    pre = ' · '.join(x for x in (c['prefix'], lok) if x)
    return f"{pre} · {DANI[s.weekday()]} {s.day}.{s.month}. · cijeli prijenos {s:%H:%M}-{e:%H:%M}"


def je_cijeli(a, c):
    return any(c['sub'] in (k.get('sub') or []) for k in (a.get('categories') or []))


def zavrsi_live(eid, a):
    """Event je završio (nije više upcoming/initializing/live): naslov, kategorija i ekipe cijelog prijenosa.
    Vraća True kad je gotovo ili nema što raditi, False ako treba probati opet."""
    c = CIJELI.get(a.get('clubId'))
    if not c or je_cijeli(a, c):
        return True
    body = {'name': cijeli_naziv(a, c), 'categories': [{'main': c['main'], 'sub': [c['sub']]}],
            'gameInfo': {'team1Id': c['team1'], 'team2Id': TEAM_CIJELI}}
    zapisi_staro(eid, a, {'name': body['name']})
    s, d = api('PATCH', f'/events/{eid}', body)
    time.sleep(1)
    b, s2 = event_state(eid)
    ok = s < 300 and b is not None and je_cijeli(b, c) and b.get('name') == body['name']
    log(f"CIJELI PRIJENOS {s} {'OK' if ok else 'NIJE SJELO'} {eid}: {body['name']}" + ('' if s < 300 else f' {json.dumps(d)[:200]}'))
    return ok


def zavrseni(cfg, now, gotovo):
    """Eventi iz robot.json kojima je planirani kraj prošao u zadnjih 12 h, a još nisu sređeni kao cijeli prijenos.
    Vraća koliko ih još čeka (live koji se produžio čeka dok ne završi)."""
    ceka = 0
    for e in cfg.get('events', []):
        eid = e.get('id')
        if not eid or eid in gotovo:
            continue
        kraj = dt.datetime.fromisoformat(e['end'].replace('Z', '+00:00'))
        if not (now - dt.timedelta(hours=12) <= kraj <= now):
            continue
        a, s = event_state(eid)
        if a is None:
            ceka += 1
            continue
        if a.get('status') in ('upcoming', 'initializing', 'live'):
            ceka += 1  # još traje (produžen ili kasni), probamo idući krug
            continue
        if a.get('status') == 'deleted' or zavrsi_live(eid, a):
            gotovo.add(eid)
        else:
            ceka += 1
    return ceka


def title(m):
    return m.get('name') or f"{m['group']} · {m['home']} vs {m['away']}"


def name_only(m):
    """Tekma bez Pixellot ekipa (npr. Tika Taka): mijenja se samo naslov."""
    return not (m.get('homeId') and m.get('awayId'))


def sjelo(eid, m, s, full):
    """Nakon PATCH-a 2xx: svježi GET i provjera da su ekipe (i naslov, ako je slan) stvarno u eventu."""
    if s >= 300:
        return False
    time.sleep(1)
    a, s2 = event_state(eid)
    ok = a is not None and (name_only(m) or teams_of(a) == (m['homeId'], m['awayId'])) and (not full or a.get('name') == title(m))
    if not ok:
        log(f'NIJE SJELO (GET {s2}): u eventu je', repr(a and a.get('name')), teams_of(a))
    return ok


def set_teams(eid, m):
    if name_only(m):
        s, d = api('PATCH', f'/events/{eid}', {'name': title(m)})
        ok = sjelo(eid, m, s, True)
        log(f"PATCH {s} {'OK' if ok else 'NIJE SJELO'} {eid}: {title(m)}" + ('' if s < 300 else f' {json.dumps(d)[:200]}'))
        return ok
    body = {'name': title(m), 'gameInfo': {'team1Id': m['homeId'], 'team2Id': m['awayId']}}
    if m['group'] in GROUPS:  # live se pojavi na stranici skupine koja trenutno igra
        body['categories'] = [{'main': MAIN_CAT, 'sub': [SEASON, GROUPS[m['group']]]}]
    s, d = api('PATCH', f'/events/{eid}', body)
    ok = sjelo(eid, m, s, True)
    if not ok:  # ako naslov ne prođe ili nije sjeo, barem ekipe
        log('cijeli PATCH nije sjeo, šaljem samo ekipe:', s)
        s, d = api('PATCH', f'/events/{eid}', {'gameInfo': {'team1Id': m['homeId'], 'team2Id': m['awayId']}})
        ok = sjelo(eid, m, s, False)
    log(f"PATCH {s} {'OK' if ok else 'NIJE SJELO'}: {m['home']} vs {m['away']} ({m['group']})"
        + ('' if s < 300 else f' {json.dumps(d)[:200]}'))
    return ok


def check():
    login(force=True)
    cfg = load_cfg()
    print('offset', cfg.get('offset_min'), 'delay', cfg.get('delay_min'))
    for ev in cfg['events']:
        eid = ev.get('id')
        if not eid:
            print(ev, 'nema event id')
            continue
        s, d = api('GET', f'/events/{eid}')
        if s >= 300:
            print(eid, 'GREŠKA', s, json.dumps(d)[:200])
            continue
        a = d['data']['attributes']
        g = a.get('gameInfo') or {}
        print(eid, a['name'], a['startDateTime'], '-', a['endDateTime'], a['status'], '|', g.get('team1'), 'vs', g.get('team2'))
    # svi eventi koji danas počinju ili su sad live (da se vidi je li ručni Go live napravio novi event)
    day = dt.datetime.now(TZ).date().isoformat()
    s, d = api('GET', '/events?sort=-createdAt&limit=100&offset=0')
    print('--- danas / live ---', s)
    for r in (d.get('data') or []) if isinstance(d, dict) else []:
        a = r.get('attributes') or {}
        st = a.get('startDateTime') or ''
        try:
            dan = dt.datetime.fromisoformat(st.replace('Z', '+00:00')).astimezone(TZ).date().isoformat()
        except Exception:
            dan = ''
        if dan == day or a.get('status') == 'live':
            print(r['id'], a.get('status'), st, a.get('endDateTime'), (a.get('system') or {}).get('id') if isinstance(a.get('system'), dict) else a.get('system'), a.get('name'))


def redispatch():
    repo, gh = os.environ.get('GITHUB_REPOSITORY'), os.environ.get('GITHUB_TOKEN')
    if not (repo and gh):
        return
    s, d = http('POST', f'https://api.github.com/repos/{repo}/actions/workflows/robot.yml/dispatches',
                {'ref': REF, 'inputs': {'mode': 'run'}}, {'Authorization': f'Bearer {gh}'})
    log('ponovno pokretanje robota:', s)


def run():
    start = time.time()
    M = schedule()
    login(force=True)
    applied, fails, said, gotovo = {}, {}, {}, set()
    ceka = 0
    while True:
        now = dt.datetime.now(dt.timezone.utc)
        try:
            cfg = load_cfg()
            for ev in active_events(cfg, now):  # više kamera/lokacija u isto vrijeme
                eid = ev['id']
                cur, todays = current_match(M, cfg, now, eid)
                if not cur:
                    continue
                key = (eid, cur.get('homeId'), cur.get('awayId'), title(cur))
                if applied.get(eid) != key:
                    a, s = event_state(eid)
                    ok = None
                    if a is None:  # bez svježeg stanja nema PATCH-a: ne znamo je li event live ili vod
                        log(f'GET eventa {eid} -> {s}, ne šaljem ništa, probam za 20 s')
                        ok = False
                    elif (name_only(cur) and a.get('name') == title(cur)) or \
                            (not name_only(cur) and teams_of(a) == (cur['homeId'], cur['awayId'])):
                        applied[eid] = key
                    elif a.get('status') in ('upcoming', 'initializing', 'live'):
                        zapisi_staro(eid, a, cur)
                        ok = set_teams(eid, cur)
                        if ok:
                            applied[eid] = key
                    elif said.get(eid) != a.get('status'):
                        said[eid] = a.get('status')
                        log('event je', a.get('status'), '- ne diram')
                    if ok is False:
                        fails[eid] = fails.get(eid, 0) + 1
                        if fails[eid] in (5, 15, 45):
                            print(f'::error::event {eid}: ekipe {title(cur)} nisu postavljene {fails[eid]} puta zaredom', flush=True)
                    elif ok:
                        fails.pop(eid, None)
        except Exception as x:  # jedan loš krug ne smije ugasiti robota usred prijenosa
            log('GREŠKA u krugu:', type(x).__name__, x)
        try:
            ceka = zavrseni(cfg, now, gotovo)
        except Exception as x:
            log('GREŠKA kod cijelih prijenosa:', type(x).__name__, x)
        # kraj: nakon zadnjeg dana i zadnje utakmice, i kad su današnji eventi sređeni kao cijeli prijenosi (najviše 3 h čekanja)
        last = M[-1]['t'] + dt.timedelta(minutes=60)
        if now > last and (not ceka or now > last + dt.timedelta(hours=3)):
            log('raspored gotov, kraj')
            return
        if time.time() - start > MAX_RUN:
            redispatch()
            return
        time.sleep(20)


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'check'
    {'check': check, 'run': run}[mode]()
