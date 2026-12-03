import copy, json, os, tempfile, unittest

from legacy_auto import postavke
from legacy_auto.roboti import fix_vods as fv
from legacy_auto.roboti.cijeli_prijenosi import vrijeme as T
from legacy_auto.tests.lazni import CDN, LazniApi, klijent

CFG = postavke.ucitaj()
DOB, MOJE = CFG['dobermann'], CFG['fix_vods']
MAIN, SEZONA, SK = DOB['main'], DOB['sezona'], DOB['skupine']
DRUGI = {'main': 'd' * 24, 'sub': ['e' * 24]}
PANO = 'https://d2xmwwnz8ujmjr.cloudfront.net/legacysports/x/venue_hls/pano_hls/pano-thumbnail.jpeg'
GOTOVO = {'vodCommerceType': 'members', 'thumbnails': {'hd': CDN + '/events/x/thumbnails/a.jpeg'}}   # naplata za 5.12. i vlastita slika
RASPORED = [
    {'start': '2026-12-05T07:15:00Z', 'group': '2019 B2', 'home': 'ŽNK DINAMO', 'away': 'NK ZELENGAJ B', 'homeId': 'a1', 'awayId': 'a2', 'oldEventId': 'old1'},
    {'start': '2026-12-05T07:50:00Z', 'group': '2020 A', 'home': 'NK RUDEŠ', 'away': 'MŠN LAVIĆI', 'homeId': 'b1', 'awayId': 'b2', 'oldEventId': 'old2'},
    {'start': '2026-12-05T07:58:00Z', 'group': '2020 A', 'home': 'NK RUDEŠ', 'away': 'NK ZAGOREC A', 'homeId': 'c1', 'awayId': 'c2'},
]


def spoji(start, kraj):
    m = fv.spoji(T(start), T(kraj), RASPORED, MOJE['tolerancija_prije_min'], MOJE['pomak_starta_s'])
    return m and m['homeId']


def vod(name='ŽNK DINAMO vs NK ZELENGAJ B', start='2026-12-05T07:13:00Z', kraj='2026-12-05T07:47:00Z', **jos):
    return dict({'name': name, 'status': 'vod', 'clubId': DOB['klub'], 'createdAt': '2026-12-05T20:00:00Z',
                 'startDateTime': start, 'endDateTime': kraj, 'categories': [DRUGI, {'main': MAIN, 'sub': [SEZONA]}],
                 'gameInfo': {'team1': 'DMC-336', 'team2': 'DMC-325', 'type': 'game'},
                 'vodCommerceType': 'premium', 'thumbnails': {'hd': PANO, 'user': {}}}, **jos)


class Logika(unittest.TestCase):
    def test_spajanje_po_vremenu(self):
        self.assertEqual(spoji('2026-12-05T07:13:00Z', '2026-12-05T07:47:00Z'), 'a1')
        # rub tolerancije: tekma smije početi najviše 10 min prije snimke
        self.assertEqual(spoji('2026-12-05T07:25:00Z', '2026-12-05T07:45:00Z'), 'a1')
        self.assertIsNone(spoji('2026-12-05T07:26:00Z', '2026-12-05T07:45:00Z'))
        # rub kraja: tekma koja počinje točno na kraju snimke još je kandidat, minutu kasnije nije
        self.assertEqual(spoji('2026-12-05T07:30:00Z', '2026-12-05T07:50:00Z'), 'b1')
        self.assertIsNone(spoji('2026-12-05T07:30:00Z', '2026-12-05T07:49:00Z'))
        # dvije susjedne: bira onu kojoj je start najbliže 5 min nakon starta snimke
        self.assertEqual(spoji('2026-12-05T07:44:00Z', '2026-12-05T08:20:00Z'), 'b1')   # +6 min prema +14 min
        self.assertEqual(spoji('2026-12-05T07:52:00Z', '2026-12-05T08:20:00Z'), 'c1')   # -2 min prema +6 min
        self.assertEqual(spoji('2026-12-05T07:20:00Z', '2026-12-05T08:00:00Z'), 'a1')   # -5 min prema +30 i +38 min
        self.assertIsNone(spoji('2026-12-06T07:13:00Z', '2026-12-06T07:47:00Z'))

    def test_filter_kandidata(self):
        r = lambda a, prisiljen=False: fv.razlog_preskoka(a, DOB, MOJE, '2026-12-05', prisiljen)
        self.assertIsNone(r(vod()))
        self.assertEqual(r(vod(clubId='x')), 'nije Dobermann')
        self.assertEqual(r(vod(createdAt='2026-12-04T23:59:00Z')), 'starija od --od')
        self.assertEqual(r(vod(kraj='2026-12-05T08:04:00Z')), 'dulja od tekme')          # 51 min
        self.assertIsNone(r(vod(kraj='2026-12-05T08:03:00Z')))                           # 50 min
        self.assertEqual(r(vod('TEST 82')), 'TEST')
        self.assertEqual(r(vod(categories=[{'main': MAIN, 'sub': [DOB['cijeli_sub']]}])), 'u CIJELI PRIJENOSI')
        gotova = vod('2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B', categories=[{'main': MAIN, 'sub': [SEZONA, SK['2019 B2']]}], **GOTOVO)
        self.assertEqual(r(gotova), 'već sređena')
        self.assertIsNone(r(gotova, True))                                                # --prisili vrijedi i za sređenu
        self.assertIsNone(r(vod('TEST', kraj='2026-12-05T12:00:00Z'), True))
        self.assertEqual(r(vod(clubId='x'), True), 'nije Dobermann')

    def test_vec_sredjen(self):
        self.assertFalse(fv.sredjen(vod(), DOB))
        self.assertFalse(fv.sredjen(vod('2019 B2 · A vs B'), DOB))                                                    # naziv da, skupina ne
        self.assertFalse(fv.sredjen(vod('2019 B2 · A vs B', categories=[{'main': MAIN, 'sub': [SK['2020 A']]}]), DOB))  # kriva skupina
        self.assertFalse(fv.sredjen(vod('2019 B2 · bez ekipa', categories=[{'main': MAIN, 'sub': [SK['2019 B2']]}]), DOB))
        kat = [{'main': MAIN, 'sub': [SEZONA, SK['2019 B2']]}]
        self.assertTrue(fv.sredjen(vod('2019 B2 · A vs B', categories=kat, **GOTOVO), DOB))
        # napola sređena (pao korak naplate ili slike) ostaje kandidat
        self.assertFalse(fv.sredjen(vod('2019 B2 · A vs B', categories=kat, **dict(GOTOVO, vodCommerceType='premium')), DOB))
        self.assertFalse(fv.sredjen(vod('2019 B2 · A vs B', categories=kat, vodCommerceType='members'), DOB))


class Tok(unittest.TestCase):
    K1, BEZ, GOTOVA, TUDJA, DUGA, DEC12 = ('%x' % i * 24 for i in range(1, 7))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = self.tmp.name
        self.api = LazniApi({
            self.K1: vod(),
            self.BEZ: vod('NK A vs NK B', start='2026-12-05T15:00:00Z', kraj='2026-12-05T15:34:00Z'),
            self.GOTOVA: vod('2020 A · NK RUDEŠ vs MŠN LAVIĆI', start='2026-12-05T07:48:00Z', kraj='2026-12-05T08:22:00Z',
                             categories=[{'main': MAIN, 'sub': [SEZONA, SK['2020 A']]}], **GOTOVO),
            self.TUDJA: vod(clubId='x' * 24),
            self.DUGA: vod('DOBERMANN SUBOTA 1', start='2026-12-05T07:00:00Z', kraj='2026-12-05T12:25:00Z'),
        })
        self.cfg = copy.deepcopy(CFG)
        self.cfg['ekipe_live']['raspored_json'] = os.path.join(self.out, 'raspored.json')
        self.cfg['fix_vods']['thumb_mape'] = [os.path.join(self.out, 'nema'), os.path.join(self.out, 'slike')]
        with open(self.cfg['ekipe_live']['raspored_json'], 'w', encoding='utf-8') as f:
            json.dump(RASPORED + [dict(RASPORED[0], start='2026-12-12T07:15:00Z', oldEventId='old9')], f, ensure_ascii=False)
        os.makedirs(os.path.join(self.out, 'slike'))
        for ime in ('old1', self.DEC12):
            with open(os.path.join(self.out, 'slike', ime + '.jpg'), 'wb') as f:
                f.write(b'jpg')
        self.stanje = copy.deepcopy(self.api.eventi)

    def tearDown(self):
        self.tmp.cleanup()

    def patchevi(self, eid):
        return [b for m, p, b in self.api.pisanja() if p == f'/events/{eid}']

    def test_dry_ne_pise_nista(self):
        px, dn = klijent('dry', self.api, self.out)
        self.assertEqual(fv.pokreni(px, dn, self.cfg, ['--od', '2026-12-05']), 0)
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(self.api.uploadi, [])
        self.assertEqual([p['id'] for p in dn.planovi], [self.K1] * 3)
        with open(os.path.join(self.out, 'test_zadnji.md'), encoding='utf-8') as f:
            izvjestaj = f.read()
        self.assertIn(f'NEMA {self.BEZ}', izvjestaj)
        self.assertIn('-> 2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B', izvjestaj)

    def test_apply(self):
        px, dn = klijent('apply', self.api, self.out)
        self.assertEqual(fv.pokreni(px, dn, self.cfg, ['--od', '2026-12-05']), 0)
        self.assertEqual(self.patchevi(self.K1), [
            {'name': '2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B',
             'categories': [DRUGI, {'main': MAIN, 'sub': [SEZONA, SK['2019 B2']]}],
             'gameInfo': {'team1Id': 'a1', 'team2Id': 'a2'}},
            {'vodCommerceType': 'members'},
            {'thumbnails': {'hd': 'tmp/slika1.jpeg'}},
        ])
        self.assertEqual(len(self.api.pisanja()), 3)
        for eid in (self.BEZ, self.GOTOVA, self.TUDJA, self.DUGA):                        # snimka bez tekme i ostale nisu dirane
            self.assertEqual(self.api.eventi[eid], self.stanje[eid])
        self.assertEqual(self.api.eventi[self.K1]['gameInfo']['team1'], 'DMC-336')
        self.assertEqual(fv.pokreni(px, dn, self.cfg, ['--od', '2026-12-05']), 0)         # drugi prolaz: već sređena
        self.assertEqual(len(self.api.pisanja()), 3)

    def test_premium_od_i_slika_po_id_snimke(self):
        self.api.eventi[self.DEC12] = vod(start='2026-12-12T07:13:00Z', kraj='2026-12-12T07:47:00Z', vodCommerceType='members')
        px, dn = klijent('apply', self.api, self.out)
        self.assertEqual(fv.pokreni(px, dn, self.cfg, ['--od', '2026-12-05', '--samo', self.DEC12]), 0)
        self.assertEqual([list(b) for b in self.patchevi(self.DEC12)], [['name', 'categories', 'gameInfo'], ['vodCommerceType'], ['thumbnails']])
        self.assertEqual(self.api.eventi[self.DEC12]['vodCommerceType'], 'premium')
        self.assertEqual(len(self.api.pisanja()), 3)                                      # --samo: K1 nije diran

    def test_prisili(self):
        px, dn = klijent('apply', self.api, self.out)
        self.assertEqual(fv.pokreni(px, dn, self.cfg, ['--od', '2026-12-05', '--samo', self.BEZ, '--prisili', f'{self.BEZ}=old2']), 0)
        self.assertEqual(self.api.eventi[self.BEZ]['name'], '2020 A · NK RUDEŠ vs MŠN LAVIĆI')
        self.assertEqual(self.patchevi(self.K1), [])
        # nepoznat oldEventId i ID kojeg nema među VOD-ovima su greška, ništa se ne šalje
        n = len(self.api.pisanja())
        self.assertEqual(fv.pokreni(px, dn, self.cfg, ['--samo', 'f' * 24, '--prisili', f'{self.K1}=nema']), 1)
        self.assertEqual(len(self.api.pisanja()), n)

    def test_vlastiti_thumbnail_ostaje_i_404(self):
        self.api.eventi[self.K1]['thumbnails'] = {'hd': CDN + '/events/x/thumbnails/moj.jpeg'}
        self.api.eventi[self.BEZ].update(startDateTime='2026-12-05T07:48:00Z', endDateTime='2026-12-05T08:22:00Z')
        self.api.patch_status[self.BEZ] = 404
        px, dn = klijent('apply', self.api, self.out)
        self.assertEqual(fv.pokreni(px, dn, self.cfg, ['--od', '2026-12-05']), 1)
        self.assertEqual([list(b) for b in self.patchevi(self.K1)], [['name', 'categories', 'gameInfo'], ['vodCommerceType']])
        self.assertEqual(len(self.patchevi(self.BEZ)), 1)                                 # nakon 404 dalje ne pokušava


if __name__ == '__main__':
    unittest.main()
