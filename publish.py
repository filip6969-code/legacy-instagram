"""Legacy Sports: automatski Instagram storyji.

Pokreće se svaki sat (GitHub Actions). Svaki put:
  1. povuče današnje utakmice s javnog Legacy API-ja
  2. ujutro (od overview_hour) objavi pregled dana za svaku ligu s 2+ utakmice
  3. za svaku utakmicu koja počinje unutar story_hours_before sati objavi njen story
  4. zapamti što je objavljeno (state.json), da se ništa ne objavi dvaput

Bez IG_TOKEN (ili s DRY_RUN=1) samo napravi slike i ispiše što bi objavio.
  python3 publish.py          normalno pokretanje
  python3 publish.py check    provjeri radi li token (ispiše Instagram korisničko ime)
"""
import datetime as dt, json, os, shutil, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, 'legacy'))
from fetch_events import TZ, get_matches, build_data  # noqa: E402

CFG = json.load(open(os.path.join(ROOT, 'config.json')))
STATE_PATH = os.path.join(ROOT, 'state.json')
TOKEN = os.environ.get('IG_TOKEN', '').strip()
DRY = os.environ.get('DRY_RUN') == '1' or not TOKEN
IN_ACTIONS = os.environ.get('GITHUB_ACTIONS') == 'true'


def api(method, path, params):
    url = f"{CFG['api_host']}/{CFG['api_version']}/{path}"
    params = dict(params, access_token=TOKEN)
    data = urllib.parse.urlencode(params).encode()
    if method == 'GET':
        req = urllib.request.Request(url + '?' + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors='replace')
        raise RuntimeError(f'{method} {path}: HTTP {e.code} {body[:400]}') from None


def publish_story(image_url):
    c = api('POST', f"{CFG['ig_user_id']}/media", {'image_url': image_url, 'media_type': 'STORIES'})
    cid = c['id']
    for _ in range(30):  # čekaj da Instagram obradi sliku
        st = api('GET', cid, {'fields': 'status_code'}).get('status_code')
        if st == 'FINISHED':
            break
        if st in ('ERROR', 'EXPIRED'):
            raise RuntimeError(f'container {cid} status {st}')
        time.sleep(3)
    return api('POST', f"{CFG['ig_user_id']}/media_publish", {'creation_id': cid})['id']


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def push(msg, paths):
    if not IN_ACTIONS:
        return None
    git('config', 'user.name', 'legacy-stories-bot')
    git('config', 'user.email', 'actions@users.noreply.github.com')
    git('add', '-A', *paths)
    if not git('status', '--porcelain'):
        return git('rev-parse', 'HEAD')
    git('commit', '-m', msg)
    for _ in range(3):
        try:
            git('push')
            break
        except subprocess.CalledProcessError:
            git('pull', '--rebase')
    return git('rev-parse', 'HEAD')


def wait_public(url):
    for _ in range(20):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method='HEAD'), timeout=20) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(3)
    return False


def cleanup_old(days=14):
    base = os.path.join(ROOT, 'docs', 'stories')
    if not os.path.isdir(base):
        return
    limit = (dt.datetime.now(TZ) - dt.timedelta(days=days)).date().isoformat()
    for d in os.listdir(base):
        if d < limit:
            shutil.rmtree(os.path.join(base, d), ignore_errors=True)


def check():
    if not TOKEN:
        sys.exit('IG_TOKEN nije postavljen')
    me = api('GET', CFG['ig_user_id'], {'fields': 'username'})
    lim = api('GET', f"{CFG['ig_user_id']}/content_publishing_limit", {'fields': 'quota_usage,config'})
    print('Token radi. Instagram račun:', me.get('username'), '| limit objava:', lim)


def main():
    now = dt.datetime.fromisoformat(os.environ['TEST_NOW']).replace(tzinfo=TZ) if os.environ.get('TEST_NOW') else dt.datetime.now(TZ)
    today = now.date().isoformat()
    state = json.load(open(STATE_PATH)) if os.path.exists(STATE_PATH) else {'posted': {}}
    posted = state['posted']
    pre = 'dry:' if DRY else ''
    print(f"{now:%d.%m.%Y %H:%M} | {'PROBNI RAD (ništa se ne objavljuje)' if DRY else 'objava uključena'}")

    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    matches = [m for m in get_matches(day_start, day_start + dt.timedelta(days=1), CFG['league_groups'])
               if m['league'] not in CFG['skip_leagues']]
    by_league = {}
    for m in matches:
        by_league.setdefault(m['league'], []).append(m)

    def due(key):
        p = posted.get(pre + key)
        return not p or (p.get('error') and p.get('attempts', 0) < 3)

    overview = {lg for lg, ms in by_league.items()
                if now.hour >= CFG['overview_hour'] and len(ms) >= 2 and due(f'overview:{today}:{lg}')}
    stories = {m['event_id'] for m in matches
               if m['league'] not in CFG['no_match_stories']
               and 0 < (dt.datetime.fromisoformat(m['iso']) - now).total_seconds() <= CFG['story_hours_before'] * 3600
               and due(f"story:{m['event_id']}")}
    print(f'Danas {len(matches)} utakmica. Za objavu: {len(overview)} pregled(a), {len(stories)} story(ja).')
    if not overview and not stories:
        return

    data = build_data(matches, overview_leagues=overview, story_event_ids=stories)
    from render import render
    outdir = os.path.join(ROOT, 'docs', 'stories', today)
    items = render(data, outdir)
    jobs = []
    for it in items:
        key = f"overview:{today}:{it['league']}" if it['kind'] == 'raspored' else f"story:{it['event_id']}"
        jobs.append((0 if it['kind'] == 'raspored' else 1, it.get('iso', ''), key, it))
    jobs.sort(key=lambda j: (j[0], j[1]))

    cleanup_old()
    sha = push(f'storyji {now:%d.%m. %H:%M}', ['docs/stories'])
    repo = os.environ.get('GITHUB_REPOSITORY', 'LOKALNO/legacy-instagram')

    for n, (_, _, key, it) in enumerate(jobs):
        rel = os.path.relpath(it['path'], ROOT).replace(os.sep, '/')
        url = f'https://raw.githubusercontent.com/{repo}/{sha or "main"}/{rel}'
        rec = posted.get(pre + key, {})
        try:
            if n >= CFG['max_posts_per_run']:
                print('  limit po pokretanju, ostatak iduće pokretanje:', key)
                continue
            if DRY:
                print(f"  [probno] {it['name']}  (link za sticker: {it['link']})")
                posted[pre + key] = {'at': now.isoformat(), 'file': rel}
                continue
            if not wait_public(url):
                raise RuntimeError('slika nije javno dostupna: ' + url)
            mid = publish_story(url)
            posted[key] = {'at': now.isoformat(), 'file': rel, 'media_id': mid}
            print(f"  objavljeno {it['name']} -> {mid}")
            time.sleep(5)
        except Exception as e:
            posted[pre + key] = {'error': str(e)[:300], 'attempts': rec.get('attempts', 0) + 1, 'at': now.isoformat()}
            print('  GREŠKA', key, e)

    json.dump(state, open(STATE_PATH, 'w'), ensure_ascii=False, indent=1)
    push(f'stanje {now:%d.%m. %H:%M}', ['state.json'])


if __name__ == '__main__':
    check() if sys.argv[1:] == ['check'] else main()
