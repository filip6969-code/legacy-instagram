"""Povlači utakmice s javnog Legacy/Pixellot API-ja (bez logina) i slaže podatke za generator storyja."""
import base64, datetime as dt, json, re, urllib.request, zoneinfo

API = 'https://legacysports.watch.pixellot.tv/api/event/list'
CATEGORY_URL = 'https://www.legacysports.app/category/{}/'
EVENT_URL = 'https://www.legacysports.app/events/{}/'
LEGACY_LOGO = 'https://d36t7dxy4sauub.cloudfront.net/categories/logo-1b60c15ba0e2a5537aad33bddc83df2d49d814027e36e429.png'
TZ = zoneinfo.ZoneInfo('Europe/Zagreb')
DAYS_HR = ['PONEDJELJAK', 'UTORAK', 'SRIJEDA', 'ČETVRTAK', 'PETAK', 'SUBOTA', 'NEDJELJA']
MONTHS_HR = ['SIJEČNJA', 'VELJAČE', 'OŽUJKA', 'TRAVNJA', 'SVIBNJA', 'LIPNJA', 'SRPNJA', 'KOLOVOZA', 'RUJNA', 'LISTOPADA', 'STUDENOGA', 'PROSINCA']
PREFIXES = {'NK', 'HNK', 'GNK', 'ŽNK', 'HŠK', 'NŠ', 'OŠ', 'MŠN', 'ŠNK', 'RNK', 'SNK'}


def _post(body):
    req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={'content-type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def events(status):
    out, page = [], 0
    while True:
        c = _post({'page': page, 'size': 50, 'next': True, 'count': False, 'filters': {'status': status}})['content']
        out += c['entries']
        if not c.get('nextExists') or page > 20:
            return out
        page += 1


def data_uri(url):
    if not url:
        return None
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            mime = r.headers.get_content_type() or 'image/png'
            return f'data:{mime};base64,' + base64.b64encode(r.read()).decode()
    except Exception as e:  # grb nije obavezan, generator ima zamjenu
        print('  grb nije skinut:', url, e)
        return None


def split_name(name):
    w = name.split()
    if len(w) > 1 and w[0].upper() in PREFIXES:
        return w[0], ' '.join(w[1:])
    return '', name


def league_name(title, groups):
    t = re.sub(r'\s+', ' ', title.strip().upper())
    for pattern, name in groups.items():  # npr. sve "DOBERMANN 2019 B2" -> "ZIMSKA LIGA DOBERMANN"
        if re.search(pattern, t):
            return name
    return re.sub(r'^(\d)\.\s*(NL|HNL|ZNL)', r'\1. \2', t)


def dates_label(isos):
    ds = sorted({i[:10] for i in isos})
    d0, d1 = dt.date.fromisoformat(ds[0]), dt.date.fromisoformat(ds[-1])
    if d0 == d1:
        return f'{DAYS_HR[d0.weekday()]} {d0.day}. {MONTHS_HR[d0.month - 1]} {d0.year}.'
    if d0.month == d1.month:
        return f'{d0.day}. – {d1.day}. {MONTHS_HR[d0.month - 1]} {d0.year}.'
    return f'{d0.day}. {MONTHS_HR[d0.month - 1]} – {d1.day}. {MONTHS_HR[d1.month - 1]} {d1.year}.'


def get_matches(start, end, league_groups=None):
    """Sve utakmice (live + upcoming) koje počinju između start i end, sortirane po vremenu."""
    league_groups = league_groups or {}
    seen, out = set(), []
    for e in events('live') + events('upcoming'):
        if e['_id'] in seen:
            continue
        seen.add(e['_id'])
        s = dt.datetime.fromtimestamp(e['gameStartDate'] / 1000, TZ)
        teams = e.get('eventTeams') or {}
        if not (start <= s <= end) or not teams.get('homeTeam') or not teams.get('awayTeam'):
            continue
        side = {}
        for k in ('homeTeam', 'awayTeam'):
            t = teams[k]
            pre, nm = split_name(t['name'].strip())
            side[k] = {'full': t['name'].strip(), 'prefix': pre, 'name': nm, 'logo': t.get('logo')}
        parents = []
        for m in e.get('mediaIdentities') or []:
            for p in m.get('mediaParentIdentities') or []:
                if p['_id'] not in parents:
                    parents.append(p['_id'])
        out.append({
            'event_id': e['_id'], 'league': league_name(e['title'], league_groups), 'title': e['title'].strip(),
            'iso': s.isoformat(), 'date': s.strftime('%d.%m.'), 'day': DAYS_HR[s.weekday()], 'time': s.strftime('%H:%M'),
            'home': side['homeTeam'], 'away': side['awayTeam'],
            'link': EVENT_URL.format(e['_id']),
            'category_link': CATEGORY_URL.format(parents[0]) if parents else 'https://www.legacysports.app/',
        })
    return sorted(out, key=lambda m: m['iso'])


def build_data(matches, overview_leagues=None, story_event_ids=None):
    """Podaci za stories.html.
    overview_leagues: lige za koje treba pregled (None = sve s 2+ utakmice)
    story_event_ids: utakmice za koje treba story (None = sve)"""
    groups = {}
    for m in matches:
        groups.setdefault(m['league'], []).append(m)
    out, logos = [], {}
    for league, ms in groups.items():
        want_overview = (overview_leagues is None and len(ms) >= 2) or (overview_leagues is not None and league in overview_leagues)
        want_stories = [m['event_id'] for m in ms if story_event_ids is None or m['event_id'] in story_event_ids]
        if not want_overview and not want_stories:
            continue
        for m in ms:
            for t in (m['home'], m['away']):
                if t['logo'] and t['logo'] not in logos:
                    logos[t['logo']] = data_uri(t['logo'])
        out.append({'league': league, 'dates': dates_label([m['iso'] for m in ms]), 'matches': ms,
                    'overview': want_overview, 'stories': want_stories})
    return {'groups': out, 'logos': logos, 'legacy_logo': data_uri(LEGACY_LOGO)}


if __name__ == '__main__':  # ručna provjera: python3 legacy/fetch_events.py
    now = dt.datetime.now(TZ)
    ms = get_matches(now - dt.timedelta(hours=3), now + dt.timedelta(days=3))
    for m in ms:
        print(m['date'], m['time'], m['league'], '|', m['home']['full'], 'vs', m['away']['full'], '|', m['link'])
