"""Pixellot admin API: jedini ulaz za sve robote.

- login: Firebase, tajne PIXELLOT_EMAIL i PIXELLOT_PASSWORD iz okoline (GitHub secrets), nikad iz koda
- dry je zadano: u dry načinu api() odbija sve osim GET-a (DryBlokada), pa greška u robotu ne može ništa promijeniti
- promijeni(): svježi GET, uvjet, staro stanje u dnevnik, PATCH, GET, provjera da je sjelo
- ništa se ne briše: klijent nema DELETE
"""
import json, os, time, urllib.error, urllib.request

API = 'https://abe.pixellot.tv/api/v3'
TENANT = 'legacysports'
# javni web ključ stranice club.pixellot.tv (isti kao u robot/robot.py), nije tajna
FIREBASE = 'https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=AIzaSyD2D07zEVw1XhbnAqaz8zkQLFz4txVbahs'


class DryBlokada(RuntimeError):
    """Pokušaj pisanja u dry načinu."""


def http(method, url, body=None, headers=None, timeout=30, data=None):
    """Vrati (status, json ili {'raw': tekst}). body ide kao JSON, data kao sirovi bajtovi (upload)."""
    h = {'Accept': 'application/json'}
    if data is None:
        h['Content-Type'] = 'application/json'
        data = json.dumps(body).encode() if body is not None else None
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode(errors='replace')
            status = r.status
    except urllib.error.HTTPError as e:
        txt, status = e.read().decode(errors='replace'), e.code
    try:
        return status, (json.loads(txt) if txt else {})
    except ValueError:
        return status, {'raw': txt[:300]}


def atributi(x):
    return (x.get('attributes') or x) if isinstance(x, dict) else {}


def podskup(poslano, stanje):
    """Je li sve što smo poslali stvarno u novom stanju. Dict se gleda po ključevima, ostalo mora biti jednako."""
    if isinstance(poslano, dict):
        return isinstance(stanje, dict) and all(podskup(v, stanje.get(k)) for k, v in poslano.items())
    return poslano == stanje


def thumb_sjeo(novo, staro):
    """Provjera za PATCH thumbnails.hd: fileKey postane URL, pa se gleda da je hd nova vlastita slika."""
    hd = (novo.get('thumbnails') or {}).get('hd') or ''
    return '/thumbnails/' in hd and hd != ((staro.get('thumbnails') or {}).get('hd') or '')


class Pixellot:
    def __init__(self, mode='dry', dnevnik=None, http=http, cekaj=time.sleep):
        self.mode = 'apply' if mode == 'apply' else 'dry'
        self.dn, self.http, self.cekaj = dnevnik, http, cekaj
        self._tok, self._tok_t = None, 0
        self.pauza_provjere = 1  # s između PATCH-a i GET-a za provjeru

    # ---------- login i pozivi ----------
    def login(self, force=False):
        if self._tok and not force and time.time() - self._tok_t < 40 * 60:
            return self._tok
        email, pw = os.environ.get('PIXELLOT_EMAIL'), os.environ.get('PIXELLOT_PASSWORD')
        if not email or not pw:
            raise RuntimeError('Nema PIXELLOT_EMAIL / PIXELLOT_PASSWORD (tajne postoje samo u GitHub Actions).')
        s, d = self.http('POST', FIREBASE, {'email': email, 'password': pw, 'returnSecureToken': True},
                         {'Referer': 'https://club.pixellot.tv/', 'Origin': 'https://club.pixellot.tv'})
        tok = d.get('idToken') if s < 300 and isinstance(d, dict) else None
        if not tok:
            err = (d.get('error') or {}).get('message') if isinstance(d, dict) else d
            raise RuntimeError(f'Login nije uspio: HTTP {s} {err}')
        self._tok, self._tok_t = tok, time.time()
        return tok

    def api(self, method, path, body=None):
        if method != 'GET' and self.mode != 'apply':
            raise DryBlokada(f'DRY: {method} {path} nije poslan')
        if method == 'DELETE':
            raise RuntimeError('Ništa se ne briše u Pixellotu.')
        for pokusaj in range(2):
            tok = self.login(force=pokusaj == 1)
            s, d = self.http(method, f'{API}{path}{"&" if "?" in path else "?"}tenant={TENANT}', body,
                             {'X-Authorization': f'Bearer {tok}'})
            if s != 401:
                break
        return s, d

    def sve(self, path, najvise=0):
        """Sve stranice popisa (offset po 100), bez duplikata. Nepotpun popis je greška, ne tihi podskup."""
        sep = '&' if '?' in path else '?'
        vidjeni, out, off = set(), [], 0
        while off < 50000:
            for _ in range(3):
                s, d = self.api('GET', f'{path}{sep}limit=100&offset={off}')
                if s < 300:
                    break
                self.cekaj(2)
            if s >= 300:
                raise RuntimeError(f'GET {path} offset {off} -> {s} {str(d)[:200]}')
            rows = d.get('data') if isinstance(d, dict) else d
            rows = rows if isinstance(rows, list) else []
            novi = [r for r in rows if r.get('id') and r['id'] not in vidjeni]
            for r in novi:
                vidjeni.add(r['id'])
                out.append(r)
            if not novi or len(rows) < 100 or (najvise and len(out) >= najvise):
                break
            off += 100
        return out[:najvise or None]

    def eventi(self, najvise=0, status=None):
        """Eventi tenanta, najnoviji prvi. Svaki je {'id', 'attributes'}."""
        return self.sve('/events?sort=-createdAt' + (f'&status={status}' if status else ''), najvise)

    def event(self, eid):
        """(atributi ili None, HTTP status)."""
        s, d = self.api('GET', f'/events/{eid}')
        return (atributi(d.get('data') or {}) if s < 300 and isinstance(d, dict) else None), s

    # ---------- izmjene ----------
    def promijeni(self, eid, body, opis='', uvjet=None, provjera=None):
        """Jedini put za izmjenu eventa.
        uvjet(atributi) -> None ako se smije, inače tekst razloga (gleda se na SVJEŽEM stanju).
        provjera(novo, staro) -> bool; bez nje se gleda je li body podskup novog stanja.
        Vrati dict: ok (True, False ili None za dry), patch, provjera, staro, name."""
        s, d = self.api('GET', f'/events/{eid}')
        if s >= 300:
            return {'ok': False, 'patch': 'nije slan', 'provjera': f'GREŠKA: GET {s}'}
        a = atributi(d.get('data') or {})
        rez = {'name': a.get('name'), 'start': a.get('startDateTime'), 'staro': {k: a.get(k) for k in body}}
        razlog = uvjet(a) if uvjet else None
        if razlog:
            return dict(rez, ok=False, preskoceno=True, patch='nije slan', provjera=f'preskočeno: {razlog}')
        red = {'id': eid, 'name': a.get('name'), 'status': a.get('status'), 'start': a.get('startDateTime'),
               'opis': opis, 'staro': rez['staro'], 'novo': body}
        if self.mode != 'apply':
            self.dn.plan(red)
            return dict(rez, ok=None, patch='dry', provjera='DRY: nije poslano')
        try:
            self.dn.zapisi(dict(red, tip='staro stanje prije PATCH-a'))
        except Exception as x:
            return dict(rez, ok=False, patch='nije slan', provjera=f'GREŠKA: staro stanje nije zapisano ({x})')
        s2, d2 = self.api('PATCH', f'/events/{eid}', body)
        if s2 >= 300:
            rez.update(ok=False, patch=s2, provjera=f'GREŠKA: PATCH {s2} {str(d2)[:150]}')
        else:
            self.cekaj(self.pauza_provjere)
            novo, s3 = self.event(eid)
            ok = novo is not None and bool(provjera(novo, a) if provjera else podskup(body, novo))
            rez.update(ok=ok, patch=s2, provjera='OK' if ok else 'NIJE SJELO')
        try:
            self.dn.zapisi({'tip': 'rezultat', 'id': eid, 'name': a.get('name'), 'patch': rez['patch'], 'provjera': rez['provjera']})
        except Exception as x:
            rez['provjera'] += f' (rezultat nije zapisan: {x})'
        if rez['ok']:
            self.dn.log_izmjena(f"{a.get('name')} ({eid}): {opis}. Staro: {json.dumps(rez['staro'], ensure_ascii=False, default=str)[:300]}")
        return rez

    def upload_jpg(self, put):
        """Upload slike, vrati fileKey za PATCH thumbnails.hd. Samo apply."""
        if self.mode != 'apply':
            raise DryBlokada('DRY: upload nije poslan')
        s, d = self.http('GET', API + '/files/signedUrl/temporary?contentType=image/jpeg', None,
                         {'X-Authorization': 'Bearer ' + self.login()})
        dd = atributi(d.get('data', d) if isinstance(d, dict) else {})
        if s >= 300 or not dd.get('url'):
            raise RuntimeError(f'signedUrl -> {s} {str(d)[:150]}')
        with open(put, 'rb') as f:
            s2, _ = self.http('PUT', dd['url'], headers={'Content-Type': 'image/jpeg'}, timeout=60, data=f.read())
        if s2 >= 300:
            raise RuntimeError(f'PUT slike -> {s2}')
        return dd['fileKey']

    def stvori_event(self, body, opis=''):
        """POST /events. Dry: samo plan. Vrati (id ili None, status, odgovor)."""
        red = {'id': None, 'name': body.get('name'), 'start': body.get('startDateTime'), 'opis': opis or 'novi event', 'novo': body}
        if self.mode != 'apply':
            self.dn.plan(red)
            return None, 'dry', {}
        self.dn.zapisi(dict(red, tip='stvaram event'))
        s, d = self.api('POST', '/events', body)
        eid = (d.get('data') or {}).get('id') if s < 300 and isinstance(d, dict) else None
        self.dn.zapisi({'tip': 'rezultat', 'id': eid, 'name': body.get('name'), 'post': s, 'odgovor': '' if eid else str(d)[:300]})
        if eid:
            self.dn.log_izmjena(f"novi event {body.get('name')} ({eid}), start {body.get('startDateTime')}")
        return eid, s, d
