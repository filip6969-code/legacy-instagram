"""Lažni Pixellot API za testove (zamjena za pixellot.http). Ništa ne ide na mrežu.

  api = LazniApi(eventi={'a'*24: {'name': 'X', 'status': 'vod'}}, ekipe={...}, kategorije={...})
  px, dn = klijent('apply', api, tmpdir)
  api.pozivi  -> [(metoda, put, body), ...]
"""
import copy, os, re, urllib.parse

from legacy_auto.dnevnik import Dnevnik
from legacy_auto.pixellot import Pixellot

CDN = 'https://d36t7dxy4sauub.cloudfront.net'


class LazniApi:
    def __init__(self, eventi=None, ekipe=None, kategorije=None):
        self.eventi = copy.deepcopy(eventi or {})
        self.ekipe = copy.deepcopy(ekipe or {})
        self.kategorije = copy.deepcopy(kategorije or {})
        self.pozivi = []
        self.ne_sjeda = False      # PATCH vrati 200, ali ništa ne promijeni
        self.patch_status = {}     # id -> status (npr. 404 za deleted)
        self.uploadi = []
        self._n = 0

    def _lista(self, d, q):
        rows = [{'id': k, 'attributes': v} for k, v in d.items()]
        if q.get('status'):
            st = q['status'][0].split(',')
            rows = [r for r in rows if r['attributes'].get('status') in st]
        if q.get('search'):
            s = q['search'][0].lower()
            rows = [r for r in rows if s in str(r['attributes'].get('name', '')).lower() or s in str(r['attributes'].get('shortName', '')).lower()]
        if q.get('sort') == ['-createdAt']:
            rows.sort(key=lambda r: r['attributes'].get('createdAt') or r['id'], reverse=True)
        off, lim = int(q.get('offset', ['0'])[0]), int(q.get('limit', ['100'])[0])
        return 200, {'data': rows[off:off + lim]}

    def __call__(self, method, url, body=None, headers=None, timeout=30, data=None):
        if 'identitytoolkit' in url:
            return 200, {'idToken': 'x' * 40}
        if url.startswith('https://upload.test/'):
            self.uploadi.append(len(data or b''))
            return 200, {}
        u = urllib.parse.urlparse(url)
        path, q = u.path.split('/api/v3', 1)[-1], urllib.parse.parse_qs(u.query)
        self.pozivi.append((method, path, copy.deepcopy(body)))
        if path == '/files/signedUrl/temporary':
            self._n += 1
            return 200, {'data': {'url': f'https://upload.test/{self._n}', 'fileKey': f'tmp/slika{self._n}.jpeg'}}
        m = re.fullmatch(r'/(events|teams|categories)(?:/([0-9a-zA-Z_-]+))?', path)
        if not m:
            return 404, {'errors': [{'title': 'nepoznat put ' + path}]}
        d = {'events': self.eventi, 'teams': self.ekipe, 'categories': self.kategorije}[m.group(1)]
        eid = m.group(2)
        if method == 'GET':
            if eid is None:
                return self._lista(d, q)
            return (200, {'data': {'id': eid, 'attributes': copy.deepcopy(d[eid])}}) if eid in d else (404, {'errors': [{'title': 'NotFoundError'}]})
        if method == 'POST' and m.group(1) == 'events' and eid is None:
            self._n += 1
            nid = f'{self._n:024x}'
            d[nid] = dict(copy.deepcopy(body), status='upcoming')  # kao pravi Pixellot: novi event je upcoming
            return 201, {'data': {'id': nid, 'attributes': copy.deepcopy(body)}}
        if method == 'PATCH' and eid in d:
            if eid in self.patch_status:
                return self.patch_status[eid], {'errors': [{'title': 'greška'}]}
            if not self.ne_sjeda:
                for k, v in (body or {}).items():
                    if k == 'thumbnails' and isinstance(v, dict) and v.get('hd'):
                        url_hd = f"{CDN}/events/{eid}/thumbnails/{os.path.basename(v['hd'])}"
                        d[eid]['thumbnails'] = dict(d[eid].get('thumbnails') or {}, hd=url_hd, user={'hd': url_hd})
                    elif isinstance(v, dict) and isinstance(d[eid].get(k), dict):
                        d[eid][k] = dict(d[eid][k], **v)
                    else:
                        d[eid][k] = copy.deepcopy(v)
            return 200, {'data': {'id': eid, 'attributes': copy.deepcopy(d[eid])}}
        return 404, {'errors': [{'title': 'NotFoundError'}]}

    def pisanja(self):
        return [p for p in self.pozivi if p[0] != 'GET']


def klijent(mode, api, out, robot='test'):
    """(Pixellot, Dnevnik) na lažnom API-ju, bez čekanja, dnevnik u mapu out."""
    os.environ.setdefault('PIXELLOT_EMAIL', 'test@example.invalid')
    os.environ.setdefault('PIXELLOT_PASSWORD', 'x')
    dn = Dnevnik(robot, mode, out)
    return Pixellot(mode, dn, http=api, cekaj=lambda s: None), dn
