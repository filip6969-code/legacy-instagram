"""Rez svih tekmi jednog dana iz dugih liveova (Dobermann + Tika Taka), jedan run, jedno odobrenje.

  python cut/rez_dan.py --dan 2026-12-12 [--mode dry|apply] [--samo kljuc,kljuc] [--paralelno 4]

Za svaku tekmu iz robot/raspored.json tog dana:
  - nađe dugi live na istoj kameri koji je pokriva (stvarno vrijeme snimke = media sequence * 6 s od 2020-01-01,
    minus 18 s; provjereno 12.12. usporedbom kadrova s uploadom s kamere, Ponikve -22 s, Trešnjevka T2 -15 s),
  - rez = [početak - 3 min, početak + slot + 3 min] (slot = do iduće tekme na istoj kameri; Dobermann 35 min),
  - Tika Taka: ako postoji upload s kamere s videom (Control app), ne reže se nego se upload sredi
    (naziv, ekipe iz Teams, klupske potkategorije, thumbnail); prazne kopije uploada idu isTest (ništa se ne briše),
  - inače: ffmpeg iz cloud HLS-a -> multipart upload -> novi VOD event (klub, kamera, ekipe, kategorije, premium)
    -> thumbnail (Dobermann: docs/thumbs/rez-<dan>/<kljuc>.jpg, Tika Taka: grb vs grb kao robot thumbs).
cut/uploadi_mapa.json {"GGGG-MM-DD": [{naziv, pocetak, start, home, away[, sufiks]}]} ručno veže upload (naziv i početak u adminu)
za red rasporeda (start, home, away), za obje lige.
Za taj dan vrijedi samo mapa: uploadi se sređuju bez nagađanja i ništa se ne skriva (isTest se ne dira).
--samo-uploadi: bez rezanja iz clouda. Ekipa bez ID-a traži se po imenu u Teams; ako je nema, upiše se samo naziv.
Dry (zadano) ništa ne šalje: Pixellot klijent odbija sve osim GET-a. Izlaz u /tmp/out (plan, pregled thumbova, log).
"""
import argparse, concurrent.futures as cf, datetime as dt, json, os, re, subprocess, sys, threading, traceback, unicodedata, urllib.request, urllib.parse, uuid, zoneinfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault('LEGACY_OUT', '/tmp/out')
from legacy_auto import postavke, dnevnik
from legacy_auto.pixellot import Pixellot, atributi, thumb_sjeo
from legacy_auto.roboti import thumb_slika as G
from legacy_auto.roboti.thumbs import Ekipe, cat_logo, find_url, fullkey, ucitaj_zamjene

UTC = dt.timezone.utc
ZG = zoneinfo.ZoneInfo('Europe/Zagreb')
T0 = dt.datetime(2020, 1, 1, tzinfo=UTC)
SEQ_POMAK = -18          # s, vidi gore
RUB = 3 * 60             # ±3 min (Filip 10.12.)
DOB_CLUB, TT_CLUB = '6b012effa0008c882924d9cd', '6b1aebf7b1241644304e4e5a'
DOB_MAIN, DOB_SEZONA = '6b012f9b6b9d6b74e643af15', '6b012f6c94c8de7d4e3a1eb5'
TT_MAIN, TT_PAKET = '6b1aeb1fb1241644304e4696', '6b1c438aff2a76609ff53760'
OUT = os.environ['LEGACY_OUT']
os.makedirs(OUT, exist_ok=True)
LOCK = threading.Lock()


def iso(t):
    return t.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%S.000Z')


def t_(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))


def lok(t):
    return t.astimezone(ZG).strftime('%H:%M')


def norm(s):
    s = unicodedata.normalize('NFKD', (s or '').upper())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'[^A-Z0-9]+', ' ', s).strip()


def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as r:
        return r.read().decode(errors='replace')


def hls_info(a):
    """Cloud HLS (najbolja varijanta): url, prvi seq, trajanje. Upload s kamere: url i trajanje, bez seq."""
    urls = a.get('urls') or {}
    h = urls.get('hd') if isinstance(urls.get('hd'), str) else None
    if not h:
        return None
    try:
        m = get(h)
        if '#EXT-X-STREAM-INF' in m:
            var = [l for l in m.splitlines() if l and not l.startswith('#')]
            h = urllib.parse.urljoin(h, var[-1]); m = get(h)
        inf = [float(x) for x in re.findall(r'#EXTINF:([\d.]+)', m)]
        if not inf:
            return None
        seq = int(re.search(r'MEDIA-SEQUENCE:(\d+)', m).group(1)) if 'MEDIA-SEQUENCE' in m else None
        return {'url': h, 'seq': seq, 'dur': sum(inf), 'cloud': '/cloud_hls/' in h}
    except Exception as x:
        return {'err': str(x)[:100]}


def trajanje(f):
    """Trajanje mp4-a u sekundama, 0 ako je isječak prazan."""
    o = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', f], capture_output=True, text=True).stdout
    return float((json.loads(o or '{}').get('format') or {}).get('duration') or 0)


def izrezi(hls, ss, dur, tmp):
    """Isječak iz HLS-a bez rekodiranja; vraća trajanje. Kad je kamera usred snimke pala, vremena u snimci kreću
    ispočetka i ffmpeg -ss ne nađe ništa: tad se segmenti biraju po zbroju trajanja iz popisa."""
    izlaz = ['-c', 'copy', '-bsf:a', 'aac_adtstoasc', '-movflags', '+faststart', tmp]
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(ss), '-i', hls, '-t', str(dur), *izlaz], check=True, timeout=3000)
    real = trajanje(tmp)
    if real >= 0.8 * dur:
        return real
    print(f'izrezi: -ss dao {real:.0f} od {dur} s, biram segmente', flush=True)
    # dok je kamera bila ugašena snimka ne teče, pa je sve nakon pada ranije nego po satu: 2 min zalihe da ne fali početak
    ss, dur = max(0, ss - 120), dur + min(ss, 120)
    glava, red, tagovi, t, uzeto = [], [], [], 0.0, 0.0
    for l in get(hls).splitlines():
        if l.startswith(('#EXTM3U', '#EXT-X-VERSION', '#EXT-X-TARGETDURATION')):
            glava.append(l)
        elif l.startswith('#EXT-X-MAP') or l.startswith('#EXT-X-KEY'):
            red.append(re.sub(r'URI="([^"]+)"', lambda m: f'URI="{urllib.parse.urljoin(hls, m.group(1))}"', l))
        elif l.startswith(('#EXTINF', '#EXT-X-DISCONTINUITY', '#EXT-X-BYTERANGE')) and not l.startswith('#EXT-X-DISCONTINUITY-SEQUENCE'):
            tagovi.append(l)
        elif l and not l.startswith('#'):
            d = next((float(re.search(r'[\d.]+', x[8:]).group()) for x in tagovi if x.startswith('#EXTINF')), 0)
            if t + d > ss and t < ss + dur:
                red += tagovi + [urllib.parse.urljoin(hls, l)]
                uzeto += d
            t += d
            tagovi = []
    pop = tmp + '.m3u8'
    with open(pop, 'w') as f:
        f.write('\n'.join(glava + red + ['#EXT-X-ENDLIST']) + '\n')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-protocol_whitelist', 'file,http,https,tcp,tls,crypto', '-i', pop, *izlaz], check=True, timeout=3000)
    real = trajanje(tmp)
    if abs(real - uzeto) > 30:
        raise RuntimeError(f'segmenti traju {uzeto:.0f} s, isječak {real:.0f} s')
    return real


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dan', required=True)
    ap.add_argument('--mode', default='dry', choices=['dry', 'apply'])
    ap.add_argument('--samo', default='')
    ap.add_argument('--samo-uploadi', action='store_true')
    ap.add_argument('--paralelno', type=int, default=4)
    arg = ap.parse_args()
    if arg.mode == 'apply' and os.environ.get('LEGACY_SAMO_DRY') == '1':
        sys.exit('samo dry')
    dn = dnevnik.Dnevnik('rez_dan', arg.mode, OUT)
    px = Pixellot(arg.mode, dn)
    cfg = postavke.ucitaj()
    samo = {x for x in arg.samo.split(',') if x}
    D = arg.dan

    # ---------- podaci ----------
    evs = []
    for e in px.sve('/events?sort=-createdAt', 1500):
        a = atributi(e); a['id'] = e['id']
        if (a.get('startDateTime') or '').startswith(D) and a.get('status') != 'deleted':
            evs.append(a)
    byid = {a['id']: a for a in evs}
    cats = {c['id']: atributi(c) for c in px.sve('/categories')}
    # klupske potkategorije = vidljive potkategorije glavne TT kategorije (paket od 13.12. ima access.main, ne popis)
    tt_subs = [cid for cid, c in cats.items() if TT_MAIN in (c.get('relations') or {}) and not c.get('isHidden')
               and 'CIJELI' not in (c.get('name') or '').upper()]
    print('TT klupskih potkategorija:', len(tt_subs), flush=True)
    tt_sub_po_imenu = {norm(cats[x]['name']): x for x in tt_subs if x in cats}
    mapa = json.load(open(os.path.join(ROOT, 'cut', 'tikataka_ekipe_mapa.json'), encoding='utf-8'))
    mapa = {norm(k): v for k, v in mapa.items()}
    GROUPS = dict(re.findall(r"'(\d{4} [AB]\d?)': '([0-9a-f]{24})'", open(os.path.join(ROOT, 'robot', 'robot.py'), encoding='utf-8').read()))

    duge = {}
    for a in evs:
        if a.get('streamType') == 'zixi' and a.get('status') == 'vod' and a.get('clubId') in (DOB_CLUB, TT_CLUB):
            h = hls_info(a)
            if h and h.get('seq'):
                st = T0 + dt.timedelta(seconds=h['seq'] * 6 + SEQ_POMAK)
                duge[a['id']] = dict(a=a, hls=h['url'], od=st, do=st + dt.timedelta(seconds=h['dur']),
                                     sys=(a.get('system') or {}).get('id'), cam=(a.get('system') or {}).get('name', '')[-2:])
    uploadi = []
    for a in evs:
        if a.get('clubId') == TT_CLUB and a.get('streamType') == 'vod' and not (a.get('name') or '').startswith('TIKA TAKA') \
                and not a.get('mp4FileInfo') and not a.get('isTest'):
            h = hls_info(a) if a.get('urls') else None
            uploadi.append(dict(a=a, video=bool(h and h.get('dur')), dur=(h or {}).get('dur', 0), hls=(h or {}).get('url'),
                                od=t_(a['startDateTime']), do=t_(a['endDateTime']), sys=(a.get('system') or {}).get('id')))
    print('DUGI', len(duge), 'UPLOADI', len(uploadi), flush=True)

    tekme = [t for t in json.load(open(os.path.join(ROOT, 'robot', 'raspored.json'), encoding='utf-8')) if t['start'].startswith(D)]
    for t in tekme:
        for k in ('home', 'away'):
            t[k] = re.sub(r'\s+', ' ', t[k]).strip()
    # kamera tekme = kamera dugog eventa iz rasporeda (robot.json ID može biti star, pokrivanje se traži po kameri)
    for t in tekme:
        ev = byid.get(t.get('eventId')) or {}
        t['sys'] = (ev.get('system') or {}).get('id')
        t['cam'] = ((ev.get('system') or {}).get('name') or '')[-2:]
        t['tt'] = 'TIKA' in t['group']
        t['od'] = t_(t['start'])
    # kamere koje se taj dan ne diraju (cut/izuzmi.json {"GGGG-MM-DD": ["63", ...]}): ni rez ni uploadi
    izf = os.path.join(ROOT, 'cut', 'izuzmi.json')
    izuzmi = set((json.load(open(izf, encoding='utf-8')) if os.path.exists(izf) else {}).get(D, []))
    if izuzmi:
        van = [t for t in tekme if t['cam'] in izuzmi]
        print('IZUZETE KAMERE', sorted(izuzmi), '-> preskačem', len(van), 'tekmi:', ', '.join(f"{t['start'][11:16]}Z {t['home']} vs {t['away']}" for t in van), flush=True)
        tekme = [t for t in tekme if t['cam'] not in izuzmi]
    for t in tekme:
        isti = sorted(x['od'] for x in tekme if x['sys'] == t['sys'] and x['od'] > t['od'])
        if not t['tt']:
            slot = 35
        else:
            razlike = sorted({int((b['od'] - a['od']).total_seconds() // 60) for a in tekme for b in tekme
                              if a['sys'] == t['sys'] == b['sys'] and b['od'] > a['od']})
            tipicno = min([r for r in razlike if r >= 30] or [45])
            slot = int((isti[0] - t['od']).total_seconds() // 60) if isti and (isti[0] - t['od']).total_seconds() <= 90 * 60 else tipicno
        t['slot'] = slot
        t['w0'] = t['od'] - dt.timedelta(seconds=RUB)
        t['w1'] = t['od'] + dt.timedelta(minutes=slot, seconds=RUB)
        t['kljuc'] = ('d' if not t['tt'] else 't') + t['od'].strftime('%H%M') + '-' + norm(t['home'])[:6].replace(' ', '') + '-' + norm(t['away'])[:6].replace(' ', '')

    # ---------- ručna mapa uploada i ekipe bez ID-a ----------
    mf = os.path.join(ROOT, 'cut', 'uploadi_mapa.json')
    rucno = (json.load(open(mf, encoding='utf-8')) if os.path.exists(mf) else {}).get(D)
    if rucno is not None:
        jed = lambda x: re.sub(r'\s+', ' ', x or '').strip()
        veze, bez_veze = {}, []
        for v in rucno:
            m_ = [a['id'] for a in evs if a.get('streamType') == 'vod' and not a.get('isTest') and jed(a.get('name')) == v['naziv']
                  and abs((t_(a['startDateTime']) - t_(v['pocetak'])).total_seconds()) < 90]
            veze.update({i: v for i in m_})
            if not m_:
                bez_veze.append(v['naziv'] + ' ' + v['pocetak'])
        print('MAPA', len(rucno), 'redova ->', len(veze), 'evenata; nije nađeno:', bez_veze, flush=True)
        rucno = veze
    nf = os.path.join(ROOT, 'cut', 'nove_ekipe.json')   # ekipe koje se u apply smiju otvoriti u Teams (bez loga)
    nove = set(json.load(open(nf, encoding='utf-8'))) if os.path.exists(nf) else set()
    print('TT POTKATEGORIJE', sorted(tt_sub_po_imenu), flush=True)

    def tt_sub(ime):
        """Klupska potkategorija: mapa, točno ime, pa najdulje ime potkategorije kojim ime ekipe počinje."""
        for k in (norm(mapa.get(norm(ime), '')), norm(ime)):
            if k in tt_sub_po_imenu:
                return k
        for k in (norm(mapa.get(norm(ime), '')), norm(ime)):
            c = [x for x in tt_sub_po_imenu if x and k.startswith(x + ' ')]
            if c:
                return max(c, key=len)
        return None

    teams, po_klubu = {}, {}   # po_klubu: klupska potkategorija -> prva ekipa tog kluba
    for x in px.sve('/teams'):
        ime = atributi(x).get('name') or ''
        teams.setdefault(fullkey(ime), x['id'])
        if tt_sub(ime):
            po_klubu.setdefault(tt_sub(ime), (ime, x['id']))
    for t in tekme:
        for k in ('home', 'away'):
            if t.get(k + 'Id'):
                continue
            for ime in (t[k], mapa.get(norm(t[k])) or '', cats[tt_sub_po_imenu[tt_sub(t[k])]]['name'] if t['tt'] and tt_sub(t[k]) else ''):
                if ime and fullkey(ime) in teams:
                    t[k + 'Id'] = teams[fullkey(ime)]
                    t.setdefault('nadjeno', []).append(f'{t[k]} = {ime}')
                    break
            if not t.get(k + 'Id') and t['tt'] and tt_sub(t[k]) in po_klubu:
                ime, t[k + 'Id'] = po_klubu[tt_sub(t[k])]
                t.setdefault('nadjeno', []).append(f'{t[k]} = {ime}')
            if not t.get(k + 'Id') and t[k] in nove:
                t['nova_' + k] = True

    # ---------- plan ----------
    plan, uzeti_uploadi = [], set()
    postoji = {a['name']: a['id'] for a in evs if a.get('streamType') == 'vod' and not a.get('isTest')}
    for t in sorted(tekme, key=lambda x: (x['tt'], x['od'])):
        if samo and t['kljuc'] not in samo:
            continue
        p = dict(kljuc=t['kljuc'], liga='TT' if t['tt'] else 'DOB', sat=lok(t['od']), grupa=t['group'], home=t['home'], away=t['away'],
                 homeId=t.get('homeId'), awayId=t.get('awayId'), slot=t['slot'])
        biljeske = ['ekipa po imenu: ' + x for x in t.get('nadjeno', [])] + [f'nema ekipe u Teams: {t[k]}' for k in ('home', 'away') if not t.get(k + 'Id')]
        if t['tt']:
            p['name'] = t.get('name') or f"TIKA TAKA · {t['group'][10:]} · {t['home']} vs {t['away']}"
            god = t['group'].replace('TIKA TAKA', '').strip()
            subs = []
            for n in (t['home'], t['away']):
                cilj = norm(mapa.get(norm(n), ''))
                sid = tt_sub_po_imenu.get(cilj)
                sid = sid or tt_sub_po_imenu.get(tt_sub(n))
                if not sid:
                    (biljeske if rucno is not None else p.setdefault('greske', [])).append(f'nema klupske potkategorije za {n}')
                elif sid not in subs:
                    subs.append(sid)
            p['categories'] = [{'main': TT_MAIN, 'sub': subs}]
            p['label'] = 'GODIŠTE ' + god if god else ''
            # uploadi s kamere za ovu tekmu: ista kamera, većina uploada unutar prozora (±10 min)
            sl = t['od'] + dt.timedelta(minutes=t['slot'])
            kand = []
            for u in uploadi:
                if rucno is not None or u['sys'] != t['sys'] or u['a']['id'] in uzeti_uploadi:
                    continue
                duz = (u['do'] - u['od']).total_seconds()
                prek = (min(u['do'], sl + dt.timedelta(minutes=10)) - max(u['od'], t['od'] - dt.timedelta(minutes=10))).total_seconds()
                if duz > 0 and prek >= 0.6 * duz and duz <= 1.6 * t['slot'] * 60:
                    kand.append(u)
            s_videom = sorted([u for u in kand if u['video']], key=lambda u: -u['dur'])
            for u in kand:
                uzeti_uploadi.add(u['a']['id'])
            if s_videom:
                p.update(tip='sredi', id=s_videom[0]['a']['id'], izvor=f"upload s kamere {lok(s_videom[0]['od'])}-{lok(s_videom[0]['do'])}, {round(s_videom[0]['dur']/60)} min",
                         sakrij=[u['a']['id'] for u in kand if u is not s_videom[0]])
                plan.append(p)
                continue
            p['sakrij'] = [u['a']['id'] for u in kand]
        else:
            p['name'] = f"{t['group']} · {t['home']} vs {t['away']}"
            gid = GROUPS.get(t['group'])
            if not gid:
                p.setdefault('greske', []).append(f"nepoznata skupina {t['group']}")
            p['categories'] = [{'main': DOB_MAIN, 'sub': [DOB_SEZONA] + ([gid] if gid else [])}]
        if biljeske:
            p['napomena'] = '; '.join(biljeske)
        if rucno is not None:
            moji = [(byid[i], v) for i, v in rucno.items() if v['start'] == t['start'] and jed(v['home']) == t['home'] and jed(v['away']) == t['away'] and i in byid]
            hls = {a['id']: hls_info(a) or {} for a, _ in moji}
            s_vid = sorted([x for x in moji if hls[x[0]['id']].get('dur')], key=lambda x: -hls[x[0]['id']]['dur'])
            uzeto = set()
            for a, v in s_vid:
                if v.get('sufiks', '') in uzeto:
                    continue
                uzeto.add(v.get('sufiks', ''))
                if jed(a.get('name')) == p['name'] + v.get('sufiks', '') and [set(b.get('sub') or []) for b in a.get('categories') or []] == [set(b['sub']) for b in p['categories']]:
                    plan.append(dict(p, name=a['name'], tip='vec_postoji', id=a['id']))
                    continue
                plan.append(dict(p, kljuc=p['kljuc'], name=p['name'] + v.get('sufiks', ''), tip='sredi', id=a['id'], sakrij=[],
                                 izvor=f"upload \"{a.get('name')}\" {lok(t_(a['startDateTime']))}-{lok(t_(a['endDateTime']))}, {round(hls[a['id']]['dur']/60)} min, "
                                       f"klub {a.get('clubId')}, {a.get('commerceType')}/{a.get('vodCommerceType')}"))
            for a, v in moji:
                if a['id'] not in {q.get('id') for q in plan}:
                    plan.append(dict(p, tip='preskoci', id=a['id'], razlog=f"upload {a['id']} {'je kopija' if hls[a['id']].get('dur') else 'nema video'}, ne dira se"))
            if moji:
                continue
        if arg.samo_uploadi:
            plan.append(dict(p, tip='preskoci', razlog='nema uploada, rez isključen'))
            continue
        isti_naziv = [n for n in postoji if n == p['name'] or (n or '').startswith(p['name'] + ' (')]   # i "(1. poluvrijeme)"
        if isti_naziv:
            p.update(tip='vec_postoji', id=postoji[isti_naziv[0]])
            plan.append(p); continue
        # rez iz clouda: dugi live na istoj kameri s najviše pokrivanja
        naj, pok = None, 0
        for g in duge.values():
            if g['sys'] != t['sys']:
                continue
            o = (min(g['do'], t['w1']) - max(g['od'], t['w0'])).total_seconds()
            if o > pok:
                naj, pok = g, o
        prozor = (t['w1'] - t['w0']).total_seconds()
        p['nova'] = [k for k in ('home', 'away') if t.get('nova_' + k)]
        for k in ('home', 'away'):   # POST traži obje ekipe i barem jednu potkategoriju
            if not t.get(k + 'Id') and k not in p['nova']:
                p.setdefault('greske', []).append(f'nema ekipe u Teams: {t[k]}')
        if not p['categories'][0]['sub']:
            p.setdefault('greske', []).append('nijedna ekipa nema klupsku potkategoriju')
        if not naj or pok < 0.3 * prozor:
            p.update(tip='preskoci', razlog=f"cloud ima samo {round(pok/60)} od {round(prozor/60)} min")
            plan.append(p); continue
        c0 = max(t['w0'], naj['od']); c1 = min(t['w1'], naj['do'])
        p.update(tip='rez', izvor_id=naj['a']['id'], hls=naj['hls'], ss=int((c0 - naj['od']).total_seconds()), dur=int((c1 - c0).total_seconds()),
                 start=iso(c0), pokriva=round(100 * pok / prozor), od=lok(c0), do=lok(c1),
                 clubId=naj['a']['clubId'], system=naj['sys'], gi=naj['a'].get('gameInfo') or {})
        if p['pokriva'] < 90:
            fali = []
            if c0 > t['w0']: fali.append(f"prvih {round((c0 - t['w0']).total_seconds()/60)} min")
            if c1 < t['w1']: fali.append(f"zadnjih {round((t['w1'] - c1).total_seconds()/60)} min")
            p['napomena'] = '; '.join([x for x in (p.get('napomena'), 'djelomično, fali ' + ' i '.join(fali)) if x])
        plan.append(p)
    ne_uzeti = [u for u in uploadi if u['a']['id'] not in uzeti_uploadi]

    # ---------- thumbovi ----------
    mains = [v for v in cats.values() if (v.get('type') or '') == 'main']
    ek = Ekipe(px, mains, ['ŽNK'], print, ucitaj_zamjene(os.path.join(ROOT, 'legacy_auto', 'podaci', 'grbovi', 'zamjene.json')))
    os.makedirs(os.path.join(OUT, 'thumbs'), exist_ok=True)
    tt_main = cats.get(TT_MAIN, {})
    for p in plan:
        if p['tip'] in ('preskoci', 'vec_postoji'):
            continue
        out = os.path.join(OUT, 'thumbs', p['kljuc'] + '.jpg')
        if p['liga'] == 'DOB':
            src = os.path.join(ROOT, 'docs', 'thumbs', f'rez-{D}', p['kljuc'] + '.jpg')
            if os.path.exists(src):
                import shutil; shutil.copy(src, out); p['thumb'] = 'dobermann stil'
            elif rucno is not None:
                p['thumb'] = 'NEMA, ostaje Pixellotov'
            else:
                p.setdefault('greske', []).append('nema Dobermann thumba ' + os.path.relpath(src, ROOT))
            continue
        l1 = l2 = None
        for i, tid in ((1, p.get('homeId')), (2, p.get('awayId'))):
            tm = ek.by_id(tid)
            u = find_url((tm or {}).get('images') or (tm or {}).get('logo')) if tm else None
            ime = p['home'] if i == 1 else p['away']
            u = u or ek.logo_for(ime, None, tt_main.get('name') or '', None) or (ek.logo_for(cats[tt_sub_po_imenu[tt_sub(ime)]]['name'], None, tt_main.get('name') or '', None) if tt_sub(ime) else None) \
                or (cat_logo(cats[tt_sub_po_imenu[tt_sub(ime)]]) if tt_sub(ime) else None)
            if i == 1: l1 = u
            else: l2 = u
        ev = dict(main=G.clean(tt_main.get('name')), label=p['label'], team1=p['home'], team2=p['away'], logo1=l1, logo2=l2,
                  logo_kategorije=cat_logo(tt_main), start=t_(p.get('start') or plan_start(p, byid)))
        try:
            G.napravi(ev, out, cfg)
            p['thumb'] = f"grb1={'da' if l1 else 'INICIJALI'} grb2={'da' if l2 else 'INICIJALI'}"
            if not (l1 and l2):
                if rucno is None:
                    p.setdefault('greske', []).append('thumb bez grba (inicijali)')
        except Exception as x:
            p.setdefault('greske', []).append(f'thumb: {x}')

    # ---------- izvještaj ----------
    json.dump(plan, open(os.path.join(OUT, 'plan.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
    L = [f"# Rez {D} ({arg.mode})", '']
    from collections import Counter
    L.append('Ukupno: ' + ', '.join(f'{k} {v}' for k, v in Counter((p['liga'], p['tip']) for p in plan).items()))
    for p in plan:
        x = f"- {p['liga']} {p['sat']} {p['name']} | {p['tip']}"
        if p['tip'] == 'rez':
            x += f" | cloud {p['od']}-{p['do']} ({round(p['dur']/60)} min, {p['pokriva']} %)"
        if p['tip'] == 'sredi':
            x += f" | {p['izvor']} | {p['id']}"
        if p['tip'] == 'preskoci':
            x += ' | ' + p['razlog']
        if p.get('sakrij'):
            x += f" | sakrij {len(p['sakrij'])}: {','.join(p['sakrij'])}"
        for k in ('napomena', 'thumb'):
            if p.get(k): x += f' | {p[k]}'
        if p.get('nova'): x += ' | NOVA EKIPA: ' + ', '.join(p[k] for k in p['nova'])
        if p.get('greske'):
            x += ' | GREŠKE: ' + '; '.join(p['greske'])
        L.append(x)
    L += ['', f'Uploadi koji nisu vezani ni za jednu tekmu (ne diraju se): {len(ne_uzeti)}']
    L += [f"- {u['a']['id']} {lok(u['od'])}-{lok(u['do'])} {u['a']['name']} video={u['video']}" for u in ne_uzeti]
    open(os.path.join(OUT, 'plan.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    print('\n'.join(L), flush=True)
    try:
        thumbs = sorted(os.path.join(OUT, 'thumbs', f) for f in os.listdir(os.path.join(OUT, 'thumbs')))
        if thumbs:
            G.pregled(thumbs, os.path.join(OUT, 'pregled.jpg'))
    except Exception as x:
        print('pregled:', x)

    if any(p.get('greske') for p in plan):
        print('IMA GREŠAKA: te tekme se u apply preskaču', flush=True)
    if arg.mode != 'apply':
        return 0

    # ---------- apply ----------
    redovi, rez = [], {}

    def log(r):
        with LOCK:
            redovi.append(r); print('LOG', r, flush=True)
            open(os.path.join(OUT, 'LOG_redovi.md'), 'a', encoding='utf-8').write(r + '\n')

    def nije_test(a):
        return 'event je isTest' if a.get('isTest') else None

    # 1. sređivanje uploada i skrivanje kopija (brzo, redom)
    for p in plan:
        if p.get('greske'):
            continue
        if p['tip'] == 'sredi':
            eid = p['id']
            body = {'name': p['name'], 'categories': p['categories']}
            r1 = px.promijeni(eid, body, 'rez_dan: naziv i klupske potkategorije')
            r2 = {'provjera': 'ekipe bez ID-a, samo naziv'} if not (p['homeId'] and p['awayId']) else px.promijeni(eid, {'gameInfo': {'team1Id': p['homeId'], 'team2Id': p['awayId']}}, 'rez_dan: ekipe iz Teams',
                              provjera=lambda n, s: (n.get('gameInfo') or {}).get('team1Id') == p['homeId'] and (n.get('gameInfo') or {}).get('team2Id') == p['awayId'])
            r3 = {'provjera': 'nema slike'}
            out = os.path.join(OUT, 'thumbs', p['kljuc'] + '.jpg')
            if os.path.exists(out):
                key = px.upload_jpg(out)
                r3 = px.promijeni(eid, {'thumbnails': {'hd': key}}, 'rez_dan: thumbnail grb vs grb', provjera=thumb_sjeo)
            log(f"- SREĐEN upload {eid}: staro {json.dumps(r1.get('staro'), ensure_ascii=False)[:400]}, gameInfo staro team1Id/team2Id "
                f"{json.dumps(((r2.get('staro') or {}).get('gameInfo') or {}).get('team1Id'))}/{json.dumps(((r2.get('staro') or {}).get('gameInfo') or {}).get('team2Id'))}, "
                f"thumb staro {json.dumps((r3.get('staro') or {}).get('thumbnails'), ensure_ascii=False)[:200]} -> {p['name']} | {r1.get('provjera')}/{r2.get('provjera')}/{r3.get('provjera')}")
        for sid in p.get('sakrij') or []:
            r = px.promijeni(sid, {'isTest': True}, f"rez_dan: kopija uploada za {p['name']}", nije_test)
            log(f"- SAKRIVEN (isTest false -> true) {sid} \"{r.get('name')}\" | {r.get('provjera')}")

    # 1b. nove ekipe, po uzoru na protivnika (sport, spol, boja)
    otvorene = {}
    for p in plan:
        if p.get('greske') or p['tip'] != 'rez':
            continue
        for k in p.get('nova') or []:
            if p[k] not in otvorene:
                uzor = ek.by_id(p['awayId' if k == 'home' else 'homeId']) or {}
                body = {'name': p[k], 'tenant': 'legacysports', **{f: uzor[f] for f in ('color', 'sportType', 'gender') if uzor.get(f)}}
                s, d = px.api('POST', '/teams', body)
                otvorene[p[k]] = (d.get('data') or {}).get('id') if s < 300 else None
                log(f"- NOVA EKIPA u Teams {p[k]}: {otvorene[p[k]] or f'GREŠKA {s} {str(d)[:200]}'}")
            p[k + 'Id'] = otvorene[p[k]]
            if not p[k + 'Id']:
                p.setdefault('greske', []).append(f'ekipa {p[k]} nije otvorena')

    # 2. rezovi (paralelno)
    def jedan(p):
        tmp = f"/tmp/rez_{p['kljuc']}.mp4"
        try:
            real = izrezi(p['hls'], p['ss'], p['dur'], tmp)
            if real < 0.8 * p['dur']:
                raise RuntimeError(f'isječak prekratak {real} od {p["dur"]}')
            H = lambda: {'X-Authorization': 'Bearer ' + px.login()}
            API = 'https://abe.pixellot.tv/api/v3'
            q = lambda x: urllib.parse.urlencode(dict(x, tenant='legacysports'))
            fn = '$' + uuid.uuid4().hex
            s, d = px.http('GET', f'{API}/files/multipart-upload-id?' + q({'fileName': fn}), None, H())
            uid = d['data']['uploadId']; parts = []; n = 1
            with open(tmp, 'rb') as f:
                while True:
                    blob = f.read(100 * 1024 * 1024)
                    if not blob: break
                    s, d = px.http('GET', f'{API}/files/multipart-upload-part?' + q({'fileName': fn, 'uploadId': uid, 'partNumber': n}), None, H())
                    rq = urllib.request.Request(d['data']['preSignedUrl'], data=blob, method='PUT', headers={'Content-Type': 'video/mp4'})
                    with urllib.request.urlopen(rq, timeout=600) as r:
                        parts.append({'ETag': r.headers.get('ETag'), 'PartNumber': n})
                    n += 1
            s, d = px.http('POST', f'{API}/files/complete-multipart-upload?tenant=legacysports', {'fileName': fn, 'uploadId': uid, 'parts': parts}, H())
            if s >= 300:
                raise RuntimeError(f'complete-multipart {s} {str(d)[:200]}')
            dd = d.get('data', d)
            st = t_(p['start']); en = st + dt.timedelta(seconds=int(real))
            gi0 = p['gi']
            gi = {k: gi0.get(k) for k in ('name', 'type', 'autoProduction', 'cameraAutoProduction', 'numberOfPlayers', 'gender') if gi0.get(k) is not None}
            gi.update({k: v for k, v in (('team1Id', p['homeId']), ('team2Id', p['awayId'])) if v}, team1Color='#000000', team2Color='#000000')
            body = {'name': p['name'], 'clubId': p['clubId'], 'status': 'vod', 'streamType': 'vod', 'permission': 'club',
                    'system': {'id': p['system']}, 'startDateTime': iso(st), 'endDateTime': iso(en), 'gameInfo': gi,
                    'commerceType': 'premium', 'vodCommerceType': 'premium', 'categories': p['categories'],
                    'mp4FileInfo': {'key': dd.get('key'), 'location': dd.get('location'), 'duration': real}}
            eid, s, d = px.stvori_event(body, f"rez_dan iz {p['izvor_id']} ss {p['ss']} dur {p['dur']}")
            if not eid:
                raise RuntimeError(f'POST {s} {str(d)[:300]}')
            th = 'bez thumba'
            out = os.path.join(OUT, 'thumbs', p['kljuc'] + '.jpg')
            if os.path.exists(out):
                key = px.upload_jpg(out)
                r3 = px.promijeni(eid, {'thumbnails': {'hd': key}}, 'rez_dan: thumbnail', provjera=thumb_sjeo)
                th = r3.get('provjera')
            log(f"- NOVI VOD {eid} \"{p['name']}\" {lok(st)}-{lok(en)} ({round(real/60)} min) iz {p['izvor_id']} | thumb {th}")
            return eid
        except Exception as x:
            traceback.print_exc()
            log(f"- GREŠKA rez {p['kljuc']} {p['name']}: {x}")
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    rezovi = [p for p in plan if p['tip'] == 'rez' and not p.get('greske')]
    with cf.ThreadPoolExecutor(arg.paralelno) as ex:
        list(ex.map(jedan, rezovi))
    print('\n'.join(['', '# LOG redovi'] + redovi))
    return 0


def plan_start(p, byid):
    a = byid.get(p.get('id')) or {}
    return a.get('startDateTime') or dt.datetime.now(UTC).isoformat()


if __name__ == '__main__':
    sys.exit(main())
