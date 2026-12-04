"""Testovi robota sakrij_testove (bez mreže). Iz korijena repoa: python -X utf8 -m unittest legacy_auto.tests.test_sakrij_testove

Testovi pravila su preneseni iz robot/test_sakrij_testove.py (bez procitaj_nalog, nalog preko pusha više ne postoji).
Novo: argumenti iznimki, glavni tok na lažnom API-ju i ekvivalencija sa starim robotom."""
import contextlib, copy, datetime as dt, importlib.util, io, itertools, json, os, tempfile, unittest
from unittest import mock

from legacy_auto import postavke
from legacy_auto.roboti import sakrij_testove as S
from legacy_auto.tests.lazni import LazniApi, klijent

SADA = dt.datetime(2026, 12, 3, 12, 0, tzinfo=dt.timezone.utc)
LT_MAIN, LT_A, LT_B = '6b09f832efeb8f2557544744', '6b09f845b9ee9e5c814401db', '6b09f845d082758571f5aea3'
DOBERMANN, SEZONA, SKUPINA, CIJELI = '6b012f9b6b9d6b74e643af15', '6b012f6c94c8de7d4e3a1eb5', '6b06049c6b3807bf16c0ee6d', '6b0da97ef6d34768b62f8419'
PRAVA = [{'main': DOBERMANN, 'sub': [SEZONA, SKUPINA]}]
LEGACY_TEST = [{'main': LT_MAIN, 'sub': [LT_A]}]
KAMERA_82 = {'id': '69961836d23a5a0499c55b35', 'name': 'LEM76-4025-B13582'}
KAMERA_65 = {'id': '6990000000000000000000aa', 'name': 'LEM76-0000-B00065'}
CFG = {
    'sati_nakon_kraja': 24, 'max_kratko_min': 10,
    'legacy_test': {'main': [LT_MAIN], 'sub': [LT_A, LT_B]},
    'zadrzi_kamere': [{'opis': 'kamera 82', 'kamere': ['69961836d23a5a0499c55b35', 'LEM76-4025-B13582'], 'datumi': ['2026-12-02']}],
}


def ev(name, cats=None, status='vod', start='2026-11-28T09:00:00.000Z', minuta=60, is_test=False, system=None):
    s = dt.datetime.fromisoformat(start.replace('Z', '+00:00'))
    e = s + dt.timedelta(minutes=minuta)
    return {'id': 'x' * 24, 'attributes': {'name': name, 'status': status, 'isTest': is_test, 'categories': cats or [],
                                           'startDateTime': s.isoformat().replace('+00:00', 'Z'),
                                           'endDateTime': e.isoformat().replace('+00:00', 'Z'), 'system': system or KAMERA_65}}


def k(e):
    return S.klasificiraj(e, CFG, SADA)


class Zadani(unittest.TestCase):
    def test_test_rez_u_legacy_test(self):
        self.assertEqual(k(ev('TEST REZ · 2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B', LEGACY_TEST)), 'SAKRIJ')

    def test_test_vs_test_bez_kategorije(self):
        self.assertEqual(k(ev('Test vs Test')), 'SAKRIJ')

    def test_samo_test(self):
        self.assertEqual(k(ev('test')), 'SAKRIJ')

    def test_zadrzi_s_kvacicom(self):
        self.assertEqual(k(ev('TEST ZADRŽI kamera 82 probni')), 'ZADRZI')

    def test_zadrzi_bez_kvacice(self):
        self.assertEqual(k(ev('Test Zadrzi 3')), 'ZADRZI')

    def test_prava_utakmica(self):
        self.assertIsNone(k(ev('2019 B2 · NK ZAPRUĐE vs NK ODRA B', PRAVA, minuta=24)))

    def test_cijeli_prijenos(self):
        cats = [{'main': DOBERMANN, 'sub': [SEZONA, CIJELI]}]
        self.assertIsNone(k(ev('Nedjelja 29.11. · Cijeli prijenos 18:58–19:56', cats, start='2026-11-29T17:58:00Z', minuta=58)))

    def test_protest_contest(self):
        self.assertIsNone(k(ev('NK Protest vs NK Contest', PRAVA)))

    def test_live_s_test_u_nazivu(self):
        self.assertIsNone(k(ev('TEST live kamera', status='live')))


class Zadrzi(unittest.TestCase):
    def test_vise_razmaka_tocka_i_sredina_naziva(self):
        for n in ('TEST  ZADRŽI', 'test.zadrzi', 'proba Test   Zadrži 2', 'NK A vs NK B test zadrži', 'testzadrzi', 'TEST . ZADRZI'):
            self.assertEqual(k(ev(n)), 'ZADRZI', n)

    def test_razlozena_kvacica(self):
        self.assertEqual(k(ev('test zadrži')), 'ZADRZI')  # z + kombinirajuća kvačica

    def test_zadrzi_ima_prednost_pred_legacy_test(self):
        self.assertEqual(k(ev('TEST ZADRŽI rez', LEGACY_TEST)), 'ZADRZI')

    def test_zadrzi_i_kad_je_live(self):
        self.assertEqual(k(ev('test zadrži', status='live')), 'ZADRZI')

    def test_kamera_82_na_dan_iznimke(self):
        self.assertEqual(k(ev('Test vs Test', start='2026-12-02T10:00:00Z', system=KAMERA_82)), 'ZADRZI')

    def test_kamera_82_system_kao_string(self):
        self.assertEqual(k(ev('test', start='2026-12-02T10:00:00Z', system='69961836d23a5a0499c55b35')), 'ZADRZI')

    def test_kamera_82_ponoc_po_zagrebu(self):
        # 1.12. 23:30 UTC je 2.12. 00:30 u Zagrebu
        self.assertEqual(k(ev('test', start='2026-12-01T23:30:00Z', system=KAMERA_82)), 'ZADRZI')
        # 2.12. 23:30 UTC je već 3.12. u Zagrebu, a kraj je mlađi od 24 h
        self.assertIsNone(k(ev('test', start='2026-12-02T23:30:00Z', system=KAMERA_82)))

    def test_kamera_82_drugi_dan_nije_iznimka(self):
        self.assertEqual(k(ev('test', start='2026-11-30T10:00:00Z', system=KAMERA_82)), 'SAKRIJ')

    def test_druga_kamera_na_dan_iznimke(self):
        # 2.12. 08:00 UTC + 60 min: kraj je stariji od 24 h u odnosu na SADA
        self.assertEqual(k(ev('test', start='2026-12-02T08:00:00Z', system=KAMERA_65)), 'SAKRIJ')

    def test_iznimka_se_gasi_brisanjem_iz_configa(self):
        cfg = copy.deepcopy(CFG)
        cfg['zadrzi_kamere'] = []
        self.assertEqual(S.klasificiraj(ev('test', start='2026-12-02T08:00:00Z', system=KAMERA_82), cfg, SADA), 'SAKRIJ')


class OsimId(unittest.TestCase):
    """zadrzi_kamere.osim_id: pojedini event s kamere pod iznimkom koji se ipak smije sakriti."""
    CFG2 = dict(CFG, zadrzi_kamere=[dict(CFG['zadrzi_kamere'][0], osim_id=['p' * 24])])

    def e(self, eid, **kw):
        x = ev('test', system=KAMERA_82, start='2026-11-28T10:00:00Z', **kw)
        x['id'] = eid
        return x

    def test_pusten_id_ide_po_obicnim_pravilima(self):
        cfg = dict(self.CFG2, zadrzi_kamere=[dict(self.CFG2['zadrzi_kamere'][0], datumi=['2026-11-28'])])
        self.assertEqual(S.klasificiraj(self.e('p' * 24), cfg, SADA), 'SAKRIJ')
        self.assertEqual(S.klasificiraj(self.e('q' * 24), cfg, SADA), 'ZADRZI')      # drugi event iste kamere ostaje
        self.assertIsNone(S.klasificiraj(self.e('p' * 24, status='live'), cfg, SADA))  # pravilo 4 i dalje vrijedi
        x = self.e('p' * 24); x['attributes']['name'] = 'test zadrži'
        self.assertEqual(S.klasificiraj(x, cfg, SADA), 'ZADRZI')                      # "test zadrži" ima prednost

    def test_bez_osim_id_sve_kao_prije(self):
        cfg = dict(CFG, zadrzi_kamere=[dict(CFG['zadrzi_kamere'][0], datumi=['2026-11-28'])])
        self.assertEqual(S.klasificiraj(self.e('p' * 24), cfg, SADA), 'ZADRZI')


class Sakrij(unittest.TestCase):
    def test_rijec_koja_pocinje_s_test(self):
        for n in ('NK Zagreb Test Live streama', 'testiranje', 'TEST 7', 'test2', 'Ćiro vs Test', 'Umag Trophy TEst', '(test) proba', 'NK LEGACY-test'):
            self.assertEqual(k(ev(n)), 'SAKRIJ', n)

    def test_test_usred_rijeci_nije_test(self):
        for n in ('Protest', 'Contest', 'NK Atest vs NK Latest', 'S1test vs S1test2'):
            self.assertIsNone(k(ev(n, PRAVA)), n)

    def test_legacy_test_bez_test_u_nazivu(self):
        self.assertEqual(k(ev('2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B', LEGACY_TEST)), 'SAKRIJ')

    def test_legacy_test_samo_podkategorija(self):
        self.assertEqual(k(ev('proba reza', [{'main': None, 'sub': [LT_B]}])), 'SAKRIJ')

    def test_vec_sakriven(self):
        self.assertIsNone(k(ev('test', is_test=True)))
        self.assertIsNone(k(ev('rez', LEGACY_TEST, is_test=True)))


class Pravilo4(unittest.TestCase):
    def test_statusi_koji_se_ne_diraju(self):
        for st in ('upcoming', 'initializing', 'live', 'moving-to-vod', 'deleted', None, ''):
            self.assertIsNone(k(ev('TEST', status=st)), st)
            self.assertIsNone(k(ev('rez', LEGACY_TEST, status=st)), st)

    def test_zavrseni_statusi(self):
        for st in ('vod', 'ended', 'archived'):
            self.assertEqual(k(ev('TEST', status=st)), 'SAKRIJ', st)

    def test_kraj_mladi_od_24_h(self):
        self.assertIsNone(k(ev('test', start='2026-12-02T11:30:00Z', minuta=60)))   # kraj 23,5 h prije SADA
        self.assertEqual(k(ev('test', start='2026-12-02T10:30:00Z', minuta=60)), 'SAKRIJ')  # kraj 24,5 h prije

    def test_bez_kraja(self):
        e = ev('test')
        e['attributes']['endDateTime'] = None
        self.assertIsNone(k(e))


class Sumnjivo(unittest.TestCase):
    def test_test_u_nazivu_ali_u_pravoj_kategoriji(self):
        e = ev('TEST 2019 B2 · NK A vs NK B', PRAVA)
        self.assertEqual(S.klasificiraj_razlog(e, CFG, SADA), ('SUMNJIVO', 'test u nazivu, ali u pravoj kategoriji'))

    def test_legacy_test_i_prava_kategorija(self):
        self.assertEqual(k(ev('NK A vs NK B', LEGACY_TEST + PRAVA)), 'SUMNJIVO')

    def test_kratki(self):
        self.assertEqual(k(ev('2019 B2 · NK A vs NK B', PRAVA, minuta=9)), 'SUMNJIVO')
        self.assertIsNone(k(ev('2019 B2 · NK A vs NK B', PRAVA, minuta=10)))

    def test_bez_kategorije(self):
        self.assertEqual(k(ev('NK A vs NK B')), 'SUMNJIVO')

    def test_skracena_dobermann_tekma_je_prava(self):
        self.assertIsNone(k(ev('2018 A · NK HAŠK A vs NK TRNJE A', PRAVA, minuta=24)))

    def test_dugi_cijeli_prijenos_je_pravi(self):
        cats = [{'main': DOBERMANN, 'sub': [SEZONA, CIJELI]}]
        self.assertIsNone(k(ev('Nedjelja 29.11. · Cijeli prijenos 08:00–13:25', cats, start='2026-11-29T07:00:00Z', minuta=325)))

    def test_kratki_live_se_ne_prijavljuje(self):
        self.assertIsNone(k(ev('NK A vs NK B', status='live', minuta=5)))


class Cistoca(unittest.TestCase):
    def test_ne_mijenja_event_i_prima_ravne_atribute(self):
        e = ev('Test vs Test')
        prije = copy.deepcopy(e)
        k(e)
        self.assertEqual(e, prije)
        self.assertEqual(k(e['attributes']), 'SAKRIJ')

    def test_prave_postavke_se_ucitaju(self):
        c = S.pravila(postavke.ucitaj())
        self.assertEqual(c['sati_nakon_kraja'], 24)
        self.assertEqual(c['max_kratko_min'], 10)
        self.assertEqual(c['limit'], 20)
        self.assertIn(LT_MAIN, c['legacy_test']['main'])
        self.assertIsInstance(c['zadrzi_kamere'], list)   # iznimka kamere 82 od 2.12. maknuta 3.12.2026. (Filip)
        for blok in c['zadrzi_kamere']:
            self.assertTrue(blok.get('kamere') and blok.get('datumi'), blok)


class Ocijeni(unittest.TestCase):
    """Jednokratna iznimka po nalogu: moving-to-vod se gleda kao vod, sva ostala pravila vrijede."""
    MTV = ('moving-to-vod',)

    def o(self, e, i_statusi=MTV):
        return S.ocijeni(e, CFG, SADA, i_statusi)[0]

    def test_zaglavljeni_test_po_nalogu(self):
        self.assertEqual(self.o(ev('TEST Live', status='moving-to-vod')), 'SAKRIJ')
        self.assertIn('po nalogu', S.ocijeni(ev('TEST Live', status='moving-to-vod'), CFG, SADA, self.MTV)[1])

    def test_bez_naloga_se_ne_dira(self):
        self.assertIsNone(self.o(ev('TEST Live', status='moving-to-vod'), ()))
        self.assertIsNone(k(ev('TEST Live', status='moving-to-vod')))   # klasificiraj se ne mijenja

    def test_ostali_statusi_nikad(self):
        for st in ('live', 'upcoming', 'initializing', 'deleted'):
            self.assertIsNone(self.o(ev('TEST', status=st)), st)
            self.assertIsNone(self.o(ev('TEST', status=st), (st,)), st)   # i kad bi netko to upisao u nalog

    def test_zadrzi_i_dalje_ima_prednost(self):
        self.assertEqual(self.o(ev('test zadrži', status='moving-to-vod')), 'ZADRZI')
        self.assertEqual(self.o(ev('test', status='moving-to-vod', start='2026-12-02T10:00:00Z', system=KAMERA_82)), 'ZADRZI')

    def test_mladi_od_24_h_ostaje(self):
        r = S.ocijeni(ev('TEST 2', status='moving-to-vod', start='2026-12-02T12:05:00Z', minuta=18), CFG, SADA, self.MTV)
        self.assertEqual(r, (None, 'kraj je mlađi od praga'))

    def test_vec_sakriven_i_prava_utakmica(self):
        self.assertIsNone(self.o(ev('TEST', status='moving-to-vod', is_test=True)))
        self.assertIsNone(self.o(ev('NK A vs NK B', PRAVA, status='moving-to-vod')))
        self.assertIsNone(self.o(ev('NK A vs NK B', status='moving-to-vod')))            # bez kategorije: nije test
        self.assertIsNone(self.o(ev('TEST u pravoj', PRAVA, status='moving-to-vod')))     # sumnjivo se ne skriva ni po nalogu

    def test_i_prava_test_u_pravoj_kategoriji(self):
        p = lambda e, st=self.MTV: S.ocijeni(e, CFG, SADA, st, True)
        self.assertEqual(p(ev('TEST u pravoj', PRAVA, status='moving-to-vod'))[0], 'SAKRIJ')
        self.assertIn('po nalogu', p(ev('TEST u pravoj', PRAVA, status='moving-to-vod'))[1])
        self.assertEqual(p(ev('NK TRNJE vs TEST', PRAVA), ())[0], 'SAKRIJ')                 # vod, prava kategorija
        self.assertIsNone(p(ev('TEST u pravoj', PRAVA, status='moving-to-vod'), ())[0])     # bez i_statusi status ostaje pravilo 4
        self.assertIsNone(p(ev('NK A vs NK B', PRAVA, status='moving-to-vod'))[0])          # prava utakmica nikad
        self.assertIsNone(p(ev('NK A vs NK B', status='moving-to-vod'))[0])                 # bez kategorije i bez testa
        self.assertNotEqual(p(ev('NK A vs NK B', PRAVA, minuta=5), ())[0], 'SAKRIJ')        # kratki ostaje sumnjiv
        self.assertNotEqual(p(ev('Trening', LEGACY_TEST + PRAVA), ())[0], 'SAKRIJ')         # LEGACY TEST uz pravu ostaje sumnjiv
        self.assertEqual(p(ev('test zadrži', PRAVA, status='moving-to-vod'))[0], 'ZADRZI')
        self.assertIsNone(p(ev('TEST', PRAVA, status='moving-to-vod', is_test=True))[0])
        self.assertIsNone(p(ev('TEST', PRAVA, status='moving-to-vod', start='2026-12-02T12:05:00Z'))[0])   # mlađi od 24 h
        for st in ('live', 'upcoming', 'initializing'):
            self.assertIsNone(p(ev('TEST', PRAVA, status=st), (st,))[0], st)
        self.assertEqual(k(ev('TEST u pravoj', PRAVA)), 'SUMNJIVO')                         # klasificiraj se ne mijenja

    def test_i_sumnjivo_po_nalogu(self):
        s = lambda e, st=self.MTV: S.ocijeni(e, CFG, SADA, st, False, True)
        self.assertEqual(s(ev('LIMAČI 1', PRAVA, status='moving-to-vod', minuta=1))[0], 'SAKRIJ')       # kratki u pravoj kategoriji
        self.assertIn('po nalogu', s(ev('LIMAČI 1', PRAVA, status='moving-to-vod', minuta=1))[1])
        self.assertEqual(s(ev('PREKO TRNJA vs Other', status='moving-to-vod', minuta=20))[0], 'SAKRIJ')  # bez kategorije
        self.assertIsNone(s(ev('NK TRNJE', status='deleted', minuta=11), ('deleted',))[0])   # deleted nikad (PATCH ionako vraća 404)
        self.assertEqual(s(ev('Trening', LEGACY_TEST + PRAVA), ())[0], 'SAKRIJ')
        self.assertIsNone(s(ev('NK A vs NK B', PRAVA, status='moving-to-vod'))[0])     # obična utakmica nikad, ni s popisa
        self.assertIsNone(s(ev('NK A vs NK B', PRAVA), ())[0])
        self.assertIsNone(s(ev('LIMAČI 1', PRAVA, status='moving-to-vod', minuta=1), ())[0])   # bez i_statusi pravilo 4
        self.assertIsNone(s(ev('LIMAČI 1', PRAVA, status='live', minuta=1), ('live',))[0])
        self.assertEqual(s(ev('test zadrži', status='moving-to-vod', minuta=1))[0], 'ZADRZI')
        self.assertIsNone(s(ev('X', status='moving-to-vod', minuta=1, is_test=True))[0])
        self.assertIsNone(s(ev('X', status='moving-to-vod', minuta=1, start='2026-12-03T05:00:00Z'))[0])   # mlađi od 24 h
        self.assertEqual(k(ev('LIMAČI 1', PRAVA, minuta=1)), 'SUMNJIVO')               # klasificiraj se ne mijenja
        self.assertIsNone(S.ocijeni(ev('LIMAČI 1', PRAVA, status='moving-to-vod', minuta=1), CFG, SADA, self.MTV)[0])   # bez i_sumnjivo ne

    def test_bez_praga_po_nalogu(self):
        cfg0 = dict(CFG, sati_nakon_kraja=0)
        svjez = dict(start='2026-12-02T12:05:00Z', minuta=18)
        self.assertEqual(S.ocijeni(ev('TEST 2', status='moving-to-vod', **svjez), cfg0, SADA, self.MTV)[0], 'SAKRIJ')
        self.assertEqual(S.ocijeni(ev('Test vs Test', **svjez), cfg0, SADA)[0], 'SAKRIJ')
        self.assertIsNone(S.ocijeni(ev('Test vs Test', **svjez), CFG, SADA)[0])                       # bez naloga čeka 24 h
        self.assertIsNone(S.ocijeni(ev('TEST', start='2026-12-03T11:30:00Z', minuta=60), cfg0, SADA)[0])   # kraj još nije prošao
        self.assertEqual(S.ocijeni(ev('test', system=KAMERA_82, **svjez), cfg0, SADA)[0], 'ZADRZI')   # kamera 82 ostaje
        self.assertIsNone(S.ocijeni(ev('TEST', status='live', **svjez), cfg0, SADA, ('live',))[0])
        self.assertIsNone(S.ocijeni(ev('NK A vs NK B', PRAVA, **svjez), cfg0, SADA)[0])

    def test_vod_radi_kao_i_prije(self):
        self.assertEqual(self.o(ev('test')), 'SAKRIJ')
        self.assertNotIn('po nalogu', S.ocijeni(ev('test'), CFG, SADA, self.MTV)[1])


class Javno(unittest.TestCase):
    # stvarni oblik: javni _id i reference_id NISU admin ID
    REZ2 = {'_id': '6b0b42b774538a30b6814f4f', 'reference_id': '6b0b42b6e015b81a87e5a18d', 'title': 'TEST REZ 2 · 2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B',
            'gameStartDate': 1795850280000, 'event_date': 1795850280000}
    TVT = {'_id': '6b0070ac89e13a252bf0646c', 'title': 'Test vs Test ', 'gameStartDate': 1795192020000, 'event_date': 1795191120000}
    SLIKA = {'_id': '6b09fd9d89e13a252bf1260c', 'title': 'drugi naslov', 'content': {'img': 'https://x/events/6b09fd9dd082758571f5c993/a.jpg'}}

    def javni(self):
        import json
        return [dict(e, _tekst=json.dumps(e)) for e in (self.REZ2, self.TVT, self.SLIKA)]

    def test_naslov_i_start(self):
        self.assertTrue(S.javno_vidljiv(self.javni(), '6b0b42b65c2687b7a3d636db', 'TEST REZ 2 · 2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B', '2026-11-28T07:18:00Z'))

    def test_start_iz_event_date_i_razmak_u_naslovu(self):
        self.assertTrue(S.javno_vidljiv(self.javni(), '6b0070aca8af031b4b512ec4', 'Test vs Test', '2026-11-20T16:12:00.000Z'))

    def test_admin_id_u_url_slike(self):
        self.assertTrue(S.javno_vidljiv(self.javni(), '6b09fd9dd082758571f5c993', 'TEST 5 (razmak 5 min)', '2026-11-27T22:41:00Z'))

    def test_isti_naslov_drugi_termin_nije_taj_event(self):
        self.assertFalse(S.javno_vidljiv(self.javni(), 'f' * 24, 'Test vs Test', '2026-12-02T16:45:00Z'))

    def test_nema_ga(self):
        self.assertFalse(S.javno_vidljiv(self.javni(), '6b0b3e8b49219efd133442cf', 'TEST REZ · 2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B', '2026-11-28T07:18:00Z'))
        self.assertFalse(S.javno_vidljiv([], 'a' * 24, 'test', '2026-11-28T07:18:00Z'))


class JavniTestovi(unittest.TestCase):
    def test_parovi_i_redoslijed(self):
        import json
        admin = [
            {'id': 'a' * 24, 'attributes': {'name': 'TEST 2', 'status': 'moving-to-vod', 'startDateTime': '2026-12-02T12:05:00Z'}},
            {'id': 'b' * 24, 'attributes': {'name': 'TEST 2', 'status': 'vod', 'startDateTime': '2026-11-27T21:00:00Z'}},   # isti naslov, drugi termin
            {'id': 'c' * 24, 'attributes': {'name': 'krivo ime', 'status': 'vod', 'startDateTime': '2026-10-01T10:00:00Z'}},
            {'id': 'd' * 24, 'attributes': {'name': 'NK A vs NK B', 'status': 'vod', 'startDateTime': '2026-10-01T10:00:00Z'}},
        ]
        javni = [
            {'_id': '1' * 24, 'title': 'NK A vs NK B', 'event_date': 1790848800000, 'status': 'archived'},              # nije test
            {'_id': '2' * 24, 'title': 'test stari', 'event_date': 1780000000000, 'status': 'ended'},                    # nema para
            {'_id': '3' * 24, 'title': 'TEST 2 ', 'event_date': 1796213100000, 'status': 'ended'},                       # 2.12. 12:05Z -> a
            {'_id': '4' * 24, 'title': 'Test slika', 'event_date': 1790000000000, 'status': 'archived', 'content': 'https://x/events/' + 'c' * 24 + '/t.jpg'},
            {'_id': '5' * 24, 'title': 'NK Protest', 'event_date': 1790000000000, 'status': 'archived'},                 # nije test
        ]
        for j in javni:
            j['_tekst'] = json.dumps(j)
        r = S.javni_testovi(javni, admin)
        self.assertEqual([j['_id'][0] for j, _ in r], ['3', '4', '2'])
        self.assertEqual([[e['id'][0] for e in p] for _, p in r], [['a'], ['c'], []])
        tekst = '\n'.join(S.tablica_javnih_testova(javni, admin, CFG, SADA))
        self.assertIn('(3)', tekst)
        self.assertIn('status moving-to-vod se ne dira', tekst)
        self.assertIn('nema para u adminu', tekst)

    def test_test_ekipa_bez_testa_u_naslovu(self):
        import json
        ek = lambda h, a, ks='': {'homeTeam': {'name': h}, 'awayTeam': {'name': a, 'shortName': ks}}
        admin = [ev('NK TRNJE', PRAVA, start='2026-02-17T22:20:00Z')]
        admin[0]['id'] = 'a' * 24
        javni = [
            {'_id': '1' * 24, 'title': 'NK TRNJE', 'event_date': 1771366800000, 'status': 'archived', 'eventTeams': ek('NK Zagreb juniori', 'NK slovenia Test', 'LS_TEST')},
            {'_id': '2' * 24, 'title': 'NK A vs NK B', 'event_date': 1790000000000, 'status': 'archived', 'eventTeams': ek('NK A', 'NK B')},
            {'_id': '3' * 24, 'title': 'TEST', 'event_date': 1790000000000, 'status': 'ended', 'eventTeams': ek('test', 'NK B')},       # ide u tablicu naslova
            {'_id': '4' * 24, 'title': 'LIMAČI 1', 'event_date': 1780000000000, 'status': 'ended', 'eventTeams': ek('NK X', 'Ekipa', 'LS_TEST')},
            {'_id': '5' * 24, 'title': 'NK Protest', 'event_date': 1780000000000, 'status': 'ended', 'eventTeams': ek('NK Protest', 'NK B')},
            {'_id': '6' * 24, 'title': 'bez ekipa', 'event_date': 1780000000000, 'status': 'ended'},
        ]
        for j in javni:
            j['_tekst'] = json.dumps(j)
        r = S.javni_testovi(javni, admin, po_ekipi=True)
        self.assertEqual(sorted(j['_id'][0] for j, _ in r), ['1', '4'])
        self.assertEqual([[e['id'][0] for e in p] for j, p in r if j['_id'][0] == '1'], [['a']])
        self.assertEqual([j['_id'][0] for j, _ in S.javni_testovi(javni, admin)], ['3'])      # stara tablica ista
        tekst = '\n'.join(S.tablica_javnih_test_ekipa(javni, admin, {}))
        self.assertIn('(2)', tekst)
        self.assertIn('NK Zagreb juniori vs NK slovenia Test', tekst)
        self.assertIn('nema para u adminu', tekst)

    def test_blizanci_se_razdvajaju_po_vremenu_id_a(self):
        # stvarni slučaj 26.11.: tri "test" eventa u dvije minute, javni ID nastaje do 1 s nakon admin ID-a
        admin = [{'id': i, 'attributes': {'name': 'test', 'status': 'moving-to-vod', 'startDateTime': s}} for i, s in (
            ('6b087370850c1540829a1246', '2026-11-26T18:00:00Z'), ('6b0872cfd74831ce2210893f', '2026-11-26T17:58:00Z'),
            ('6b0872285c2687b7a3c325d5', '2026-11-26T17:58:00Z'))]
        javni = [{'_id': '6b08737189e13a252bf117b3', 'title': 'test', 'event_date': 1795716000000, '_tekst': ''},
                 {'_id': '6b0872d074538a30b6811829', 'title': 'test', 'event_date': 1795715880000, '_tekst': ''},
                 {'_id': '6b08722874538a30b681181f', 'title': 'test', 'event_date': 1795715880000, '_tekst': ''}]
        r = {j['_id']: [e['id'] for e in p] for j, p in S.javni_testovi(javni, admin)}
        self.assertEqual(r, {'6b08737189e13a252bf117b3': ['6b087370850c1540829a1246'], '6b0872d074538a30b6811829': ['6b0872cfd74831ce2210893f'],
                             '6b08722874538a30b681181f': ['6b0872285c2687b7a3c325d5']})


class Argumenti(unittest.TestCase):
    def a(self, *argv):
        a, greske = S.argumenti(list(argv), 20)
        return (a.id, a.i_statusi, a.i_prava_kategorija, a.bez_praga, a.i_sumnjivo, a.limit), greske

    def test_bez_argumenata_je_obican_prolaz(self):
        self.assertEqual(self.a(), ((None, (), False, False, False, 20), []))
        self.assertEqual(self.a('--limit', '3'), ((None, (), False, False, False, 3), []))

    def test_popis_i_sve_iznimke(self):
        r, greske = self.a('--id', 'a, b,,a', '--i-statusi', 'moving-to-vod', '--i-prava-kategorija', '--bez-praga', '--i-sumnjivo', '--limit', '3')
        self.assertEqual(greske, [])
        self.assertEqual(r, ({'a', 'b'}, ('moving-to-vod',), True, True, True, 3))
        self.assertEqual(self.a('--id', 'a'), (({'a'}, (), False, False, False, 20), []))

    def test_iznimke_bez_id_su_greska_i_odbacuju_se(self):
        for argv in (['--i-statusi', 'moving-to-vod'], ['--i-prava-kategorija'], ['--bez-praga'], ['--i-sumnjivo'],
                     ['--id', ' , ', '--bez-praga'], ['--id', '']):
            r, greske = self.a(*argv)
            self.assertTrue(greske, argv)
            self.assertEqual(r, (None, (), False, False, False, 20), argv)

    def test_i_statusi_samo_moving_to_vod(self):
        for krivo in ('live', 'upcoming', 'initializing', 'deleted', 'vod', 'moving-to-vod,live'):
            r, greske = self.a('--id', 'a' * 24, '--i-statusi', krivo, '--i-sumnjivo')
            self.assertTrue(greske, krivo)
            self.assertEqual(r, (None, (), False, False, False, 20), krivo)   # s greškom ne ostaje ni popis ni iznimke


# ---------- glavni tok na lažnom API-ju ----------
T1, T2, S1, U1, Z1, M1, D1, H1, P1, F1 = (c * 24 for c in 'abcdef0123')
STARI_START = '2026-01-10T09:00:00Z'
CFG_SVE = {'sakrij_testove': {'sati_nakon_kraja': 24, 'max_kratko_min': 10, 'limit': 20, 'pauza_s': 0.3, 'zadrzi_kamere': []},
           'legacy_test': CFG['legacy_test']}


def at(name, cats=None, status='vod', is_test=False, start=STARI_START):
    return ev(name, cats, status, start, 60, is_test)['attributes']


class MijenjaSe(LazniApi):
    """Između popisa i svježeg GET-a netko je T1 preimenovao u "test zadrži"."""
    def __call__(self, method, url, *a, **k):
        if method == 'GET' and url.split('?')[0].endswith('/events/' + T1):
            self.eventi[T1]['name'] = 'test zadrži'
        return super().__call__(method, url, *a, **k)


class GlavniTok(unittest.TestCase):
    EVENTI = {
        T1: at('test'),                                # SAKRIJ: test u nazivu
        T2: at('rez', LEGACY_TEST),                    # SAKRIJ: kategorija LEGACY TEST
        S1: at('NK A vs NK B'),                        # SUMNJIVO: bez kategorije
        P1: at('TEST u pravoj', PRAVA),                # SUMNJIVO: test u pravoj kategoriji
        U1: at('2019 B2 · NK A vs NK B', PRAVA),       # obična utakmica
        Z1: at('test zadrži'),                         # ZADRZI
        M1: at('TEST live', status='moving-to-vod'),   # zaglavljen
        D1: at('test', status='deleted'),              # deleted se nikad ne dira
        H1: at('test', is_test=True),                  # već sakriven
    }

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.api = LazniApi(self.EVENTI, kategorije={LT_MAIN: {'name': 'LEGACY TEST'}})
        self.javno = []   # što javni popis vraća pod "archived"

    def vrti(self, mode, *argv):
        self.px, self.dn = klijent(mode, self.api, self.tmp.name, 'sakrij_testove')
        self.cekanja = []
        self.px.cekaj = self.cekanja.append
        with mock.patch.object(S.javni, 'eventi', side_effect=lambda st: copy.deepcopy(self.javno) if st == 'archived' else []) as m, \
                contextlib.redirect_stdout(io.StringIO()):
            izlaz = S.pokreni(self.px, self.dn, CFG_SVE, list(argv))
        self.javnih_citanja = m.call_count // len(S.javni.STATUSI)
        with open(self.dn.put('sakrij_testove_zadnji.md'), encoding='utf-8') as f:
            self.izvjestaj = f.read()
        return izlaz

    def patchani(self):
        for metoda, put, body in self.api.pisanja():
            self.assertEqual((metoda, body), ('PATCH', {'isTest': True}))   # jedino polje koje robot mijenja
        return sorted(p[1].split('/')[-1] for p in self.api.pisanja())

    def test_dry_ne_pise_nista(self):
        self.assertEqual(self.vrti('dry'), 0)
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(self.api.eventi, self.EVENTI)
        self.assertFalse(os.path.exists(self.dn.put('sakrij_testove.jsonl')))
        self.assertEqual(sorted(p['id'] for p in self.dn.planovi), [T1, T2])
        self.assertTrue(all(p['novo'] == {'isTest': True} and p['staro'] == {'isTest': False} for p in self.dn.planovi))
        for dio in ('## sakrij_testove: DRY', '### SAKRIJ (2)', '### SUMNJIVO (robot ne dira) (2)', '### ZADRZI (robot ne dira) (1)',
                    'LEGACY TEST', 'DRY: nije poslano', '### Javno vidljivi s "test" u naslovu (0)', 'Pregledano evenata: 9'):
            self.assertIn(dio, self.izvjestaj)
        self.assertNotIn('### Greške', self.izvjestaj)
        self.assertNotIn(20, self.cekanja)

    def test_apply_pise_samo_istest_i_samo_za_sakrij(self):
        self.assertEqual(self.vrti('apply'), 0)
        self.assertEqual(self.patchani(), [T1, T2])
        ocekivano = copy.deepcopy(self.EVENTI)
        ocekivano[T1]['isTest'] = ocekivano[T2]['isTest'] = True
        self.assertEqual(self.api.eventi, ocekivano)   # ništa drugo nije dirano
        with open(self.dn.put('sakrij_testove.jsonl'), encoding='utf-8') as f:
            redovi = [json.loads(l) for l in f]
        self.assertEqual([r['tip'] for r in redovi], ['staro stanje prije PATCH-a', 'rezultat'] * 2)
        self.assertEqual(len(self.dn.redovi_log), 2)
        self.assertIn('Nakon skrivanja: nijedan od 2 nije u javnom popisu', self.izvjestaj)
        self.assertIn('Prije skrivanja u javnom popisu: 0 od 2', self.izvjestaj)
        self.assertIn(20, self.cekanja)
        self.assertNotIn(40, self.cekanja)
        self.assertEqual(self.vrti('apply'), 0)        # drugi prolaz nema što sakriti
        self.assertEqual(self.patchani(), [T1, T2])

    def test_kocnica(self):
        self.assertEqual(self.vrti('apply', '--limit', '1'), 1)
        self.assertEqual(self.api.pisanja(), [])
        self.assertIn('KOČNICA: 2 evenata za sakriti, limit je 1', self.izvjestaj)
        self.assertEqual(self.vrti('dry', '--limit', '1'), 0)   # u dry je to samo napomena
        self.assertEqual(self.dn.planovi, [])
        self.assertIn('Za apply bi trebao limit najmanje 2 (sad 1)', self.izvjestaj)
        self.assertEqual(self.vrti('apply', '--limit', '2'), 0)
        self.assertEqual(self.patchani(), [T1, T2])

    def test_404_na_jednom_ne_rusi_ostale(self):
        self.api.patch_status[T1] = 404
        self.assertEqual(self.vrti('apply'), 1)
        self.assertFalse(self.api.eventi[T1]['isTest'])
        self.assertTrue(self.api.eventi[T2]['isTest'])
        self.assertIn('### Greške', self.izvjestaj)
        self.assertIn(f'- {T1}: GREŠKA: PATCH 404', self.izvjestaj)
        self.assertIn('Nakon skrivanja: nijedan od 1 nije', self.izvjestaj)

    def test_nije_sjelo_je_greska(self):
        self.api.ne_sjeda = True
        self.assertEqual(self.vrti('apply'), 1)
        self.assertIn('NIJE SJELO', self.izvjestaj)

    def test_uvjet_na_svjezem_stanju(self):
        self.api = MijenjaSe(self.EVENTI)
        self.assertEqual(self.vrti('apply'), 0)
        self.assertEqual(self.patchani(), [T2])
        self.assertIn('preskočeno: stanje se promijenilo (ZADRZI', self.izvjestaj)

    def test_popis_id_i_status_po_iznimci(self):
        nema = '9' * 24
        self.assertEqual(self.vrti('apply', '--id', ','.join([T1, M1, S1, U1, D1, nema]), '--i-statusi', 'moving-to-vod'), 0)
        self.assertEqual(self.patchani(), [T1, M1])
        self.assertIn('nije na popisu --id', self.izvjestaj)             # T2 je SAKRIJ, ali nije na popisu
        self.assertIn('pravila ga ne daju sakriti', self.izvjestaj)      # S1, U1, D1
        self.assertIn('status deleted se ne dira', self.izvjestaj)
        self.assertIn('nije test po pravilima', self.izvjestaj)
        self.assertIn('zaglavljen u moving-to-vod (po nalogu)', self.izvjestaj)
        self.assertIn(f'kojih nema među eventima: {nema}', self.izvjestaj)

    def test_sve_iznimke_a_utakmica_deleted_i_zadrzi_nikad(self):
        svi = ','.join(self.EVENTI)
        self.assertEqual(self.vrti('dry', '--id', svi, '--i-statusi', 'moving-to-vod', '--i-prava-kategorija', '--bez-praga', '--i-sumnjivo'), 0)
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(sorted(p['id'] for p in self.dn.planovi), sorted([T1, T2, S1, P1, M1]))
        self.assertEqual(self.vrti('apply', '--id', svi, '--i-statusi', 'moving-to-vod', '--i-prava-kategorija', '--bez-praga', '--i-sumnjivo'), 0)
        self.assertEqual(self.patchani(), sorted([T1, T2, S1, P1, M1]))  # U1, Z1, D1 i H1 ostaju

    def test_bez_praga_samo_uz_id(self):
        svjez = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)).replace(microsecond=0).isoformat().replace('+00:00', 'Z')
        self.api.eventi[F1] = at('test', start=svjez)   # kraj prije 1 h
        self.assertEqual(self.vrti('apply', '--id', F1), 0)
        self.assertEqual(self.api.pisanja(), [])
        self.assertIn('kraj je mlađi od praga', self.izvjestaj)
        self.assertEqual(self.vrti('apply', '--id', F1, '--bez-praga'), 0)
        self.assertEqual(self.patchani(), [F1])
        self.assertIn('(po nalogu, bez čekanja praga)', self.izvjestaj)

    def test_iznimke_bez_id_obican_prolaz_u_dry(self):
        for argv in (['--i-sumnjivo'], ['--i-statusi', 'moving-to-vod'], ['--id', D1, '--i-statusi', 'deleted'], ['--id', '']):
            self.assertEqual(self.vrti('apply', *argv), 1, argv)
            self.assertEqual(self.api.pisanja(), [], argv)
            self.assertEqual(self.dn.planovi, [], argv)
            self.assertIn('## sakrij_testove: DRY', self.izvjestaj)
            self.assertIn('KRIVI ARGUMENTI', self.izvjestaj)
            self.assertIn('### SAKRIJ (2)', self.izvjestaj)

    def test_jos_se_vidi_na_javnom_popisu(self):
        ms = int(dt.datetime(2026, 1, 10, 9, tzinfo=dt.timezone.utc).timestamp() * 1000)
        self.javno = [{'_id': '7' * 24, 'title': 'test', 'status': 'archived', 'event_date': ms}]
        self.assertEqual(self.vrti('apply'), 1)
        self.assertEqual(self.patchani(), [T1, T2])
        self.assertEqual([c for c in self.cekanja if c >= 20], [20, 40])
        self.assertEqual(self.javnih_citanja, 3)   # prije, nakon 20 s, nakon 40 s
        self.assertIn(f'JOŠ SE VIDE na javnom popisu (moguć keš, provjeriti kasnije): {T1}', self.izvjestaj)
        self.assertIn('Prije skrivanja u javnom popisu: 1 od 2', self.izvjestaj)
        self.assertIn(f'- {T1}: još u javnom popisu', self.izvjestaj)
        self.assertIn('### Javno vidljivi s "test" u naslovu (1)', self.izvjestaj)

    def test_javni_popis_ne_radi(self):
        self.px, self.dn = klijent('apply', self.api, self.tmp.name, 'sakrij_testove')
        with mock.patch.object(S.javni, 'eventi', side_effect=OSError('nema mreže')), contextlib.redirect_stdout(io.StringIO()) as ispis:
            self.assertEqual(S.pokreni(self.px, self.dn, CFG_SVE, []), 0)
        self.assertEqual(self.patchani(), [T1, T2])
        self.assertIn('Javni popis nije provjeren: nema mreže', ispis.getvalue())


# ---------- ekvivalencija sa starim robotom ----------
class Ekvivalencija(unittest.TestCase):
    """Nova pravila moraju dati iste odluke kao robot/sakrij_testove.py (učitan po putanji, ne mijenja se)."""
    NAZIVI = ['test', 'Test vs Test', 'TEST REZ · 2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B', 'NK A vs NK B', 'Protest', 'S1test vs S1test2',
              'test zadrži', 'TEST . ZADRZI 2', 'test zadrži', 'NK LEGACY-test', 'testiranje', '', None]
    STATUSI = ['vod', 'ended', 'archived', 'moving-to-vod', 'live', 'upcoming', 'initializing', 'deleted', None]
    KATEGORIJE = [[], PRAVA, LEGACY_TEST, LEGACY_TEST + PRAVA, [{'main': None, 'sub': [LT_B]}], [{'main': DOBERMANN, 'sub': [LT_A]}], None, ['smeće']]
    TRAJANJA = [9, 10, 60]
    STAROST_H = [-1, 1, 23.5, 24.5, 200, None]   # None: nema kraja
    CFG_E = dict(CFG, zadrzi_kamere=[dict(CFG['zadrzi_kamere'][0], osim_id=['p' * 24])])

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('stari_sakrij_testove', os.path.join(postavke.ROOT, 'robot', 'sakrij_testove.py'))
        cls.stari = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.stari)

    @staticmethod
    def event(naziv, status, cats, minuta, starost_h, is_test, system=KAMERA_65, eid='x' * 24):
        iso = lambda t: t.isoformat().replace('+00:00', 'Z')
        kraj = None if starost_h is None else SADA - dt.timedelta(hours=starost_h)
        return {'id': eid, 'attributes': {'name': naziv, 'status': status, 'isTest': is_test, 'categories': cats, 'system': system,
                                          'startDateTime': iso((kraj or SADA) - dt.timedelta(minutes=minuta)), 'endDateTime': kraj and iso(kraj)}}

    def test_klasificiraj_razlog_na_mrezi(self):
        n, oznake = 0, set()
        for komb in itertools.product(self.NAZIVI, self.STATUSI, self.KATEGORIJE, self.TRAJANJA, self.STAROST_H, (False, True),
                                      ((KAMERA_65, 'x' * 24), (KAMERA_82, 'x' * 24), (KAMERA_82, 'p' * 24))):
            e = self.event(*komb[:6], *komb[6])
            novo = S.klasificiraj_razlog(e, self.CFG_E, SADA)
            if novo != self.stari.klasificiraj_razlog(e, self.CFG_E, SADA):
                self.fail(f'razlika na {e}: novi {novo}, stari {self.stari.klasificiraj_razlog(e, self.CFG_E, SADA)}')
            n += 1
            oznake.add(novo[0])
        self.assertGreaterEqual(n, 500)
        self.assertEqual(oznake, {'SAKRIJ', 'SUMNJIVO', 'ZADRZI', None})   # mreža stvarno pokriva sve ishode

    def test_ocijeni_s_iznimkama_na_mrezi(self):
        iznimke = list(itertools.product([(), ('moving-to-vod',), ('moving-to-vod', 'deleted', 'live')], (False, True), (False, True)))
        n, sakrij = 0, 0
        for komb in itertools.product(self.NAZIVI, self.STATUSI, self.KATEGORIJE, (9, 60), (1, 24.5), (False, True)):
            e = self.event(*komb)
            for cfg in (self.CFG_E, dict(self.CFG_E, sati_nakon_kraja=0)):   # drugi je --bez-praga
                for iz in iznimke:
                    novo = S.ocijeni(e, cfg, SADA, *iz)
                    self.assertEqual(novo, self.stari.ocijeni(e, cfg, SADA, *iz), (e, iz))
                    n += 1
                    sakrij += novo[0] == 'SAKRIJ'
                    if novo[0] == 'SAKRIJ':
                        self.assertNotIn(e['attributes']['status'], ('deleted', 'live', 'upcoming', 'initializing', None))
        self.assertGreaterEqual(n, 500)
        self.assertGreater(sakrij, 0)

    def test_postavke_su_iste_kao_stari_config(self):
        novo, staro = S.pravila(postavke.ucitaj()), self.stari.ucitaj_cfg()
        for k in ('sati_nakon_kraja', 'max_kratko_min', 'pauza_s', 'legacy_test', 'zadrzi_kamere'):
            self.assertEqual(novo.get(k), staro.get(k), k)
        self.assertEqual(novo.get('limit'), staro.get('limit_cron'))
        self.assertEqual(S.NALOG_STATUSI, self.stari.NALOG_STATUSI)
        self.assertEqual(S.ZAVRSENI, self.stari.ZAVRSENI)


if __name__ == '__main__':
    unittest.main()
