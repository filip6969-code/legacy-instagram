import datetime as dt, io, json, os, re, tempfile, unittest
from unittest import mock

from PIL import Image, ImageDraw

from legacy_auto import postavke
from legacy_auto.roboti import thumb_slika as G, thumbs as T
from legacy_auto.tests.lazni import CDN, LazniApi, klijent

DOBERMANN, LEGACY_TEST = '6b012f9b6b9d6b74e643af15', '6b09f832efeb8f2557544744'
PRESKOCI = {DOBERMANN: 'Dobermann (svoj stil)', LEGACY_TEST: 'LEGACY TEST'}
STARO = os.path.join(postavke.ROOT, 'docs', 'thumbs', 'auto')   # izvještaji starog robota (tools/thumb_auto)
ZONA = [0, 840, 640, 1080]


def hid(n):
    return f'{n:024x}'


def probni_grb(boja=(200, 30, 30)):
    im = Image.new('RGBA', (300, 360), (0, 0, 0, 0))
    ImageDraw.Draw(im).polygon([(10, 10), (290, 10), (290, 200), (150, 350), (10, 200)], fill=boja + (255,), outline=(255, 255, 255, 255), width=8)
    return im


def png(im):
    b = io.BytesIO()
    im.save(b, 'PNG')
    return b.getvalue()


def stari(ime):
    with open(os.path.join(STARO, ime), encoding='utf-8') as f:
        return json.load(f)


class Pravila(unittest.TestCase):
    CATS = {'nl': {'name': '2. NL KADETI I JUNIORI', 'type': 'main'}, 'trnje': {'name': 'NK TRNJE', 'type': 'main'},
            'kad': {'name': 'NK TRNJE KADETI 1', 'type': 'sub'}, DOBERMANN: {'name': 'ZIMSKA LIGA DOBERMANN 26/27', 'type': 'main'},
            LEGACY_TEST: {'name': 'LEGACY TEST', 'type': 'main'}}

    def pick(self, *blokovi):
        return T.pick_category({'categories': list(blokovi)}, self.CATS, PRESKOCI, ['2. NL'])

    def test_has_custom(self):
        self.assertTrue(T.has_custom({'thumbnails': {'hd': CDN + '/events/a/thumbnails/x.jpeg'}}))
        self.assertTrue(T.has_custom({'thumbnails': {'hd': None, 'user': {'hd': 'https://drugdje/x.jpg'}}}))
        self.assertFalse(T.has_custom({'thumbnails': {'hd': 'https://d2xmwwnz8ujmjr.cloudfront.net/legacysports/a/pano-thumbnail.jpeg', 'user': {}}}))
        self.assertFalse(T.has_custom({'thumbnails': {'hd': None, 'user': {}}}))
        self.assertFalse(T.has_custom({}))

    def test_pick_category(self):
        self.assertEqual(self.pick(), (None, None, []))
        self.assertEqual(self.pick({'main': 'nepoznata'}), (None, None, []))
        self.assertEqual(self.pick({'main': 'trnje', 'sub': ['kad', 'nema']}), ('trnje', self.CATS['trnje'], [self.CATS['kad']]))
        self.assertEqual(self.pick({'main': 'trnje', 'sub': ['kad']}, {'main': 'nl'})[0], 'nl')      # 2. NL ima prednost
        self.assertEqual(self.pick({'main': 'trnje'}, {'main': DOBERMANN}), ('SKIP', 'Dobermann (svoj stil)', []))
        self.assertEqual(self.pick({'main': LEGACY_TEST})[:2], ('SKIP', 'LEGACY TEST'))

    def test_make_label(self):
        sub = lambda *n: [{'name': x} for x in n]
        self.assertEqual(T.make_label('2. NL KADETI I JUNIORI', sub('JUNIORI'), [], set()), '')
        self.assertEqual(T.make_label('NK TRNJE', sub('NK TRNJE MLAĐI PIONIRI 2'), ['NK TRNJE', 'GNK DINAMO'], {'NKTRNJE'}), 'MLAĐI PIONIRI 2')
        self.assertEqual(T.make_label('GOŠK DUBROVNIK', sub('2026/2027', 'GOŠK DUBROVNIK', 'KADETI 1', 'JUNIORI 1', 'SENIORI'), [], {'GOŠKDUBROVNIK'}), 'KADETI 1  ·  JUNIORI 1')
        self.assertEqual(T.make_label('PREKO TRNJA DO ZVIJEZDA', sub('2015.GODIŠTE'), ['NK SESVETE 2015', 'HNK GORICA 2015'], set()), 'GODIŠTE 2015')
        self.assertEqual(T.make_label('PRVI KORACI', sub('2014.'), ['A', 'B'], set()), 'GODIŠTE 2014')
        self.assertEqual(T.make_label('2. LIGA', sub('NK ADRIATIC', 'NK TRNJE'), ['NK Adriatic', 'NK PRIMORAC'], {'NKTRNJE'}), '')  # ime ekipe i ime kluba nisu generacija

    def test_real_team(self):
        for n in ('NK Trnje', 'GNK DINAMO ZAGREB', 'Arzignano', 'HNK ZADAR', 'Ravnice'):
            self.assertTrue(T.real_team(n), n)
        for n in ('B', 'b', 'Centar', 'CENTA', 'Other', 'Abc', '9ka', 'HD', 'test1', 'Teren 8', 'Pitch 2', 'Medulin 3.', 'VALKANE.1', 'Ravnice 1', 'Lijevo', '', None):
            self.assertFalse(T.real_team(n), n)

    def test_core_fullkey_norm(self):
        self.assertEqual(T.fullkey('NK Kustosija'), T.fullkey('NK KUSTOŠIJA'))
        self.assertEqual(T.fullkey('nk "Trnje"'), 'NKTRNJE')
        self.assertEqual({T.core(x) for x in ('Kustošija', 'NK KUSTOSIJA', 'NK KUSTOŠIJA')}, {'KUSTOSIJA'})
        self.assertEqual(T.core('ŽNK Dinamo'), 'DINAMO')
        self.assertEqual(T.core('NK Međimurje Đ'), 'MEDIMURJED')
        self.assertEqual(T.norm('Nk Špansko-2'), 'NKŠPANSKO2')

    def test_fuzzy_logo(self):
        idx = self.idx('NK KUSTOŠIJA', 'GNK ŠIBENIK', 'ŽNK DINAMO', 'NK LOKOMOTIVA', 'ŽNK LOKOMOTIVA', 'RAVNICE')
        f = lambda n, z=('ŽNK',): T.fuzzy_logo(n, idx, z)
        self.assertEqual(f('Kustošija'), ('u:NK KUSTOŠIJA', 'NK KUSTOŠIJA'))
        self.assertEqual(f('NK Kustosija'), ('u:NK KUSTOŠIJA', 'NK KUSTOŠIJA'))
        self.assertEqual(f('HNK Sibenik'), (None, 'drugi prefiks: GNK ŠIBENIK'))
        self.assertEqual(f('NK DINAMO'), (None, 'drugi prefiks: ŽNK DINAMO'))
        self.assertEqual(f('NK HD'), (None, 'prekratko ime'))
        self.assertEqual(f('Hajduk'), (None, 'nema ekipe s grbom'))
        self.assertEqual(f('Lokomotiva'), (None, 'više klubova: NK LOKOMOTIVA, ŽNK LOKOMOTIVA'))
        self.assertEqual(f('ravnice'), ('u:RAVNICE', 'RAVNICE'))
        # namjerna izmjena: ime bez prefiksa ne dobiva grb ženskog kluba; sa ŽNK u imenu i dalje da
        self.assertEqual(f('DINAMO'), (None, 'ženski klub: ŽNK DINAMO'))
        self.assertEqual(f('DINAMO', ()), ('u:ŽNK DINAMO', 'ŽNK DINAMO'))
        self.assertEqual(f('ŽNK Dinamo'), ('u:ŽNK DINAMO', 'ŽNK DINAMO'))

    @staticmethod
    def idx(*imena):
        d = {}
        for n in imena:
            d.setdefault(T.core(n), []).append((T.fullkey(n), G.clean(n), 'u:' + n))
        return d

    def test_isto_kao_stari_prepravak(self):
        """Primjeri iz starog redo-dry runa (docs/thumbs/auto/prepravak.json): iste odluke, osim DINAMO -> ŽNK DINAMO."""
        j = stari('prepravak.json')
        parovi = [x.split(' -> ') for r in j['za_prepravak'] for x in r['nadjeno']]
        ostaju = [k.rsplit(' (', 1) for k in j['ostaju_inicijali']]
        drugi = [r[:-1].split(': ')[1] for _, r in ostaju if r.startswith('drugi prefiks')]
        idx = self.idx(*{nadjen for _, nadjen in parovi}, *drugi)
        self.assertIn(['KUSTOŠIJA', 'NK KUSTOŠIJA'], parovi)
        for ime, nadjen in parovi:
            self.assertEqual(T.fuzzy_logo(ime, idx)[1], nadjen, ime)                    # bez ženskog pravila = stari robot
            if ime != 'DINAMO':
                self.assertEqual(T.fuzzy_logo(ime, idx, ['ŽNK'])[1], nadjen, ime)
        self.assertEqual(T.fuzzy_logo('DINAMO', idx, ['ŽNK']), (None, 'ženski klub: ŽNK DINAMO'))
        self.assertEqual(len(ostaju), 44)
        for ime, razlog in ostaju:
            self.assertEqual(T.fuzzy_logo(ime, idx, ['ŽNK']), (None, razlog[:-1]), ime)
        self.assertIn(['HNK SIBENIK', 'drugi prefiks: GNK ŠIBENIK)'], ostaju)
        for r in j['za_prepravak']:   # stari ih je crtao, znači obje ekipe su mu bile prave
            self.assertTrue(all(T.real_team(n) for n in r['ekipe'].split(' vs ')), r['ekipe'])

    def test_isto_kao_stari_izvjestaj(self):
        """Eventi koje je stari robot preskočio jer nema dvije prave ekipe (docs/thumbs/auto/izvjestaj.json)."""
        linije = stari('izvjestaj.json')['skipped']['nisu prepoznate dvije prave ekipe']
        self.assertEqual(len(linije), 33)
        for l in linije:
            n1, n2 = re.search(r'\[(.*)\]$', l).group(1).split(' / ')
            self.assertFalse(T.real_team(n1) and T.real_team(n2) and T.norm(n1) != T.norm(n2), l)

    def test_vec_napravljeni(self):
        with tempfile.TemporaryDirectory() as d:
            staro, novo = os.path.join(d, 's.jsonl'), os.path.join(d, 'n.jsonl')
            with open(staro, 'w', encoding='utf-8') as f:
                f.write('{"id": "a", "patch": 200}\n{"id": "b", "patch": 404}\nsmece\n{"id": "c", "patch": 200, "redo": true}\n')
            with open(novo, 'w', encoding='utf-8') as f:
                f.write('{"tip": "staro stanje prije PATCH-a", "id": "d"}\n{"tip": "rezultat", "id": "e", "patch": 200, "provjera": "OK"}\n'
                        '{"tip": "rezultat", "id": "f", "patch": 200, "provjera": "NIJE SJELO"}\n')
            self.assertEqual(T.vec_napravljeni(staro, novo, os.path.join(d, 'nema.jsonl')), {'a', 'c', 'e'})


class Zamjene(unittest.TestCase):
    def test_popis_zamjena(self):
        with tempfile.TemporaryDirectory() as d:
            Image.new('RGBA', (10, 10)).save(os.path.join(d, 'hajduk.png'))
            put = os.path.join(d, 'zamjene.json')
            with open(put, 'w', encoding='utf-8') as f:
                json.dump({'_opis': 'x', 'HNK HAJDUK(S)': 'hajduk.png', 'DINAMO': ['dinamo_zagreb.png', '=ŽNK DINAMO'], 'RIJEKA': 'rijeka.png'}, f)
            z = T.ucitaj_zamjene(put)
            idx = {'DINAMO': [('ZNKDINAMO', 'ŽNK DINAMO', 'https://cdn/dinamo.png')]}
            self.assertEqual(T.zamjena_logo('hnk hajduk (s)', z, idx)[0], os.path.join(d, 'hajduk.png'))
            self.assertEqual(T.zamjena_logo('DINAMO', z, idx)[0], 'https://cdn/dinamo.png')   # fajla nema, ide ekipa iz Teams
            self.assertEqual(T.zamjena_logo('RIJEKA', z, idx), (None, None))                  # fajla nema
            self.assertEqual(T.zamjena_logo('NK DINAMO', z, idx), (None, None))               # nije na popisu
            self.assertEqual(T.ucitaj_zamjene(os.path.join(d, 'nema.json')), {})

    def test_stvarni_popis_se_ucitava(self):
        z = T.ucitaj_zamjene(postavke.put(postavke.ucitaj()['thumbs']['zamjene_grbova']))
        self.assertIn(T.fullkey('DINAMO'), z)
        self.assertNotIn(T.fullkey('_opis'), z)


class Slika(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = postavke.ucitaj()
        self.grb, self.logo = os.path.join(self.tmp.name, 'grb.png'), os.path.join(self.tmp.name, 'logo.png')
        probni_grb().save(self.grb)
        probni_grb((30, 160, 60)).save(self.logo)

    def tearDown(self):
        self.tmp.cleanup()

    def ev(self, **k):
        # najgori slučaj za zonu: znakovi ispod crte u imenu domaćina i najduži red s datumom
        return dict(dict(main='NK TRNJE', label='MLAĐI PIONIRI 2', team1='U13_NK VRHNIKA (Đ), Q', team2='NK SESVETSKI KRALJEVAC JUNIORI 1',
                         logo1=self.grb, logo2=None, logo_kategorije=self.logo, start=dt.datetime(2026, 11, 30, 17, tzinfo=dt.timezone.utc)), **k)

    def test_s_logom_kategorije(self):
        out = os.path.join(self.tmp.name, 'a.jpg')
        g = G.napravi(self.ev(), out, self.cfg)
        with Image.open(out) as im:
            self.assertEqual((im.size, im.format), ((1920, 1080), 'JPEG'))
        self.assertLess(os.path.getsize(out), 1_000_000)
        self.assertEqual(set(g), {'oznaka', 'grb1', 'grb2', 'ime1', 'ime2', 'datum', 'logo_kategorije'})
        self.assertEqual(G.u_zoni(g, ZONA), [])
        self.assertLess(g['ime1'][3], 838)           # ime domaćina (sa sjenom) završava iznad zone
        self.assertGreaterEqual(g['datum'][0], 660)  # PONEDJELJAK  ·  30.11.2026. počinje desno od zone
        l, grb = g['logo_kategorije'], g['grb1']
        vel = self.cfg['thumbs']['logo_kategorije']['velicina']
        self.assertLessEqual(max(l[2] - l[0], l[3] - l[1]), min(vel, max(grb[2] - grb[0], grb[3] - grb[1])))
        self.assertLess(l[3], g['oznaka'][1])        # na vrhu, iznad oznake generacije
        self.assertLess(l[2], 960)                   # lijevo uz naziv kategorije
        for k in ('grb1', 'grb2', 'ime1', 'ime2', 'oznaka'):
            self.assertFalse(G.sijece(l, g[k]), k)   # logo ne dira grbove, imena ni oznaku generacije

    def test_bez_loga_i_s_logom_koji_se_ne_da_ucitati(self):
        for lk in (None, os.path.join(self.tmp.name, 'nema.png')):
            _, g = G.slozi(self.ev(logo_kategorije=lk, label='', team1='NK TRNJE'), self.cfg)
            self.assertEqual(set(g), {'grb1', 'grb2', 'ime1', 'ime2', 'datum'})
            self.assertEqual(G.u_zoni(g, ZONA), [])

    def test_logo_iskljucen_i_prevelik(self):
        cfg = dict(self.cfg, thumbs=dict(self.cfg['thumbs'], logo_kategorije={'ukljucen': False}))
        self.assertNotIn('logo_kategorije', G.slozi(self.ev(), cfg)[1])
        cfg['thumbs']['logo_kategorije'] = {'ukljucen': True, 'polozaj': 'sredina', 'velicina': 999, 'prozirnost': 0.5}
        l = G.slozi(self.ev(), cfg)[1]['logo_kategorije']
        self.assertEqual(max(l[2] - l[0], l[3] - l[1]), G.GRB)   # nikad veći od grba ekipe
        self.assertEqual(((l[0] + l[2]) // 2, (l[1] + l[3]) // 2), (960, 520))   # stari način: na sredini, iza VS

    def test_u_zoni_hvata_stari_raspored(self):
        # stari gen_match_thumb.py: ime domaćina na y 815 (okvir do 851), datum centriran (lijevi rub 604)
        self.assertEqual(G.u_zoni({'ime1': (290, 784, 653, 851), 'datum': (604, 999, 1316, 1034), 'grb1': (250, 300, 690, 740)}, ZONA), ['ime1', 'datum'])

    def test_pregled_ima_crveni_okvir_zone(self):
        a, out = os.path.join(self.tmp.name, 'a.jpg'), os.path.join(self.tmp.name, 'p.jpg')
        Image.new('RGB', (1920, 1080), (10, 10, 30)).save(a)
        G.pregled([a, a], out, ZONA)
        with Image.open(out) as im:
            self.assertEqual(im.size, (1920, 270))
            r, g, b = im.getpixel((1, 240))   # lijevi rub okvira zone na prvoj sličici
        self.assertTrue(r > 180 and g < 90 and b < 90, (r, g, b))


K_TRNJE, K_NL, K_KAD, K_BEZ = hid(0xc1), hid(0xc2), hid(0xc3), hid(0xc4)
T_TRNJE, T_ZNK, T_KUST, T_ADR = hid(0xe1), hid(0xe2), hid(0xe3), hid(0xe4)
E_NOVI, E_SVOJ, E_DOB, E_TEST, E_LIVE, E_BEZ, E_CENTAR, E_NL, E_STARI = (hid(n) for n in range(1, 10))


def ev(name, status='vod', cat=K_TRNJE, sub=(), t1=None, t2=None, n=0, **k):
    gi = {'team1': name.split(' vs ')[0], 'team2': name.split(' vs ')[-1]}
    gi.update({'team1Id': t1} if t1 else {}, **({'team2Id': t2} if t2 else {}))
    return dict({'name': name, 'status': status, 'isTest': False, 'startDateTime': '2026-11-30T17:00:00.000Z', 'createdAt': f'2026-11-{n + 1:02d}T10:00:00Z',
                 'categories': [{'main': cat, 'sub': list(sub)}] if cat else [], 'gameInfo': gi, 'thumbnails': {'hd': None, 'user': {}}}, **k)


def svoj(eid):
    return {'hd': f'{CDN}/events/{eid}/thumbnails/rucno.jpeg', 'user': {'hd': f'{CDN}/events/{eid}/thumbnails/rucno.jpeg'}}


class Tok(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, 'out')
        slika = png(probni_grb())
        for p in (mock.patch.object(G, 'CACHE', os.path.join(self.tmp.name, 'cache')),       # grbovi se "skidaju" bez mreže
                  mock.patch.object(G.urllib.request, 'urlopen', lambda req, timeout=0: io.BytesIO(slika))):
            p.start()
            self.addCleanup(p.stop)
        self.stari_log = os.path.join(self.tmp.name, 'stari.jsonl')
        with open(self.stari_log, 'w', encoding='utf-8') as f:
            f.write(json.dumps({'id': E_STARI, 'name': 'NK TRNJE vs Kustošija', 'patch': 200}) + '\n')
        self.cfg = postavke.ucitaj()
        self.cfg['thumbs'] = dict(self.cfg['thumbs'], stari_log=self.stari_log, limit=50, limit_dry_slika=12,
                                  banneri=dict(self.cfg['thumbs']['banneri'], svi_tudji=False))   # testovi bannera; svi_tudji ima svoj test
        self.api = LazniApi(
            eventi={
                E_NOVI: ev('NK TRNJE vs DINAMO', sub=[K_KAD], t1=T_TRNJE, n=9),          # treba thumbnail; DINAMO nema muški grb
                E_NL: ev('NK ADRIATIC vs NK TRNJE', status='upcoming', t1=T_ADR, t2=T_TRNJE, n=8,
                         categories=[{'main': K_TRNJE, 'sub': [K_KAD]}, {'main': K_NL, 'sub': []}]),
                E_SVOJ: ev('NK TRNJE vs NK ADRIATIC', t1=T_TRNJE, t2=T_ADR, n=7, thumbnails=svoj(E_SVOJ)),
                E_DOB: ev('NK ZAPRUĐE vs NK ODRA', cat='6b012f9b6b9d6b74e643af15', n=6),
                E_TEST: ev('NK TRNJE vs NK ADRIATIC', isTest=True, n=5),
                E_LIVE: ev('NK TRNJE vs NK ADRIATIC', status='live', n=4),
                E_BEZ: ev('NK TRNJE vs NK ADRIATIC', cat=None, n=3),
                E_CENTAR: ev('Centar vs CENTAR', n=2),
                E_STARI: ev('NK TRNJE vs Kustošija', t1=T_TRNJE, n=1, thumbnails=svoj(E_STARI)),   # robot ga je već napravio s inicijalima
            },
            ekipe={T_TRNJE: {'name': 'NK TRNJE', 'images': {'logo': CDN + '/teams/trnje/logo.png'}},
                   T_ADR: {'name': 'NK ADRIATIC', 'logo': CDN + '/teams/adriatic/logo.png'},
                   T_ZNK: {'name': 'ŽNK DINAMO', 'logo': CDN + '/teams/znk/logo.png'},
                   T_KUST: {'name': 'NK KUSTOŠIJA', 'logo': CDN + '/teams/kustosija/logo.png'}},
            kategorije={K_TRNJE: {'name': 'NK TRNJE', 'type': 'main', 'logo': CDN + '/categories/trnje.png'},
                        K_NL: {'name': '2. NL KADETI I JUNIORI', 'type': 'main', 'logo': None},
                        K_KAD: {'name': 'NK TRNJE KADETI 1', 'type': 'sub'},
                        '6b012f9b6b9d6b74e643af15': {'name': 'ZIMSKA LIGA DOBERMANN 26/27', 'type': 'main'}})
        self.pocetno = json.dumps(self.api.eventi, sort_keys=True)

    def tearDown(self):
        self.tmp.cleanup()

    def run_robot(self, mode, *argv, api=None):
        px, dn = klijent(mode, api or self.api, self.out, robot='thumbs')
        rc = T.pokreni(px, dn, self.cfg, list(argv))
        dn.zatvori()
        with open(os.path.join(self.out, 'thumbs_zadnji.md'), encoding='utf-8') as f:
            return rc, dn, f.read()

    def patchevi(self, api=None):
        return [(p[1], p[2]) for p in (api or self.api).pisanja()]

    def test_prazan_argv_je_dry_bez_pisanja(self):
        rc, dn, md = self.run_robot('dry')
        self.assertEqual(rc, 0)
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(self.api.uploadi, [])
        self.assertEqual(json.dumps(self.api.eventi, sort_keys=True), self.pocetno)
        self.assertEqual({p['id'] for p in dn.planovi}, {E_NOVI, E_NL})
        self.assertEqual([set(p['novo']) for p in dn.planovi], [{'thumbnails'}] * 2)
        for eid in (E_NOVI, E_NL):
            with Image.open(os.path.join(self.out, 'thumbs_pregled', eid + '.jpg')) as im:
                self.assertEqual(im.size, (1920, 1080))
        self.assertTrue(os.path.exists(os.path.join(self.out, 'thumbs_pregled.jpg')))
        self.assertFalse(os.path.exists(os.path.join(self.out, 'thumbs.jsonl')))
        self.assertIn(f'{E_NOVI} | vod | 2026-11-30 | NK TRNJE | KADETI 1 | NK TRNJE vs DINAMO | grb1=da grb2=da | logo kategorije=da', md)   # DINAMO s popisa zamjena
        self.assertIn(f'{E_NL} | upcoming | 2026-11-30 | 2. NL KADETI I JUNIORI |  | NK ADRIATIC vs NK TRNJE | grb1=da grb2=da | logo kategorije=ne', md)
        for razlog in ('- isTest: 1', '- Dobermann (svoj stil): 1', '- bez kategorije: 1', '- nisu prepoznate dvije prave ekipe: 1', '## Planirano (2)', '## Greške (0)'):
            self.assertIn(razlog, md)
        # vlastiti tuđi thumbnail koji nije banner se ne dira, samo se popisuje
        self.assertNotIn(E_SVOJ, md.split('## Preskočeno')[0])
        self.assertIn(f'  - {E_SVOJ} | 2026-11-30 | NK TRNJE vs NK ADRIATIC | slika na 1 utakmica, 1 par', md)
        self.assertNotIn(E_LIVE, md)

    def test_dry_crta_najvise_limit_dry_slika(self):
        self.cfg['thumbs']['limit_dry_slika'] = 1
        _, dn, md = self.run_robot('dry')
        self.assertEqual(len(dn.planovi), 2)
        self.assertEqual(os.listdir(os.path.join(self.out, 'thumbs_pregled')), [E_NOVI + '.jpg'])

    def test_apply_salje_samo_thumbnails_hd(self):
        rc, dn, md = self.run_robot('apply')
        self.assertEqual(rc, 0)
        self.assertEqual(len(self.api.uploadi), 2)
        self.assertEqual(self.patchevi(), [(f'/events/{E_NOVI}', {'thumbnails': {'hd': 'tmp/slika1.jpeg'}}), (f'/events/{E_NL}', {'thumbnails': {'hd': 'tmp/slika2.jpeg'}})])
        kasnije = json.loads(self.pocetno)
        for eid in (E_SVOJ, E_DOB, E_TEST, E_LIVE, E_BEZ, E_CENTAR, E_STARI):
            self.assertEqual(self.api.eventi[eid], kasnije[eid], eid)
        with open(os.path.join(self.out, 'thumbs.jsonl'), encoding='utf-8') as f:
            L = [json.loads(l) for l in f]
        self.assertEqual([x['tip'] for x in L], ['staro stanje prije PATCH-a', 'rezultat'] * 2)
        self.assertEqual(L[0]['staro'], {'thumbnails': {'hd': None, 'user': {}}})
        self.assertIn('## Postavljeno (2)', md)
        # drugi run nema što raditi: thumbnail je sada vlastiti i ID je u dnevniku
        n = len(self.api.pisanja())
        rc, _, md = self.run_robot('apply')
        self.assertEqual((rc, len(self.api.pisanja())), (0, n))
        self.assertIn('## Postavljeno (0)', md)

    def test_apply_limit(self):
        rc, _, md = self.run_robot('apply', '--limit', '1')
        self.assertEqual([p[0] for p in self.patchevi()], [f'/events/{E_NOVI}'])
        self.assertIn('- limit runa (ide idući put): 1', md)

    def test_apply_ne_prepisuje_thumbnail_koji_je_stigao_u_medjuvremenu(self):
        class Mijenja(LazniApi):
            def __call__(self, method, url, *a, **k):   # netko ručno stavi thumbnail nakon popisa, prije PATCH-a
                if url.split('?')[0].endswith('/events/' + E_NOVI):
                    self.eventi[E_NOVI]['thumbnails'] = svoj(E_NOVI)
                return super().__call__(method, url, *a, **k)
        api = Mijenja(self.api.eventi, self.api.ekipe, self.api.kategorije)
        rc, _, md = self.run_robot('apply', api=api)
        self.assertEqual([p[0] for p in self.patchevi(api)], [f'/events/{E_NL}'])
        self.assertIn('preskočeno: u međuvremenu je dobio vlastiti thumbnail', md)

    def test_apply_nije_sjelo_je_greska(self):
        self.api.ne_sjeda = True
        rc, _, md = self.run_robot('apply')
        self.assertEqual(rc, 1)
        self.assertIn('NIJE SJELO', md)

    def test_prepravak_bez_id_samo_popis(self):
        for mode in ('dry', 'apply'):
            rc, dn, md = self.run_robot(mode, '--prepravak')
            self.assertEqual((rc, self.api.pisanja(), self.api.uploadi, dn.planovi), (0, [], [], []))
            self.assertIn('## Za prepravak (1)', md)
            self.assertIn(f'{E_STARI} | vod | 2026-11-30 | NK TRNJE |  | NK TRNJE vs KUSTOŠIJA | grb1=da grb2=da | logo kategorije=ne | nađeno: KUSTOŠIJA -> NK KUSTOŠIJA', md)
            self.assertNotIn(E_NOVI, md)   # nije robotov thumbnail
        self.assertTrue(os.path.exists(os.path.join(self.out, 'thumbs_prepravak.jpg')))

    def test_prepravak_apply_samo_odobreni_id_iz_dnevnika(self):
        rc, _, md = self.run_robot('apply', '--prepravak', '--id', f'{E_STARI}, {E_SVOJ},{E_NOVI}')
        self.assertEqual(rc, 0)
        self.assertEqual(self.patchevi(), [(f'/events/{E_STARI}', {'thumbnails': {'hd': 'tmp/slika1.jpeg'}})])
        self.assertIn('NISU na popisu za prepravak', md)
        self.assertIn('## Postavljeno (1)', md)
        self.assertNotEqual(self.api.eventi[E_STARI]['thumbnails']['hd'], svoj(E_STARI)['hd'])
        self.assertEqual(self.api.eventi[E_SVOJ]['thumbnails'], svoj(E_SVOJ))

    def test_prepravak_zenski_klub_ostaje_na_inicijalima(self):
        self.api.eventi[E_STARI]['name'] = 'NK TRNJE vs DINAMO'
        self.api.eventi[E_STARI]['gameInfo']['team2'] = 'DINAMO'
        self.cfg = dict(self.cfg, thumbs=dict(self.cfg['thumbs'], zamjene_grbova='nema/zamjene.json'))   # bez popisa zamjena
        rc, _, md = self.run_robot('apply', '--prepravak', '--id', E_STARI)
        self.assertEqual(self.api.pisanja(), [])
        self.assertIn('## Za prepravak (0)', md)
        self.assertIn('- DINAMO (ženski klub: ŽNK DINAMO): 1', md)

    def test_prepravak_dinamo_s_popisa_zamjena(self):
        self.api.eventi[E_STARI]['name'] = 'NK TRNJE vs DINAMO'
        self.api.eventi[E_STARI]['gameInfo']['team2'] = 'DINAMO'
        rc, _, md = self.run_robot('dry', '--prepravak')
        self.assertEqual(self.api.pisanja(), [])
        self.assertIn('## Za prepravak (1)', md)
        self.assertIn('nađeno: DINAMO -> popis zamjena:', md)

    # ---------- generički banner na tuđim eventima ----------
    def s_bannerom(self):
        E_B1, E_B2 = hid(21), hid(22)
        self.api.eventi[E_B1] = ev('NK ADRIATIC vs NK KUSTOŠIJA', cat=K_NL, t1=T_ADR, t2=T_KUST, n=11, thumbnails=svoj(E_B1))
        self.api.eventi[E_B2] = ev('NK KUSTOŠIJA vs NK TRNJE', cat=K_NL, t1=T_KUST, t2=T_TRNJE, n=12, thumbnails=svoj(E_B2))
        return E_B1, E_B2

    def test_banner_se_samo_popise_dok_je_mijenjaj_iskljucen(self):
        E_B1, E_B2 = self.s_bannerom()
        self.cfg['thumbs']['banneri'] = {'ukljuceno': True, 'mijenjaj': False, 'min_parova': 2}
        rc, _, md = self.run_robot('apply')
        self.assertEqual(rc, 0)
        self.assertEqual({p[0] for p in self.patchevi()}, {f'/events/{E_NOVI}', f'/events/{E_NL}'})
        self.assertIn('## Banneri koje bi robot zamijenio (3', md)   # ista probna slika je i na E_SVOJ (treći par)

    def test_banner_se_zamijeni_a_slika_jednog_para_ostaje(self):
        E_B1, E_B2 = self.s_bannerom()
        self.api.eventi[E_SVOJ]['gameInfo'] = dict(self.api.eventi[E_B1]['gameInfo'])   # isti par kao B1: uzvrat
        del self.api.eventi[E_B2]
        self.cfg['thumbs']['banneri'] = {'ukljuceno': True, 'mijenjaj': True, 'min_parova': 2}
        rc, _, md = self.run_robot('apply')
        self.assertNotIn(f'/events/{E_B1}', {p[0] for p in self.patchevi()})   # jedan par ekipa: nije banner
        self.api.eventi[E_B2] = ev('NK KUSTOŠIJA vs NK TRNJE', cat=K_NL, t1=T_KUST, t2=T_TRNJE, n=12, thumbnails=svoj(E_B2))
        rc, _, md = self.run_robot('apply')
        self.assertEqual(rc, 0)
        for eid in (E_B1, E_B2, E_SVOJ):
            self.assertIn(f'/events/{eid}', {p[0] for p in self.patchevi()})
            self.assertNotIn('rucno', self.api.eventi[eid]['thumbnails']['hd'])
        self.assertIn('banner (ista slika na 3 utakmica (2 različitih parova))', md)
        n = len(self.api.pisanja())
        self.run_robot('apply')
        self.assertEqual(len(self.api.pisanja()), n)   # drugi put ih ne dira: sad su u dnevniku robota

    def test_svi_tudji_mijenja_i_sliku_jednog_para(self):
        E_B1, E_B2 = self.s_bannerom()
        self.api.eventi[E_SVOJ]['gameInfo'] = dict(self.api.eventi[E_B1]['gameInfo'])
        del self.api.eventi[E_B2]
        self.cfg['thumbs']['banneri'] = {'ukljuceno': True, 'mijenjaj': True, 'min_parova': 2, 'svi_tudji': True}
        rc, _, md = self.run_robot('apply')
        self.assertEqual(rc, 0)
        for eid in (E_B1, E_SVOJ):
            self.assertIn(f'/events/{eid}', {p[0] for p in self.patchevi()})
        self.assertIn('banner (tuđi thumbnail)', md)

    def test_banner_ostaje_kad_fali_grb_i_na_turniru(self):
        E_B1, E_B2 = self.s_bannerom()
        self.api.eventi[E_B2]['gameInfo'] = {'team1': 'NK KUSTOŠIJA', 'team2': 'NK NEPOZNATI', 'team1Id': T_KUST}
        self.cfg['thumbs']['banneri'] = {'ukljuceno': True, 'mijenjaj': True, 'min_parova': 2}
        rc, _, md = self.run_robot('apply')
        self.assertNotIn(f'/events/{E_B2}', {p[0] for p in self.patchevi()})
        self.assertIn(f'/events/{E_B1}', {p[0] for p in self.patchevi()})
        self.assertIn('banner ostaje jer fali grb', md)
        n = len(self.api.pisanja())
        E_B3 = hid(23)
        self.api.eventi[E_B3] = ev('NK ADRIATIC vs NK TRNJE', cat=K_NL, t1=T_ADR, t2=T_TRNJE, n=13, thumbnails=svoj(E_B3))
        self.cfg['thumbs']['banneri']['preskoci_main'] = {K_NL: 'turnir'}
        self.run_robot('apply')
        self.assertEqual(len(self.api.pisanja()), n)

    def test_banner_iskljucen_ne_dira_nista(self):
        self.s_bannerom()
        self.cfg['thumbs']['banneri'] = {'ukljuceno': False, 'mijenjaj': True}
        self.run_robot('apply')
        self.assertEqual({p[0] for p in self.patchevi()}, {f'/events/{E_NOVI}', f'/events/{E_NL}'})


class Banneri(unittest.TestCase):
    def test_otisak_isti_nakon_smanjenja_i_jpega(self):
        im = Image.new('RGB', (1290, 720), (10, 20, 60))
        d = ImageDraw.Draw(im)
        d.rectangle([100, 100, 900, 400], fill=(230, 180, 40)); d.ellipse([800, 300, 1200, 700], fill=(250, 250, 250))
        def bajtovi(x, fmt, **k):
            b = io.BytesIO(); x.save(b, fmt, **k); return b.getvalue()
        h1, h2 = T.otisak(bajtovi(im, 'PNG')), T.otisak(bajtovi(im.resize((960, 536)), 'JPEG', quality=70))
        self.assertLessEqual(T.razlika(h1, h2), 6)
        d.rectangle([150, 450, 600, 700], fill=(200, 0, 0))
        self.assertGreater(T.razlika(h1, T.otisak(bajtovi(im, 'PNG'))), 6)

    def test_nadji_bannere(self):
        A, B, C = frozenset('ab'), frozenset('cd'), frozenset('ef')
        h, h_slican, drugi = '0' * 64, '0' * 63 + '3', 'f' * 64
        self.assertEqual(T.nadji_bannere([(1, h, A), (2, h, A), (3, drugi, B)], min_parova=2), {})
        r = T.nadji_bannere([(1, h, A), (2, h_slican, B), (3, drugi, C)], min_parova=2)
        self.assertEqual(set(r), {1, 2})
        self.assertEqual(set(T.nadji_bannere([(3, drugi, C)], poznati=['f' * 63 + 'e'])), {3})
        self.assertEqual(T.nadji_bannere([(1, h, A), (2, h, B)], min_parova=3), {})
        self.assertEqual(set(T.nadji_bannere([(1, h, A), (2, h, B)], min_parova=2)), {1, 2})   # 10.12.: 2 para je dosta


if __name__ == '__main__':
    unittest.main()
