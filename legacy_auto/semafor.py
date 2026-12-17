"""HNS Semafor: čitanje rasporeda natjecanja (samo GET, ništa ne piše u Pixellot).

Semafor (semafor.hns.family) je iza Cloudflarea koji blokira GitHub Actions i oblak (test 16.12.2026.: 403).
Zato ovo radi na Filipovom kompu, a robot `semafor_unos` u Actions čita samo JSON koji ovo napravi.

  python -m legacy_auto.semafor                       # natjecanja iz postavke.json -> rasporedi/semafor/2nl.json
  python -m legacy_auto.semafor --html stranica.html  # bez mreže, iz spremljene stranice (za testove)

Stranica natjecanja /natjecanja/<id>/x/ ima cijelu sezonu u <li class="row" data-round data-match>:
.date "DD.MM.GGGG. HH:MM" (ili "Odgođeno"), .club1/.club2 (data-id kluba), .res1/.res2 ("-" = nije odigrano), .facility.
Redovi s .competition su bočni popis drugih liga i preskaču se.
ZAMKA: budući termini su placeholderi (kadeti 10:00, juniori 12:00) dok klubovi ne upišu pravi sat.
"""
import argparse, datetime as dt, html.parser, json, os, re, sys, time, urllib.request

from . import postavke

URL = 'https://semafor.hns.family/natjecanja/{}/x/'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
POLJA = ('date', 'club1', 'club2', 'res1', 'res2', 'facility', 'competition')


class _Parser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.redovi, self.red, self.dubina, self.polje = [], None, 0, []  # polje: stog (ime, dubina)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.red is None:
            if tag == 'li' and 'row' in (a.get('class') or '').split() and a.get('data-match'):
                self.red = {'match': a['data-match'], 'kolo': a.get('data-round'), 'tekst': {}, 'id': {}}
                self.dubina = 1
            return
        self.dubina += tag not in ('img', 'br', 'input', 'meta', 'hr')
        for k in (a.get('class') or '').split():
            if k in POLJA:
                self.polje.append((k, self.dubina))
                if a.get('data-id'):
                    self.red['id'][k] = a['data-id']

    def handle_endtag(self, tag):
        if self.red is None or tag in ('img', 'br', 'input', 'meta', 'hr'):
            return
        while self.polje and self.polje[-1][1] >= self.dubina:
            self.polje.pop()
        self.dubina -= 1
        if self.dubina == 0:
            self.redovi.append(self.red)
            self.red = None

    def handle_data(self, d):
        if self.red is not None and self.polje and d.strip():
            k = self.polje[-1][0]
            self.red['tekst'][k] = (self.red['tekst'].get(k, '') + ' ' + d.strip()).strip()


def parsiraj(tekst):
    """HTML stranice natjecanja -> tekme (bez duplikata po ID-u utakmice, redom kako su na stranici)."""
    p = _Parser()
    p.feed(tekst)
    out, vidjeni = [], set()
    for r in p.redovi:
        t = r['tekst']
        if 'competition' in t or 'date' not in t or r['match'] in vidjeni:
            continue
        vidjeni.add(r['match'])
        m = re.fullmatch(r'(\d{2})\.(\d{2})\.(\d{4})\.\s+(\d{2}):(\d{2})', t['date'])
        r1, r2 = t.get('res1', ''), t.get('res2', '')
        out.append({
            'match': r['match'], 'kolo': int(r['kolo']) if (r['kolo'] or '').isdigit() else None,
            'datum': f'{m[3]}-{m[2]}-{m[1]}' if m else None, 'sat': f'{m[4]}:{m[5]}' if m else None,
            'status': 'odgodjeno' if not m else ('odigrano' if r1.isdigit() and r2.isdigit() else 'najavljeno'),
            'domaci': t.get('club1', ''), 'domaci_id': r['id'].get('club1'),
            'gosti': t.get('club2', ''), 'gosti_id': r['id'].get('club2'),
            'rezultat': f'{r1}:{r2}' if r1.isdigit() and r2.isdigit() else '',
            'teren': t.get('facility', ''),
        })
    return out


def dohvati(cid, pokusaja=3, pauza=10):
    req = urllib.request.Request(URL.format(cid), headers={'User-Agent': UA, 'Accept-Language': 'hr,en;q=0.8'})
    for i in range(pokusaja):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode('utf-8', errors='replace')
        except Exception as x:
            if i == pokusaja - 1:
                raise RuntimeError(f'Semafor {cid}: {x}')
            time.sleep(pauza)


def procitaj(natjecanja, dohvat=dohvati):
    """{ime: id} -> sažetak za JSON. Natjecanje bez ijedne tekme je greška (promijenjena stranica ili blokada)."""
    out = {'procitano': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), 'izvor': 'semafor.hns.family', 'natjecanja': {}}
    for ime, cid in natjecanja.items():
        tekme = parsiraj(dohvat(cid))
        if not tekme:
            raise RuntimeError(f'{ime} ({cid}): 0 tekmi, Semafor je promijenio stranicu ili nas blokira')
        out['natjecanja'][ime] = {'id': cid, 'tekme': tekme}
    return out


def main(argv=None):
    from .dnevnik import utf8_ispis
    utf8_ispis()
    cfg = postavke.ucitaj()['semafor']
    ap = argparse.ArgumentParser(prog='python -m legacy_auto.semafor')
    ap.add_argument('--out', default=cfg['json'])
    ap.add_argument('--html', help='spremljena stranica jednog natjecanja umjesto mreže (ispiše tekme)')
    a = ap.parse_args(argv)
    if a.html:
        with open(a.html, encoding='utf-8') as f:
            print(json.dumps(parsiraj(f.read()), ensure_ascii=False, indent=1))
        return 0
    podaci = procitaj(cfg['natjecanja'])
    put = postavke.put(a.out)
    os.makedirs(os.path.dirname(put), exist_ok=True)
    with open(put, 'w', encoding='utf-8') as f:
        json.dump(podaci, f, ensure_ascii=False, indent=1)
        f.write('\n')
    for ime, n in podaci['natjecanja'].items():
        st = {}
        for t in n['tekme']:
            st[t['status']] = st.get(t['status'], 0) + 1
        print(f"{ime}: {len(n['tekme'])} tekmi {st}")
    print('Zapisano:', put)
    return 0


if __name__ == '__main__':
    sys.exit(main())
