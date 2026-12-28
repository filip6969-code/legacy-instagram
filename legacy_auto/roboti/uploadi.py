"""Novi uploadi s kamera (Control app): robot nađe utakmicu u rasporedu i upiše ekipe, thumbnail, naziv, klub i ligu.

  python -m legacy_auto uploadi [--mode dry|apply] [--samo id,id]

Upload iz Control appa sjedne bez skupine (Dobermann) ili bez klubova (Tika Taka). Robot ga veže na robot/raspored.json:
  - obje ekipe iz naziva se slažu i početak je do 25 min od termina, ili
  - ista kamera, početak do 10 min od termina i slaže se barem jedna ekipa (u appu zna ostati naziv prošle tekme).
Kad nije siguran, NE dira ga nego ga popiše u "Treba pogledati". Run s NOVIM takvim uploadom ili greškom završava
crveno, pa GitHub pošalje mail; isti problem se ne javlja ponovno (uploadi_problemi.json).
Kategorija ide zadnja: dok nije upisana, upload je i dalje kandidat, pa se prekinut posao nastavi u idućem runu.
Ništa se ne briše, ne skriva (kopije se samo popišu) i ne mijenja se naplata. Inicijali umjesto grba se ne stavljaju.
"""
import argparse, collections, datetime as dt, json, os, re, tempfile, traceback, urllib.parse, urllib.request

from .. import dnevnik, postavke
from ..pixellot import atributi
from . import dobermann_slika, thumb_slika as G
from .cijeli_prijenosi import izvrsi, kategorije, naplata, postavi_thumb, sub_od, vlastiti_thumb, vrijeme
from .thumbs import Ekipe, _ascii, cat_logo, find_url, fullkey, ucitaj_zamjene, zamjena_logo

PREFIKSI = {'NK', 'HNK', 'GNK', 'ZNK', 'HSK', 'HNSK', 'FK', 'FC', 'MSN', 'SN', 'NS', 'SNK', 'RNK'}
SUM = {'VK'}                        # oznake iz appa koje nisu dio imena
POLUVRIJEME = re.compile(r'[\s\-(]*\b([12])\s*\.?\s*POL(?:UVRIJEME)?\b\.?\)?', re.I)


# ---------- čista logika ----------
def dijelovi(naziv):
    """'2020 A · NK X vs NK Y -2pol' -> (skupina ili '', 'NK X', 'NK Y', '2' ili ''). Bez "vs": ekipe su prazne."""
    pol = POLUVRIJEME.search(naziv or '')
    cist = POLUVRIJEME.sub('', naziv or '')
    *ispred, par = re.split(r'\s+·\s+', cist)
    ekipe = re.split(r'\s+vs\.?\s+', par.strip(), flags=re.I)
    if len(ekipe) != 2:
        return '', '', '', pol.group(1) if pol else ''
    return (ispred[-1].strip() if ispred else ''), ekipe[0].strip(), ekipe[1].strip(), pol.group(1) if pol else ''


def rijeci(ime):
    """(riječi imena bez prefiksa, oznaka ekipe A/B/C ili '', brojevi). '(Z)' je kratica mjesta i ostaje kao '(Z'."""
    t = [x for x in re.sub(r'[^A-Z0-9(]+', ' ', _ascii(G.clean(ime)).replace('(', ' (')).split() if x not in SUM]
    if t and t[0] in PREFIKSI:
        t = t[1:]
    slovo = t.pop() if len(t) > 1 and t[-1] in ('A', 'B', 'C') else ''
    return {x for x in t if not x.isdigit()}, slovo, {x for x in t if x.isdigit()}


def slaganje(a, b):
    """2 = isto ime, 1 = isti klub uz dodatak ('NK UTRINA' i 'NK UTRINA KRULJAC'), 0 = nije isto."""
    (ra, sa, ba), (rb, sb, bb) = rijeci(a), rijeci(b)
    if not ra or not rb:
        return 0
    if (sa and sb and sa != sb) or (ba and bb and ba != bb) or ('CITY' in ra) != ('CITY' in rb):
        return 0
    if (ra, sa, ba) == (rb, sb, bb):
        return 2
    kratki, dugi = sorted((ra, rb), key=len)
    ima = lambda x: x in dugi or (x.startswith('(') and any(y.startswith(x[1:]) for y in dugi if y != x))
    if all(ima(x) for x in kratki) or (len(ra) == len(rb) and all(any(y in ra or (x.startswith('(') and y.startswith(x[1:]))
                                       or (y.startswith('(') and x.startswith(y[1:])) for y in (rb if x in ra else ra)) for x in ra ^ rb)):
        return 1
    return 0


def ekipa_se_slaze(t1, t2, tekma):
    """Koliko se ekipa iz naziva slaže s tekmom (0, 1, 2), neovisno o redoslijedu."""
    par = lambda x, y: (slaganje(x, tekma['home']) > 0) + (slaganje(y, tekma['away']) > 0)
    return max(par(t1, t2), par(t2, t1)) if t1 or t2 else 0


def povezi(u, tekme, c):
    """u: {od, naziv, kamera}; tekme iste lige: {od, home, away, grupa, kamera}. Vrati (tekma, kako) ili (None, razlog)."""
    skupina, t1, t2, _ = dijelovi(u['naziv'])
    razmak = lambda t: abs((t['od'] - u['od']).total_seconds()) / 60
    oko = sorted((t for t in tekme if razmak(t) <= c['naziv_min']), key=razmak)
    if not oko:
        return None, 'u rasporedu nema tekme oko tog vremena'
    obje = [t for t in oko if ekipa_se_slaze(t1, t2, t) == 2]
    blizu = [t for t in oko if t['kamera'] and t['kamera'] == u['kamera'] and razmak(t) <= c['kamera_min'] and ekipa_se_slaze(t1, t2, t)]
    if obje:
        naj = obje[0]
        if len(obje) > 1 and razmak(obje[1]) - razmak(naj) < c['kamera_min']:
            return None, 'dvije iste tekme blizu tog vremena'
        if razmak(naj) <= c['kamera_min']:
            return naj, 'ekipe i vrijeme'
        if blizu and blizu[0] is not naj:
            return None, 'naziv i kamera pokazuju na različite tekme'
        if re.match(r'\d{4}', skupina) and skupina not in naj['grupa']:
            return None, f"godište u nazivu ({skupina}) nije kao u rasporedu ({naj['grupa']})"
        return naj, 'ekipe, početak odmaknut'
    if blizu:
        if len(blizu) > 1 and razmak(blizu[1]) - razmak(blizu[0]) < 5:
            return None, 'dvije tekme jednako blizu na istoj kameri'
        return blizu[0], 'kamera i vrijeme (naziv u appu je od druge tekme)'
    return None, 'nijedna tekma oko tog vremena nema te ekipe' if t1 else 'naziv nema dvije ekipe'


def trajanje_hls(a):
    """Sekunde videa iz HLS-a, 0 ako videa (još) nema."""
    h = (a.get('urls') or {}).get('hd') if isinstance(a.get('urls'), dict) else None
    if not isinstance(h, str):
        return 0

    def get(u):
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as r:
            return r.read().decode(errors='replace')
    try:
        m = get(h)
        if '#EXT-X-STREAM-INF' in m:
            m = get(urllib.parse.urljoin(h, [x for x in m.splitlines() if x and not x.startswith('#')][-1]))
        return sum(float(x) for x in re.findall(r'#EXTINF:([\d.]+)', m))
    except Exception:
        return 0


class Klubovi:
    """Tika Taka: ime ekipe -> klupska potkategorija (cut/tikataka_ekipe_mapa.json, točno ime, pa najdulji početak imena)."""
    def __init__(self, cats, main, mapa):
        self.po_imenu = {fullkey(c['name']): i for i, c in cats.items()
                         if main in (c.get('relations') or {}) and not c.get('isHidden') and 'CIJELI' not in c['name'].upper()}
        self.duga = sorted(((G.clean(cats[i]['name']), i) for i in self.po_imenu.values()), key=lambda x: -len(x[0]))
        self.mapa = {fullkey(k): v for k, v in mapa.items()}

    def nadji(self, ime):
        imena = [x for x in (self.mapa.get(fullkey(ime)), ime) if x]
        for x in imena:
            if fullkey(x) in self.po_imenu:
                return self.po_imenu[fullkey(x)]
        for x in imena:
            for naziv, i in self.duga:
                if _ascii(G.clean(x)).startswith(_ascii(naziv) + ' '):
                    return i


# ---------- glavni tok ----------
def pokreni(px, dn, cfg, argv, trajanje=trajanje_hls):
    c, dob, tt = cfg['uploadi'], cfg['dobermann'], cfg['tika_taka']
    ap = argparse.ArgumentParser(prog='uploadi')
    ap.add_argument('--samo', default='', help='samo ovi ID-evi: id,id')
    arg = ap.parse_args(argv)
    samo = {x.strip() for x in arg.samo.split(',') if x.strip()}
    px.pauza_provjere = max(px.pauza_provjere, c['pauza_provjere_s'])   # Pixellot kategoriju pokaže s par sekundi zakašnjenja
    od = (dnevnik.sada() - dt.timedelta(days=c['dana_unatrag'])).isoformat()
    main_od = {dob['klub']: dob['main'], tt['klub']: tt['main']}

    svi = []
    for e in px.eventi(c['pregledaj']):
        a = dict(atributi(e), id=e['id'])
        if a.get('clubId') in main_od and a.get('streamType') == 'vod' and a.get('status') == 'vod' and not a.get('isTest'):
            svi.append(a)

    def sredjen(a):
        """Ima skupinu (Dobermann) ili barem jedan klub (Tika Taka)."""
        return bool(set(sub_od(a, main_od[a['clubId']])) - {dob['sezona']})

    def treba(a):
        if (a.get('createdAt') or '') < od or a.get('mp4FileInfo') or (samo and a['id'] not in samo) \
                or (a.get('name') or '').upper().startswith('TEST'):
            return None
        if not sredjen(a):
            return 'sve'
        # sređen Dobermann bez naše slike (grb je falio): robot thumbs ga ne dira, pa se slika nadopunjava ovdje
        return 'thumb' if a['clubId'] == dob['klub'] and dob['cijeli_sub'] not in sub_od(a, dob['main']) and not vlastiti_thumb(a) else None

    posao = [(a, treba(a)) for a in svi if treba(a)]
    L, problemi, greska, uradjeno = [], {}, False, 0

    def problem(a, razlog):
        problemi[a['id']] = f"{a['id']} | {(a.get('startDateTime') or '')[:16]}Z | kamera {kamera(a) or '?'} | {a.get('name')} | {razlog}"

    def kamera(a):
        return ((a.get('system') or {}).get('name') or '')[-2:]

    if posao:
        cats = {k['id']: atributi(k) for k in px.sve('/categories')}
        with open(postavke.put(tt['ekipe_mapa']), encoding='utf-8') as f:
            mapa = json.load(f)
        klubovi = Klubovi(cats, tt['main'], mapa)
        with open(postavke.put(cfg['unos']['grbovi_json']), encoding='utf-8') as f:
            dob_grbovi = json.load(f)
        ek = Ekipe(px, [v for v in cats.values() if v.get('type') == 'main'], cfg['thumbs'].get('zenski_prefiksi', []), print,
                   ucitaj_zamjene(postavke.put(cfg['thumbs']['zamjene_grbova'])))
        teams = {}
        for t in px.sve('/teams'):
            teams.setdefault(fullkey(atributi(t).get('name')), t['id'])
        raspored = ucitaj_raspored(px, cfg, posao, c, kamera)

        def tim(t, k):
            """ID ekipe: iz rasporeda, pa po imenu, zamjenskom imenu i imenu klupske potkategorije."""
            klub = klubovi.nadji(t[k]) if t['tt'] else None
            imena = [t[k], klubovi.mapa.get(fullkey(t[k])) if t['tt'] else None, cats[klub]['name'] if klub else None]
            return t.get(k + 'Id') or next((teams[fullkey(x)] for x in imena if x and fullkey(x) in teams), None)

        def grb(t, k):
            v = None if t['tt'] else dob_grbovi.get(t[k])
            if v:
                return v if v.startswith('http') else postavke.put(os.path.join('docs/grbovi_hd', os.path.basename(v)))
            v, _ = zamjena_logo(t[k], ek.zamjene, ek.idx())   # ručno odabran grb ide prije onog iz Teams (npr. NK ILOVAC u Teams ima fotografiju)
            if v:
                return v
            e = ek.by_id(tim(t, k)) or {}
            klub = klubovi.nadji(t[k]) if t['tt'] else None
            ime_lige = cats.get(tt['main'] if t['tt'] else dob['main'], {}).get('name') or ''
            return find_url(e.get('images') or e.get('logo')) or ek.logo_for(t[k], None, ime_lige, None) or (cat_logo(cats[klub]) if klub else None)

        def slika(t, out):
            """Nacrta thumbnail. Vrati None ako je u redu, inače zašto ga nema."""
            l1, l2 = grb(t, 'home'), grb(t, 'away')
            fali = [t[k] for k, l in (('home', l1), ('away', l2)) if not G.safe_logo(l)]
            if fali:
                return 'nema grba: ' + ', '.join(fali)
            ev = dict(team1=t['home'], team2=t['away'], logo1=l1, logo2=l2, start=t['od'])
            if t['tt']:
                m, god = cats.get(tt['main'], {}), t['grupa'].replace('TIKA TAKA', '').strip()
                g = G.napravi(dict(ev, main=G.clean(m.get('name')), label='GODIŠTE ' + god if god else '', logo_kategorije=cat_logo(m)), out, cfg)
            else:
                g = dobermann_slika.napravi(dict(ev, skupina=t['grupa']), out, cfg)
            los = G.u_zoni(g, cfg.get('zona_datuma') or G.ZONA)
            return 'u zoni datuma je ' + ', '.join(los) if los else None

        # ---------- vezanje ----------
        veze = collections.defaultdict(list)
        for a, sto in posao:
            st, kr = vrijeme(a['startDateTime']), vrijeme(a['endDateTime'])
            min_, moji = (kr - st).total_seconds() / 60, [t for t in raspored if t['tt'] == (a['clubId'] == tt['klub'])]
            traje = trajanje(a) / 60
            if traje < c['najkrace_min']:
                star = dnevnik.sada() - vrijeme(a.get('createdAt') or a['startDateTime']) > dt.timedelta(hours=c['ceka_video_h'])
                if star:
                    problem(a, f'nema videa ni nakon {c["ceka_video_h"]} h' if not traje else f'video traje samo {traje:.0f} min')
                else:
                    L.append(f"- ČEKA video: {a['id']} {a.get('name')}")
                continue
            if min_ > c['najdulje_min']['tt' if a['clubId'] == tt['klub'] else 'dob']:
                problem(a, f'traje {min_:.0f} min, dulje od jedne tekme')
                continue
            t, kako = povezi(dict(od=st, naziv=a.get('name'), kamera=kamera(a)), moji, c)
            if t is None:
                problem(a, kako)
                continue
            pol = dijelovi(a.get('name'))[3]
            ime = (t.get('name') or (f"{t['grupa']} · {t['home']} vs {t['away']}" if not t['tt'] else
                                     f"TIKA TAKA · {t['grupa'].replace('TIKA TAKA', '').strip()} · {t['home']} vs {t['away']}")) + (f' ({pol}. poluvrijeme)' if pol else '')
            veze[ime, t['start']].append((traje, a, sto, t, kako))

        # ---------- upis ----------
        for (ime, start), grupa in veze.items():
            grupa.sort(key=lambda x: -x[0])
            postoji = next((b for b in svi if sredjen(b) and re.sub(r'\s+', ' ', b.get('name') or '') == re.sub(r'\s+', ' ', ime)
                            and abs((vrijeme(b['startDateTime']) - vrijeme(start)).total_seconds()) < 45 * 60), None)
            for i, (traje, a, sto, t, kako) in enumerate(grupa):
                if sto == 'sve' and (postoji or i):
                    problem(a, f"kopija: tekmu \"{ime}\" već ima {(postoji or grupa[0][1])['id']}")
                    continue
                try:
                    g = sredi(px, dn, cfg, a, sto, t, ime, kako, traje, main_od, klubovi, tim, slika, sredjen, problem, L)
                    greska |= g
                    uradjeno += not g and a['id'] not in problemi
                except Exception as x:
                    traceback.print_exc()
                    greska = True
                    L.append(f"- GREŠKA {a['id']} {a.get('name')}: {x}")

    # ---------- izvještaj ----------
    put = dn.put('uploadi_problemi.json')
    try:
        with open(put, encoding='utf-8') as f:
            stari = json.load(f)
    except (OSError, ValueError):
        stari = {}
    novi = [i for i in problemi if i not in stari]
    if px.mode == 'apply' and not samo and stari != problemi:
        with open(put, 'w', encoding='utf-8') as f:
            json.dump(problemi, f, ensure_ascii=False, indent=1)
    dn.izvjestaj([f'# uploadi ({px.mode})', '', f"Nesređenih uploada: {len(posao)}, riješeno {uradjeno}, treba pogledati {len(problemi)} (novih {len(novi)}).", '']
                 + L + ['', f'## Treba pogledati ({len(problemi)})'] + ['- ' + ('NOVO ' if i in novi else '') + x for i, x in problemi.items()])
    return 1 if greska or novi else 0


def ucitaj_raspored(px, cfg, posao, c, kamera):
    """Tekme iz rasporeda oko uploada, s kamerom dugog livea iz eventId (robot.json kad event nije dostupan)."""
    with open(postavke.put(cfg['ekipe_live']['raspored_json']), encoding='utf-8') as f:
        sve = json.load(f)
    with open(postavke.put(cfg['ekipe_live']['robot_json']), encoding='utf-8') as f:
        rucno = {e['id']: e.get('kamera') or '' for e in json.load(f).get('events') or []}
    vremena, kamere, out = [vrijeme(a['startDateTime']) for a, _ in posao], {}, []
    for t in sve:
        t = dict(t, od=vrijeme(t['start']), tt='TIKA' in t['group'], grupa=t['group'])
        if not any(abs((t['od'] - v).total_seconds()) <= c['naziv_min'] * 60 for v in vremena):
            continue
        for k in ('home', 'away'):
            t[k] = re.sub(r'\s+', ' ', t[k]).strip()
        eid = t.get('eventId')
        if eid and eid not in kamere:
            a, _ = px.event(eid)
            kamere[eid] = kamera(a or {}) or rucno.get(eid, '')
        t['kamera'] = kamere.get(eid, '')
        out.append(t)
    return out


def sredi(px, dn, cfg, a, sto, t, ime, kako, traje, main_od, klubovi, tim, slika, sredjen, problem, L):
    """Upiše jedan upload. Vrati je li bilo greške."""
    dob, eid, main = cfg['dobermann'], a['id'], main_od[a['clubId']]
    napomene = []
    if t['tt']:
        nadjeni = {k: klubovi.nadji(t[k]) for k in ('home', 'away')}
        sub = list(dict.fromkeys(x for x in nadjeni.values() if x))
        napomene += [f'nema kluba na stranici za {t[k]}' for k, x in nadjeni.items() if not x]
    else:
        sub = [dob['sezona'], dob['skupine'][t['grupa']]] if t['grupa'] in dob['skupine'] else []
    if not sub:
        problem(a, f"\"{ime}\": " + ('; '.join(napomene) or f"nepoznata skupina {t['grupa']}"))
        return False
    placa = 'premium' if t['tt'] else naplata(t['od'], dob['premium_od'])
    if sto == 'sve' and a.get('vodCommerceType') != placa:
        problem(a, f"\"{ime}\": naplata je {a.get('vodCommerceType')}, a treba {placa}; ne objavljujem dok se to ne riješi")
        return False
    id1, id2, gi = tim(t, 'home'), tim(t, 'away'), a.get('gameInfo') or {}
    if not (id1 and id2):
        napomene.append('nema u Teams: ' + ', '.join(t[k] for k, x in (('home', id1), ('away', id2)) if not x))
        if sto == 'sve' and 'naziv u appu' in kako:
            problem(a, f"\"{ime}\": na uploadu su krive ekipe, a prave ne postoje u Teams")
            return False

    def uvjet(x):
        if x.get('status') != 'vod' or x.get('isTest'):
            return f"status {x.get('status')}, isTest {x.get('isTest')}"
        return 'u međuvremenu je sređen' if sto == 'sve' and sredjen(x) else None

    rez, greska = [], False
    if sto == 'sve' and id1 and id2:
        rez, greska, nema = izvrsi(px, eid, [('ekipe', {'gameInfo': {'team1Id': id1, 'team2Id': id2}},
                                              (gi.get('team1Id'), gi.get('team2Id')) == (id1, id2))], uvjet)
        if nema:
            L.append(f'- GREŠKA {eid}: event više ne postoji')
            return True
    with tempfile.TemporaryDirectory() as tmp:
        mapa = tmp if px.mode == 'apply' else dn.put('uploadi_pregled')
        os.makedirs(mapa, exist_ok=True)
        out = os.path.join(mapa, eid + '.jpg')
        zasto = slika(t, out)
        if zasto:
            napomene.append('bez thumbnaila, ' + zasto)
        else:
            tekst, g = postavi_thumb(px, eid, out, uvjet)
            rez.append(tekst)
            greska |= g
            if tekst.endswith('OK'):   # robot thumbs čita ovaj popis, da našu sliku ne zamijeni opet
                with open(dn.put('uploadi_thumbs.jsonl'), 'a', encoding='utf-8') as f:
                    f.write(json.dumps({'tip': 'rezultat', 'id': eid, 'provjera': 'OK'}) + '\n')
    if sto == 'sve':
        r, g, _ = izvrsi(px, eid, [('naziv i kategorija', {'name': ime, 'categories': kategorije(a.get('categories'), main, sub)}, False)], uvjet)
        rez, greska = rez + r, greska | g
    L.append(f"- {eid} \"{a.get('name')}\" ({traje:.0f} min) -> {ime} [{kako}]: " + '; '.join(rez + napomene))
    if napomene and sto == 'sve' and any('kluba na stranici' in x for x in napomene):
        problem(a, f"sređeno kao \"{ime}\", ali " + '; '.join(napomene))
    return greska
