"""Instagram storyji: pregled dana po ligi i story pred utakmicu (prenesen publish.py).

Dohvat utakmica, podaci za slike i crtanje ostaju u legacy/ (fetch_events.py, render.py, stories.html), ovdje se samo uvoze.
Objava ide samo kad je --mode apply I postoji IG_TOKEN I okolina DRY_RUN nije '1'. Inače je proba:
slike u out mapu, ništa u docs/stories, ništa u git, ništa na Instagram.

  python -m legacy_auto stories                            proba za sada
  python -m legacy_auto stories --sada 2026-12-05T08:00    proba drugog trenutka (vrijeme Zagreb), stanje se ne zapisuje
  python -m legacy_auto stories --provjera                 radi li IG_TOKEN
"""
import argparse, datetime as dt, json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

from .. import postavke

sys.path.insert(0, os.path.join(postavke.ROOT, 'legacy'))
from fetch_events import TZ, get_matches, build_data  # noqa: E402


def plan(sada, utakmice, cfg, objavljeno, dry):
    """(lige za pregled dana, ID-evi utakmica za story). cfg je cfg['stories']. Pravila ista kao u publish.main."""
    pre, danas = 'dry:' if dry else '', sada.date().isoformat()

    def treba(kljuc):
        p = objavljeno.get(pre + kljuc)
        return not p or bool(p.get('error') and p.get('attempts', 0) < 3)

    utakmice = [m for m in utakmice if m['league'] not in cfg['skip_leagues']]
    po_ligi = {}
    for m in utakmice:
        po_ligi.setdefault(m['league'], []).append(m)
    pregledi = {lg for lg, ms in po_ligi.items()
                if sada.hour >= cfg['overview_hour'] and len(ms) >= 2 and treba(f'overview:{danas}:{lg}')}
    storyji = {m['event_id'] for m in utakmice
               if m['league'] not in cfg['no_match_stories']
               and 0 < (dt.datetime.fromisoformat(m['iso']) - sada).total_seconds() <= cfg['story_hours_before'] * 3600
               and treba(f"story:{m['event_id']}")}
    return pregledi, storyji


def red_objave(stavke, danas):
    """Slike iz rendera kao [(ključ, stavka)]: prvo pregledi, pa storyji po vremenu početka."""
    red = [(0 if it['kind'] == 'raspored' else 1, it.get('iso', ''),
            f"overview:{danas}:{it['league']}" if it['kind'] == 'raspored' else f"story:{it['event_id']}", it) for it in stavke]
    return [(kljuc, it) for _, _, kljuc, it in sorted(red, key=lambda j: j[:2])]


def slike(utakmice, pregledi, storyji, mapa):
    from render import render  # playwright se uvozi tek ovdje, prije skidanja grbova
    return render(build_data(utakmice, overview_leagues=pregledi, story_event_ids=storyji), mapa)


# ---------- objava (samo apply) ----------
def api(s, token, method, path, params):
    url = f"{s['api_host']}/{s['api_version']}/{path}"
    data = urllib.parse.urlencode(dict(params, access_token=token)).encode()
    req = urllib.request.Request(url + '?' + data.decode()) if method == 'GET' else urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path}: HTTP {e.code} {e.read().decode(errors='replace')[:400]}") from None


def objavi_story(s, token, url_slike):
    cid = api(s, token, 'POST', f"{s['ig_user_id']}/media", {'image_url': url_slike, 'media_type': 'STORIES'})['id']
    for _ in range(30):  # čekaj da Instagram obradi sliku
        st = api(s, token, 'GET', cid, {'fields': 'status_code'}).get('status_code')
        if st == 'FINISHED':
            break
        if st in ('ERROR', 'EXPIRED'):
            raise RuntimeError(f'container {cid} status {st}')
        time.sleep(3)
    return api(s, token, 'POST', f"{s['ig_user_id']}/media_publish", {'creation_id': cid})['id']


def git(*args):
    return subprocess.run(['git', *args], cwd=postavke.ROOT, check=True, capture_output=True, text=True).stdout.strip()


def push(poruka, putanje):
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        return None
    git('config', 'user.name', 'legacy-stories-bot')
    git('config', 'user.email', 'actions@users.noreply.github.com')
    git('add', '-A', *putanje)
    if not git('status', '--porcelain'):
        return git('rev-parse', 'HEAD')
    git('commit', '-m', poruka)
    for _ in range(3):
        try:
            git('push')
            break
        except subprocess.CalledProcessError:
            git('pull', '--rebase')
    return git('rev-parse', 'HEAD')


def cekaj_javno(url):
    for _ in range(20):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method='HEAD'), timeout=20) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(3)
    return False


def provjera(dn, s, token):
    if not token:
        dn.izvjestaj(['IG_TOKEN nije postavljen.'])
        return 1
    ja = api(s, token, 'GET', s['ig_user_id'], {'fields': 'username'})
    lim = api(s, token, 'GET', f"{s['ig_user_id']}/content_publishing_limit", {'fields': 'quota_usage,config'})
    dn.izvjestaj([f"Token radi. Instagram račun: {ja.get('username')} | limit objava: {lim}"])
    return 0


def pokreni(px, dn, cfg, argv):
    ap = argparse.ArgumentParser(prog='python -m legacy_auto stories')
    ap.add_argument('--sada', help='vrijeme Zagreb, npr. 2026-12-05T08:00: proba tog trenutka, stanje se ne zapisuje')
    ap.add_argument('--provjera', action='store_true', help='samo provjeri radi li IG_TOKEN')
    a = ap.parse_args(argv)
    s = cfg['stories']
    token = os.environ.get('IG_TOKEN', '').strip()
    if a.provjera:
        return provjera(dn, s, token)

    put_stanja = dn.put('stories_state.json')
    # u Actions se stanje izvan repoa gubi nakon runa, pa bi isti story išao svaki sat
    stanje_se_gubi = os.environ.get('GITHUB_ACTIONS') == 'true' and not os.path.abspath(put_stanja).startswith(postavke.ROOT + os.sep)
    razlozi = [r for r, da in (('mode nije apply', px.mode != 'apply'), ('nema IG_TOKEN', not token),
                               ('DRY_RUN=1', os.environ.get('DRY_RUN') == '1'), ('zadan je --sada', bool(a.sada)),
                               ('stanje nije u repou', stanje_se_gubi)) if da]
    dry = bool(razlozi)
    pre = 'dry:' if dry else ''

    sada = dt.datetime.fromisoformat(a.sada).replace(tzinfo=TZ) if a.sada else dt.datetime.now(TZ)
    danas = sada.date().isoformat()
    stanje = {'posted': {}}
    if os.path.exists(put_stanja):
        with open(put_stanja, encoding='utf-8') as f:
            stanje = json.load(f)
    objavljeno = stanje['posted']

    pocetak = sada.replace(hour=0, minute=0, second=0, microsecond=0)
    utakmice = [m for m in get_matches(pocetak, pocetak + dt.timedelta(days=1), s['league_groups'])
                if m['league'] not in s['skip_leagues']]
    pregledi, storyji = plan(sada, utakmice, s, objavljeno, dry)
    L = [f"stories {sada:%d.%m.%Y %H:%M} | " + (f"PROBA, ništa se ne objavljuje ({', '.join(razlozi)})" if dry else 'OBJAVA UKLJUČENA'),
         f'Danas {len(utakmice)} utakmica. Za objavu: {len(pregledi)} pregled(a), {len(storyji)} story(ja).']
    if not pregledi and not storyji:
        dn.izvjestaj(L)
        return 0

    mapa = dn.put(os.path.join('stories', danas)) if dry else os.path.join(postavke.ROOT, 'docs', 'stories', danas)
    try:
        stavke = slike(utakmice, pregledi, storyji, mapa)
    except ImportError as e:
        L.append(f'Slike nisu napravljene ({e}). Samo plan, stanje se ne zapisuje:')
        L += [f'- pregled dana: {lg}' for lg in sorted(pregledi)]
        L += [f"- story: {m['time']} {m['league']} | {m['home']['full']} vs {m['away']['full']} (link: {m['link']})"
              for m in utakmice if m['event_id'] in storyji]
        dn.izvjestaj(L)
        return 1 if not dry else 0

    sha = None if dry else push(f'storyji {sada:%d.%m. %H:%M}', ['docs/stories'])
    repo = os.environ.get('GITHUB_REPOSITORY', 'LOKALNO/legacy-instagram')
    greske = 0
    for n, (kljuc, it) in enumerate(red_objave(stavke, danas)):
        rel = os.path.relpath(it['path'], dn.out if dry else postavke.ROOT).replace(os.sep, '/')
        zapis = objavljeno.get(pre + kljuc, {})
        try:
            if n >= s['max_posts_per_run']:
                L.append(f'- limit po pokretanju, ostatak iduće pokretanje: {kljuc}')
                continue
            if dry:
                L.append(f"- [probno] {it['name']} (link: {it['link']})")
                dn.plan({'kljuc': kljuc, 'slika': it['path'], 'link': it['link']})
                objavljeno[pre + kljuc] = {'at': sada.isoformat(), 'file': rel}
                continue
            url = f'https://raw.githubusercontent.com/{repo}/{sha or "main"}/{rel}'
            if not cekaj_javno(url):
                raise RuntimeError('slika nije javno dostupna: ' + url)
            mid = objavi_story(s, token, url)
            objavljeno[kljuc] = {'at': sada.isoformat(), 'file': rel, 'media_id': mid}
            L.append(f"- objavljeno {it['name']} -> {mid}")
            time.sleep(5)
        except Exception as e:
            greske += 1
            objavljeno[pre + kljuc] = {'error': str(e)[:300], 'attempts': zapis.get('attempts', 0) + 1, 'at': sada.isoformat()}
            L.append(f'- GREŠKA {kljuc}: {e}')

    if not a.sada:
        with open(put_stanja, 'w', encoding='utf-8') as f:
            json.dump(stanje, f, ensure_ascii=False, indent=1)
        if not dry:
            push(f'stanje {sada:%d.%m. %H:%M}', [put_stanja])
    dn.izvjestaj(L)
    return 1 if greske else 0
