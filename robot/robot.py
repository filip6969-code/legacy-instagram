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


def load_cfg():
    """robot.json čita svježe s GitHuba (da 'kasnimo' djeluje odmah), a ako ne ide, lokalno."""
    repo, gh = os.environ.get('GITHUB_REPOSITORY'), os.environ.get('GITHUB_TOKEN')
    if repo and gh:
        s, d = http('GET', f'https://api.github.com/repos/{repo}/contents/robot/robot.json?ref=main',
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


def current_match(M, cfg, now):
    shift = dt.timedelta(minutes=cfg.get('offset_min', 5) + cfg.get('delay_min', 0))
    day = now.astimezone(TZ).date().isoformat()
    todays = [m for m in M if m['day'] == day]
    cur = None
    for m in todays:
        if now >= m['t'] + shift:
            cur = m
    if cur is None and todays:
        cur = todays[0]  # prije prve utakmice odmah pokaži prvi par
    return cur, todays


def active_event(cfg, now):
    """Event koji je sad u tijeku, ili prvi idući danas (da se ekipe postave prije starta)."""
    evs = [e for e in cfg.get('events', []) if e.get('id')]
    for e in evs:
        e['_s'] = dt.datetime.fromisoformat(e['start'].replace('Z', '+00:00'))
        e['_e'] = dt.datetime.fromisoformat(e['end'].replace('Z', '+00:00'))
    for e in evs:
        if e['_s'] - dt.timedelta(minutes=20) <= now < e['_e']:
            return e
    return None


def event_teams(eid):
    s, d = api('GET', f'/events/{eid}')
    if s >= 300:
        return None, None, s
    a = d['data']['attributes']
    g = a.get('gameInfo') or {}
    return (g.get('team1Id'), g.get('team2Id')), a.get('status'), s


MAIN_CAT = '6b012f9b6b9d6b74e643af15'
SEASON = '6b012f6c94c8de7d4e3a1eb5'
GROUPS = {'2017 B1': '6b0604922143c4abda346c63', '2017 B2': '6b0604936b3807bf16c0ee3b', '2018 A': '6b0604945c2687b7a3b14e89',
          '2018 B1': '6b0604960c8e9b9501ebe62e', '2018 B2': '6b0604975c2687b7a3b14e92', '2018 B3': '6b0604982143c4abda346cb5',
          '2019 A': '6b0604992143c4abda346cbe', '2019 B1': '6b06049b5c2687b7a3b14ed4', '2019 B2': '6b06049c6b3807bf16c0ee6d',
          '2020 A': '6b06049d5c2687b7a3b14ee6', '2020 B': '6b06049e6b3807bf16c0ee83'}


def title(m):
    return f"{m['group']} · {m['home']} vs {m['away']}"


def set_teams(eid, m):
    body = {'name': title(m), 'gameInfo': {'team1Id': m['homeId'], 'team2Id': m['awayId']}}
    if m['group'] in GROUPS:  # live se pojavi na stranici skupine koja trenutno igra
        body['categories'] = [{'main': MAIN_CAT, 'sub': [SEASON, GROUPS[m['group']]]}]
    s, d = api('PATCH', f'/events/{eid}', body)
    if s >= 300:  # ako naslov ne prođe, barem ekipe
        log('naslov odbijen, šaljem samo ekipe:', s)
        s, d = api('PATCH', f'/events/{eid}', {'gameInfo': {'team1Id': m['homeId'], 'team2Id': m['awayId']}})
    log(f"PATCH {s}: {m['home']} vs {m['away']} ({m['group']})" + ('' if s < 300 else f' {json.dumps(d)[:200]}'))
    return s < 300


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


def redispatch():
    repo, gh = os.environ.get('GITHUB_REPOSITORY'), os.environ.get('GITHUB_TOKEN')
    if not (repo and gh):
        return
    s, d = http('POST', f'https://api.github.com/repos/{repo}/actions/workflows/robot.yml/dispatches',
                {'ref': 'main', 'inputs': {'mode': 'run'}}, {'Authorization': f'Bearer {gh}'})
    log('ponovno pokretanje robota:', s)


def run():
    start = time.time()
    M = schedule()
    last_day = max(m['day'] for m in M)
    login(force=True)
    applied = {}
    while True:
        now = dt.datetime.now(dt.timezone.utc)
        cfg = load_cfg()
        cur, todays = current_match(M, cfg, now)
        ev = active_event(cfg, now)
        eid = ev['id'] if ev else None
        if cur and eid:
            key = (eid, cur['homeId'], cur['awayId'])
            if applied.get(eid) != key:
                teams, status, s = event_teams(eid)
                if teams == (cur['homeId'], cur['awayId']):
                    applied[eid] = key
                elif status in ('upcoming', 'initializing', 'live') or s >= 300:
                    if set_teams(eid, cur):
                        applied[eid] = key
                else:
                    log('event je', status, '- ne diram')
        # kraj: nakon zadnjeg dana i zadnje utakmice
        last = M[-1]['t'] + dt.timedelta(minutes=60)
        if now > last:
            log('raspored gotov, kraj')
            return
        if time.time() - start > MAX_RUN:
            redispatch()
            return
        time.sleep(20)


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'check'
    {'check': check, 'run': run}[mode]()
