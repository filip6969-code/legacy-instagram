"""Čuvar livea i dnevnik kvarova. NIKAD ne piše u Pixellot (samo GET).

  python -m legacy_auto cuvar                              jedan prolaz
  python -m legacy_auto cuvar --petlja 360                 vrti se 360 min, svakih cuvar.petlja_s
  python -m legacy_auto cuvar --sada 2026-11-28T12:45:00Z  proba s lažnim satom (ništa se ne zapisuje ni ne šalje)

Izvori: admin API (ako login prođe) i javni popis. Vlastiti fajlovi u mapi dnevnika: stanje između prolaza
(cuvar.stanje) i dnevnik kvarova (cuvar.dnevnik, jsonl, samo se dopisuje: dokaz za Pixellot support).
Obavijest na mobitel: okolina CUVAR_NTFY_URL (tajna), samo u apply načinu, samo za nove kvarove i oporavke.
"""
import argparse, datetime as dt, json, os, shutil, statistics, subprocess, traceback, urllib.request, zoneinfo

from .. import dnevnik, javni
from ..pixellot import atributi

UTC = dt.timezone.utc
TZ = zoneinfo.ZoneInfo('Europe/Zagreb')
NIJE, INIT, NESTAO, SLIKA = 'nije krenuo', 'zapeo na initializing', 'nestao usred prijenosa', 'slika crna ili prazna'
VRATIO, KRAJ = 'vratio se', 'kraj u kvaru'
AKTIVNI = ('upcoming', 'initializing', 'live')
POLJA = ('naziv', 'start', 'kraj', 'kamera', 'serijski', 'firmware', 'javni_status', 'admin_status')
KADAR = 320 * 180


def vr(s):
    """ISO tekst (i sa Z) u datetime UTC, ili None."""
    try:
        d = dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def iso(d):
    return d.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def hm(s):
    d = vr(s)
    return d.astimezone(TZ).strftime('%H:%M') if d else '?'


def minuta(od, do):
    return round((do - od).total_seconds() / 60)


# ---------- čista logika ----------
def ocijeni(ocekivani, javno_live, sada, stanje, cfg):
    """Jedan prolaz bez mreže.
    ocekivani: {id: event} viđeni u ovom prolazu (polja iz POLJA, uz to test, slika, nepoznato),
    javno_live: skup id-eva koji su javno uživo, stanje: {id: event + uzivo, bio_uzivo, kvar, od} iz prošlog prolaza.
    Vrati (zapisi za dnevnik kvarova, novo stanje). Isti kvar se za isti event zapisuje jednom."""
    c = cfg.get('cuvar') or {}
    kasni = dt.timedelta(minutes=c.get('kasni_min', 5))
    zapisi, novo = [], {}

    def zapis(eid, e, simptom, napomena, **jos):
        zapisi.append(dict({'t': iso(sada), 'simptom': simptom, 'event_id': eid}, **{k: e.get(k) for k in POLJA},
                           napomena=napomena, **jos))

    for eid in {**stanje, **ocekivani}:
        st = stanje.get(eid) or {}
        # event kojeg u ovom prolazu nema na popisu: statusi se ne prepisuju iz prošlog prolaza
        e = dict(st, **(ocekivani.get(eid) or {'admin_status': None, 'javni_status': None}))
        start, kraj = vr(e.get('start')), vr(e.get('kraj'))
        if e.get('test') or not start:
            continue
        uzivo = e.get('admin_status') == 'live' or eid in javno_live
        kvar, od = st.get('kvar'), st.get('od')
        # javni popis nema planirani kraj: nakon bez_kraja_min od starta event se više ne prati
        kraj_ef = kraj or start + dt.timedelta(minutes=c.get('bez_kraja_min', 120))
        if sada >= kraj_ef and not uzivo:
            if kvar:
                n = minuta(vr(od), kraj_ef)
                zapis(eid, e, KRAJ, f'{kvar}: ispad {n} min, do planiranog kraja', ispad_min=n)
            continue
        if e.get('nepoznato'):  # ovaj prolaz ga ne može vidjeti (npr. pao login): stanje ostaje kakvo je bilo
            novo[eid] = st
            continue
        na_popisu = '' if eid in ocekivani else 'nema ga na popisu'
        simptom, napomena = None, na_popisu
        if uzivo:
            if e.get('slika') == 'crna' or (e.get('slika') is None and kvar == SLIKA):
                simptom, napomena = SLIKA, e.get('slika_opis') or ''
        elif st.get('bio_uzivo'):
            if kraj and kraj - sada > dt.timedelta(minutes=2):
                simptom = NESTAO
                napomena = ', '.join(x for x in (f'do planiranog kraja još {minuta(sada, kraj)} min', na_popisu) if x)
            else:
                simptom = kvar  # zadnje 2 min ili kraj nije poznat: novi kvar se ne otvara, otvoreni ostaje
        elif sada >= start + kasni:
            simptom = INIT if e.get('admin_status') == 'initializing' else NIJE
            napomena = ', '.join(x for x in (f'kasni {minuta(start, sada)} min', na_popisu) if x)
        n_st = dict({k: e.get(k) for k in POLJA}, uzivo=uzivo, bio_uzivo=uzivo or bool(st.get('bio_uzivo')), kvar=kvar, od=od)
        if simptom and simptom != kvar:
            zapis(eid, e, simptom, napomena)
            n_st.update(kvar=simptom, od=od if kvar else iso(sada))  # ispad se mjeri od prvog kvara
        elif kvar and not simptom:
            n = minuta(vr(od), sada)
            zapis(eid, e, VRATIO, f'{kvar}: ispad {n} min', ispad_min=n)
            n_st.update(kvar=None, od=None)
        novo[eid] = n_st
    return zapisi, novo


def analiza_kadra(b, cfg):
    """(crno ili prazno, opis) za jedan sivi kadar 320x180."""
    c = cfg.get('cuvar') or {}
    b = b[:KADAR]
    sr, dev = statistics.fmean(b), statistics.pstdev(b)
    tamnih = sum(1 for x in b if x < c.get('slika_tamno_ispod', 18)) / len(b)
    crno = ((sr < c.get('slika_srednja_ispod', 14) and dev < c.get('slika_dev_ispod', 8))
            or dev < c.get('slika_dev_min', 4) or tamnih > c.get('slika_udio_tamnih', 0.94))
    return crno, f'srednja {sr:.0f}, devijacija {dev:.1f}, tamnih piksela {tamnih:.0%}'


def kamera(system, cfg):
    """(broj kamere, serijski, firmware) iz polja system eventa i cfg['kamere']."""
    s = system if isinstance(system, dict) else {'id': system}
    ser, sid = s.get('name'), s.get('id')
    for broj, k in (cfg.get('kamere') or {}).items():
        if (ser and k.get('serijski') == ser) or (sid and k.get('system_id') == sid):
            return broj, k.get('serijski'), k.get('firmware')
    # nepoznata kamera: broj su zadnje dvije znamenke serijskog (docs/predaje/PREDAJA_chat_projekt.md)
    return (ser[-2:], ser, None) if isinstance(ser, str) and ser else (None, None, None)


def tekst_obavijesti(z):
    kam = f", kamera {z['kamera']}" if z.get('kamera') else ''
    glava, sto = {NIJE: ('LIVE NE IDE', f", trebao krenuti {hm(z.get('start'))}"),
                  INIT: ('LIVE ZAPEO NA INITIALIZING', f", trebao krenuti {hm(z.get('start'))}"),
                  NESTAO: ('LIVE PAO', f", planirani kraj {hm(z.get('kraj'))}"),
                  SLIKA: ('SLIKA CRNA ILI PRAZNA', ''),
                  VRATIO: ('LIVE OPET IDE', f", {z.get('napomena')}")}[z['simptom']]
    return f"{glava}: {z.get('naziv')}{kam}{sto}, sada {hm(z['t'])}"


# ---------- mreža i disk ----------
def posalji(tekst):
    """POST teksta na CUVAR_NTFY_URL (kao ntfy.sh). None ako varijable nema. Adresa je tajna: ne ide ni u log ni u grešku."""
    url = os.environ.get('CUVAR_NTFY_URL')
    if not url:
        return None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=tekst.encode('utf-8'), method='POST'), timeout=15) as r:
            return r.status < 300
    except (OSError, ValueError):
        return False


def kadar(url):
    """Jedan sivi kadar s HLS adrese, ili None. m3u8 vraća 200 i kad je slika "stream not available", zato treba kadar."""
    try:
        r = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-rw_timeout', '8000000', '-i', url, '-frames:v', '1',
                            '-vf', 'scale=320:180,format=gray', '-f', 'rawvideo', '-'], capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if len(r.stdout) >= KADAR else None


def iz_admina(a, cfg):
    broj, ser, fw = kamera(a.get('system'), cfg)
    return {'naziv': a.get('name'), 'start': a.get('startDateTime'), 'kraj': a.get('endDateTime'), 'admin_status': a.get('status'),
            'kamera': broj, 'serijski': ser, 'firmware': fw, 'test': bool(a.get('isTest'))}


def iz_javnog(e):
    # bez kraja i kamere: ako ih stanje zna iz ranijeg prolaza s loginom, ostaju
    d, g = javni.ekipe(e)
    s = javni.start(e)
    return {'naziv': f"{e.get('title') or ''} · {d} vs {g}".strip(' ·'), 'start': iso(s) if s else None,
            'admin_status': None, 'javni_status': e.get('status')}


def prikupi(px, cfg, stanje):
    """Vrati (ocekivani ili None ako nijedan izvor ne radi, javno_live, login, napomene)."""
    c = cfg.get('cuvar') or {}
    nap, jav, ocek, urls = [], {}, {}, {}
    javno_ok = login = True
    try:
        for status in ('upcoming', 'live'):
            for e in javni.eventi(status):
                jav[javni.admin_id(e) or 'j' + str(e.get('_id'))] = e
    except Exception as x:
        javno_ok = False
        nap.append(f'Javni popis nije dohvaćen ({type(x).__name__}).')
    try:
        # ne znamo prima li API popis statusa odvojen zarezom: najnovijih N bez filtera, filtrira se ovdje
        redovi = px.eventi(najvise=c.get('pregledaj', 300))
    except (RuntimeError, OSError) as x:
        login = False
        nap.append(f"Bez admin API-ja, gleda se samo javni popis ({str(x).rstrip('.')}).")
    if not login and not javno_ok:
        return None, set(), False, nap
    if login:
        for r in redovi:
            a = atributi(r)
            if a.get('status') in AKTIVNI or r['id'] in stanje:
                ocek[r['id']] = iz_admina(a, cfg)
                u = a.get('urls') if isinstance(a.get('urls'), dict) else {}
                urls[r['id']] = u.get('hd') or u.get('pano')
        for eid in stanje:  # praćeni event koji nije među najnovijih N
            if eid not in ocek and not eid.startswith('j'):
                a, s = px.event(eid)
                ocek[eid] = iz_admina(a, cfg) if a else {'test': True} if s == 404 else {'nepoznato': True}
        ff = shutil.which('ffmpeg')
        for eid, e in ocek.items():
            e['javni_status'] = (jav.get(eid) or {}).get('status')
            if e.get('admin_status') == 'live' and not e.get('test'):
                b = kadar(urls[eid]) if ff and urls.get(eid) else None
                if b:
                    crno, e['slika_opis'] = analiza_kadra(b, cfg)
                    e['slika'] = 'crna' if crno else 'ok'
                else:
                    e['slika_opis'] = 'slika nije provjerena' + ('' if ff else ' (nema ffmpeg-a)')
    else:
        ocek = {k: iz_javnog(e) for k, e in jav.items()}
        for eid, st in stanje.items():
            if eid not in ocek and st.get('admin_status'):  # zadnji put viđen u adminu, javno se ne može povezati
                ocek[eid] = {'nepoznato': True}
    return ocek, {k for k, e in jav.items() if e.get('status') == 'live'}, login, nap


def prolaz(px, dn, cfg, sada=None, proba=False, tiho=False):
    """Jedan prolaz: prikupi, ocijeni, zapiši stanje i dnevnik, u apply pošalji obavijesti. Vrati 0 ili 1."""
    c = cfg.get('cuvar') or {}
    sada = sada or dnevnik.sada()
    put_stanja, put_dnevnika = dn.put(c.get('stanje', 'cuvar_stanje.json')), dn.put(c.get('dnevnik', 'kvarovi.jsonl'))
    glava = f"## Čuvar livea ({px.mode}), {sada.astimezone(TZ):%d.%m.%Y. %H:%M}"
    nap, stanje = [], {}
    if os.path.exists(put_stanja):
        try:
            with open(put_stanja, encoding='utf-8') as f:
                stanje = json.load(f)['eventi']
        except (ValueError, KeyError, TypeError):
            nap.append('Stanje iz prošlog prolaza nije čitljivo, kreće se ispočetka.')
    ocek, javno_live, login, nap2 = prikupi(px, cfg, stanje)
    nap += nap2
    if ocek is None:
        dn.izvjestaj([glava, '', 'GREŠKA: ni admin ni javni popis nisu dostupni, ovaj prolaz nije ništa provjerio.', *nap])
        return 1
    if login:  # admin popis pokriva sve: zapisi pod javnim ID-em iz prolaza bez logina više se ne prate
        stanje = {k: v for k, v in stanje.items() if not k.startswith('j')}
    zapisi, novo = ocijeni(ocek, javno_live, sada, stanje, cfg)

    if proba:
        nap.append('Proba (--sada): stanje i dnevnik kvarova nisu zapisani, obavijesti nisu poslane.')
    else:
        if zapisi:  # dnevnik prije stanja: ako prolaz ovdje pukne, kvar se zapiše dvaput, a ne nijednom
            with open(put_dnevnika, 'a', encoding='utf-8') as f:
                f.write(''.join(json.dumps(z, ensure_ascii=False) + '\n' for z in zapisi))
                f.flush()
                os.fsync(f.fileno())
        with open(put_stanja + '.tmp', 'w', encoding='utf-8') as f:
            json.dump({'t': iso(sada), 'eventi': novo}, f, ensure_ascii=False, indent=1)
        os.replace(put_stanja + '.tmp', put_stanja)
        for z in zapisi:
            if z['simptom'] == KRAJ:
                continue
            tekst = tekst_obavijesti(z)
            if px.mode != 'apply':
                dn.plan({'opis': 'obavijest (dry: nije poslana)', 'tekst': tekst})
                continue
            r = posalji(tekst)
            if not r:
                nap.append('CUVAR_NTFY_URL nije postavljen: obavijest nije poslana, kvar je samo u dnevniku.' if r is None
                           else f'Obavijest nije prošla: {tekst}')

    uzivo = [e for e in novo.values() if e.get('uzivo')]
    otvoreni = [e for e in novo.values() if e.get('kvar')]
    kratko = (f"Izvor: {'admin i javni popis' if login else 'samo javni popis'}. Prati se {len(novo)} evenata, "
              f"uživo {len(uzivo)}, otvorenih kvarova {len(otvoreni)}, novih zapisa {len(zapisi)}.")
    if tiho and not zapisi and not nap:
        print(f'{glava[3:]}: {kratko}', flush=True)
        return 0
    L = [glava, '', kratko, *dict.fromkeys(nap)]
    if zapisi:
        L += ['', '### Novi zapisi u dnevniku kvarova', '',
              '| vrijeme | simptom | event | start | kraj | kamera | firmware | admin | javno | napomena |', '|---|---|---|---|---|---|---|---|---|---|']
        L += [f"| {hm(z['t'])} | {z['simptom']} | {z.get('naziv')} ({z['event_id']}) | {hm(z.get('start'))} | {hm(z.get('kraj'))} | "
              f"{z.get('kamera') or '?'} | {z.get('firmware') or '?'} | {z.get('admin_status') or '?'} | {z.get('javni_status') or '?'} | {z.get('napomena')} |"
              for z in zapisi]
    if uzivo or otvoreni:
        L += ['', '### Uživo i otvoreni kvarovi', '']
        L += [f"- {e.get('naziv')}, kamera {e.get('kamera') or '?'}: " + (f"KVAR {e['kvar']} od {hm(e.get('od'))}" if e.get('kvar') else 'uživo')
              + (f" ({ocek[eid]['slika_opis']})" if (ocek.get(eid) or {}).get('slika_opis') else '')
              for eid, e in novo.items() if e.get('uzivo') or e.get('kvar')]
    iduci = sorted((e for e in novo.values() if vr(e.get('start')) > sada), key=lambda e: vr(e['start']))
    if iduci:
        L += ['', f'### Idući ({len(iduci)}, prikazano najviše 5)', '']
        L += [f"- {vr(e['start']).astimezone(TZ):%d.%m. %H:%M} {e.get('naziv')}, kamera {e.get('kamera') or '?'}" for e in iduci[:5]]
    dn.izvjestaj(L)
    return 0


def pokreni(px, dn, cfg, argv):
    ap = argparse.ArgumentParser(prog='python -m legacy_auto cuvar')
    ap.add_argument('--petlja', type=float, default=0, metavar='MIN', help='vrti se MIN minuta')
    ap.add_argument('--sada', metavar='ISO', help='proba s lažnim satom, ništa se ne zapisuje')
    a = ap.parse_args(argv)
    if a.sada:
        sada = vr(a.sada)
        if not sada:
            print(f'--sada nije ISO vrijeme: {a.sada}')
            return 1
        return prolaz(px, dn, cfg, sada, proba=True)
    pauza = (cfg.get('cuvar') or {}).get('petlja_s', 180)
    n = int(a.petlja * 60 // pauza) + 1
    kod = 0
    for i in range(n):
        if i:
            px.cekaj(pauza)
        try:
            kod |= prolaz(px, dn, cfg, tiho=0 < i < n - 1)
        except Exception:  # jedan loš prolaz ne smije ugasiti čuvara usred prijenosa
            traceback.print_exc()
            kod = 1
    return kod
