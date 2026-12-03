import copy, json, os, tempfile, unittest

from PIL import ImageChops

from legacy_auto import postavke
from legacy_auto.roboti import cijeli_prijenosi as cp, cijeli_slika
from legacy_auto.tests.lazni import CDN, LazniApi, klijent

CFG = postavke.ucitaj()
DOB = CFG['dobermann']
MAIN, CIJELI, SEZONA = DOB['main'], DOB['cijeli_sub'], DOB['sezona']
DRUGI = {'main': 'd' * 24, 'sub': ['e' * 24]}
PANO = 'https://d2xmwwnz8ujmjr.cloudfront.net/legacysports/x/venue_hls/pano_hls/pano-thumbnail.jpeg'
T = cp.vrijeme


def ev(name='DOBERMANN SUBOTA 1', status='vod', start='2026-12-05T07:00:00Z', kraj='2026-12-05T12:25:00Z', **jos):
    return dict({'name': name, 'status': status, 'startDateTime': start, 'endDateTime': kraj,
                 'categories': [DRUGI, {'main': MAIN, 'sub': [SEZONA, DOB['skupine']['2020 B']]}],
                 'gameInfo': {'team1Id': '1' * 24, 'team2Id': '2' * 24, 'type': 'game'},
                 'vodCommerceType': 'premium', 'thumbnails': {'hd': PANO, 'user': {}}}, **jos)


class Logika(unittest.TestCase):
    def test_naziv(self):
        self.assertEqual(cp.naziv(T('2026-11-29T07:00:00Z'), T('2026-11-29T12:25:00Z')), 'Nedjelja 29.11. · Cijeli prijenos 08:00–13:25')
        self.assertEqual(cp.naziv(T('2026-12-05T06:55:00.000Z'), T('2026-12-05T12:25:00.000Z')), 'Subota 5.12. · Cijeli prijenos 07:55–13:25')
        # ljetno vrijeme (+2)
        self.assertEqual(cp.naziv(T('2027-04-03T07:00:00Z'), T('2027-04-03T12:00:00Z')), 'Subota 3.4. · Cijeli prijenos 09:00–14:00')
        # kraj iza ponoći: dan je dan početka
        self.assertEqual(cp.naziv(T('2026-12-05T22:30:00Z'), T('2026-12-06T00:30:00Z')), 'Subota 5.12. · Cijeli prijenos 23:30–01:30')
        # UTC je još subota, a lokalno već nedjelja
        self.assertEqual(cp.naziv(T('2026-12-05T23:30:00Z'), T('2026-12-06T01:00:00Z')), 'Nedjelja 6.12. · Cijeli prijenos 00:30–02:00')

    def test_kategorije_ne_gaze_druge_main_blokove(self):
        stare = [DRUGI, {'main': MAIN, 'sub': [SEZONA, 'x']}, {'main': 'f' * 24, 'sub': []}]
        self.assertEqual(cp.kategorije(stare, MAIN, [CIJELI]), [DRUGI, {'main': MAIN, 'sub': [CIJELI]}, {'main': 'f' * 24, 'sub': []}])
        self.assertEqual(stare[1]['sub'], [SEZONA, 'x'])                       # ulaz nije diran
        self.assertEqual(cp.kategorije([DRUGI], MAIN, [CIJELI]), [DRUGI, {'main': MAIN, 'sub': [CIJELI]}])
        self.assertEqual(cp.kategorije(None, MAIN, [CIJELI]), [{'main': MAIN, 'sub': [CIJELI]}])
        dupli = [{'main': MAIN, 'sub': ['x']}, {'main': MAIN, 'sub': ['y']}]
        self.assertEqual(cp.kategorije(dupli, MAIN, [CIJELI]), [{'main': MAIN, 'sub': [CIJELI]}])

    def test_naplata_po_datumu(self):
        self.assertEqual(cp.naplata(T('2026-12-06T07:00:00Z'), '2026-12-12'), 'members')
        self.assertEqual(cp.naplata(T('2026-12-11T22:59:00Z'), '2026-12-12'), 'members')   # lokalno 11.12. 23:59
        self.assertEqual(cp.naplata(T('2026-12-11T23:00:00Z'), '2026-12-12'), 'premium')   # lokalno 12.12. 00:00
        self.assertEqual(cp.naplata(T('2027-01-09T07:00:00Z'), '2026-12-12'), 'premium')

    def test_vec_sredjen_i_vlastiti_thumb(self):
        gotov = ev('Subota 5.12. · Cijeli prijenos 08:00–13:25', categories=[DRUGI, {'main': MAIN, 'sub': [CIJELI]}])
        self.assertTrue(cp.sredjen(gotov, DOB))
        self.assertFalse(cp.sredjen(ev('Subota 5.12. · Cijeli prijenos 08:00–13:25'), DOB))                    # još u skupini
        self.assertFalse(cp.sredjen(dict(gotov, categories=[{'main': MAIN, 'sub': [SEZONA, CIJELI]}]), DOB))  # nije jedina
        self.assertFalse(cp.sredjen(dict(gotov, name='DOBERMANN SUBOTA 1'), DOB))
        self.assertFalse(cp.vlastiti_thumb(ev()))
        self.assertFalse(cp.vlastiti_thumb({'thumbnails': {'hd': None}}))
        self.assertTrue(cp.vlastiti_thumb({'thumbnails': {'hd': CDN + '/events/x/thumbnails/a.jpeg'}}))


class Slika(unittest.TestCase):
    def test_velicina_i_zona_datuma(self):
        x0, y0, x1, y1 = zona = CFG['zona_datuma']
        prazna = cijeli_slika.podloga().convert('RGB')
        with tempfile.TemporaryDirectory() as tmp:
            # najdulji i najkraći dan u tjednu
            for start, kraj in [('2026-12-21T09:00:00Z', '2026-12-21T14:25:00Z'), ('2026-12-05T07:00:00Z', '2026-12-05T12:25:00Z')]:
                img = cijeli_slika.slika(T(start).astimezone(cp.TZ), T(kraj).astimezone(cp.TZ), postavke.put(CFG['thumbs']['assets']),
                                         postavke.put(CFG['cijeli_prijenosi']['thumb_mapa']), zona)
                self.assertEqual(img.size, (1920, 1080))
                razlika = ImageChops.difference(img, prazna)
                self.assertIsNone(razlika.crop((x0, y0, x1, y1)).getbbox())          # u zoni samo pozadina, bez teksta i loga
                traka = razlika.crop((0, 985, 1920, 1080)).getbbox()                 # tekst trake postoji i desno je od zone
                self.assertGreaterEqual(traka[0], 680)
                self.assertLess(traka[2], 1920)
                p = cijeli_slika.spremi(img, os.path.join(tmp, 'a', 's.jpg'))
                self.assertLess(os.path.getsize(p), 1_000_000)


class Tok(unittest.TestCase):
    OBRISAN, DUGI, GOTOV, LIVE, KRATKI, SVOJ = ('%x' % i * 24 for i in range(1, 7))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = self.tmp.name
        self.api = LazniApi({
            self.OBRISAN: ev('obrisan'),
            self.DUGI: ev(),
            self.GOTOV: ev('Subota 28.11. · Cijeli prijenos 07:55–13:25', categories=[{'main': MAIN, 'sub': [CIJELI]}],
                           thumbnails={'hd': CDN + '/events/x/thumbnails/stari.jpeg'}),
            self.LIVE: ev('live', status='live'),
            self.KRATKI: ev('kratki', kraj='2026-12-05T07:40:00Z'),
            self.SVOJ: ev('svoj thumb', start='2026-12-12T07:00:00Z', kraj='2026-12-12T12:00:00Z',
                          thumbnails={'hd': CDN + '/events/x/thumbnails/live.jpeg'}),
        })
        self.api.patch_status[self.OBRISAN] = 404
        self.cfg = copy.deepcopy(CFG)
        self.cfg['ekipe_live']['robot_json'] = os.path.join(self.out, 'robot.json')
        with open(self.cfg['ekipe_live']['robot_json'], 'w', encoding='utf-8') as f:
            json.dump({'events': [{'id': x} for x in (self.OBRISAN, self.DUGI, self.GOTOV, self.LIVE, self.KRATKI)]}, f)

    def tearDown(self):
        self.tmp.cleanup()

    def patchevi(self, eid):
        return [b for m, p, b in self.api.pisanja() if p == f'/events/{eid}']

    def test_dry_ne_pise_nista(self):
        px, dn = klijent('dry', self.api, self.out)
        self.assertEqual(cp.pokreni(px, dn, self.cfg, []), 0)
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(self.api.uploadi, [])
        self.assertEqual([p['id'] for p in dn.planovi], [self.OBRISAN] * 5 + [self.DUGI] * 5)
        self.assertTrue(os.path.exists(os.path.join(self.out, 'cijeli_pregled', self.DUGI + '.jpg')))
        self.assertEqual(dn.planovi[5]['staro'], {'name': 'DOBERMANN SUBOTA 1'})

    def test_apply(self):
        px, dn = klijent('apply', self.api, self.out)
        self.assertEqual(cp.pokreni(px, dn, self.cfg, ['--id', self.SVOJ]), 1)    # 1 zbog obrisanog
        self.assertEqual(self.patchevi(self.OBRISAN), [{'name': 'Subota 5.12. · Cijeli prijenos 08:00–13:25'}])   # 404, dalje ne pokušava
        self.assertEqual(self.patchevi(self.DUGI), [
            {'name': 'Subota 5.12. · Cijeli prijenos 08:00–13:25'},
            {'categories': [DRUGI, {'main': MAIN, 'sub': [CIJELI]}]},
            {'gameInfo': {'team1Id': DOB['cijeli_ekipe'][0], 'team2Id': DOB['cijeli_ekipe'][1]}},
            {'vodCommerceType': 'members'},
            {'thumbnails': {'hd': 'tmp/slika1.jpeg'}},
        ])
        e = self.api.eventi[self.DUGI]
        self.assertEqual(e['gameInfo']['type'], 'game')
        self.assertTrue(cp.sredjen(e, DOB) and cp.vlastiti_thumb(e))
        # 12.12. je premium (već je); "uživo" slika dugog livea se pri sređivanju zamijeni
        self.assertEqual([list(b) for b in self.patchevi(self.SVOJ)], [['name'], ['categories'], ['gameInfo'], ['thumbnails']])
        for eid in (self.GOTOV, self.LIVE, self.KRATKI):
            self.assertEqual(self.patchevi(eid), [])
        self.assertEqual(len(self.api.uploadi), 2)
        # drugi prolaz: sređeni se više ne diraju
        self.api.patch_status.clear()
        self.api.eventi[self.OBRISAN]['status'] = 'deleted'
        n = len(self.api.pisanja())
        self.assertEqual(cp.pokreni(px, dn, self.cfg, ['--id', self.SVOJ]), 0)
        self.assertEqual(len(self.api.pisanja()), n)

    def test_novi_thumb(self):
        px, dn = klijent('apply', self.api, self.out)
        self.api.patch_status.clear()
        self.api.eventi[self.OBRISAN]['status'] = 'deleted'
        self.assertEqual(cp.pokreni(px, dn, self.cfg, ['--novi-thumb']), 1)             # bez --id ne radi ništa
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(cp.pokreni(px, dn, self.cfg, ['--novi-thumb', '--id', self.GOTOV]), 0)
        self.assertEqual([list(b) for b in self.patchevi(self.GOTOV)], [['thumbnails']])   # sređenom samo slika
        self.assertEqual(self.api.eventi[self.GOTOV]['name'], 'Subota 28.11. · Cijeli prijenos 07:55–13:25')
        self.assertEqual(self.patchevi(self.OBRISAN), [])

    def test_get_greska_ne_rusi_ostale(self):
        px, dn = klijent('dry', self.api, self.out)
        self.assertEqual(cp.pokreni(px, dn, self.cfg, ['--id', 'f' * 24]), 1)
        self.assertEqual(len(dn.planovi), 10)


if __name__ == '__main__':
    unittest.main()
