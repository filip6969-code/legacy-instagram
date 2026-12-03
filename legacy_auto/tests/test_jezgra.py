import json, os, tempfile, unittest

from legacy_auto import __main__ as ulaz, postavke
from legacy_auto.pixellot import DryBlokada, podskup, thumb_sjeo
from legacy_auto.tests.lazni import LazniApi, klijent

E = 'a' * 24


def redovi(out, ime='test.jsonl'):
    p = os.path.join(out, ime)
    return [json.loads(l) for l in open(p, encoding='utf-8')] if os.path.exists(p) else []


class Jezgra(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = self.tmp.name
        self.api = LazniApi({E: {'name': 'Stari', 'status': 'vod', 'isTest': False, 'gameInfo': {'team1Id': '1', 'team2Id': '2', 'team1': 'A'}}})

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_ne_salje_nista(self):
        px, dn = klijent('dry', self.api, self.out)
        with self.assertRaises(DryBlokada):
            px.api('PATCH', f'/events/{E}', {'isTest': True})
        with self.assertRaises(DryBlokada):
            px.upload_jpg('x.jpg')
        r = px.promijeni(E, {'isTest': True}, 'test')
        self.assertIsNone(r['ok'])
        self.assertEqual(px.stvori_event({'name': 'N'})[0], None)
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(redovi(self.out), [])           # jsonl se u dry ne dira
        self.assertEqual(len(dn.planovi), 2)
        self.assertEqual(dn.planovi[0]['staro'], {'isTest': False})

    def test_nepoznat_mode_je_dry(self):
        px, _ = klijent('APPLY!', self.api, self.out)
        self.assertEqual(px.mode, 'dry')

    def test_apply_staro_stanje_prije_patcha_i_provjera(self):
        px, dn = klijent('apply', self.api, self.out)
        r = px.promijeni(E, {'gameInfo': {'team1Id': '9', 'team2Id': '8'}}, 'ekipe')
        self.assertTrue(r['ok'])
        self.assertEqual(r['provjera'], 'OK')
        L = redovi(self.out)
        self.assertEqual([x['tip'] for x in L], ['staro stanje prije PATCH-a', 'rezultat'])
        self.assertEqual(L[0]['staro']['gameInfo']['team1Id'], '1')
        self.assertEqual(self.api.eventi[E]['gameInfo'], {'team1Id': '9', 'team2Id': '8', 'team1': 'A'})
        dn.zatvori()
        self.assertIn('ekipe', open(os.path.join(self.out, 'LOG_IZMJENA_redovi.md'), encoding='utf-8').read())

    def test_nije_sjelo(self):
        self.api.ne_sjeda = True
        px, dn = klijent('apply', self.api, self.out)
        r = px.promijeni(E, {'isTest': True})
        self.assertFalse(r['ok'])
        self.assertEqual(r['provjera'], 'NIJE SJELO')
        self.assertEqual(dn.redovi_log, [])

    def test_patch_greska_i_uvjet(self):
        self.api.patch_status[E] = 404
        px, _ = klijent('apply', self.api, self.out)
        self.assertIn('GREŠKA: PATCH 404', px.promijeni(E, {'isTest': True})['provjera'])
        r = px.promijeni(E, {'isTest': True}, uvjet=lambda a: 'status nije dobar')
        self.assertTrue(r['preskoceno'])
        self.assertEqual(len(self.api.pisanja()), 1)     # samo prvi PATCH, drugi nije ni poslan

    def test_bez_loga_nema_patcha(self):
        px, dn = klijent('apply', self.api, self.out)
        dn.zapisi = lambda red: (_ for _ in ()).throw(OSError('disk pun'))
        r = px.promijeni(E, {'isTest': True})
        self.assertFalse(r['ok'])
        self.assertEqual(self.api.pisanja(), [])

    def test_nema_delete(self):
        px, _ = klijent('apply', self.api, self.out)
        with self.assertRaises(RuntimeError):
            px.api('DELETE', f'/events/{E}')
        self.assertEqual(self.api.pisanja(), [])

    def test_upload_i_thumb_provjera(self):
        px, _ = klijent('apply', self.api, self.out)
        p = os.path.join(self.out, 's.jpg')
        open(p, 'wb').write(b'jpg')
        key = px.upload_jpg(p)
        r = px.promijeni(E, {'thumbnails': {'hd': key}}, 'thumbnail', provjera=thumb_sjeo)
        self.assertTrue(r['ok'])
        self.assertEqual(self.api.uploadi, [3])

    def test_sve_stranice_bez_duplikata(self):
        api = LazniApi({f'{i:024x}': {'name': str(i), 'status': 'vod'} for i in range(250)})
        px, _ = klijent('dry', api, self.out)
        self.assertEqual(len(px.eventi()), 250)
        self.assertEqual(len(px.eventi(najvise=120)), 120)
        self.assertEqual(len(px.eventi(status='upcoming')), 0)

    def test_podskup(self):
        self.assertTrue(podskup({'a': {'b': 1}}, {'a': {'b': 1, 'c': 2}, 'd': 3}))
        self.assertFalse(podskup({'a': {'b': 1}}, {'a': {'b': 2}}))
        self.assertFalse(podskup({'a': [1]}, {'a': [1, 2]}))

    def test_stvori_event_apply(self):
        px, dn = klijent('apply', self.api, self.out)
        eid, s, _ = px.stvori_event({'name': 'Novi', 'startDateTime': '2026-12-05T07:00:00Z'})
        self.assertEqual(s, 201)
        self.assertIn(eid, self.api.eventi)
        self.assertEqual([x['tip'] for x in redovi(self.out)], ['stvaram event', 'rezultat'])


class Ulaz(unittest.TestCase):
    def test_apply_je_zakljucan_dok_filip_ne_kaze_da(self):
        self.assertEqual(postavke.ucitaj()['apply_dozvoljen'], [])
        for robot in ulaz.ROBOTI:
            with self.assertRaises(SystemExit):
                ulaz.main([robot, '--mode', 'apply'])

    def test_sve_samo_dry(self):
        with self.assertRaises(SystemExit):
            ulaz.main(['sve', '--mode', 'apply'])

    def test_svaki_robot_iz_postavki_postoji(self):
        cfg = postavke.ucitaj()
        self.assertEqual(set(cfg['sve_dry']) - set(ulaz.ROBOTI), set())


if __name__ == '__main__':
    unittest.main()
