"""Unit testovi za klasificiraj (bez mreže). Pokretanje: python -m unittest discover -s robot -p "test_sakrij_testove.py" -v"""
import os, sys, copy, unittest, datetime as dt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sakrij_testove as S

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

    def test_pravi_config_se_ucita(self):
        c = S.ucitaj_cfg()
        self.assertEqual(c['sati_nakon_kraja'], 24)
        self.assertEqual(c['max_kratko_min'], 10)
        self.assertEqual(c['limit_cron'], 20)
        self.assertIn(LT_MAIN, c['legacy_test']['main'])
        self.assertIsInstance(c['zadrzi_kamere'], list)   # iznimka kamere 82 od 2.12. maknuta 3.12.2026. (Filip)
        for blok in c['zadrzi_kamere']:
            self.assertTrue(blok.get('kamere') and blok.get('datumi'), blok)


class Nalog(unittest.TestCase):
    DOBAR = {'mode': 'apply', 'limit': 10, 'vrijedi_do': '2026-12-03T12:30:00Z', 'id': ['a' * 24, 'b' * 24]}

    def n(self, **izmjene):
        nalog = dict(self.DOBAR, **izmjene)
        return S.procitaj_nalog(nalog, SADA)

    def test_dobar_nalog(self):
        mode, limit, ids, i_statusi, i_prava, bez_praga, i_sumnjivo, _ = self.n()
        self.assertIs(i_sumnjivo, False)
        self.assertEqual((mode, limit, ids, i_statusi, i_prava, bez_praga), ('apply', 10, {'a' * 24, 'b' * 24}, (), False, False))

    def test_i_sumnjivo_samo_bool(self):
        self.assertIs(self.n(i_sumnjivo=True)[6], True)
        for krivo in ('true', 1, None, ['x']):
            self.assertEqual(self.n(i_sumnjivo=krivo)[:7], ('dry', None, None, (), False, False, False), krivo)

    def test_bez_praga_samo_bool(self):
        self.assertIs(self.n(bez_praga=True)[5], True)
        for krivo in ('true', 1, 0, None, ['x']):
            self.assertEqual(self.n(bez_praga=krivo)[:6], ('dry', None, None, (), False, False), krivo)

    def test_i_prava_kategorija_samo_bool(self):
        self.assertEqual(self.n(i_prava_kategorija=True)[:5], ('apply', 10, {'a' * 24, 'b' * 24}, (), True))
        self.assertIs(self.n(i_prava_kategorija=False)[4], False)
        for krivo in ('true', 1, 'da', None, ['x']):
            self.assertEqual(self.n(i_prava_kategorija=krivo)[:5], ('dry', None, None, (), False), krivo)

    def test_i_statusi_samo_moving_to_vod(self):
        self.assertEqual(self.n(i_statusi=['moving-to-vod'])[:4], ('apply', 10, {'a' * 24, 'b' * 24}, ('moving-to-vod',)))
        self.assertEqual(self.n(i_statusi=['deleted'])[3], ('deleted',))   # u adminu obrisan, a javno vidljiv
        for krivo in (['live'], ['upcoming'], ['initializing'], ['moving-to-vod', 'live'], 'moving-to-vod', [None], {'a': 1}):
            self.assertEqual(self.n(i_statusi=krivo)[:4], ('dry', None, None, ()), krivo)

    def test_istekao(self):
        self.assertEqual(self.n(vrijedi_do='2026-12-03T12:00:00Z')[0], 'dry')   # točno SADA
        self.assertEqual(self.n(vrijedi_do='2026-12-03T11:59:00Z')[0], 'dry')

    def test_predaleko_u_buducnosti(self):
        self.assertEqual(self.n(vrijedi_do='2026-12-03T14:01:00Z')[0], 'dry')
        self.assertEqual(self.n(vrijedi_do='2026-12-03T14:00:00Z')[0], 'apply')

    def test_nepotpun_ili_krivi_nalog_je_dry(self):
        for izmjena in ({'mode': 'dry'}, {'mode': 'APPLY'}, {'vrijedi_do': None}, {'vrijedi_do': 'sutra'}, {'id': []}, {'id': None},
                        {'id': 'a' * 24}, {'id': ['a' * 24, 5]}, {'limit': 0}, {'limit': '10'}, {'limit': True}, {'limit': None}):
            self.assertEqual(self.n(**izmjena)[:3], ('dry', None, None), izmjena)
        for nalog in (None, [], 'apply', 5):
            self.assertEqual(S.procitaj_nalog(nalog, SADA)[:3], ('dry', None, None), nalog)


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
        for st in ('live', 'upcoming', 'initializing'):
            self.assertIsNone(self.o(ev('TEST', status=st)), st)
            self.assertIsNone(self.o(ev('TEST', status=st), (st,)), st)   # i kad bi netko to upisao u nalog
        self.assertIsNone(self.o(ev('TEST', status='deleted')))                       # deleted samo ako ga nalog izričito navede
        self.assertEqual(self.o(ev('TEST', status='deleted'), ('deleted',)), 'SAKRIJ')
        self.assertIn('admin status deleted', S.ocijeni(ev('TEST', status='deleted'), CFG, SADA, ('deleted',))[1])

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
        self.assertEqual(s(ev('NK TRNJE', status='deleted', minuta=11), ('deleted',))[0], 'SAKRIJ')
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


if __name__ == '__main__':
    unittest.main()
