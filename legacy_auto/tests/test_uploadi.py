import copy, json, os, tempfile, unittest
from unittest import mock

from legacy_auto import dnevnik, postavke
from legacy_auto.roboti import uploadi as U
from legacy_auto.tests.lazni import CDN, LazniApi, klijent

CFG = postavke.ucitaj()
DOB, TT = CFG['dobermann'], CFG['tika_taka']
SUB_A, SUB_B = 'a1' * 12, 'b1' * 12
LIVE_D, LIVE_T = 'd0' * 12, 'e0' * 12
RASPORED = [
    {'start': '2026-12-20T07:15:00Z', 'group': '2020 B', 'home': 'NK MLADOST (B) B', 'away': 'NK TRNJE B', 'homeId': 'm1', 'awayId': 't1', 'eventId': LIVE_D},
    {'start': '2026-12-20T07:50:00Z', 'group': '2020 B', 'home': 'NK GORICA B', 'away': 'NK TRNJE B', 'homeId': 'g1', 'awayId': 't1', 'eventId': LIVE_D},
    {'start': '2026-12-20T08:30:00Z', 'group': 'TIKA TAKA 2018', 'home': 'NK SLAVEN  A', 'away': 'NK NOVI PROTIVNIK', 'eventId': LIVE_T,
     'name': 'TIKA TAKA · BORONGAJ T2 · 2018 · NK SLAVEN A vs NK NOVI PROTIVNIK'},
]


def upload(naziv, start, kraj, klub=DOB['klub'], kamera='B13572', **jos):
    main, sub = (DOB['main'], [DOB['sezona']]) if klub == DOB['klub'] else (TT['main'], [])
    return dict({'name': naziv, 'status': 'vod', 'streamType': 'vod', 'clubId': klub, 'createdAt': '2026-12-21T10:00:00Z',
                 'startDateTime': start, 'endDateTime': kraj, 'system': {'id': 's', 'name': kamera}, 'commerceType': 'premium',
                 'vodCommerceType': 'premium', 'categories': [{'main': main, 'sub': sub}], 'gameInfo': {'team1Id': 'm1', 'team2Id': 't1'},
                 'thumbnails': {'hd': 'https://x/pano-thumbnail.jpeg'}, 'urls': {'hd': 'https://x/hd.m3u8'}}, **jos)


GORICA = upload('NK MLADOST (B) B vs NK TRNJE B', '2026-12-20T07:47:00Z', '2026-12-20T08:26:00Z')
SLAVEN = upload('NK SLAVEN A vs NK NOVI PROTIVNIK -VK', '2026-12-20T08:27:00Z', '2026-12-20T09:18:00Z', TT['klub'], 'B13567')
KATEGORIJE = {DOB['main']: {'name': 'DOBERMANN', 'type': 'main'}, TT['main']: {'name': 'ZIMSKA LIGA TIKA TAKA', 'type': 'main'},
              SUB_A: {'name': 'NK SLAVEN', 'relations': {TT['main']: 1}}, SUB_B: {'name': 'NK NOVI PROTIVNIK', 'relations': {TT['main']: 2}}}
GRB = os.path.join(postavke.put('docs/grbovi_hd'), 'odra.png')
EKIPE = {'s1': {'name': 'NK SLAVEN A', 'images': {'logo': {'url': 'https://x/s.png'}}}, 'i1': {'name': 'NK NOVI PROTIVNIK', 'images': {'logo': {'url': 'https://x/i.png'}}}}


class Vezanje(unittest.TestCase):
    def tekma(self, sat, home, away, kamera='82', grupa='2018 A'):
        return dict(od=U.vrijeme(f'2026-12-19T{sat}:00Z'), home=home, away=away, kamera=kamera, grupa=grupa)

    def povezi(self, sat, naziv, tekme, kamera='82'):
        return U.povezi(dict(od=U.vrijeme(f'2026-12-19T{sat}:00Z'), naziv=naziv, kamera=kamera), tekme, CFG['uploadi'])

    def test_imena(self):
        for a, b, ocekivano in (('NK UTRINA VK', 'NK UTRINA KRULJAC', 1), ('NK SAVA ZAGREB', 'NK SAVA (Z)', 1), ('Nk Kustosija', 'NK KUSTOŠIJA', 2),
                                ('NK SLAVEN BELUPO A', 'NK SLAVEN BELUPO B', 0), ('NK ZAGREB CITY', 'NK ZAGREB A', 0), ('NK TRNJE', 'NK TRNJE BJ', 1),
                                ('NK ZAGREB CITY 2017', 'NK ZAGREB CITY 2018', 0), ('NK ODRA', 'NK DUBRAVA', 0), ('?', '?', 0)):
            self.assertEqual(U.slaganje(a, b), ocekivano, (a, b))
            self.assertEqual(U.slaganje(b, a), ocekivano, (b, a))

    def test_dijelovi(self):
        self.assertEqual(U.dijelovi('2020 A · NK X vs NK Y'), ('2020 A', 'NK X', 'NK Y', ''))
        self.assertEqual(U.dijelovi('NK PONIKVE vs NK ZAGREB CITY -2pol'), ('', 'NK PONIKVE', 'NK ZAGREB CITY', '2'))
        self.assertEqual(U.dijelovi('Snimka 1')[:3], ('', '', ''))

    def test_isti_par_dvaput_bira_termin(self):
        t = [self.tekma('08:00', 'NK TRNJE', 'NK KURILOVEC'), self.tekma('09:00', 'NK TRNJE', 'NK KURILOVEC')]
        self.assertIs(self.povezi('08:54', 'NK TRNJE vs NK KURILOVEC', t)[0], t[1])

    def test_stari_naziv_u_appu(self):
        t = [self.tekma('07:15', 'NK MLADOST (B) B', 'NK TRNJE B'), self.tekma('07:50', 'NK GORICA B', 'NK TRNJE B')]
        self.assertIs(self.povezi('07:47', 'NK MLADOST (B) B vs NK TRNJE B', t)[0], t[1])
        self.assertIsNone(self.povezi('07:47', 'NK MLADOST (B) B vs NK TRNJE B', t, kamera='63')[0])   # druga kamera: ne nagađa

    def test_nesigurno_se_ne_veze(self):
        t = [self.tekma('08:00', 'NK ODRA', 'NK DUBRAVA')]
        self.assertIsNone(self.povezi('08:00', 'NK RUDEŠ vs NK JARUN', t)[0])
        self.assertIsNone(self.povezi('08:00', 'Snimka 1', t)[0])
        self.assertIsNone(self.povezi('10:00', 'NK ODRA vs NK DUBRAVA', t)[0])
        self.assertIsNone(self.povezi('08:15', '2015 · NK ODRA vs NK DUBRAVA', t)[0])                 # godište se ne slaže


class Robot(unittest.TestCase):
    def setUp(self):
        self.out = tempfile.mkdtemp()
        r = os.path.join(self.out, 'raspored.json')
        with open(r, 'w', encoding='utf-8') as f:
            json.dump(RASPORED, f)
        self.cfg = copy.deepcopy(CFG)
        self.cfg['ekipe_live']['raspored_json'] = r
        pravi = U.G.load_logo
        for p in (mock.patch.object(U.G, 'load_logo', lambda s: pravi(GRB if s and s.startswith('https://') else s)),
                  mock.patch.object(dnevnik, 'sada', lambda: U.vrijeme('2026-12-21T12:00:00Z'))):
            p.start()
            self.addCleanup(p.stop)

    def pokreni(self, eventi, mode='apply', traje=2300, ekipe=EKIPE):
        live = {LIVE_D: {'name': 'live', 'system': {'name': 'B13572'}}, LIVE_T: {'name': 'live', 'system': {'name': 'B13567'}}}
        self.api = LazniApi({**live, **eventi}, ekipe, KATEGORIJE)
        px, dn = klijent(mode, self.api, self.out, 'uploadi')
        kod = U.pokreni(px, dn, self.cfg, [], trajanje=lambda a: traje)
        with open(dn.put('uploadi_zadnji.md'), encoding='utf-8') as f:
            return kod, f.read()

    def test_sredi_obje_lige_i_drugi_run_ne_dira(self):
        kod, tekst = self.pokreni({'g' * 24: GORICA, 's' * 24: SLAVEN})
        self.assertEqual(kod, 0, tekst)
        g, s = self.api.eventi['g' * 24], self.api.eventi['s' * 24]
        self.assertEqual(g['name'], '2020 B · NK GORICA B vs NK TRNJE B')
        self.assertEqual(g['categories'], [{'main': DOB['main'], 'sub': [DOB['sezona'], DOB['skupine']['2020 B']]}])
        self.assertEqual((g['gameInfo']['team1Id'], g['gameInfo']['team2Id']), ('g1', 't1'))
        self.assertEqual(s['name'], 'TIKA TAKA · BORONGAJ T2 · 2018 · NK SLAVEN A vs NK NOVI PROTIVNIK')
        self.assertEqual(s['categories'], [{'main': TT['main'], 'sub': [SUB_A, SUB_B]}])
        self.assertEqual((s['gameInfo']['team1Id'], s['gameInfo']['team2Id']), ('s1', 'i1'))
        for e in (g, s):
            self.assertIn(CDN + '/events/', e['thumbnails']['hd'])
        self.assertIn('categories', self.api.pisanja()[-1][2])      # kategorija je zadnja izmjena
        kod, _ = self.pokreni({'g' * 24: g, 's' * 24: s})
        self.assertEqual((kod, self.api.pisanja()), (0, []))

    def test_dry_ne_pise(self):
        self.pokreni({'g' * 24: GORICA}, 'dry')
        self.assertEqual(self.api.pisanja(), [])

    def test_kopija_i_nepoznato_se_ne_diraju_i_jave_se_jednom(self):
        nep = dict(GORICA, name='NK RUDEŠ vs NK JARUN')
        eventi = {'g' * 24: GORICA, 'h' * 24: dict(GORICA), 'n' * 24: nep}
        kod, tekst = self.pokreni(eventi)
        self.assertEqual(kod, 1)
        self.assertIn('kopija', tekst)
        self.assertEqual({p[1] for p in self.api.pisanja()}, {'/events/' + 'g' * 24})
        kod, tekst = self.pokreni({k: self.api.eventi[k] for k in eventi})
        self.assertEqual((kod, self.api.pisanja()), (0, []))
        self.assertIn('Treba pogledati (2)', tekst)

    def test_ceka_video_i_naplatu(self):
        svjez = dict(GORICA, createdAt='2026-12-21T11:00:00Z')
        self.assertEqual(self.pokreni({'g' * 24: svjez}, traje=0)[0], 0)
        self.assertEqual(self.api.pisanja(), [])
        kod, tekst = self.pokreni({'g' * 24: dict(GORICA, vodCommerceType='members')})
        self.assertEqual((kod, self.api.pisanja()), (1, []))
        self.assertIn('naplata je members', tekst)

    def test_bez_grba_nema_inicijala(self):
        kod, tekst = self.pokreni({'s' * 24: SLAVEN}, ekipe={'s1': EKIPE['s1'], 'i1': {'name': 'NK NOVI PROTIVNIK'}})
        self.assertIn('nema grba: NK NOVI PROTIVNIK', tekst)
        self.assertEqual(self.api.uploadi, [])
        self.assertEqual(self.api.eventi['s' * 24]['categories'][0]['sub'], [SUB_A, SUB_B])


if __name__ == '__main__':
    unittest.main()
