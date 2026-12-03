"""Robot za thumbnailove: utakmice bez vlastitog thumbnaila dobiju sliku grb vs grb s kategorijom iza.

Radi na GitHub Actions (.github/workflows/thumbs.yml), svakih 30 min.
Postavke u tools/thumb_auto/config.json:
  mode   : dry   = samo napravi slike i izvjestaj, nista ne salje u Pixellot
           apply = postavi thumbnail u Pixellot (staro stanje ide u logs/thumbs.jsonl)
  limit  : najvise koliko thumbnaila po jednom runu
  scan   : koliko najnovijih evenata po statusu pregledati (0 = sve, za stare tekme)

Prepravak grbova (samo ručno, workflow_dispatch mode):
  redo-dry   = popis thumbnaila koje je robot već postavio s grbom od inicijala, a grb se sada može naći
               (docs/thumbs/auto/prepravak.json i prepravak_pregled.jpg), ništa ne šalje
  redo-apply = prepravi SAMO evente čiji je id u tools/thumb_auto/prepravak.json ("ids"), staro stanje u logs/thumbs.jsonl

Pravila:
  - Postojeci vlastiti thumbnail se NIKAD ne prepisuje.
  - Ne dira: live evente, isTest, ZIMSKA LIGA DOBERMANN (ima svoj stil), LEGACY TEST, evente bez kategorije.
  - Ako se ne prepoznaju dvije prave ekipe (npr. "Centar vs Centar", "NK Trnje vs B"), event ide u izvjestaj, ne dira se.
  - Vracanje: PATCH /events/<id> {"thumbnails": {"hd": null}} (stara slika je u logs/thumbs.jsonl).
"""
import os, sys, re, json, time, datetime as dt, urllib.request, urllib.parse, traceback, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'robot'))
sys.path.insert(0, HERE)
import robot as R  # login, api, http
import gen_match_thumb as G
from PIL import Image

CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
MODE = os.environ.get('MODE') or CFG.get('mode', 'dry')
LIMIT = int(os.environ.get('LIMIT') or CFG.get('limit', 40))
SCAN = int(os.environ.get('SCAN') or CFG.get('scan', 300))
OUT = os.path.join(ROOT, 'docs', 'thumbs', 'auto')
LOGF = os.path.join(ROOT, 'logs', 'thumbs.jsonl')
TMP = '/tmp/thumb_out'
os.makedirs(OUT, exist_ok=True); os.makedirs(TMP, exist_ok=True); os.makedirs(os.path.dirname(LOGF), exist_ok=True)

SKIP_MAIN = {'6b012f9b6b9d6b74e643af15': 'Dobermann (svoj stil)', '6b09f832efeb8f2557544744': 'LEGACY TEST'}
PREFER_MAIN = ['2. NL']  # kad je event u vise glavnih kategorija, ove idu iza
JUNK = re.compile(r'^(A|B|C|\d+|9KA|TEST.*|LEFT|RIGHT|CENTER|CENTAR|CENTA|LIJEVO|DESNO|LIJEVA|DESNA|OTHER|ABC|PO|POS|HSKP|TEREN\s*\d*\.?|PITCH\s*\d*|DUGI RAT.*|STOBRE[CČ].*|VRANJIC.*|TROGIR|FESB|DUGOPOLJE|MEDULIN.*|VALKANE.*|RAVNICE \d+)$')

report = {'mode': MODE, 'start': dt.datetime.now(dt.timezone.utc).isoformat(), 'notes': [], 'done': [], 'planned': [], 'skipped': {}, 'errors': []}


def note(*a):
    msg = ' '.join(str(x) for x in a)
    print(msg, flush=True)
    report['notes'].append(msg)


def skip(reason, e, extra=''):
    a = e['attributes']
    report['skipped'].setdefault(reason, []).append(f"{e['id']} | {(a.get('startDateTime') or '')[:10]} | {a.get('name')} {extra}".strip())


def rows(d):
    if isinstance(d, dict):
        x = d.get('data', d.get('items', d.get('results')))
        if isinstance(x, list):
            return x
    return d if isinstance(d, list) else []


def attrs(x):
    return x.get('attributes', x)


def xid(x):
    return x.get('id') or x.get('_id')


# ---------- dohvat podataka ----------
def paged(path, want):
    """Pokusa offset, pa page, pa skip. Vrati listu i nacin."""
    sep = '&' if '?' in path else '?'
    s, d = R.api('GET', f'{path}{sep}limit=100')
    first = rows(d)
    if s >= 300:
        raise RuntimeError(f'GET {path} -> {s} {str(d)[:200]}')
    if len(first) < 100 or (want and len(first) >= want):
        return first[:want or None], 'single'
    for param, val in (('offset', 100), ('page', 2), ('page', 1), ('skip', 100)):
        s2, d2 = R.api('GET', f'{path}{sep}limit=100&{param}={val}')
        r2 = rows(d2)
        if s2 < 300 and r2 and xid(r2[0]) not in {xid(x) for x in first}:
            out, n = list(first), val
            step = 100 if param in ('offset', 'skip') else 1
            while r2:
                out += r2
                if want and len(out) >= want or len(r2) < 100:
                    break
                n += step
                s2, d2 = R.api('GET', f'{path}{sep}limit=100&{param}={n}')
                r2 = rows(d2) if s2 < 300 else []
            return out[:want or None], f'{param}'
    return first, 'samo prva stranica'


def load_categories():
    cats, how = paged('/categories', 0)
    note('kategorije:', len(cats), 'paging:', how)
    if cats:
        note('kategorija primjer kljucevi:', sorted(attrs(cats[0]).keys()))
    return {xid(c): attrs(c) for c in cats}


def cat_logo(c):
    return find_url(c.get('logo') or (c.get('images') or {}).get('logo'))


def find_url(v):
    if isinstance(v, str) and v.startswith('http'):
        return v
    if isinstance(v, dict):
        for k in ('url', 'hd', 'original', 'src', 'location'):
            u = find_url(v.get(k))
            if u:
                return u
        for x in v.values():
            u = find_url(x)
            if u:
                return u
    if isinstance(v, list):
        for x in v:
            u = find_url(x)
            if u:
                return u
    return None


_team_cache = {}


def team_by_id(tid):
    if not tid or str(tid).startswith('fake'):
        return None
    if tid not in _team_cache:
        s, d = R.api('GET', f'/teams/{tid}')
        _team_cache[tid] = attrs(d.get('data', d)) if s < 300 and isinstance(d, dict) else None
    return _team_cache[tid]


def team_by_name(name):
    key = 'n:' + norm(name)
    if key not in _team_cache:
        s, d = R.api('GET', '/teams?limit=20&search=' + urllib.parse.quote(name.strip()))
        hit = None
        for t in rows(d) if s < 300 else []:
            if norm(attrs(t).get('name')) == norm(name):
                hit = attrs(t)
                break
        _team_cache[key] = hit
    return _team_cache[key]


def norm(s):
    return re.sub(r'[^A-ZČĆŽŠĐ0-9]', '', G.clean(s))


# ---------- odluka za jedan event ----------
def has_custom(a):
    th = a.get('thumbnails') or {}
    if find_url(th.get('user')):
        return True
    hd = th.get('hd') or ''
    return '/thumbnails/' in hd and 'd36t7' in hd


def pick_category(a, cats):
    blocks = [b for b in (a.get('categories') or []) if b.get('main') in cats]
    if not blocks:
        return None, None, []
    for b in blocks:
        if b['main'] in SKIP_MAIN:
            return 'SKIP', SKIP_MAIN[b['main']], []
    best = blocks[0]
    for b in blocks:
        if any(G.clean(cats[b['main']].get('name')).startswith(p) for p in PREFER_MAIN):
            best = b
            break
    subs = [cats[s] for s in (best.get('sub') or []) if s in cats]
    return best['main'], cats[best['main']], subs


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


def teams_of(a):
    g = a.get('gameInfo') or {}
    n1, n2 = g.get('team1'), g.get('team2')
    t1, t2 = team_by_id(g.get('team1Id')), team_by_id(g.get('team2Id'))
    if t1 and t1.get('name'):
        n1 = t1['name']
    if t2 and t2.get('name'):
        n2 = t2['name']
    bad = lambda n: not n or G.clean(n).startswith('DMC-') or len(norm(n)) < 2
    if bad(n1) or bad(n2):
        parts = re.split(r'\s+vs\.?\s+', a.get('name') or '', flags=re.I)
        if len(parts) == 2:
            n1, n2 = parts
    l1 = g.get('team1Logo') or (find_url((t1 or {}).get('images') or (t1 or {}).get('logo')) if t1 else None)
    l2 = g.get('team2Logo') or (find_url((t2 or {}).get('images') or (t2 or {}).get('logo')) if t2 else None)
    return n1, n2, l1, l2


def real_team(n):
    c = G.clean(n)
    return bool(c) and not JUNK.match(c) and len(norm(c)) >= 3


PREFIX = re.compile(r'^(NK|HNK|GNK|ŽNK|HŠK|HNŠK|FK|FC|MŠN|NŠ|ŠNK|RNK|SNK)\s+')


def _ascii(s):
    s = unicodedata.normalize('NFKD', s.replace('Đ', 'D').replace('đ', 'd'))
    return ''.join(ch for ch in s if not unicodedata.combining(ch))


def fullkey(name):
    """Ime bez kvačica i razmaka, s prefiksom: 'NK Kustosija' i 'NK KUSTOŠIJA' -> 'NKKUSTOSIJA'."""
    return re.sub(r'[^A-Z0-9]', '', _ascii(G.clean(name)))


def core(name):
    """Isto, ali bez prefiksa kluba: 'Kustošija', 'NK KUSTOSIJA', 'NK KUSTOŠIJA' -> 'KUSTOSIJA'."""
    return re.sub(r'[^A-Z0-9]', '', _ascii(PREFIX.sub('', G.clean(name))))


_idx = None
CLUB_IDX = {}   # core -> [(fullkey, ime, logo)] iz glavnih kategorija (klubova) s logom


def team_index():
    """core -> [(fullkey, ime, logo)] za sve ekipe iz Teams koje imaju grb. Učita se jednom po runu."""
    global _idx
    if _idx is None:
        _idx = {}
        try:
            teams, how = paged('/teams', 5000)
            note('ekipe za traženje grba:', len(teams), 'paging:', how)
        except Exception as x:
            note('popis ekipa nije dohvaćen, traženje bez prefiksa ne radi:', x)
            teams = []
        for t in teams:
            a = attrs(t)
            u = find_url(a.get('images') or a.get('logo'))
            if a.get('name') and u:
                _idx.setdefault(core(a['name']), []).append((fullkey(a['name']), G.clean(a['name']), u))
    return _idx


def fuzzy_logo(name):
    """Grb po imenu bez prefiksa i kvačica. Vrati (url, ime nađene ekipe) ili (None, razlog).
    Ime s prefiksom mora se poklopiti s istim prefiksom ('NK KUSTOSIJA' = 'NK KUSTOŠIJA').
    Ime bez prefiksa ('KUSTOŠIJA', 'DINAMO') prolazi samo ako postoji točno jedan takav klub;
    kad ih je više (NK DINAMO, ŽNK DINAMO), ostaje grb od inicijala."""
    k = core(name)
    if len(k) < 4:
        return None, 'prekratko ime'
    cands = list(team_index().get(k, [])) + list(CLUB_IDX.get(k, []))
    if not cands:
        return None, 'nema ekipe s grbom'
    fk = fullkey(name)
    same = [c for c in cands if c[0] == fk]
    if same:
        return same[0][2], same[0][1]
    if fk != k:
        return None, 'drugi prefiks: ' + ', '.join(sorted({c[1] for c in cands})[:4])
    if len({c[0] for c in cands}) == 1:
        return cands[0][2], cands[0][1]
    return None, 'više klubova: ' + ', '.join(sorted({c[1] for c in cands})[:4])


def logo_exact(name, url, club_logos, main_name, main_logo):
    if url:
        return url
    t = team_by_name(name)
    u = find_url((t or {}).get('images') or (t or {}).get('logo')) if t else None
    if u:
        return u
    if norm(name) in club_logos:
        return club_logos[norm(name)]
    # ekipa je sam klub iz kategorije ("Nk Trnje", "ADRIATIC", "NK TRNJE kadeti")
    core_main = norm(PREFIX.sub('', main_name))
    if main_logo and len(core_main) >= 4 and core_main in norm(PREFIX.sub('', G.clean(name))):
        return main_logo
    return None


def logo_for(name, url, club_logos, main_name, main_logo):
    return logo_exact(name, url, club_logos, main_name, main_logo) or fuzzy_logo(name)[0]


# ---------- upload ----------
def upload_jpg(path):
    s, d = R.http('GET', R.API + '/files/signedUrl/temporary?contentType=image/jpeg', None,
                  {'X-Authorization': 'Bearer ' + R.login()})
    dd = d.get('data', d)
    dd = dd.get('attributes', dd)
    req = urllib.request.Request(dd['url'], data=open(path, 'rb').read(), method='PUT', headers={'Content-Type': 'image/jpeg'})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.status >= 300:
            raise RuntimeError(f'PUT {r.status}')
    return dd['fileKey']


def contact_sheet(paths, out):
    if not paths:
        return
    cols, w, h = 4, 480, 270
    rws = (len(paths) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * w, rws * h), (15, 15, 15))
    for i, p in enumerate(paths):
        sheet.paste(Image.open(p).resize((w, h)), ((i % cols) * w, (i // cols) * h))
    sheet.save(out, quality=82, optimize=True)


def redo(evs, cats, main_names, club_logos, done_before):
    """Thumbnaili koje je robot već postavio s grbom od inicijala, a grb se sada može naći."""
    apply = MODE == 'redo-apply'
    ids_ok = set()
    nalog = os.path.join(HERE, 'prepravak.json')
    if apply and os.path.exists(nalog):
        ids_ok = set(json.load(open(nalog, encoding='utf-8')).get('ids', []))
    note('PREPRAVAK', MODE, 'odobrenih id-eva:', len(ids_ok))
    out_rows, previews, bez, errors = [], [], {}, []
    for e in evs:
        a = attrs(e)
        e['attributes'] = a
        try:
            if e['id'] not in done_before or not has_custom(a) or a.get('isTest'):
                continue
            mid, mcat, subs = pick_category(a, cats)
            if mid in (None, 'SKIP'):
                continue
            n1, n2, l1, l2 = teams_of(a)
            if not (n1 and n2 and real_team(n1) and real_team(n2)):
                continue
            main_name = G.clean(mcat.get('name'))
            ml = cat_logo(mcat)
            old = [logo_exact(n1, l1, club_logos, main_name, ml), logo_exact(n2, l2, club_logos, main_name, ml)]
            new, why = list(old), []
            for i, n in enumerate((n1, n2)):
                if old[i]:
                    continue
                u, m = fuzzy_logo(n)
                if u:
                    new[i] = u
                    why.append(f'{G.clean(n)} -> {m}')
                else:
                    bez.setdefault(f'{G.clean(n)} ({m})', []).append(e['id'])
            if new == old:
                continue
            label = make_label(main_name, subs, [n1, n2], main_names)
            start = dt.datetime.fromisoformat((a.get('startDateTime') or a.get('createdAt')).replace('Z', '+00:00'))
            out = os.path.join(TMP, e['id'] + '.jpg')
            G.make(dict(main=main_name, label=label, team1=n1, team2=n2, logo1=new[0], logo2=new[1], start=start), out)
            row = {'id': e['id'], 'name': a.get('name'), 'start': str(start.date()), 'main': main_name,
                   'ekipe': f'{G.clean(n1)} vs {G.clean(n2)}', 'nadjeno': why,
                   'jos_inicijali': [G.clean(n) for i, n in enumerate((n1, n2)) if not new[i]],
                   'stari_thumbnail': (a.get('thumbnails') or {}).get('hd')}
            if len(previews) < 24:
                previews.append(out)
            if apply and e['id'] in ids_ok:
                key = upload_jpg(out)
                s, d = R.api('PATCH', f"/events/{e['id']}", {'thumbnails': {'hd': key}})
                with open(LOGF, 'a', encoding='utf-8') as f:
                    f.write(json.dumps({'t': dt.datetime.now(dt.timezone.utc).isoformat(), 'id': e['id'], 'name': a.get('name'), 'redo': True,
                                        'old_thumbnails': a.get('thumbnails'), 'new_fileKey': key, 'patch': s}, ensure_ascii=False) + '\n')
                row['patch'] = s
                if s >= 300:
                    errors.append(f"PATCH {e['id']} {s} {str(d)[:200]}")
                time.sleep(0.5)
            out_rows.append(row)
        except Exception as x:
            errors.append(f"{e.get('id')} {a.get('name')}: {x}")
            traceback.print_exc()
    contact_sheet(previews, os.path.join(OUT, 'prepravak_pregled.jpg'))
    rep = {'mode': MODE, 'vrijeme': dt.datetime.now(dt.timezone.utc).isoformat(), 'za_prepravak': out_rows,
           'ostaju_inicijali': {k: len(v) for k, v in sorted(bez.items(), key=lambda kv: -len(kv[1]))}, 'greske': errors, 'notes': report['notes']}
    json.dump(rep, open(os.path.join(OUT, 'prepravak.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    note('PREPRAVAK REZULTAT: za prepravak', len(out_rows), '| prepravljeno', sum(1 for r in out_rows if r.get('patch', 999) < 300),
         '| ostaju inicijali (imena)', len(bez), '| greške', len(errors))


def main():
    note('MODE', MODE, 'LIMIT', LIMIT, 'SCAN', SCAN)
    R.login()
    cats = load_categories()
    mains = {k: v for k, v in cats.items() if (v.get('type') or '') == 'main'}
    main_names = {norm(v.get('name')) for v in mains.values()}
    club_logos = {norm(v.get('name')): cat_logo(v) for v in mains.values() if cat_logo(v)}
    for v in mains.values():
        if v.get('name') and cat_logo(v):
            CLUB_IDX.setdefault(core(v['name']), []).append((fullkey(v['name']), G.clean(v['name']), cat_logo(v)))
    evs, how = paged('/events?sort=-createdAt', SCAN)
    note('eventi:', len(evs), 'paging:', how)
    from collections import Counter
    report['statusi'] = dict(Counter(attrs(e).get('status') for e in evs))
    note('statusi:', report['statusi'])
    allowed = set(CFG.get('statuses', ['upcoming', 'vod']))
    if evs:
        note('event primjer kljucevi:', sorted(attrs(evs[0]).keys()))
    done_before = set()
    if os.path.exists(LOGF):
        for line in open(LOGF, encoding='utf-8'):
            try:
                j = json.loads(line)
                if j.get('patch', 999) < 300:
                    done_before.add(j['id'])
            except Exception:
                pass
    if MODE in ('redo-dry', 'redo-apply'):
        return redo(evs, cats, main_names, club_logos, done_before)
    previews, n = [], 0
    for e in evs:
        e['attributes'] = attrs(e)
        a = e['attributes']
        try:
            if a.get('status') not in allowed:
                continue
            if a.get('isTest'):
                skip('isTest', e); continue
            if has_custom(a) or e['id'] in done_before:
                continue
            mid, mcat, subs = pick_category(a, cats)
            if mid is None:
                skip('bez kategorije', e); continue
            if mid == 'SKIP':
                skip(mcat, e); continue
            n1, n2, l1, l2 = teams_of(a)
            if not (n1 and n2 and real_team(n1) and real_team(n2) and norm(n1) != norm(n2)):
                skip('nisu prepoznate dvije prave ekipe', e, f'[{n1} / {n2}]'); continue
            if n >= LIMIT:
                skip('limit runa (ide idući put)', e); continue
            main_name = G.clean(mcat.get('name'))
            label = make_label(main_name, subs, [n1, n2], main_names)
            start = dt.datetime.fromisoformat((a.get('startDateTime') or a.get('createdAt')).replace('Z', '+00:00'))
            ev = dict(main=main_name, label=label, team1=n1, team2=n2,
                      logo1=logo_for(n1, l1, club_logos, main_name, cat_logo(mcat)), logo2=logo_for(n2, l2, club_logos, main_name, cat_logo(mcat)), start=start)
            out = os.path.join(TMP, e['id'] + '.jpg')
            G.make(ev, out)
            n += 1
            info = f"{e['id']} | {a.get('status')} | {start.date()} | {main_name} | {label} | {G.clean(n1)} vs {G.clean(n2)} | grb1={'da' if ev['logo1'] else 'inicijali'} grb2={'da' if ev['logo2'] else 'inicijali'}"
            if MODE != 'apply':
                report['planned'].append(info)
                if len(previews) < 24:
                    previews.append(out)
                continue
            key = upload_jpg(out)
            s, d = R.api('PATCH', f"/events/{e['id']}", {'thumbnails': {'hd': key}})
            with open(LOGF, 'a', encoding='utf-8') as f:
                f.write(json.dumps({'t': dt.datetime.now(dt.timezone.utc).isoformat(), 'id': e['id'], 'name': a.get('name'),
                                    'old_thumbnails': a.get('thumbnails'), 'new_fileKey': key, 'patch': s}, ensure_ascii=False) + '\n')
            if s >= 300:
                report['errors'].append(f"PATCH {e['id']} {s} {str(d)[:200]}")
            else:
                report['done'].append(info)
                if len(previews) < 24:
                    previews.append(out)
            time.sleep(0.5)
        except Exception as x:
            report['errors'].append(f"{e.get('id')} {a.get('name')}: {x}")
            traceback.print_exc()
    contact_sheet(previews, os.path.join(OUT, 'zadnji_run.jpg'))
    report['end'] = dt.datetime.now(dt.timezone.utc).isoformat()
    report['counts'] = {'pregledano': len(evs), 'napravljeno' if MODE == 'apply' else 'planirano': len(report['done'] or report['planned']),
                        'preskoceno': {k: len(v) for k, v in report['skipped'].items()}, 'greske': len(report['errors'])}
    note('REZULTAT', json.dumps(report['counts'], ensure_ascii=False))
    json.dump(report, open(os.path.join(OUT, 'izvjestaj.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
