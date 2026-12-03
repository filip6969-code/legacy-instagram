"""Javni API (bez logina): legacysports.watch.pixellot.tv/api/event/list. READ-ONLY.

Zamke (docs/predaje/PREDAJA_sakrij_testove.md): reference_id NIJE admin ID; admin ID je u URL-u slike
(content.PosterH, .../events/<admin ID>/thumbnails/...) kad event ima vlastiti thumbnail. Admin moving-to-vod
se javno vidi kao ended, vod kao archived.
"""
import datetime as dt, json, re, urllib.request

from . import postavke

STATUSI = ('upcoming', 'live', 'ended', 'archived')


def _post(body, url=None):
    req = urllib.request.Request(url or postavke.ucitaj()['javni_api'], data=json.dumps(body).encode(),
                                 headers={'content-type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def eventi(status, post=_post, max_stranica=300):
    out, page = [], 0
    while page < max_stranica:
        c = post({'page': page, 'size': 50, 'next': True, 'count': False, 'filters': {'status': status}})['content']
        out += c.get('entries') or []
        if not c.get('nextExists'):
            break
        page += 1
    return out


def admin_id(e):
    """Admin ID iz URL-a vlastitog thumbnaila, ili None."""
    m = re.search(r'/events/([0-9a-f]{24})/thumbnails/', json.dumps(e.get('content') or {}))
    return m.group(1) if m else None


def start(e):
    v = e.get('gameStartDate') or e.get('event_date')
    return dt.datetime.fromtimestamp(v / 1000, dt.timezone.utc) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def ekipe(e):
    t = e.get('eventTeams') if isinstance(e.get('eventTeams'), dict) else {}
    return tuple(str((t.get(k) or {}).get('name') or '') for k in ('homeTeam', 'awayTeam'))
