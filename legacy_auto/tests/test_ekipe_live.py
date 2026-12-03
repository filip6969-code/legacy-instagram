import contextlib, copy, datetime as dt, importlib.util, io, json, os, tempfile, unittest, warnings
from unittest import mock

from legacy_auto import postavke
from legacy_auto.roboti import ekipe_live as el
from legacy_auto.tests.lazni import LazniApi, klijent

CFG = postavke.ucitaj()
DOB = CFG['dobermann']

# Zamrznuti podaci vikenda 28./29.11.2026. (robot/raspored.json i robot/robot.json kakvi su bili 3.12.),
# da testovi ne ovise o fajlovima koji se mijenjaju svaki vikend i workflowom "kasnimo".
RASPORED = [dict(zip(('start', 'group', 'home', 'away', 'homeId', 'awayId'), (f'2026-{r[0]}:00Z',) + r[1:])) for r in [
    ('11-28T07:15', '2019 B2', 'ŽNK DINAMO', 'NK ZELENGAJ B', '6b0607355c2687b7a3b16a93', '6b0607340c8e9b9501ec0937'),
    ('11-28T07:50', '2020 A', 'NK RUDEŠ', 'MŠN LAVIĆI', '69fb6c948fde5667e75533de', '6b0607276b3807bf16c10acc'),
    ('11-28T08:25', '2020 A', 'NK RUDEŠ', 'NK ZAGOREC A', '69fb6c948fde5667e75533de', '6b0607312143c4abda34898a'),
    ('11-28T09:00', '2020 A', 'MŠN LAVIĆI', 'NK ZAGOREC A', '6b0607276b3807bf16c10acc', '6b0607312143c4abda34898a'),
    ('11-28T09:35', '2017 B1', 'NK MLADOST (B) B', 'NK DUGO SELO', '6b0607252143c4abda34889c', '6b06071a2143c4abda3487a0'),
    ('11-28T10:10', '2017 B1', 'NK KOBRE SAMOBOR A', 'NK DUGO SELO', '6b0607202143c4abda348851', '6b06071a2143c4abda3487a0'),
    ('11-28T10:45', '2017 B2', 'NK KOBRE SAMOBOR B', 'NK LUČKO B', '6b0607215c2687b7a3b16908', '6b0607240c8e9b9501ec07e5'),
    ('11-28T11:20', '2017 B1', 'NK KOBRE SAMOBOR A', 'NK RUDEŠ B', '6b0607202143c4abda348851', '6b06072b5c2687b7a3b169ca'),
    ('11-28T11:55', '2017 B2', 'NK KOBRE SAMOBOR B', 'NK TRNJE B', '6b0607215c2687b7a3b16908', '6b06072e5c2687b7a3b169ea'),
    ('11-28T12:30', '2017 B1', 'NK HAŠK A', 'NK TRNJE A', '6b06071d2143c4abda34880d', '6b06072d5c2687b7a3b169e2'),
    ('11-28T13:05', '2018 B1', 'NK POSAVJE KRŠKO', 'NK TRNJE', '6b0607290c8e9b9501ec086a', '69e37b237a103c99b7130fb9'),
    ('11-28T13:40', '2019 A', 'NK KOBRE SAMOBOR', 'NK RUDEŠ A', '6b0607206b3807bf16c10a51', '6b06072a5c2687b7a3b169c4'),
    ('11-28T14:15', '2017 B2', 'NK HAŠK B', 'NK ZAPRUĐE', '6b06071e6b3807bf16c10a12', '6b0607332143c4abda3489be'),
    ('11-28T14:50', '2018 B1', 'NK POSAVJE KRŠKO', 'NK ZELENGAJ A', '6b0607290c8e9b9501ec086a', '6b0607340c8e9b9501ec0931'),
    ('11-28T15:25', '2019 A', 'NK KOBRE SAMOBOR', 'NK MLADOST (B) A', '6b0607206b3807bf16c10a51', '6b0607256b3807bf16c10a7b'),
    ('11-28T16:00', '2019 B1', 'NK POSAVJE KRŠKO', 'NK ZELENGAJ A', '6b0607290c8e9b9501ec086a', '6b0607340c8e9b9501ec0931'),
    ('11-28T16:35', '2019 B1', 'NK POSAVJE KRŠKO', 'NK SAVA STRMEC', '6b0607290c8e9b9501ec086a', '6b06072b2143c4abda34891f'),
    ('11-28T17:10', '2019 B2', 'NK VELIKA MLAKA', 'NK MLADOST (B) B', '6b0607306b3807bf16c10b78', '6b0607252143c4abda34889c'),
    ('11-28T17:45', '2018 B2', 'NK VELIKA MLAKA', 'NK SAVA STRMEC', '6b0607306b3807bf16c10b78', '6b06072b2143c4abda34891f'),
    ('11-28T18:20', '2018 B2', 'NK SAVA STRMEC', 'NK MLADOST (B) B', '6b06072b2143c4abda34891f', '6b0607252143c4abda34889c'),
    ('11-28T18:55', '2018 A', 'NK DUGO SELO A', 'NK MLADOST (B) A', '6b06071b5c2687b7a3b16864', '6b0607256b3807bf16c10a7b'),
    ('11-29T07:15', '2020 B', 'NK MLADOST (B) B', 'NK JARUN', '6b0607252143c4abda34889c', '6af6d2f5edb17ccfdbef51f3'),
    ('11-29T07:50', '2020 B', 'NK DINAMO (OO)', 'NK TRNJE B', '6b06071a5c2687b7a3b1684f', '6b06072e5c2687b7a3b169ea'),
    ('11-29T08:25', '2020 B', 'NK MLADOST (B) B', 'NK DINAMO (OO)', '6b0607252143c4abda34889c', '6b06071a5c2687b7a3b1684f'),
    ('11-29T09:00', '2020 B', 'NK JARUN', 'NK TRNJE B', '6af6d2f5edb17ccfdbef51f3', '6b06072e5c2687b7a3b169ea'),
    ('11-29T09:35', '2020 A', 'NK MLADOST (B) A', 'NK TRNJE A', '6b0607256b3807bf16c10a7b', '6b06072d5c2687b7a3b169e2'),
    ('11-29T10:10', '2018 B3', 'NK DINAMO (OO)', 'NK DUGO SELO', '6b06071a5c2687b7a3b1684f', '6b06071a2143c4abda3487a0'),
    ('11-29T10:45', '2017 B2', 'NK VELIKA MLAKA', 'NK ZAPRUĐE', '6b0607306b3807bf16c10b78', '6b0607332143c4abda3489be'),
    ('11-29T11:20', '2018 B3', 'NK DUGO SELO', 'NK HAŠK B', '6b06071a2143c4abda3487a0', '6b06071e6b3807bf16c10a12'),
    ('11-29T11:55', '2017 B2', 'NK VELIKA MLAKA', 'NK JARUN BIJELI', '6b0607306b3807bf16c10b78', '6b06071e5c2687b7a3b168ee'),
    ('11-29T12:30', '2018 B2', 'NK TRNOVČICA', 'NK TREŠNJEVKA B', '6b06072f5c2687b7a3b16a04', '6b06072d0c8e9b9501ec0889'),
    ('11-29T13:05', '2018 A', 'NK TREŠNJEVKA A', 'NK HAŠK A', '6b06072c6b3807bf16c10b34', '6b06071d2143c4abda34880d'),
    ('11-29T13:40', '2018 A', 'NK KUSTOŠIJA', 'NK HAŠK A', '6ac760e4cfaee801788f3690', '6b06071d2143c4abda34880d'),
    ('11-29T14:15', '2018 B1', 'NK NAFTAŠ IVANIČ', 'NK KRKA NM', '6b020991005fbcb8857480bf', '6b0607212143c4abda348859'),
    ('11-29T14:50', '2018 B1', 'NK NAFTAŠ IVANIČ', 'NK KURILOVEC A', '6b020991005fbcb8857480bf', '6b0607226b3807bf16c10a5d'),
    ('11-29T15:25', '2018 B1', 'NK KRKA NM', 'NK KURILOVEC A', '6b0607212143c4abda348859', '6b0607226b3807bf16c10a5d'),
    ('11-29T16:00', '2019 B1', 'NK KRKA NM', 'NK SAVA STRMEC', '6b0607212143c4abda348859', '6b06072b2143c4abda34891f'),
    ('11-29T16:35', '2019 B1', 'NK KRKA NM', 'NK ODRA A', '6b0607212143c4abda348859', '6b0607276b3807bf16c10ad5'),
    ('11-29T17:10', '2019 B2', 'NK HAŠK B', 'NK ODRA B', '6b06071e6b3807bf16c10a12', '6b0607280c8e9b9501ec084a'),
    ('11-29T17:45', '2019 A', 'NK DUGO SELO A', 'NK HAŠK A', '6b06071b5c2687b7a3b16864', '6b06071d2143c4abda34880d'),
    ('11-29T18:20', '2019 B2', 'NK ZAPRUĐE', 'NK ODRA B', '6b0607332143c4abda3489be', '6b0607280c8e9b9501ec084a'),
]]
E1, E2, E3, N1, N2, N3 = ('6b0a11f22c4e84aed7480c93', '6b0a11f35c2687b7a3cd195e', '6b0a1165a315a70ed74b4087',
                          '6b0b5308239a96040b59272f', '6b0b5309239a96040b592744', '6b0c673d5c2687b7a3de9035')
RJ = {'events': [{'id': i, 'start': f'2026-{s}:00Z', 'end': f'2026-{k}:00Z'} for i, s, k in [
    (E1, '11-28T06:55', '11-28T12:25'), (E2, '11-28T12:30', '11-28T17:40'), (E3, '11-28T17:55', '11-28T19:40'),
    (N1, '11-29T07:00', '11-29T12:25'), (N2, '11-29T12:30', '11-29T17:40'), (N3, '11-29T17:58', '11-29T19:15')]],
    'offset_min': 5, 'delay_min': 0}
RUDES, LAVICI = '69fb6c948fde5667e75533de', '6b0607276b3807bf16c10acc'
RUDES_LAVICI = {'name': '2020 A · NK RUDEŠ vs MŠN LAVIĆI', 'gameInfo': {'team1Id': RUDES, 'team2Id': LAVICI},
                'categories': [{'main': '6b012f9b6b9d6b74e643af15', 'sub': ['6b012f6c94c8de7d4e3a1eb5', '6b06049d5c2687b7a3b14ee6']}]}


def u(s):
    """'11-28 07:55' ili '11-28 07:55:20' -> UTC vrijeme u 2026."""
    return dt.datetime.fromisoformat(f'2026-{s}').replace(tzinfo=dt.timezone.utc)


def par(m):
    return m and (m['start'], m['homeId'], m['awayId'])


def stari_robot():
    """robot/robot.py učitan po putanji (uvoz nema nuspojava), svaki put svježa kopija modula."""
    spec = importlib.util.spec_from_file_location('stari_robot', os.path.join(postavke.ROOT, 'robot', 'robot.py'))
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    return old


class NaslovOdbijen(LazniApi):
    """Pixellot koji odbija PATCH s nazivom (stari slučaj "naslov odbijen, šaljem samo ekipe")."""
    def __call__(self, method, url, body=None, headers=None, timeout=30, data=None):
        if method == 'PATCH' and 'name' in (body or {}):
            self.pozivi.append((method, url.split('/api/v3', 1)[-1].split('?')[0], copy.deepcopy(body)))
            return 409, {'errors': [{'title': 'naslov odbijen'}]}
        return super().__call__(method, url, body, headers, timeout, data)


class Osnova(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = self.tmp.name
        self.cfg = copy.deepcopy(CFG)
        self.zapisi_ulaze(RASPORED, RJ)
        okolina = mock.patch.dict(os.environ)  # u Actions testovi ne smiju na GitHub ni u step summary
        okolina.start()
        self.addCleanup(okolina.stop)
        for k in ('GITHUB_REPOSITORY', 'GITHUB_TOKEN', 'GITHUB_STEP_SUMMARY'):
            os.environ.pop(k, None)
        self.izlaz = io.StringIO()
        ispis = contextlib.redirect_stdout(self.izlaz)
        ispis.__enter__()
        self.addCleanup(ispis.__exit__, None, None, None)

    def zapisi_ulaze(self, raspored, rj):
        for ime, d in (('raspored', raspored), ('robot', rj)):
            put = os.path.join(self.out, ime + '.json')
            with open(put, 'w', encoding='utf-8') as f:
                json.dump(d, f, ensure_ascii=False)
            self.cfg['ekipe_live'][ime + '_json'] = put
        self.M = el.raspored(self.cfg['ekipe_live'])

    def robot(self, mode, api):
        self.api = api
        self.px, self.dn = klijent(mode, api, self.out, 'ekipe_live')
        return el.Robot(self.px, self.dn, self.cfg, self.M)

    def live(self, **polja):
        return LazniApi({E1: dict({'name': 'Dugi live', 'status': 'live', 'gameInfo': {'team1Id': 'x', 'team2Id': 'y'}}, **polja)})

    def sat(self, pocetak):
        """Lažni sat koji px.cekaj pomiče; zamjenjuje dnevnik.sada."""
        t = [u(pocetak)]
        self.px.cekaj = lambda s: t.__setitem__(0, t[0] + dt.timedelta(seconds=s))
        self.px.pauza_provjere = 0
        return lambda: t[0]


class Odluke(Osnova):
    def tekma(self, kad, delay=0):
        return el.trenutna_tekma(self.M, dict(RJ, delay_min=delay), u(kad))[0]

    def event(self, kad):
        return (el.aktivni_event(RJ, u(kad)) or {}).get('id')

    def test_prije_prve_tekme_vec_je_prvi_par(self):
        self.assertEqual(self.tekma('11-28 05:00')['home'], 'ŽNK DINAMO')
        self.assertEqual(self.tekma('11-28 07:54:59')['home'], 'ŽNK DINAMO')
        self.assertIsNone(self.event('11-28 06:34:59'))
        self.assertEqual(self.event('11-28 06:35'), E1)          # 20 min prije starta eventa

    def test_tocno_na_offset(self):
        self.assertEqual(self.tekma('11-28 07:55')['away'], 'MŠN LAVIĆI')    # tekma 07:50 + 5
        self.assertEqual(self.tekma('11-28 08:29:59')['away'], 'MŠN LAVIĆI')
        self.assertEqual(self.tekma('11-28 08:30')['away'], 'NK ZAGOREC A')

    def test_kasnimo_10(self):
        self.assertEqual(self.tekma('11-28 08:04:59', 10)['home'], 'ŽNK DINAMO')
        self.assertEqual(self.tekma('11-28 08:05', 10)['away'], 'MŠN LAVIĆI')
        self.assertEqual(self.tekma('11-28 12:45', 10)['home'], 'NK HAŠK A')     # kao stari log 28.11. u 13:45:01

    def test_izmedju_evenata(self):
        self.assertEqual(self.event('11-28 12:24:59'), E1)
        self.assertEqual(self.event('11-28 12:25'), E2)          # idući se uzima čim prethodni završi
        self.assertEqual(self.event('11-28 17:40'), E3)
        self.assertIsNone(self.event('11-28 19:40'))             # subota gotova
        self.assertIsNone(self.event('11-29 06:39:59'))
        self.assertEqual(self.event('11-29 06:40'), N1)
        self.assertEqual(self.event('11-29 17:39:59'), N2)
        self.assertEqual(self.event('11-29 17:40'), N3)

    def test_nakon_zadnje_i_dan_bez_tekmi(self):
        self.assertEqual(self.tekma('11-29 21:00')['home'], 'NK ZAPRUĐE')
        self.assertIsNone(self.event('11-29 19:15'))
        self.assertEqual(self.tekma('11-28 23:30')['home'], 'NK MLADOST (B) B')  # po Zagrebu je već 29.11.
        self.assertEqual(el.trenutna_tekma(self.M, RJ, u('11-30 10:00')), (None, []))

    def test_event_bez_id_se_preskace(self):
        rj = {'events': [{'id': '', 'start': '2026-11-28T06:55:00Z', 'end': '2026-11-28T12:25:00Z'}]}
        self.assertIsNone(el.aktivni_event(rj, u('11-28 08:00')))

    def test_tijelo(self):
        m = self.tekma('11-28 07:55')
        self.assertEqual(el.tijelo(m, DOB), RUDES_LAVICI)
        self.assertNotIn('categories', el.tijelo(dict(m, group='2016 X'), DOB))


class Ekvivalencija(Osnova):
    """Stari robot/robot.py i novi modul: ista tekma, isti event i isti PATCH u svakoj minuti."""

    def setUp(self):
        super().setUp()
        tiho = warnings.catch_warnings()  # stari robot ne zatvara fajlove
        tiho.__enter__()
        self.addCleanup(tiho.__exit__, None, None, None)
        warnings.simplefilter('ignore', ResourceWarning)

    def usporedi(self, old, rj, minute):
        Mo, Mn = old.schedule(), self.M
        self.assertEqual([par(m) for m in Mo], [par(m) for m in Mn])
        for delay in (0, 5, 10):
            cfg_o, cfg_n = dict(copy.deepcopy(rj), delay_min=delay), dict(rj, delay_min=delay)
            for sada in minute:
                to, danas_o = old.current_match(Mo, cfg_o, sada)
                tn, danas_n = el.trenutna_tekma(Mn, cfg_n, sada)
                eo, en = old.active_event(cfg_o, sada), el.aktivni_event(cfg_n, sada)
                if (par(to), len(danas_o), eo and eo['id']) != (par(tn), len(danas_n), en and en['id']):
                    self.fail(f'razlika {sada} delay {delay}: stari {par(to)} {eo and eo["id"]}, novi {par(tn)} {en and en["id"]}')
        poslano = []
        old.api = lambda metoda, put, body=None: (poslano.append(body), (200, {}))[1]
        for m in Mo:
            old.set_teams('e', m)
        self.assertEqual(poslano, [el.tijelo(m, DOB) for m in Mn])
        self.assertEqual([old.title(m) for m in Mo], [el.naslov(m) for m in Mn])

    def minute(self, dani):
        return [dt.datetime.combine(d, dt.time(5), dt.timezone.utc) + dt.timedelta(minutes=i) for d in dani for i in range(16 * 60 + 1)]

    def test_vikend_28_29_11(self):
        old = stari_robot()
        old.HERE = self.out
        self.usporedi(old, RJ, self.minute([dt.date(2026, 11, 28), dt.date(2026, 11, 29)]))

    def test_podaci_koji_su_sada_u_repou(self):
        old = stari_robot()
        self.cfg['ekipe_live'].update(CFG['ekipe_live'])
        self.M = el.raspored(self.cfg['ekipe_live'])
        self.usporedi(old, old.load_cfg(), self.minute(sorted({m['t'].date() for m in self.M})))

    def test_id_evi_kategorija_su_isti(self):
        old = stari_robot()
        self.assertEqual((DOB['main'], DOB['sezona'], DOB['skupine']), (old.MAIN_CAT, old.SEASON, old.GROUPS))
        self.assertEqual(self.cfg['ekipe_live']['statusi'], ['upcoming', 'initializing', 'live'])


class GlavniTok(Osnova):
    SADA = '11-28 07:55'

    def krug(self, r, kad=None, rj=RJ):
        return r.krug(rj, u(kad or self.SADA))

    def test_dry_nula_pisanja_i_isti_par_samo_jednom(self):
        r = self.robot('dry', self.live())
        self.assertTrue(self.krug(r))
        self.assertFalse(self.krug(r))
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual([p['novo'] for p in self.dn.planovi], [RUDES_LAVICI])
        self.assertEqual(len(self.api.pozivi), 1)                # drugi krug nije ni pitao
        self.assertIn('(DRY)', r.prebaceno[0])

    def test_apply_patch_s_tocnim_tijelom(self):
        r = self.robot('apply', self.live())
        self.assertTrue(self.krug(r))
        self.assertEqual(self.api.pisanja(), [('PATCH', f'/events/{E1}', RUDES_LAVICI)])
        self.assertEqual(self.api.eventi[E1]['name'], RUDES_LAVICI['name'])
        prije = len(self.api.pozivi)
        self.assertFalse(self.krug(r))
        self.assertFalse(self.krug(r, '11-28 08:29'))
        self.assertEqual(len(self.api.pozivi), prije)            # isti par se ne šalje dvaput
        self.assertTrue(self.krug(r, '11-28 08:30'))             # iduća tekma
        self.assertEqual(self.api.pisanja()[-1][2]['gameInfo']['team2Id'], '6b0607312143c4abda34898a')
        with open(os.path.join(self.out, 'ekipe_live.jsonl'), encoding='utf-8') as f:
            staro = json.loads(f.readline())
        self.assertEqual(staro['staro']['gameInfo'], {'team1Id': 'x', 'team2Id': 'y'})
        self.assertEqual(staro['staro']['name'], 'Dugi live')

    def test_ekipe_vec_postavljene(self):
        r = self.robot('apply', self.live(gameInfo={'team1Id': RUDES, 'team2Id': LAVICI}))
        self.assertFalse(self.krug(r))
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(r.primijenjeno[E1], (RUDES, LAVICI))
        self.assertEqual(r.prebaceno, [])

    def test_vod_se_ne_dira_i_javlja_se_jednom(self):
        r = self.robot('apply', self.live(status='vod'))
        for kad in ('11-28 07:55', '11-28 07:55:20', '11-28 08:30'):
            self.assertFalse(self.krug(r, kad))
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(len(self.api.pozivi), 3)                # i dalje gleda svaki krug
        self.assertEqual(len(r.glasne), 1)
        self.assertIn('je vod - ne diram', r.glasne[0])
        self.assertFalse(r.lose)
        self.api.eventi[E1]['status'] = 'live'                   # ako se vrati, radi dalje
        self.assertTrue(self.krug(r, '11-28 08:30:20'))

    def test_ne_sjedne_pa_samo_ekipe_pa_brojac_pa_glasno(self):
        api = self.live()
        api.ne_sjeda = True
        r = self.robot('apply', api)
        for i in range(4):
            self.assertFalse(self.krug(r))
        self.assertEqual((r.neuspjesi[E1], r.glasne, r.lose), (4, [], False))
        self.assertFalse(self.krug(r))
        self.assertEqual(len(r.glasne), 1)
        self.assertIn('5 puta zaredom', r.glasne[0])
        self.assertTrue(r.lose)
        self.assertNotIn(E1, r.primijenjeno)
        tijela = [p[2] for p in api.pisanja()]
        self.assertEqual(tijela, [RUDES_LAVICI, {'gameInfo': RUDES_LAVICI['gameInfo']}] * 5)
        with open(os.path.join(self.out, 'ekipe_live_zadnji.md'), encoding='utf-8') as f:
            self.assertIn('GLASNO', f.read())
        self.assertFalse(self.krug(r))                           # i dalje pokušava, ali ne viče svaki krug
        self.assertEqual((len(api.pisanja()), len(r.glasne)), (12, 1))
        api.ne_sjeda = False
        self.assertTrue(self.krug(r))
        self.assertEqual(r.neuspjesi, {})

    def test_naslov_odbijen_idu_samo_ekipe(self):
        r = self.robot('apply', NaslovOdbijen({E1: {'name': 'Dugi live', 'status': 'live', 'gameInfo': {}}}))
        self.assertTrue(self.krug(r))
        self.assertEqual([p[2] for p in self.api.pisanja()], [RUDES_LAVICI, {'gameInfo': RUDES_LAVICI['gameInfo']}])
        self.assertEqual(self.api.eventi[E1], {'name': 'Dugi live', 'status': 'live', 'gameInfo': RUDES_LAVICI['gameInfo']})
        self.assertIn('(samo ekipe)', r.prebaceno[0])
        self.assertEqual(r.neuspjesi, {})
        self.assertFalse(self.krug(r))

    def test_event_ne_postoji_broji_se_kao_neuspjeh(self):
        r = self.robot('apply', LazniApi())
        self.assertFalse(self.krug(r))
        self.assertEqual((r.neuspjesi, self.api.pisanja()), ({E1: 1}, []))

    def test_petlja_cijela_subota_i_krug_koji_padne(self):
        api = LazniApi({e['id']: {'name': 'Dugi live', 'status': 'live', 'gameInfo': {}} for e in RJ['events']})
        r = self.robot('apply', api)
        sat = self.sat('11-28 05:00')
        pao = []

        def ucitaj(prethodni):
            if sat() == u('11-28 08:00') and not pao:
                pao.append(1)
                raise OSError('mreža')
            return RJ

        r.vrti(ucitaj, sat, u('11-28 21:00'))
        self.assertEqual(sat(), u('11-28 21:00'))
        self.assertEqual((r.greske, r.lose, len(r.prebaceno)), (1, False, 23))   # 21 tekma + 2 prijelaza na idući event
        self.assertEqual(r.prebaceno[0], f'07:35:00 event {E1} -> 2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B')
        self.assertEqual(r.prebaceno[-1], f'20:00:00 event {E3} -> 2018 A · NK DUGO SELO A vs NK MLADOST (B) A')
        self.assertEqual(len(api.pisanja()), 23)


class Ulaz(Osnova):
    def pokreni(self, mode, api, argv, kad):
        self.api = api
        self.px, self.dn = klijent(mode, api, self.out, 'ekipe_live')
        sat = self.sat(kad)
        with mock.patch.object(el.dnevnik, 'sada', sat):
            return el.pokreni(self.px, self.dn, self.cfg, argv)

    def test_danas_nema_tekmi_izlaz_bez_posla(self):
        for argv in ([], ['--petlja']):
            self.assertEqual(self.pokreni('apply', LazniApi(), argv, '12-03 10:00'), 0)
            self.assertEqual(self.api.pozivi, [])
        self.assertIn('Danas nema posla', self.izlaz.getvalue())

    def test_ima_tekmi_ali_nema_eventa_za_danas(self):
        self.zapisi_ulaze(RASPORED, dict(RJ, events=RJ['events'][3:]))
        self.assertEqual(self.pokreni('apply', LazniApi(), ['--petlja'], '11-28 08:00'), 0)
        self.assertEqual(self.api.pozivi, [])

    def test_jedan_krug_dry(self):
        self.assertEqual(self.pokreni('dry', self.live(), [], '11-28 07:55'), 0)
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(len(self.dn.planovi), 1)
        self.assertIn(f'event {E1} -> 2020 A · NK RUDEŠ vs MŠN LAVIĆI (DRY)', self.izlaz.getvalue())

    def test_jedan_krug_bez_logina(self):
        with mock.patch.dict(os.environ):
            px, dn = klijent('dry', self.live(), self.out, 'ekipe_live')
            os.environ.pop('PIXELLOT_EMAIL')
            with mock.patch.object(el.dnevnik, 'sada', lambda: u('11-28 07:55')):
                self.assertEqual(el.pokreni(px, dn, self.cfg, []), 0)
                self.assertEqual(el.pokreni(px, dn, self.cfg, ['--provjera']), 1)   # 2 poznate greške u zamrznutim podacima
        self.assertEqual(self.izlaz.getvalue().count('nema logina, online dio preskočen'), 2)

    def test_petlja_dry_lanac_se_nastavlja_bez_pisanja_u_pixellot(self):
        self.cfg['ekipe_live']['max_run_s'] = 60
        os.environ.update(GITHUB_REPOSITORY='netko/repo', GITHUB_TOKEN='t', GITHUB_REF_NAME='main')
        pozivi = []

        def http(method, url, body=None, headers=None, **k):
            pozivi.append((method, url, body))
            return (200, RJ) if method == 'GET' else (204, {})

        with mock.patch.object(el, 'http', http):
            self.assertEqual(self.pokreni('dry', self.live(), ['--petlja', '--workflow', 'v2_live.yml', '--workflow-ulazi', '{"robot": "ekipe_live"}'], '11-28 07:54:40'), 0)
        self.assertEqual([p for p in pozivi if p[0] != 'GET'], [('POST', 'https://api.github.com/repos/netko/repo/actions/workflows/v2_live.yml/dispatches',
                                                                {'ref': 'main', 'inputs': {'robot': 'ekipe_live'}})])
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(len(self.dn.planovi), 2)

    def test_petlja_bez_workflowa_ne_pokrece_se_ponovno(self):
        self.cfg['ekipe_live']['max_run_s'] = 60
        with mock.patch.object(el, 'http') as http:
            self.assertEqual(self.pokreni('dry', self.live(), ['--petlja'], '11-28 07:54:40'), 0)
        http.assert_not_called()
        self.assertEqual(self.api.pisanja(), [])
        self.assertIn('ne pokrećem se ponovno', self.izlaz.getvalue())
        self.assertEqual(len(self.dn.planovi), 2)                # 07:54:40 prvi par, 07:55:00 idući

    def test_petlja_apply_cita_robot_json_s_githuba_i_pokrece_se_ponovno(self):
        self.cfg['ekipe_live']['max_run_s'] = 60
        os.environ.update(GITHUB_REPOSITORY='netko/repo', GITHUB_TOKEN='t', GITHUB_REF_NAME='main')
        pozivi = []

        def http(method, url, body=None, headers=None, **k):
            pozivi.append((method, url, body))
            return (200, dict(RJ, delay_min=10)) if method == 'GET' else (204, {})

        with mock.patch.object(el, 'http', http):
            kod = self.pokreni('apply', self.live(), ['--petlja', '--workflow', 'ekipe_live.yml', '--workflow-ulazi', '{"mode": "apply", "nacin": "petlja"}'], '11-28 07:54:40')
        self.assertEqual(kod, 0)
        self.assertEqual(pozivi[0][1], 'https://api.github.com/repos/netko/repo/contents/' + self.cfg['ekipe_live']['robot_json'] + '?ref=main')
        self.assertEqual(pozivi[-1], ('POST', 'https://api.github.com/repos/netko/repo/actions/workflows/ekipe_live.yml/dispatches',
                                      {'ref': 'main', 'inputs': {'mode': 'apply', 'nacin': 'petlja'}}))
        self.assertEqual(len(self.api.pisanja()), 1)             # s GitHuba je stiglo kasnimo 10, pa ostaje prvi par
        self.assertEqual(self.api.eventi[E1]['name'], '2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B')

    def test_petlja_raspored_gotov(self):
        self.assertEqual(self.pokreni('dry', self.live(), ['--petlja'], '11-29 19:19:40'), 0)
        self.assertIn('raspored gotov, kraj', self.izlaz.getvalue())

    def test_github_ne_odgovara_vrijedi_zadnji_procitani(self):
        os.environ.update(GITHUB_REPOSITORY='netko/repo', GITHUB_TOKEN='t')
        e = self.cfg['ekipe_live']
        with mock.patch.object(el, 'http', side_effect=OSError('timeout')):
            self.assertEqual(el.ucitaj_rj(e, {'events': [], 'delay_min': 10})['delay_min'], 10)
            self.assertEqual(el.ucitaj_rj(e)['delay_min'], 0)    # prvi krug: lokalna kopija

    def test_argumenti(self):
        for argv in (['--kasnimo', '10'], ['--petlja', '--provjera'], ['--workflow', '../x'], ['--simuliraj', 'sutra']):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                el.argumenti(argv)


class Provjera(Osnova):
    def razine(self, nalazi):
        return {(r, p) for r, p, d in nalazi if r != 'OK'}

    def test_offline_pravi_podaci(self):
        nalazi = el.provjera_offline(RASPORED, RJ, self.cfg['ekipe_live'], DOB)
        lose = [n for n in nalazi if n[0] != 'OK']
        # jedino što ne štima: subotnja i nedjeljna tekma u 18:45 padaju u rupu između 2. i 3. eventa (robot.json je pomican uživo)
        self.assertEqual(lose, [('GREŠKA', 'svaka tekma je unutar nekog eventa', '28.11. 18:45 2018 B2 · NK VELIKA MLAKA vs NK SAVA STRMEC'),
                                ('GREŠKA', 'svaka tekma je unutar nekog eventa', '29.11. 18:45 2019 A · NK DUGO SELO A vs NK HAŠK A')])
        self.assertEqual(len(nalazi), 10)

    def test_offline_pokvaren_raspored(self):
        R = copy.deepcopy(RASPORED[:6])
        R[0], R[1] = R[1], R[0]                                  # nije sortirano
        R[2]['awayId'] = R[2]['homeId']                          # ista ekipa dvaput
        R.append(dict(R[3]))                                     # dupli red
        del R[4]['homeId']                                       # fali polje
        R.append(dict(RASPORED[6], start='2026-11-28T10:15:00Z', group='2016 X'))   # 5 min nakon prethodne, nepoznata skupina
        R.append(dict(RASPORED[7], start='2026-11-28T10:15:00Z'))                   # dvije tekme u isto vrijeme
        R.append(dict(RASPORED[8], start='2026-11-28T15:00:00Z'))                   # 285 min razmaka i izvan evenata
        rj = {'events': [RJ['events'][0], {'id': '', 'start': 'x', 'end': 'y'}, {'id': 'b' * 24, 'start': '2026-11-28T15:00:00Z', 'end': '2026-11-28T14:00:00Z'}]}
        self.assertEqual(self.razine(el.provjera_offline(R, rj, self.cfg['ekipe_live'], DOB)), {
            ('GREŠKA', 'svaki red ima sva polja'), ('UPOZORENJE', 'sortirano po vremenu'), ('GREŠKA', 'ista ekipa nije dvaput u tekmi'),
            ('GREŠKA', 'nema duplih redova'), ('UPOZORENJE', 'skupina je Dobermann skupina'), ('GREŠKA', 'eventi u robot.json su ispravni'),
            ('GREŠKA', 'svaka tekma je unutar nekog eventa'), ('GREŠKA', 'nema dvije tekme u isto vrijeme'),
            ('UPOZORENJE', 'razmak između tekmi 20 do 120 min')})

    def test_online(self):
        kat = [{'main': DOB['main'], 'sub': [DOB['sezona']]}]
        ekipe = {m[k]: {'name': 'x'} for m in RASPORED for k in ('homeId', 'awayId')}
        del ekipe[RUDES]
        api = LazniApi(ekipe=ekipe, eventi={
            E1: {'status': 'upcoming', 'categories': kat, 'startDateTime': '2026-11-28T06:55:00.000Z', 'endDateTime': '2026-11-28T12:25:00.000Z'},
            E2: {'status': 'vod', 'categories': kat, 'startDateTime': '2026-11-28T12:30:00Z', 'endDateTime': '2026-11-28T17:40:00Z'},
            E3: {'status': 'live', 'categories': [], 'startDateTime': '2026-11-28T17:45:00Z', 'endDateTime': '2026-11-28T19:40:00Z'}})
        px, dn = klijent('dry', api, self.out, 'ekipe_live')
        rj = dict(RJ, events=RJ['events'][:4])
        nalazi = el.provjera_online(px, RASPORED, rj, self.cfg['ekipe_live'], DOB)
        self.assertEqual(nalazi, [
            ('GREŠKA', 'ekipe postoje u Pixellotu (37)', f'NK RUDEŠ ({RUDES})'),
            ('OK', f'event {E1}', ''),
            ('GREŠKA', f'event {E2}', 'status je vod, a ne upcoming'),
            ('UPOZORENJE', f'event {E3}', 'status je live, a ne upcoming'),
            ('UPOZORENJE', f'event {E3}', 'nema Dobermann kategoriju'),
            ('UPOZORENJE', f'event {E3}', 'start u Pixellotu je 2026-11-28T17:45:00Z, u robot.json 2026-11-28T17:55:00Z'),
            ('GREŠKA', f'event {N1}', 'ne postoji (GET 404)')])
        self.assertEqual(api.pisanja(), [])

    def test_provjera_cijela_s_loginom(self):
        self.zapisi_ulaze(RASPORED[:3], dict(RJ, events=RJ['events'][:1]))
        kat = [{'main': DOB['main'], 'sub': []}]
        api = LazniApi(ekipe={m[k]: {} for m in RASPORED[:3] for k in ('homeId', 'awayId')},
                       eventi={E1: {'status': 'upcoming', 'categories': kat, 'startDateTime': '2026-11-28T06:55:00Z', 'endDateTime': '2026-11-28T12:25:00Z'}})
        px, dn = klijent('dry', api, self.out, 'ekipe_live')
        self.assertEqual(el.pokreni(px, dn, self.cfg, ['--provjera']), 0)
        self.assertIn('GREŠKA: 0, UPOZORENJE: 0, OK: 11', self.izlaz.getvalue())
        self.assertEqual(api.pisanja(), [])


class Simulacija(Osnova):
    def simuliraj(self, *argv):
        px, dn = klijent('dry', LazniApi(), self.out, 'ekipe_live')
        with mock.patch.object(el, 'http', side_effect=AssertionError('simulacija ne smije na mrežu')):
            self.assertEqual(el.pokreni(px, dn, self.cfg, ['--simuliraj', *argv]), 0)
        self.assertEqual(sorted(os.listdir(self.out)), ['raspored.json', 'robot.json'])   # ništa u dnevnik pravog robota
        return [l for l in self.izlaz.getvalue().splitlines() if ' event ' in l]

    def test_subota(self):
        L = self.simuliraj('2026-11-28')
        self.assertEqual(len(L), 23)
        self.assertEqual(L[0], f'07:35:00 event {E1} -> 2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B')
        self.assertEqual(L[1], f'08:55:00 event {E1} -> 2020 A · NK RUDEŠ vs MŠN LAVIĆI')
        self.assertEqual(L[9], f'13:25:00 event {E2} -> 2017 B2 · NK KOBRE SAMOBOR B vs NK TRNJE B')   # isti par na idućem eventu
        self.assertEqual(L, sorted(L))

    def test_nedjelja_kasnimo_10(self):
        L = self.simuliraj('2026-11-29', '--kasnimo', '10')
        self.assertEqual(len(L), 22)
        self.assertEqual(L[1], f'09:05:00 event {N1} -> 2020 B · NK DINAMO (OO) vs NK TRNJE B')
        self.assertEqual(L[-1], f'19:35:00 event {N3} -> 2019 B2 · NK ZAPRUĐE vs NK ODRA B')


if __name__ == '__main__':
    unittest.main()
