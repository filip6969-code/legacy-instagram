import contextlib, datetime as dt, io, json, os, tempfile, unittest
from unittest import mock

from legacy_auto import postavke
from legacy_auto.roboti import cuvar as C
from legacy_auto.tests.lazni import LazniApi, klijent

CFG = postavke.ucitaj()
UTC = dt.timezone.utc
A, B = 'a' * 24, 'b' * 24
KAM82 = {'id': '69961836d23a5a0499c55b35', 'name': 'LEM76-4025-B13582'}


def t(hhmm, dan=28):
    return dt.datetime(2026, 11, dan, int(hhmm[:2]), int(hhmm[3:]), tzinfo=UTC)


def ev(start, kraj, status='upcoming', **jos):
    return dict({'naziv': 'NK X vs NK Y', 'start': C.iso(t(start)), 'kraj': C.iso(t(kraj)) if kraj else None,
                 'admin_status': status, 'javni_status': None, 'kamera': '82'}, **jos)


def crta(koraci, javno=None):
    """Vremenska crta: koraci su (HH:MM, {id: event}); vrati sve zapise redom i zadnje stanje."""
    stanje, svi = {}, []
    for hhmm, ocek in koraci:
        z, stanje = C.ocijeni(ocek, (javno or {}).get(hhmm, set()), t(hhmm), stanje, CFG)
        svi += z
    return svi, stanje


def simptomi(zapisi):
    return [(z['event_id'], z['simptom']) for z in zapisi]


class Ocijeni(unittest.TestCase):
    def test_normalan_prijenos_i_kraj_nisu_kvar(self):
        z, st = crta([('07:57', {A: ev('08:00', '09:00')}), ('08:00', {A: ev('08:00', '09:00', 'initializing')}),
                      ('08:03', {A: ev('08:00', '09:00', 'live')}), ('08:30', {A: ev('08:00', '09:00', 'live')}),
                      ('08:59', {A: ev('08:00', '09:00', 'moving-to-vod')}), ('09:02', {A: ev('08:00', '09:00', 'vod')})])
        self.assertEqual(z, [])
        self.assertEqual(st, {})  # završen event se više ne pamti

    def test_nije_krenuo_jednom_pa_krenuo(self):
        e = {A: ev('08:15', '09:00')}
        z, st = crta([('08:14', e), ('08:19', e), ('08:21', e), ('08:24', e), ('08:27', e)])
        self.assertEqual(simptomi(z), [(A, C.NIJE)])  # isti kvar se ne ponavlja
        self.assertEqual((z[0]['t'], z[0]['kamera'], z[0]['napomena']), ('2026-11-28T08:21:00Z', '82', 'kasni 6 min'))
        z2, st = C.ocijeni({A: ev('08:15', '09:00', 'live')}, set(), t('08:30'), st, CFG)
        self.assertEqual(simptomi(z2), [(A, C.VRATIO)])
        self.assertEqual(z2[0]['ispad_min'], 9)
        self.assertIsNone(st[A]['kvar'])

    def test_zapeo_na_initializing(self):
        z, _ = crta([('08:00', {A: ev('08:00', '09:00', 'initializing')}), ('08:04', {A: ev('08:00', '09:00', 'initializing')}),
                     ('08:05', {A: ev('08:00', '09:00', 'initializing')}), ('08:08', {A: ev('08:00', '09:00', 'initializing')})])
        self.assertEqual(simptomi(z), [(A, C.INIT)])

    def test_javno_uzivo_je_dovoljno(self):
        e = {A: ev('08:00', '09:00', None)}
        z, st = crta([('08:10', e), ('08:13', e)], javno={'08:10': {A}, '08:13': {A}})
        self.assertEqual(z, [])
        self.assertTrue(st[A]['uzivo'])

    def test_nestao_pa_se_vratio(self):
        live, pao = {A: ev('08:00', '10:00', 'live')}, {A: ev('08:00', '10:00', 'initializing')}
        z, _ = crta([('08:03', live), ('08:30', pao), ('08:33', pao), ('08:36', {}), ('08:42', live), ('08:45', live)])
        self.assertEqual(simptomi(z), [(A, C.NESTAO), (A, C.VRATIO)])
        self.assertEqual(z[1]['ispad_min'], 12)
        self.assertIn('ispad 12 min', z[1]['napomena'])

    def test_nestao_i_kad_ga_vise_nema_na_popisu(self):
        z, _ = crta([('08:03', {A: ev('08:00', '10:00', 'live')}), ('08:30', {})])
        self.assertEqual(simptomi(z), [(A, C.NESTAO)])
        self.assertIn('nema ga na popisu', z[0]['napomena'])
        self.assertEqual((z[0]['naziv'], z[0]['kraj'], z[0]['admin_status']), ('NK X vs NK Y', '2026-11-28T10:00:00Z', None))

    def test_zadnje_dvije_minute_nisu_kvar(self):
        z, _ = crta([('08:03', {A: ev('08:00', '09:00', 'live')}), ('08:58', {A: ev('08:00', '09:00', 'moving-to-vod')})])
        self.assertEqual(z, [])

    def test_bez_planiranog_kraja_prekid_se_ne_vidi(self):
        z, _ = crta([('08:03', {A: ev('08:00', None, None)}), ('08:30', {A: ev('08:00', None, None)})], javno={'08:03': {A}})
        self.assertEqual(z, [])

    def test_test_event_se_preskace(self):
        e = {A: ev('08:00', '09:00', test=True)}
        z, st = crta([('08:10', e), ('08:20', e)])
        self.assertEqual((z, st), ([], {}))

    def test_stari_zaglavljeni_event_nije_kvar(self):
        z, st = C.ocijeni({A: ev('08:00', '09:00', 'initializing')}, set(), t('10:00', dan=29), {}, CFG)
        self.assertEqual((z, st), ([], {}))

    def test_nepoznato_cuva_stanje(self):
        _, st = crta([('08:03', {A: ev('08:00', '10:00', 'live')})])
        z, st2 = C.ocijeni({A: {'nepoznato': True}}, set(), t('08:30'), st, CFG)
        self.assertEqual((z, st2), ([], st))

    def test_slika_crna_pa_dobra(self):
        def live(slika):
            return {A: ev('08:00', '10:00', 'live', slika=slika, slika_opis='opis')}
        z, _ = crta([('08:03', live('ok')), ('08:06', live('crna')), ('08:09', live('crna')), ('08:12', live(None)), ('08:15', live('ok'))])
        self.assertEqual(simptomi(z), [(A, C.SLIKA), (A, C.VRATIO)])
        self.assertEqual(z[1]['ispad_min'], 9)

    def test_scenarij_28_11(self):
        """Dugi event 12:30 do 17:40 UTC uživo do 12:41 pa nestao do kraja; idući u 17:55 zapeo na initializing."""
        koraci, sad = [], t('12:27')
        while sad <= t('18:12'):
            s1 = 'upcoming' if sad < t('12:30') else 'live' if sad <= t('12:41') else 'initializing'
            s2 = 'upcoming' if sad < t('17:55') else 'initializing'
            koraci.append((f'{sad:%H:%M}', {A: ev('12:30', '17:40', s1, naziv='Subota popodne'), B: ev('17:55', '20:00', s2, naziv='Subota večer')}))
            sad += dt.timedelta(minutes=3)
        z, st = crta(koraci)
        self.assertEqual([(x['t'][11:16], x['event_id'], x['simptom']) for x in z],
                         [('12:42', A, C.NESTAO), ('17:42', A, C.KRAJ), ('18:00', B, C.INIT)])
        self.assertEqual(z[1]['ispad_min'], 298)  # od 12:42 do planiranog kraja 17:40
        self.assertEqual((st[B]['kvar'], st[B]['od']), (C.INIT, '2026-11-28T18:00:00Z'))
        self.assertNotIn(A, st)


class Kadar(unittest.TestCase):
    def test_umjetni_kadrovi(self):
        n = C.KADAR
        self.assertTrue(C.analiza_kadra(bytes(n), CFG)[0])                                   # crno
        self.assertTrue(C.analiza_kadra(bytes([128]) * n, CFG)[0])                           # jednolično sivo
        self.assertTrue(C.analiza_kadra(bytes(n - n // 20) + bytes([255]) * (n // 20), CFG)[0])  # crno s malo teksta
        self.assertFalse(C.analiza_kadra(bytes(i * 7 % 256 for i in range(n)), CFG)[0])      # normalna slika
        self.assertFalse(C.analiza_kadra(bytes(20 + i % 60 for i in range(n)), CFG)[0])      # tamna večernja utakmica

    def test_pragovi_iz_postavki(self):
        self.assertFalse(C.analiza_kadra(bytes([128]) * C.KADAR, {'cuvar': {'slika_dev_min': 0}})[0])


class Sitno(unittest.TestCase):
    def test_kamera(self):
        self.assertEqual(C.kamera(KAM82, CFG)[0], '82')
        self.assertIn('2.14.0', C.kamera(KAM82, CFG)[2])
        self.assertEqual(C.kamera('69908b850b67f48bb2f3c16b', CFG)[:2], ('65', 'LEM76-4025-B13565'))
        self.assertEqual(C.kamera({'name': 'LEM76-4025-B13590'}, CFG), ('90', 'LEM76-4025-B13590', None))
        self.assertEqual(C.kamera(None, CFG), (None, None, None))

    def test_tekst_obavijesti(self):
        z = {'simptom': C.NIJE, 'naziv': '2019 A · NK X vs NK Y', 'kamera': '82', 'start': '2026-12-05T07:15:00Z', 't': '2026-12-05T07:21:00Z'}
        self.assertEqual(C.tekst_obavijesti(z), 'LIVE NE IDE: 2019 A · NK X vs NK Y, kamera 82, trebao krenuti 08:15, sada 08:21')
        z = dict(z, simptom=C.VRATIO, napomena='nije krenuo: ispad 9 min', kamera=None)
        self.assertEqual(C.tekst_obavijesti(z), 'LIVE OPET IDE: 2019 A · NK X vs NK Y, nije krenuo: ispad 9 min, sada 08:21')

    def test_posalji_bez_varijable_ne_salje(self):
        with mock.patch.dict(os.environ), mock.patch.object(C.urllib.request, 'urlopen') as u:
            os.environ.pop('CUVAR_NTFY_URL', None)
            self.assertIsNone(C.posalji('x'))
            u.assert_not_called()


def javni_ev(jid, admin, status, start, naslov='2019 A'):
    return {'_id': jid, 'title': naslov, 'status': status, 'gameStartDate': int(start.timestamp() * 1000),
            'eventTeams': {'homeTeam': {'name': 'NK X'}, 'awayTeam': {'name': 'NK Y'}},
            'content': {'PosterH': f'https://cdn.test/events/{admin}/thumbnails/x.jpeg'} if admin else {}}


class Tok(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = self.tmp.name
        self.javno = {'upcoming': [], 'live': []}
        for p in (mock.patch.object(C.javni, 'eventi', side_effect=lambda s: list(self.javno[s])),
                  mock.patch.object(C, 'posalji', return_value=True),
                  mock.patch.object(C.shutil, 'which', return_value=None),
                  mock.patch.dict(os.environ), contextlib.redirect_stdout(io.StringIO())):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)
        self.addCleanup(self.tmp.cleanup)

    def cita(self, ime):
        p = os.path.join(self.out, ime)
        if not os.path.exists(p):
            return ''
        with open(p, encoding='utf-8') as f:
            return f.read()

    def kvarovi(self):
        return [json.loads(l) for l in self.cita('kvarovi.jsonl').splitlines()]

    def bez_logina(self, mode):
        px, dn = klijent(mode, LazniApi(), self.out, 'cuvar')
        os.environ.pop('PIXELLOT_EMAIL', None)
        return px, dn

    def test_bez_logina_dry_pise_dnevnik_ali_ne_salje(self):
        px, dn = self.bez_logina('dry')
        self.javno['upcoming'] = [javni_ev('1' * 24, A, 'upcoming', t('08:15')), javni_ev('2' * 24, None, 'upcoming', t('09:00'), '2020 B')]
        self.assertEqual(C.prolaz(px, dn, CFG, t('08:10')), 0)
        self.assertEqual(self.kvarovi(), [])
        self.assertEqual(set(json.loads(self.cita('cuvar_stanje.json'))['eventi']), {A, 'j' + '2' * 24})
        self.assertEqual(C.prolaz(px, dn, CFG, t('08:21')), 0)
        self.assertEqual(C.prolaz(px, dn, CFG, t('08:24')), 0)
        k = self.kvarovi()
        self.assertEqual([(x['event_id'], x['simptom'], x['javni_status'], x['admin_status']) for x in k], [(A, C.NIJE, 'upcoming', None)])
        self.assertEqual(k[0]['naziv'], '2019 A · NK X vs NK Y')
        C.posalji.assert_not_called()
        self.assertEqual([p['tekst'] for p in dn.planovi], ['LIVE NE IDE: 2019 A · NK X vs NK Y, trebao krenuti 09:15, sada 09:21'])
        self.assertIn('samo javni popis', self.cita('cuvar_zadnji.md'))
        # krene: javno uživo, oporavak s trajanjem
        self.javno['upcoming'], self.javno['live'] = self.javno['upcoming'][1:], [javni_ev('1' * 24, A, 'live', t('08:15'))]
        C.prolaz(px, dn, CFG, t('08:30'))
        self.assertEqual([(x['simptom'], x.get('ispad_min')) for x in self.kvarovi()], [(C.NIJE, None), (C.VRATIO, 9)])

    def test_bez_logina_najavljen_pa_nestao_s_popisa(self):
        px, dn = self.bez_logina('dry')
        self.javno['upcoming'] = [javni_ev('1' * 24, A, 'upcoming', t('08:15'))]
        C.prolaz(px, dn, CFG, t('08:10'))
        self.javno['upcoming'] = []
        C.prolaz(px, dn, CFG, t('08:21'))
        k = self.kvarovi()
        self.assertEqual([x['simptom'] for x in k], [C.NIJE])
        self.assertIn('nema ga na popisu', k[0]['napomena'])

    def test_apply_salje_jednom(self):
        px, dn = self.bez_logina('apply')
        self.javno['upcoming'] = [javni_ev('1' * 24, A, 'upcoming', t('08:15'))]
        for sad in ('08:10', '08:21', '08:24', '08:27'):
            C.prolaz(px, dn, CFG, t(sad))
        C.posalji.assert_called_once_with('LIVE NE IDE: 2019 A · NK X vs NK Y, trebao krenuti 09:15, sada 09:21')

    def test_apply_bez_adrese_samo_dnevnik(self):
        C.posalji.return_value = None
        px, dn = self.bez_logina('apply')
        self.javno['upcoming'] = [javni_ev('1' * 24, A, 'upcoming', t('08:15'))]
        C.prolaz(px, dn, CFG, t('08:21'))
        self.assertEqual(len(self.kvarovi()), 1)
        self.assertIn('CUVAR_NTFY_URL nije postavljen', self.cita('cuvar_zadnji.md'))

    def test_proba_nista_ne_zapisuje(self):
        px, dn = self.bez_logina('apply')
        self.javno['upcoming'] = [javni_ev('1' * 24, A, 'upcoming', t('08:15'))]
        self.assertEqual(C.pokreni(px, dn, CFG, ['--sada', '2026-11-28T08:21:00Z']), 0)
        self.assertEqual((self.cita('cuvar_stanje.json'), self.cita('kvarovi.jsonl')), ('', ''))
        C.posalji.assert_not_called()
        self.assertIn(C.NIJE, self.cita('cuvar_zadnji.md'))

    def test_nijedan_izvor_je_greska(self):
        px, dn = self.bez_logina('dry')
        C.javni.eventi.side_effect = OSError('nema mreže')
        self.assertEqual(C.prolaz(px, dn, CFG, t('08:21')), 1)
        self.assertEqual(self.cita('cuvar_stanje.json'), '')

    def admin(self, **eventi):
        api = LazniApi(eventi)
        px, dn = klijent('dry', api, self.out, 'cuvar')
        return api, px, dn

    def test_s_loginom_kamera_firmware_i_samo_get(self):
        def a(naziv, status, start, kraj, **jos):
            return dict({'name': naziv, 'status': status, 'startDateTime': C.iso(t(start)), 'endDateTime': C.iso(t(kraj)), 'system': KAM82}, **jos)
        api, px, dn = self.admin(**{A: a('Zapeo', 'initializing', '08:00', '10:00'), B: a('test 82', 'upcoming', '08:00', '10:00', isTest=True),
                                    'c' * 24: a('Stari', 'vod', '06:00', '07:00'), 'd' * 24: a('Ide', 'live', '08:00', '10:00')})
        self.javno['live'] = [javni_ev('9' * 24, 'd' * 24, 'live', t('08:00'))]
        self.assertEqual(C.prolaz(px, dn, CFG, t('08:10')), 0)
        k = self.kvarovi()
        self.assertEqual([(x['event_id'], x['simptom']) for x in k], [(A, C.INIT)])
        self.assertEqual((k[0]['kamera'], k[0]['serijski'], k[0]['admin_status']), ('82', 'LEM76-4025-B13582', 'initializing'))
        self.assertIn('2.14.0', k[0]['firmware'])
        st = json.loads(self.cita('cuvar_stanje.json'))['eventi']
        self.assertEqual(set(st), {A, 'd' * 24})
        self.assertEqual(st['d' * 24]['javni_status'], 'live')
        self.assertIn('slika nije provjerena (nema ffmpeg-a)', self.cita('cuvar_zadnji.md'))
        # live event usred prijenosa ode u vod: i dalje se prati iako više nije među aktivnima
        api.eventi['d' * 24]['status'] = 'vod'
        self.javno['live'] = []
        C.prolaz(px, dn, CFG, t('08:40'))
        self.assertEqual([(x['event_id'], x['simptom'], x['admin_status']) for x in self.kvarovi()][1:], [('d' * 24, C.NESTAO, 'vod')])
        self.assertEqual(api.pisanja(), [])

    def test_s_loginom_crna_slika(self):
        api, px, dn = self.admin(**{A: {'name': 'Ide', 'status': 'live', 'startDateTime': C.iso(t('08:00')), 'endDateTime': C.iso(t('10:00')),
                                        'system': KAM82, 'urls': {'hd': 'https://hls.test/tajna.m3u8'}}})
        C.shutil.which.return_value = 'ffmpeg'
        with mock.patch.object(C, 'kadar', return_value=bytes(C.KADAR)) as kadar:
            C.prolaz(px, dn, CFG, t('08:10'))
            kadar.assert_called_once_with('https://hls.test/tajna.m3u8')
        with mock.patch.object(C, 'kadar', return_value=None):  # ffmpeg pao: nije kvar, a otvoreni ostaje
            C.prolaz(px, dn, CFG, t('08:13'))
        self.assertEqual([x['simptom'] for x in self.kvarovi()], [C.SLIKA])
        self.assertNotIn('hls.test', self.cita('kvarovi.jsonl') + self.cita('cuvar_zadnji.md') + self.cita('cuvar_stanje.json'))

    def test_petlja(self):
        px, dn = self.bez_logina('dry')
        cekanja = []
        px.cekaj = cekanja.append
        self.assertEqual(C.pokreni(px, dn, CFG, ['--petlja', '9']), 0)
        self.assertEqual(cekanja, [180, 180, 180])
        self.assertEqual(C.javni.eventi.call_count, 8)
        self.assertEqual(C.pokreni(px, dn, CFG, []), 0)  # bez argumenata jedan prolaz
        self.assertEqual(C.javni.eventi.call_count, 10)


if __name__ == '__main__':
    unittest.main()
