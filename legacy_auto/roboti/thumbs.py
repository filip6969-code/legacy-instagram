"""Robot za thumbnailove: utakmice bez vlastitog thumbnaila dobiju sliku grb vs grb, s imenom i logom kategorije iza.

  python -m legacy_auto thumbs [--mode dry|apply] [--limit N] [--scan N]
  python -m legacy_auto thumbs --prepravak                        popis: robot je stavio inicijale, a grb se sada nalazi
  python -m legacy_auto thumbs --mode apply --prepravak --id a,b  prepravi samo te (moraju biti u dnevniku robota)

Pravila (odluke iste kao tools/thumb_auto/thumb_robot.py):
  - Postojeći vlastiti thumbnail se ne prepisuje. Iznimke: prepravak robotovog vlastitog, po ID-u, i generički banner.
  - Tuđi thumbnail (Filip 10.12.2026., banneri.svi_tudji): svaki se mijenja našim kad postoje oba grba.
  - Generički banner (Filip 8.12.2026.): ista slika na utakmicama različitih parova ekipa, ili slika s popisa
    banneri.poznati. Tuđi eventi često dobiju takav banner ("2. NL KADETI I JUNIORI"); robot ga zamijeni slikom
    grb vs grb, ali samo kad ima oba grba; turniri (banneri.preskoci_main) se ne diraju. Slika se prepoznaje po otisku (dHash), otisci se pamte u thumbs_otisci.json. Dok je
    banneri.mijenjaj false, robot ih samo popisuje u izvještaju.
  - Ne dira: isTest, statuse izvan postavki, kategorije iz preskoci_main (Dobermann, LEGACY TEST), evente bez kategorije.
  - Ako se ne prepoznaju dvije prave ekipe ("Centar vs Centar", "NK Trnje vs B"), event ide u izvještaj, ne dira se.
  - Vraćanje: PATCH thumbnails.hd = null (stara slika je u dnevniku).
"""
import argparse, collections, datetime as dt, io, json, os, re, tempfile, traceback, unicodedata, urllib.parse, urllib.request

from .. import postavke
from ..pixellot import atributi, thumb_sjeo
from . import thumb_slika as G

JUNK = re.compile(r'^(A|B|C|\d+|9KA|TEST.*|LEFT|RIGHT|CENTER|CENTAR|CENTA|LIJEVO|DESNO|LIJEVA|DESNA|OTHER|ABC|PO|POS|HSKP|TEREN\s*\d*\.?|PITCH\s*\d*|DUGI RAT.*|STOBRE[CČ].*|VRANJIC.*|TROGIR|FESB|DUGOPOLJE|MEDULIN.*|VALKANE.*|RAVNICE \d+)$')
PREFIX = re.compile(r'^(NK|HNK|GNK|ŽNK|HŠK|HNŠK|FK|FC|MŠN|NŠ|ŠNK|RNK|SNK)\s+')


# ---------- pravila (bez API-ja) ----------
def find_url(v):
    if isinstance(v, str) and v.startswith('http'):
        return v
    if isinstance(v, dict):
        for x in [v.get(k) for k in ('url', 'hd', 'original', 'src', 'location')] + list(v.values()):
            u = find_url(x)
            if u:
                return u
    if isinstance(v, list):
        for x in v:
            u = find_url(x)
            if u:
                return u
    return None


def cat_logo(c):
    return find_url(c.get('logo') or (c.get('images') or {}).get('logo'))


def norm(s):
    return re.sub(r'[^A-ZČĆŽŠĐ0-9]', '', G.clean(s))


def has_custom(a):
    """thumbnails.user Pixellot sam popuni kopijom hd nakon PATCH-a, pa i robotov thumbnail ovdje vrijedi kao vlastiti."""
    th = a.get('thumbnails') or {}
    if find_url(th.get('user')):
        return True
    hd = th.get('hd') or ''
    return '/thumbnails/' in hd and 'd36t7' in hd


def thumb_url(a):
    th = a.get('thumbnails') or {}
    hd = th.get('hd')
    return hd if isinstance(hd, str) and '/thumbnails/' in hd else find_url(th.get('user'))


def otisak(data):
    """dHash 16x16 (64 hex znaka): ista slika daje isti otisak i nakon ponovnog spremanja ili promjene veličine."""
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert('L').resize((17, 16), Image.LANCZOS)
    px, b = im.tobytes(), 0
    for y in range(16):
        for x in range(16):
            b = (b << 1) | (px[y * 17 + x] > px[y * 17 + x + 1])
    return f'{b:064x}'


def skini(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    return urllib.request.urlopen(req, timeout=30).read()


def razlika(h1, h2):
    return bin(int(h1, 16) ^ int(h2, 16)).count('1')


def nadji_bannere(stavke, prag=6, min_parova=3, poznati=()):
    """stavke: [(id, otisak, par)] -> {id: razlog}. Banner = ista slika (razlika otiska <= prag) na utakmicama
    barem min_parova različitih parova ekipa, ili slika s popisa poznatih. Slika jedne utakmice (i uzvrata) nije banner."""
    grupe = []   # [otisak predstavnika, {parovi}, [id]]
    for eid, h, par in stavke:
        g = next((g for g in grupe if razlika(g[0], h) <= prag), None)
        if g is None:
            g = [h, set(), []]
            grupe.append(g)
        g[1].add(par)
        g[2].append(eid)
    out = {}
    for h, parovi, ids in grupe:
        if any(razlika(h, p) <= prag for p in poznati):
            razlog = 'slika s popisa poznatih bannera'
        elif len(parovi) >= min_parova:
            razlog = f'ista slika na {len(ids)} utakmica ({len(parovi)} različitih parova)'
        else:
            continue
        out.update({i: razlog for i in ids})
    return out


def pick_category(a, cats, preskoci, prednost):
    """(id glavne, kategorija, podkategorije) | (None, None, []) bez kategorije | ('SKIP', razlog, [])."""
    blocks = [b for b in (a.get('categories') or []) if b.get('main') in cats]
    if not blocks:
        return None, None, []
    for b in blocks:
        if b['main'] in preskoci:
            return 'SKIP', preskoci[b['main']], []
    best = blocks[0]
    for b in blocks:
        if any(G.clean(cats[b['main']].get('name')).startswith(p) for p in prednost):
            best = b
            break
    return best['main'], cats[best['main']], [cats[s] for s in (best.get('sub') or []) if s in cats]


def make_label(main_name, subs, team_names, main_names):
    if main_name.startswith('2. NL'):
        return ''
    out = []
    for s in subs:
        t = G.clean(s.get('name'))
        if not t or norm(t) == norm(main_name) or norm(t) in main_names or re.fullmatch(r'\d{4}/\d{4}', t):
            continue
        for pre in (main_name, main_name.replace('NK ', '', 1)):
            if t.startswith(pre + ' '):
                t = t[len(pre) + 1:]
        t = re.sub(r'^(\d{4})\.?\s*GODIŠTE$', r'GODIŠTE \1', t)
        t = re.sub(r'^(\d{4})\.$', r'GODIŠTE \1', t)
        if any(norm(n).startswith(norm(t)) for n in team_names):
            continue
        if t and t not in out:
            out.append(t)
    return '  ·  '.join(out[:2])


def real_team(n):
    c = G.clean(n)
    return bool(c) and not JUNK.match(c) and len(norm(c)) >= 3


def _ascii(s):
    s = unicodedata.normalize('NFKD', s.replace('Đ', 'D').replace('đ', 'd'))
    return ''.join(ch for ch in s if not unicodedata.combining(ch))


def fullkey(name):
    """Ime bez kvačica i razmaka, s prefiksom: 'NK Kustosija' i 'NK KUSTOŠIJA' -> 'NKKUSTOSIJA'."""
    return re.sub(r'[^A-Z0-9]', '', _ascii(G.clean(name)))


def core(name):
    """Isto, ali bez prefiksa kluba: 'Kustošija', 'NK KUSTOSIJA', 'NK KUSTOŠIJA' -> 'KUSTOSIJA'."""
    return re.sub(r'[^A-Z0-9]', '', _ascii(PREFIX.sub('', G.clean(name))))


def fuzzy_logo(name, idx, zenski=()):
    """Grb po imenu bez prefiksa i kvačica. idx: core -> [(fullkey, ime, logo)]. Vrati (url, ime nađene ekipe) ili (None, razlog).
    Ime s prefiksom mora se poklopiti s istim prefiksom ('NK KUSTOSIJA' = 'NK KUSTOŠIJA').
    Ime bez prefiksa ('KUSTOŠIJA') prolazi samo ako postoji točno jedan takav klub i nije ženski
    ('DINAMO' ne dobiva grb od ŽNK DINAMO); inače ostaje grb od inicijala."""
    k = core(name)
    if len(k) < 4:
        return None, 'prekratko ime'
    cands = idx.get(k) or []
    if not cands:
        return None, 'nema ekipe s grbom'
    fk = fullkey(name)
    same = [c for c in cands if c[0] == fk]
    if same:
        return same[0][2], same[0][1]
    imena = ', '.join(sorted({c[1] for c in cands})[:4])
    if fk != k:
        return None, 'drugi prefiks: ' + imena
    if len({c[0] for c in cands}) > 1:
        return None, 'više klubova: ' + imena
    m = PREFIX.match(cands[0][1])
    if m and m.group(1) in zenski:
        return None, 'ženski klub: ' + imena
    return cands[0][2], cands[0][1]


def ucitaj_zamjene(put):
    """Ručne zamjene grbova: {ime ekipe kako piše u eventu: grb}. Grb je fajl u mapi uz popis (podaci/grbovi/x.png)
    ili "=IME EKIPE" iz Teams. Može biti popis, prvi koji postoji vrijedi. Ključ se uspoređuje bez kvačica i razmaka."""
    if not put or not os.path.exists(put):
        return {}
    with open(put, encoding='utf-8') as f:
        d = json.load(f)
    mapa = os.path.dirname(put)
    out = {}
    for ime, v in d.items():
        if ime.startswith('_'):
            continue
        out[fullkey(ime)] = [x if x.startswith('=') else os.path.join(mapa, *x.split('/')) for x in (v if isinstance(v, list) else [v])]
    return out


def zamjena_logo(name, zamjene, idx):
    """(grb, opis) po ručnom popisu, ili (None, None). Fajl mora postojati, ekipa iz Teams mora imati grb."""
    for x in zamjene.get(fullkey(name)) or []:
        if x.startswith('='):
            fk = fullkey(x[1:])
            hit = next((c for cs in idx.values() for c in cs if c[0] == fk), None)
            if hit:
                return hit[2], 'popis zamjena: ' + hit[1]
        elif os.path.exists(x):
            return x, 'popis zamjena: ' + os.path.basename(x)
    return None, None


def vec_napravljeni(*logovi):
    """ID-evi kojima je robot već uspješno postavio thumbnail: stari logs/thumbs.jsonl i novi dnevnik."""
    ids = set()
    for put in logovi:
        if not os.path.exists(put):
            continue
        with open(put, encoding='utf-8') as f:
            for line in f:
                try:
                    j = json.loads(line)
                except ValueError:
                    continue
                if 'tip' in j:  # novi dnevnik
                    ok = j['tip'] == 'rezultat' and j.get('provjera') == 'OK'
                else:
                    ok = isinstance(j.get('patch'), int) and j['patch'] < 300
                if ok and j.get('id'):
                    ids.add(j['id'])
    return ids


# ---------- ekipe i grbovi (API, cache za jedan run) ----------
class Ekipe:
    def __init__(self, px, mains, zenski, biljeska, zamjene=None):
        self.px, self.zenski, self.biljeska, self.zamjene = px, zenski, biljeska, zamjene or {}
        self.cache, self._idx = {}, None
        self.klubovi = [(v.get('name'), cat_logo(v)) for v in mains]
        self.club_logos = {norm(n): u for n, u in self.klubovi if u}

    def by_id(self, tid):
        if not tid or str(tid).startswith('fake'):
            return None
        if tid not in self.cache:
            s, d = self.px.api('GET', f'/teams/{tid}')
            self.cache[tid] = atributi(d.get('data', d)) if s < 300 and isinstance(d, dict) else None
        return self.cache[tid]

    def by_name(self, name):
        key = 'n:' + norm(name)
        if key not in self.cache:
            s, d = self.px.api('GET', '/teams?limit=20&search=' + urllib.parse.quote(name.strip()))
            rows = (d.get('data') if s < 300 and isinstance(d, dict) else None) or []
            self.cache[key] = next((atributi(t) for t in rows if norm(atributi(t).get('name')) == norm(name)), None)
        return self.cache[key]

    def idx(self):
        """core -> [(fullkey, ime, logo)]: sve ekipe iz Teams s grbom, pa glavne kategorije s logom. Jednom po runu."""
        if self._idx is None:
            self._idx = {}
            try:
                teams = [atributi(t) for t in self.px.sve('/teams')]
            except Exception as x:
                self.biljeska(f'popis ekipa nije dohvaćen, traženje bez prefiksa ide samo po kategorijama: {x}')
                teams = []
            for ime, u in [(t.get('name'), find_url(t.get('images') or t.get('logo'))) for t in teams] + self.klubovi:
                if ime and u:
                    self._idx.setdefault(core(ime), []).append((fullkey(ime), G.clean(ime), u))
        return self._idx

    def teams_of(self, a):
        g = a.get('gameInfo') or {}
        n1, n2 = g.get('team1'), g.get('team2')
        t1, t2 = self.by_id(g.get('team1Id')), self.by_id(g.get('team2Id'))
        if t1 and t1.get('name'):
            n1 = t1['name']
        if t2 and t2.get('name'):
            n2 = t2['name']
        bad = lambda n: not n or G.clean(n).startswith('DMC-') or len(norm(n)) < 2
        if bad(n1) or bad(n2):
            parts = re.split(r'\s+vs\.?\s+', a.get('name') or '', flags=re.I)
            if len(parts) == 2:
                n1, n2 = parts
        l1 = g.get('team1Logo') or (find_url(t1.get('images') or t1.get('logo')) if t1 else None)
        l2 = g.get('team2Logo') or (find_url(t2.get('images') or t2.get('logo')) if t2 else None)
        return n1, n2, l1, l2

    def logo_exact(self, name, url, main_name, main_logo):
        if url:
            return url
        t = self.by_name(name)
        u = find_url(t.get('images') or t.get('logo')) if t else None
        if u:
            return u
        if norm(name) in self.club_logos:
            return self.club_logos[norm(name)]
        # ekipa je sam klub iz kategorije ("Nk Trnje", "ADRIATIC", "NK TRNJE kadeti")
        core_main = norm(PREFIX.sub('', main_name))
        if main_logo and len(core_main) >= 4 and core_main in norm(PREFIX.sub('', G.clean(name))):
            return main_logo
        return None

    def fuzzy(self, name):
        """Prvo ručni popis zamjena, pa traženje bez prefiksa i kvačica."""
        u, m = zamjena_logo(name, self.zamjene, self.idx()) if self.zamjene else (None, None)
        return (u, m) if u else fuzzy_logo(name, self.idx(), self.zenski)

    def logo_for(self, name, url, main_name, main_logo):
        return self.logo_exact(name, url, main_name, main_logo) or self.fuzzy(name)[0]


def pocetak(a):
    return dt.datetime.fromisoformat((a.get('startDateTime') or a.get('createdAt')).replace('Z', '+00:00'))


def red(eid, a, ev):
    da = lambda u, ne: 'da' if u else ne
    return (f"{eid} | {a.get('status')} | {ev['start'].date()} | {ev['main']} | {ev['label']} | {G.clean(ev['team1'])} vs {G.clean(ev['team2'])}"
            f" | grb1={da(ev['logo1'], 'inicijali')} grb2={da(ev['logo2'], 'inicijali')} | logo kategorije={da(ev['logo_kategorije'], 'ne')}")


# ---------- glavni tok ----------
def pokreni(px, dn, cfg, argv):
    c = cfg.get('thumbs') or {}
    ap = argparse.ArgumentParser(prog='thumbs')
    ap.add_argument('--limit', type=int, default=c.get('limit', 50), help='najviše thumbnaila po runu')
    ap.add_argument('--scan', type=int, default=c.get('scan', 0), help='koliko najnovijih evenata pregledati (0 = sve)')
    ap.add_argument('--prepravak', action='store_true', help='robotovi thumbnaili s inicijalima kojima se grb sada nalazi')
    ap.add_argument('--id', default='', help='uz --prepravak: ID-evi odvojeni zarezom koji se smiju prepraviti')
    ap.add_argument('--s-logom', action='store_true', help='uz --prepravak: zadrži logo kategorije (za thumbnaile novog stila)')
    arg = ap.parse_args(argv)
    apply = px.mode == 'apply'
    zona = cfg.get('zona_datuma') or G.ZONA
    statusi = set(c.get('statuses', ['upcoming', 'vod']))
    ids = {x.strip() for x in arg.id.split(',') if x.strip()}
    biljeske, greske, gotovo, slike, popis = [], [], [], [], {}
    preskoceno, bez = {}, collections.Counter()
    bc = c.get('banneri') or {}
    kandidati, banner_popis = [], []

    cats = {k['id']: atributi(k) for k in px.sve('/categories')}
    mains = [v for v in cats.values() if (v.get('type') or '') == 'main']
    main_names = {norm(v.get('name')) for v in mains}
    ek = Ekipe(px, mains, c.get('zenski_prefiksi', ['ŽNK']), biljeske.append, ucitaj_zamjene(postavke.put(c.get('zamjene_grbova', 'legacy_auto/podaci/grbovi/zamjene.json'))))
    evs = px.eventi(najvise=arg.scan)
    napravljeni = vec_napravljeni(postavke.put(c.get('stari_log', 'logs/thumbs.jsonl')), dn.put('thumbs.jsonl'), dn.put('uploadi_thumbs.jsonl'))

    def skip(razlog, e, a, dodatak=''):
        preskoceno.setdefault(razlog, []).append(f"{e['id']} | {(a.get('startDateTime') or '')[:10]} | {a.get('name')} {dodatak}".strip())

    def kategorija_i_ekipe(a):
        """(kategorija, podkategorije, n1, n2, l1, l2) ili razlog preskakanja (None = bez kategorije)."""
        mid, mcat, subs = pick_category(a, cats, c.get('preskoci_main', {}), c.get('prednost_main', ['2. NL']))
        if mid is None or mid == 'SKIP':
            return mcat
        return (mcat, subs) + ek.teams_of(a)

    def posalji(eid, ev, info, uvjet, mapa):
        """Slika, u apply upload, pa promijeni. U dry se crta samo prvih limit_dry_slika."""
        key = '(dry: slika se ne šalje)'
        if apply or len(slike) < c.get('limit_dry_slika', 12):
            out = os.path.join(mapa, eid + '.jpg')
            los = G.u_zoni(G.napravi(ev, out, cfg), zona)
            slike.append(out)
            if los:
                return greske.append(f"{eid}: u zoni datuma je {', '.join(los)}, slika nije poslana")
            if apply:
                key = px.upload_jpg(out)
        r = px.promijeni(eid, {'thumbnails': {'hd': key}}, info, uvjet, thumb_sjeo)
        if r.get('preskoceno'):
            preskoceno.setdefault(r['provjera'], []).append(info)
        elif r['ok'] is False:
            greske.append(f"{eid}: {r['provjera']}")
        else:
            gotovo.append(info)

    def smije(a):
        if has_custom(a):
            return 'u međuvremenu je dobio vlastiti thumbnail'
        if a.get('isTest') or a.get('status') not in statusi:
            return f"isTest ili status {a.get('status')}"

    with tempfile.TemporaryDirectory() as tmp:
        mapa = tmp if apply else dn.put('thumbs_pregled')
        os.makedirs(mapa, exist_ok=True)
        n = 0
        for e in evs:
            a = atributi(e)
            try:
                if arg.prepravak:
                    if e['id'] not in napravljeni or not has_custom(a) or a.get('isTest'):
                        continue
                    k = kategorija_i_ekipe(a)
                    if not isinstance(k, tuple) or not (k[2] and k[3] and real_team(k[2]) and real_team(k[3])):
                        continue
                    mcat, subs, n1, n2, l1, l2 = k
                    main_name, ml = G.clean(mcat.get('name')), cat_logo(mcat)
                    logo, nadjeno = [], []
                    for ime, l in ((n1, l1), (n2, l2)):
                        u = ek.logo_exact(ime, l, main_name, ml)
                        if not u:
                            u, m = ek.fuzzy(ime)
                            if u:
                                nadjeno.append(f'{G.clean(ime)} -> {m}')
                            else:
                                bez[f'{G.clean(ime)} ({m})'] += 1
                        logo.append(u)
                    if not nadjeno:
                        continue
                    # stari robotovi thumbnaili ostaju u starom stilu: prepravak mijenja samo grb, bez loga kategorije
                    ev = dict(main=main_name, label=make_label(main_name, subs, [n1, n2], main_names), team1=n1, team2=n2,
                              logo1=logo[0], logo2=logo[1], logo_kategorije=ml if arg.s_logom else None, start=pocetak(a))
                    info = f"{red(e['id'], a, ev)} | nađeno: {'; '.join(nadjeno)}"
                    popis[e['id']] = info
                    if e['id'] in ids:
                        posalji(e['id'], ev, 'prepravak grba: ' + info, lambda s: None if has_custom(s) and not s.get('isTest') else 'nema vlastiti thumbnail ili je isTest', mapa)
                    elif len(slike) < c.get('limit_dry_slika', 12):
                        out = os.path.join(mapa, e['id'] + '.jpg')
                        G.napravi(ev, out, cfg)
                        slike.append(out)
                    continue
                if a.get('status') not in statusi:
                    continue
                if a.get('isTest'):
                    skip('isTest', e, a)
                    continue
                if e['id'] in napravljeni:
                    continue
                if has_custom(a):
                    if bc.get('ukljuceno'):
                        kandidati.append((e, a))
                    continue
                k = kategorija_i_ekipe(a)
                if not isinstance(k, tuple):
                    skip(k or 'bez kategorije', e, a)
                    continue
                mcat, subs, n1, n2, l1, l2 = k
                if not (n1 and n2 and real_team(n1) and real_team(n2) and norm(n1) != norm(n2)):
                    skip('nisu prepoznate dvije prave ekipe', e, a, f'[{n1} / {n2}]')
                    continue
                if n >= arg.limit:
                    skip('limit runa (ide idući put)', e, a)
                    continue
                n += 1
                main_name, ml = G.clean(mcat.get('name')), cat_logo(mcat)
                ev = dict(main=main_name, label=make_label(main_name, subs, [n1, n2], main_names), team1=n1, team2=n2,
                          logo1=ek.logo_for(n1, l1, main_name, ml), logo2=ek.logo_for(n2, l2, main_name, ml), logo_kategorije=ml, start=pocetak(a))
                posalji(e['id'], ev, red(e['id'], a, ev), smije, mapa)
            except Exception as x:
                greske.append(f"{e.get('id')} {a.get('name')}: {x}")
                traceback.print_exc()

        # ---------- generički banneri na tuđim eventima ----------
        if kandidati:
            put_o = dn.put('thumbs_otisci.json')
            try:
                with open(put_o, encoding='utf-8') as f:
                    otisci = json.load(f)
            except (OSError, ValueError):
                otisci = {}
            stavke, podaci, novih, ceka = [], {}, 0, 0
            for e, a in kandidati:
                try:
                    k = kategorija_i_ekipe(a)
                    if not isinstance(k, tuple) or not (k[2] and k[3] and real_team(k[2]) and real_team(k[3]) and norm(k[2]) != norm(k[3])):
                        continue
                    if any(b.get('main') in bc.get('preskoci_main', {}) for b in (a.get('categories') or [])):
                        continue   # turniri imaju svoj banner, ne diraju se
                    if e['id'] in bc.get('nasi_rucni', []):
                        continue   # naši ručno rađeni 2. NL thumbovi (20_grafike/alati/2nl_thumbovi/out), ne diraju se
                    url = thumb_url(a)
                    if not url:
                        continue
                    if url not in otisci:
                        if novih >= bc.get('limit_provjera', 300):
                            ceka += 1
                            continue
                        novih += 1
                        otisci[url] = otisak(skini(url))
                    stavke.append((e['id'], otisci[url], frozenset((core(k[2]), core(k[3])))))
                    podaci[e['id']] = (a, k, url)
                except Exception as x:
                    biljeske.append(f"banner provjera {e.get('id')}: {x}")
            if novih and (apply or bc.get('pamti_u_dry')):
                with open(put_o, 'w', encoding='utf-8') as f:
                    json.dump(otisci, f, indent=0, sort_keys=True)
            banneri = nadji_bannere(stavke, bc.get('prag', 6), bc.get('min_parova', 3), bc.get('poznati', []))
            if bc.get('svi_tudji'):
                # Filip 10.12.2026.: svaki tuđi thumbnail ide na naš (grb vs grb), da je cijela stranica ista
                for eid, _, _ in stavke:
                    banneri.setdefault(eid, 'tuđi thumbnail')
            biljeske.append(f"banneri: vlastitih thumbnaila s dvije ekipe {len(stavke)}, novih provjera slike {novih}, čeka provjeru {ceka}, bannera {len(banneri)}")
            for eid, h, par in stavke:
                if eid not in banneri:
                    # tuđi thumbnail koji nije prepoznat kao banner: samo popis, da se vidi i može dodati u banneri.poznati
                    a = podaci[eid][0]
                    isti = [x for x in stavke if razlika(x[1], h) <= bc.get('prag', 6)]
                    preskoceno.setdefault('tuđi thumbnail, nije prepoznat kao banner (dodaj otisak u banneri.poznati)', []).append(
                        f"{eid} | {(a.get('startDateTime') or '')[:10]} | {a.get('name')} | slika na {len(isti)} utakmica, "
                        f"{len({x[2] for x in isti})} par | otisak {h[:16]}")
                    continue
                a, (mcat, subs, n1, n2, l1, l2), url = podaci[eid]
                try:
                    main_name, ml = G.clean(mcat.get('name')), cat_logo(mcat)
                    ev = dict(main=main_name, label=make_label(main_name, subs, [n1, n2], main_names), team1=n1, team2=n2,
                              logo1=ek.logo_for(n1, l1, main_name, ml), logo2=ek.logo_for(n2, l2, main_name, ml), logo_kategorije=ml, start=pocetak(a))
                    info = f"banner ({banneri[eid]}): {red(eid, a, ev)}"
                    if not (ev['logo1'] and ev['logo2']):
                        preskoceno.setdefault('banner ostaje jer fali grb (inicijali ne idu preko bannera)', []).append(info)
                    elif not bc.get('mijenjaj'):
                        banner_popis.append(info)
                    elif n >= arg.limit:
                        preskoceno.setdefault('limit runa (ide idući put)', []).append(info)
                    else:
                        n += 1
                        def isti(s, url=url):
                            if s.get('isTest') or s.get('status') not in statusi:
                                return f"isTest ili status {s.get('status')}"
                            return None if thumb_url(s) == url else 'thumbnail se u međuvremenu promijenio'
                        posalji(eid, ev, info, isti, mapa)
                except Exception as x:
                    greske.append(f"{eid} {a.get('name')}: {x}")
                    traceback.print_exc()
        ime_pregleda = 'thumbs_prepravak.jpg' if arg.prepravak else 'thumbs_pregled.jpg'
        G.pregled(slike, dn.put(ime_pregleda), zona)

    L = [f"# thumbs ({px.mode}{', prepravak' if arg.prepravak else ''})", '',
         f"Pregledano {len(evs)} evenata, statusi: {dict(collections.Counter(atributi(e).get('status') for e in evs))}.",
         f"Kategorija: {len(cats)}. U dnevniku robota postavljenih thumbnaila: {len(napravljeni)}. Limit: {arg.limit}."]
    L += ['Bilješke: ' + '; '.join(biljeske)] if biljeske else []
    if arg.prepravak:
        L += ['', f'## Za prepravak ({len(popis)}): robot je stavio inicijale, grb se sada nalazi'] + ['- ' + x for x in popis.values()]
        L += ['', f'Odobreni ID-evi (--id): {len(ids)}. Bez --id se ništa ne šalje.']
        ostali = sorted(ids - set(popis))
        L += [f"ID-evi koji NISU na popisu za prepravak, pa nisu dirani: {', '.join(ostali)}"] if ostali else []
        L += ['', f'## Ostaju inicijali (imena: {len(bez)})'] + [f'- {k}: {v}' for k, v in bez.most_common()]
    L += ['', f"## {'Postavljeno' if apply else 'Planirano'} ({len(gotovo)})"] + ['- ' + x for x in gotovo]
    if banner_popis:
        L += ['', f'## Banneri koje bi robot zamijenio ({len(banner_popis)}; banneri.mijenjaj je isključen)'] + ['- ' + x for x in banner_popis]
    L += ['', '## Preskočeno'] + [f'- {k}: {len(v)}' + ''.join(f'\n  - {x}' for x in v[:10]) for k, v in sorted(preskoceno.items(), key=lambda kv: -len(kv[1]))]
    L += ['', f'## Greške ({len(greske)})'] + ['- ' + x for x in greske]
    if slike:
        L += ['', f"Pregled ({len(slike)} slika, zona datuma u crvenom okviru): {dn.put(ime_pregleda)}"]
    dn.izvjestaj(L)
    return 1 if greske else 0
