import contextlib, copy, datetime as dt, html, io, json, os, tempfile, unittest, zipfile
from unittest import mock

from legacy_auto import dnevnik, postavke
from legacy_auto.pixellot import Pixellot
from legacy_auto.roboti import unos as U
from legacy_auto.tests.lazni import LazniApi, klijent

CFG = postavke.ucitaj()
EKIPE = U.ucitaj_ekipe(postavke.put(CFG['unos']['ekipe_csv']))
SKUPINE = CFG['dobermann']['skupine']
ID = {e['ime']: e['id'] for e in EKIPE}
SYS82 = CFG['kamere']['82']['system_id']
D = dt.date(2026, 11, 28)
ZAGLAVLJE = 'datum;dan;pocetak;kraj;skupina;domaci;domaci_dmc;gosti;gosti_dmc;pixellot_event_id\n'


def red(pocetak, domaci='ŽNK DINAMO', gosti='ZELENGAJ B', skupina='2019 B2', datum=D, kraj=None, n=[0], **jos):
    n[0] += 1
    return dict(izvor=f'red {n[0]}', datum=datum, pocetak=U._vrijeme(pocetak), kraj=U._vrijeme(kraj), skupina=skupina,
                domaci=domaci, gosti=gosti, **jos)


def sredi(redovi, ref=None, sada=None, u=None):
    return U.sredi(redovi, EKIPE, SKUPINE, ref or {}, u or CFG['unos'], sada)


def dan(sati, datum=D):
    """Tekme jedna za drugom svakih 35 min, uvijek isti (ispravan) par."""
    return [red(s, datum=datum) for s in sati]


def svakih35(od, n):
    t0 = dt.datetime(2000, 1, 1, *map(int, od.split(':')))
    return [f'{t0 + dt.timedelta(minutes=35 * i):%H:%M}' for i in range(n)]


def docx(put, odlomak, redovi):
    c = lambda s: f'<w:tc><w:tcPr><w:tcW w:w="1"/></w:tcPr><w:p><w:r><w:t xml:space="preserve">{html.escape(s[:3])}</w:t></w:r><w:r><w:t>{html.escape(s[3:])}</w:t></w:r></w:p></w:tc>'
    x = ('<w:document><w:body><w:p><w:r><w:t>zimska liga  2026/27.</w:t></w:r></w:p><w:p><w:pPr/><w:r><w:t>' + odlomak + '</w:t></w:r></w:p>'
         '<w:tbl><w:tblPr/>' + ''.join('<w:tr><w:trPr/>' + ''.join(map(c, r)) + '</w:tr>' for r in redovi)
         + '</w:tbl><w:p><w:r><w:t>ZABRANJENO IGRATI U KOPAČKAMA 1.1.</w:t></w:r></w:p></w:body></w:document>')
    with zipfile.ZipFile(put, 'w') as z:
        z.writestr('word/document.xml', x)


class Citanje(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def put(self, ime, tekst=None):
        p = os.path.join(self.tmp.name, ime)
        if tekst is not None:
            with open(p, 'w', encoding='utf-8-sig') as f:
                f.write(tekst)
        return p

    def test_csv(self):
        p = self.put('r.csv', ZAGLAVLJE + '28.11.2026;SUB;08:15;08:50;2019 B2;ŽNK DINAMO;DMC-358;NK ZELENGAJ B;DMC-357;abc\n'
                                         '28.11.2026;SUB;08:50;09:25;2020 A;NK RUDEŠ;DMC-343;MŠN LAVIĆI;DMC-316;\n')
        t = sredi(U.citaj(p, 2026))
        self.assertEqual([U.status(x) for x in t], ['OK', 'OK'])
        self.assertEqual((U._iso(t[0]['start']), U._iso(t[0]['end'])), ('2026-11-28T07:15:00Z', '2026-11-28T07:50:00Z'))
        self.assertEqual((t[0]['skupina'], t[0]['domaci'], t[0]['homeId'], t[0]['awayId'], t[0]['stari_id']),
                         ('2019 B2', 'ŽNK DINAMO', ID['ŽNK DINAMO'], ID['NK ZELENGAJ B'], 'abc'))
        self.assertIsNone(t[1]['stari_id'])

    def test_csv_dmc_kod_se_ne_slaze(self):
        p = self.put('r.csv', ZAGLAVLJE + '28.11.2026;SUB;08:15;08:50;2019 B2;ŽNK DINAMO;DMC-319;NK ZELENGAJ B;DMC-357;\n')
        self.assertIn('DMC kod DMC-319 ne odgovara', sredi(U.citaj(p, 2026))[0]['greske'][0])

    def test_txt(self):
        p = self.put('r.txt', 'SUB 28.11.2026\n08:15-08:50 2019 B2: ŽNK DINAMO - NK ZELENGAJ B\n\nNED 29.11.2026\n'
                              '08:15-08:50 2020 B: NK MLADOST (B) B - NK JARUN\nnešto čudno\n')
        t = sredi(U.citaj(p, 2026))
        self.assertEqual([U.status(x) for x in t], ['OK', 'OK', 'GREŠKA'])
        self.assertEqual(U._iso(t[1]['start']), '2026-11-29T07:15:00Z')
        self.assertEqual((t[1]['skupina'], t[1]['homeId']), ('2020 B', ID['NK MLADOST (B) B']))
        self.assertIn('red nije prepoznat', t[2]['greske'][0])

    def test_docx(self):
        p = self.put('r.docx')
        docx(p, 'S U B O T A, 28.11.          N E D J E L J A, 29.11.', [
            ['SATI', 'GOD', 'UTAKMICA', 'REZ', '', 'SATI', 'GOD', 'UTAKMICA', 'REZ'],
            [''] * 9,
            ['08,15', '19B2', 'ŽNK DINAMO – ZELENGAJ B', '', '', '08,15', '18A', 'TREŠNJEVKA A – HAŠK A ', ''],
            ['08,50', '17B1', 'KOBRE SAMOBOR A – DUGO SELO ', '', '', '08,55', '18B1', 'NAFTAŠ IVANIĆ – KRKA NM', ''],
            ['09,25', '18A', 'DUGO SELO A – MLADOST (B) A', '', '', '', '', '', ''],
            ['10,05', '', '', '', '', '', '', '', ''],
            ['10,40', '', '', '', '', '', '', '', ''],  # prazan termin iza kraja (raspored 5./6.12.) ne produžuje zadnju tekmu
        ])
        t = sredi(U.citaj(p, 2026))
        self.assertEqual([U.status(x) for x in t], ['OK'] * 5)
        sub, ned = t[:3], t[3:]
        self.assertEqual([U._hm(x['start']) + '-' + U._hm(x['end']) for x in sub], ['08:15-08:50', '08:50-09:25', '09:25-10:05'])  # 10,05 je kraj zadnje
        self.assertEqual([U._hm(x['start']) + '-' + U._hm(x['end']) for x in ned], ['08:15-08:55', '08:55-09:30'])  # zadnja bez kraja: 35 min
        self.assertEqual([x['skupina'] for x in t], ['2019 B2', '2017 B1', '2018 A', '2018 A', '2018 B1'])
        self.assertEqual(U._iso(ned[0]['start']), '2026-11-29T07:15:00Z')
        self.assertEqual((ned[1]['domaci'], ned[1]['homeId']), ('NK NAFTAŠ IVANIČ', ID['NK NAFTAŠ IVANIČ']))  # Toni piše IVANIĆ
        self.assertEqual(U._iso(sredi(U.citaj(p, 2027))[0]['start'])[:4], '2027')

    def test_docx_datumi_i_stupci_se_ne_slazu(self):
        p = self.put('r.docx')
        docx(p, 'S U B O T A, 28.11.', [['SATI', 'GOD', 'UTAKMICA', 'REZ', '', 'SATI', 'GOD', 'UTAKMICA', 'REZ']])
        with self.assertRaises(ValueError):
            U.citaj(p, 2026)

    def test_nepoznat_nastavak(self):
        with self.assertRaises(ValueError):
            U.citaj('raspored.xlsx', 2026)


class EkipeISkupine(unittest.TestCase):
    def test_imena(self):
        for pise, ekipa in [('ŽNK DINAMO', 'ŽNK DINAMO'), ('MLADOST (B) B', 'NK MLADOST (B) B'), ('DINAMO (OO)', 'NK DINAMO (OO)'),
                            ('nk dinamo(oo)', 'NK DINAMO (OO)'), ('Naftaš Ivanić', 'NK NAFTAŠ IVANIČ'), ('ZAPRUDE', 'NK ZAPRUĐE'),
                            ('LAVIĆI', 'MŠN LAVIĆI'), ('DUGO SELO', 'NK DUGO SELO'), ('HAŠK A', 'NK HAŠK A')]:
            e, g = U.nadji_ekipu(pise, EKIPE)
            self.assertEqual((e and e['ime'], g), (ekipa, None), pise)

    def test_zamjene_imena_iz_postavki(self):
        # Filip 4.12.2026.: "GORICA" bez slova je GORICA A, "ŽGNK DINAMO" je ŽNK DINAMO
        t = sredi([red('08:15', domaci='ŽGNK DINAMO', gosti='gorica', skupina='19B1')])[0]
        self.assertEqual((t['greske'], t['domaci'], t['gosti']), ([], 'ŽNK DINAMO', 'NK GORICA A'))
        self.assertEqual((t['homeId'], t['awayId']), (ID['ŽNK DINAMO'], ID['NK GORICA A']))
        self.assertEqual(t['zamjene'], ['"ŽGNK DINAMO" čitano kao "ŽNK DINAMO"', '"gorica" čitano kao "GORICA A"'])
        self.assertEqual(U.status(t), 'OK')
        bez = sredi([red('08:15', gosti='GORICA')], u=dict(CFG['unos'], zamjene_imena={}))[0]
        self.assertEqual(bez['greske'], ['dvoznačna ekipa "GORICA", kandidati: NK GORICA A, NK GORICA B'])
        self.assertEqual(sredi([red('08:15', gosti='GORICA B')])[0]['gosti'], 'NK GORICA B')  # puno ime se ne dira

    def test_nepoznata_i_dvoznacna(self):
        e, g = U.nadji_ekipu('BARCELONA', EKIPE)
        self.assertEqual((e, g), (None, 'nepoznata ekipa "BARCELONA"'))
        e, g = U.nadji_ekipu('MLADOST (B)', EKIPE)  # tako piše u Tonijevom rasporedu 28.11.
        self.assertEqual((e, g), (None, 'dvoznačna ekipa "MLADOST (B)", kandidati: NK MLADOST (B) A, NK MLADOST (B) B'))
        e, g = U.nadji_ekipu('LUČKO', EKIPE)
        self.assertEqual((e, g), (None, 'nepoznata ekipa "LUČKO", kandidati: NK LUČKO B'))
        dvije = EKIPE + [dict(short='X', ime='NK DINAMO', id='x')]  # isti ključ kao ŽNK DINAMO
        self.assertEqual(U.nadji_ekipu('DINAMO', dvije), (None, 'dvoznačna ekipa "DINAMO", kandidati: ŽNK DINAMO, NK DINAMO'))
        self.assertEqual(U.nadji_ekipu('', EKIPE), (None, 'nepoznata ekipa ""'))

    def test_skupina(self):
        f = lambda s, ref=None, h='h', a='a': U.nadji_skupinu(s, SKUPINE, ref or {}, h, a)
        self.assertEqual(f('19B2'), ('2019 B2', False, None))
        self.assertEqual(f('17b1')[0], '2017 B1')
        self.assertEqual(f('18A')[0], '2018 A')
        self.assertEqual(f('2020 A')[0], '2020 A')
        self.assertIn('nepoznata skupina "16A"', f('16A')[2])
        self.assertIn('nepoznata skupina "prvaci"', f('prvaci')[2])

    def test_samo_godiste_po_referenci(self):
        ref = {'h': {'2020 B', '2018 B3'}, 'a': {'2020 B', '2017 B2'}, 'c': {'2020 A'}, 'oba': {'2020 A', '2020 B'}}
        f = lambda h, a: U.nadji_skupinu('20', SKUPINE, ref, h, a)
        self.assertEqual(f('h', 'a'), ('2020 B', True, None))
        for h, a in (('h', 'c'), ('h', 'nova'), ('oba', 'oba')):  # različite skupine, nepoznata ekipa, obje u obje
            s, _, g = f(h, a)
            self.assertIsNone(s)
            self.assertIn('dvoznačna (2020 A, 2020 B)', g)

    def test_referenca_iz_fajla(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'r.json')
            with open(p, 'w', encoding='utf-8') as f:
                json.dump([{'group': '2020 A', 'homeId': ID['NK RUDEŠ'], 'awayId': ID['MŠN LAVIĆI']}], f)
            t = sredi([red('08:50', 'RUDEŠ', 'MŠN LAVIĆI', '20')], U.referenca(p))[0]
            self.assertEqual((t['skupina'], t['po_ref'], U.status(t)), ('2020 A', True, 'OK'))
            self.assertEqual(U.referenca(os.path.join(d, 'nema.json')), {})
        self.assertEqual(U.status(sredi([red('08:50', 'RUDEŠ', 'MŠN LAVIĆI', '20')])[0]), 'GREŠKA')


class Provjera(unittest.TestCase):
    def jedna(self, redovi, **kw):
        t = sredi(redovi, **kw)[-1]
        return U.status(t), '; '.join(t['greske'] + t['upozorenja'])

    def test_ok_i_trajanje(self):
        t = sredi([red('08:15'), red('08:50'), red('08:15', datum=D + dt.timedelta(days=1))])
        self.assertEqual([U.status(x) for x in t], ['OK'] * 3)
        self.assertEqual([U._hm(x['end']) for x in t], ['08:50', '09:25', '08:50'])  # do iduće; zadnja u danu 35 min

    def test_nije_po_vremenu(self):
        self.assertEqual(self.jedna([red('09:00'), red('08:15')]), ('GREŠKA', 'nije po vremenu: počinje prije prethodnog reda'))

    def test_dupli_red(self):
        s, n = self.jedna([red('08:15'), red('08:15')])
        self.assertEqual(s, 'GREŠKA')
        self.assertIn('dupli red', n)

    def test_ista_ekipa_dvaput(self):
        self.assertEqual(self.jedna([red('08:15', 'ŽNK DINAMO', 'žnk dinamo')]), ('GREŠKA', 'ista ekipa dvaput u tekmi'))

    def test_dvije_tekme_u_isto_vrijeme(self):
        self.assertEqual(self.jedna([red('08:15'), red('08:15', 'RUDEŠ', 'JARUN')]),
                         ('GREŠKA', 'u isto vrijeme na istoj kameri kao tekma u 08:15'))
        s, n = self.jedna([red('08:15', kraj='08:50'), red('08:40', 'RUDEŠ', 'JARUN', kraj='09:15')])  # preklapanje po kraju
        self.assertEqual(s, 'GREŠKA')

    def test_nepoznata_skupina_i_ekipa(self):
        self.assertEqual(self.jedna([red('08:15', skupina='16A')]), ('GREŠKA', 'nepoznata skupina "16A"'))
        s, n = self.jedna([red('08:15', 'BARCELONA', 'MLADOST (B)')])
        self.assertEqual(s, 'GREŠKA')
        self.assertIn('nepoznata ekipa "BARCELONA"', n)
        self.assertIn('dvoznačna ekipa "MLADOST (B)"', n)

    def test_razmak(self):
        self.assertEqual(self.jedna([red('08:15'), red('08:30')]), ('UPOZORENJE', 'razmak od prethodne tekme 15 min'))
        self.assertEqual(self.jedna([red('08:15'), red('10:30')]), ('UPOZORENJE', 'razmak od prethodne tekme 135 min'))
        self.assertEqual(self.jedna([red('08:15'), red('08:35')])[0], 'OK')
        self.assertEqual(self.jedna([red('08:15'), red('10:15')])[0], 'OK')
        self.assertEqual(self.jedna([red('20:00'), red('08:15', datum=D + dt.timedelta(days=1))])[0], 'OK')  # preko noći se ne gleda

    def test_start_u_proslosti(self):
        sada = dt.datetime(2026, 11, 28, 8, 0, tzinfo=dt.timezone.utc)
        t = sredi([red('08:15'), red('09:30')], sada=sada)  # 07:15Z i 08:30Z
        self.assertEqual([(U.status(x), x['upozorenja']) for x in t], [('UPOZORENJE', ['start je u prošlosti']), ('OK', [])])

    def test_vrijeme_i_utakmica_nisu_prepoznati(self):
        self.assertEqual(self.jedna([red('8h')]), ('GREŠKA', 'datum ili vrijeme nije prepoznato'))
        self.assertEqual(self.jedna([red('25:00')])[0], 'GREŠKA')
        self.assertEqual(self.jedna([red('08:15', kraj='08:00')]), ('GREŠKA', 'kraj nije nakon početka'))
        self.assertEqual(U._par('DINAMO ZELENGAJ')[2], ['utakmica "DINAMO ZELENGAJ" nije u obliku "domaći - gosti"'])
        self.assertEqual(U._par('A–B')[:2], ('A', 'B'))
        self.assertEqual(U._par('NK A-TIM - B')[:2], ('NK A-TIM', 'B'))

    def test_ljetno_vrijeme(self):
        self.assertEqual(U._iso(sredi([red('08:15', datum=dt.date(2027, 3, 28))])[0]['start']), '2027-03-28T06:15:00Z')


class Plan(unittest.TestCase):
    U0 = dict(CFG['unos'], rezerva_kraja_min=0)

    def plan(self, sati, u=None, datum=D):
        return [(U._hm(e['start']), U._hm(e['end']), len(e['tekme'])) for e in U.plan_evenata(sredi(dan(sati, datum)), u or self.U0)]

    def test_kratak_dan_je_jedan_event(self):
        self.assertEqual(self.plan(svakih35('08:15', 3)), [('07:55', '10:00', 3)])
        self.assertEqual(self.plan(svakih35('08:15', 3), CFG['unos']), [('07:55', '10:20', 3)])  # zadana rezerva 20 min

    def test_granica_6h_rez_na_pocetku_tekme_i_razmak(self):
        # 28.11.: 21 tekma od 08:15; isto kao stvarni plan (07:55-13:25, 13:30-18:40, 18:45-20:30)
        self.assertEqual(self.plan(svakih35('08:15', 21)), [('07:55', '13:25', 9), ('13:30', '18:40', 9), ('18:45', '20:30', 3)])
        ev = U.plan_evenata(sredi(dan(svakih35('08:15', 21))), self.U0)
        maks = dt.timedelta(minutes=CFG['unos']['max_event_min'])
        self.assertTrue(all(e['end'] - e['start'] <= maks for e in ev))
        for a, b in zip(ev, ev[1:]):
            self.assertEqual(b['start'] - a['end'], dt.timedelta(minutes=5))
            self.assertEqual(b['start'], b['tekme'][0]['start'])

    def test_rez_minutu_prekasno_ide_tekmu_ranije(self):
        # prva u 08:14: event od 07:54, tekma u 13:30 bi dala 331 min, pa rez pada na 12:55
        self.assertEqual(self.plan(['08:14'] + svakih35('08:50', 9))[:2], [('07:54', '12:50', 8), ('12:55', '14:05', 2)])

    def test_rezerva_ne_prelazi_max(self):
        u = dict(CFG['unos'], prije_prve_min=15)  # 08:00 do 13:30 je točno 330 min, za rezervu nema mjesta
        self.assertEqual(self.plan(svakih35('08:15', 9), u), [('08:00', '13:30', 9)])

    def test_svaki_dan_posebno(self):
        t = sredi(dan(svakih35('08:15', 2)) + dan(svakih35('09:00', 2), D + dt.timedelta(days=1)))
        self.assertEqual([(U._iso(e['start']), len(e['tekme'])) for e in U.plan_evenata(t, self.U0)],
                         [('2026-11-28T06:55:00Z', 2), ('2026-11-29T07:40:00Z', 2)])

    def test_primjer_28_29_11_daje_stvarni_plan(self):
        t = sredi(U.citaj(postavke.put(U.PRIMJER), 2026))
        self.assertEqual([U.status(x) for x in t], ['OK'] * 41)
        self.assertEqual([(U._iso(e['start'])[5:16], U._iso(e['end'])[11:16]) for e in U.plan_evenata(t, self.U0)],
                         [('11-28T06:55', '12:25'), ('11-28T12:30', '17:40'), ('11-28T17:45', '19:30'),
                          ('11-29T06:55', '12:25'), ('11-29T12:30', '17:40'), ('11-29T17:45', '18:55')])

    def test_tijelo_i_naplata_po_datumu(self):
        dob = CFG['dobermann']  # premium_od 2026-12-12
        for datum, naplata in ((dt.date(2026, 12, 6), 'members'), (dt.date(2026, 12, 11), 'members'),
                               (dt.date(2026, 12, 12), 'premium'), (dt.date(2027, 1, 16), 'premium')):
            ev = U.plan_evenata(sredi(dan(['08:15'], datum)), self.U0)[0]
            b = U.tijelo(ev, dob, SYS82)
            self.assertEqual((b['commerceType'], b['vodCommerceType']), (naplata, naplata), datum)
        self.assertEqual(b['name'], '2019 B2 · ŽNK DINAMO vs NK ZELENGAJ B')
        self.assertEqual((b['startDateTime'], b['endDateTime']), ('2027-01-16T06:55:00.000Z', '2027-01-16T07:50:00.000Z'))
        self.assertEqual(b['categories'], [{'main': dob['main'], 'sub': [dob['sezona'], SKUPINE['2019 B2']]}])
        self.assertEqual((b['clubId'], b['permission'], b['system']), (dob['klub'], 'club', {'id': SYS82}))
        self.assertEqual((b['gameInfo']['team1Id'], b['gameInfo']['team2Id']), (ID['ŽNK DINAMO'], ID['NK ZELENGAJ B']))


class PadaDrugiPost(LazniApi):
    def __call__(self, method, url, body=None, *a, **kw):
        if method == 'POST' and '/events' in url and len(self.pisanja()) == 1:
            self.pozivi.append((method, '/events', body))
            return 409, {'errors': [{'details': "Can't create event: overlapping"}]}
        return super().__call__(method, url, body, *a, **kw)


class GlavniTok(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = self.tmp.name
        self.dan = (dnevnik.sada() + dt.timedelta(days=30)).astimezone(U.TZ).date()
        self.cfg = copy.deepcopy(CFG)
        self.cfg['dobermann']['premium_od'] = '2000-01-01'
        self.cfg['unos']['referenca_json'] = os.path.join(self.out, 'nema.json')  # test ne ovisi o živom robot/raspored.json
        self.ekipe = {e['id']: {'name': e['ime']} for e in EKIPE}
        self.raspored = self.csv(svakih35('08:15', 12))  # 07:55-13:25 (9 tekmi) i 13:30-15:15+20 (3 tekme)

    def csv(self, sati, ime='r.csv', domaci='ŽNK DINAMO'):
        p = os.path.join(self.out, ime)
        with open(p, 'w', encoding='utf-8-sig') as f:
            f.write(ZAGLAVLJE + ''.join(f'{self.dan:%d.%m.%Y};SUB;{s};;2019 B2;{domaci};;NK ZELENGAJ B;;\n' for s in sati))
        return p

    def utc(self, hm):
        return U._utc(self.dan, U._vrijeme(hm))

    def postojeci(self, od, do, system=SYS82, status='upcoming'):
        return {'e' * 24: {'name': 'Stari', 'status': status, 'system': {'id': system},
                           'startDateTime': U._iso(self.utc(od)), 'endDateTime': U._iso(self.utc(do))}}

    def run_(self, mode, argv, api=None, javni=None):
        self.api = api or LazniApi(ekipe=self.ekipe)
        px, self.dn = klijent(mode, self.api, self.out, robot='unos')
        with contextlib.redirect_stdout(io.StringIO()):  # izvještaj se čita iz unos_zadnji.md
            rc = U.pokreni(px, self.dn, self.cfg, argv, javni_eventi=javni or (lambda status: []))
        self.dn.zatvori()
        return rc

    def fajl(self, ime):
        with open(os.path.join(self.out, ime), encoding='utf-8') as f:
            return json.load(f) if ime.endswith('.json') else f.read()

    def test_dry_nista_ne_pise(self):
        self.assertEqual(self.run_('dry', ['--raspored', self.raspored]), 0)
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual([e['id'] for e in self.fajl('unos_robot.json')['events']], [None, None])
        self.assertEqual(self.fajl('unos_robot.json')['offset_min'], 5)
        self.assertEqual(self.fajl('unos_robot.json')['delay_min'], 0)
        self.assertEqual([e['url'] for e in self.fajl('unos_live.json')['events']], ['', ''])
        r = self.fajl('unos_raspored.json')
        self.assertEqual(len(r), 12)
        self.assertEqual(sorted(r[0]), ['away', 'awayId', 'group', 'home', 'homeId', 'oldEventId', 'start'])
        self.assertEqual((r[0]['start'], r[0]['home'], r[0]['homeId']), (U._iso(self.utc('08:15')), 'ŽNK DINAMO', ID['ŽNK DINAMO']))
        plan = self.fajl('unos_plan.json')['plan']
        self.assertEqual([p['novo']['startDateTime'] for p in plan], [U._iso(self.utc('07:55'), '.000'), U._iso(self.utc('13:30'), '.000')])
        self.assertIn('Apply bi stvorio 2 evenata', self.fajl('unos_zadnji.md'))
        self.assertIn(('GET', f"/teams/{ID['ŽNK DINAMO']}", None), self.api.pozivi)

    def test_apply_stvori_tocno_planirane(self):
        javni = lambda status: [{'_id': 'javni1', 'gameStartDate': self.utc('07:55').timestamp() * 1000,
                                 'eventTeams': {'homeTeam': {'name': 'ŽNK DINAMO'}, 'awayTeam': {'name': 'NK ZELENGAJ B'}}}]
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored], javni=javni), 0)
        posts = self.api.pisanja()
        self.assertEqual([p[:2] for p in posts], [('POST', '/events')] * 2)
        self.assertEqual([(p[2]['startDateTime'], p[2]['endDateTime']) for p in posts],
                         [(U._iso(self.utc('07:55'), '.000'), U._iso(self.utc('13:25'), '.000')),
                          (U._iso(self.utc('13:30'), '.000'), U._iso(self.utc('15:35'), '.000'))])
        self.assertEqual(posts[0][2]['commerceType'], 'premium')
        self.assertEqual(posts[0][2]['system'], {'id': SYS82})
        ids = [e['id'] for e in self.fajl('unos_robot.json')['events']]
        self.assertEqual(sorted(ids), sorted(self.api.eventi))
        self.assertEqual([e['url'] for e in self.fajl('unos_live.json')['events']], ['https://www.legacysports.app/events/javni1/', ''])
        self.assertEqual([p['id'] for p in self.fajl('unos_plan.json')['plan']], ids)
        self.assertIn('APPLY: stvoreno 2 evenata', self.fajl('unos_zadnji.md'))

    def test_kamera_iz_argumenta(self):
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--kamera', '65']), 0)
        self.assertEqual(self.api.pisanja()[0][2]['system'], {'id': CFG['kamere']['65']['system_id']})
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--kamera', '63']), 1)  # nema system_id
        self.assertEqual(self.api.pisanja(), [])

    def test_preklapanje_s_postojecim_zaustavi_apply(self):
        for status in U.STATUSI:
            api = LazniApi(self.postojeci('13:00', '14:00', status=status), ekipe=self.ekipe)
            self.assertEqual(self.run_('apply', ['--raspored', self.raspored], api), 1)
            self.assertEqual(api.pisanja(), [])
            self.assertIn('Pixellot bi vratio 409', self.fajl('unos_zadnji.md'))
            self.assertIn('APPLY ODBIJEN', self.fajl('unos_zadnji.md'))
        self.assertEqual(self.run_('dry', ['--raspored', self.raspored], LazniApi(self.postojeci('13:00', '14:00'), ekipe=self.ekipe)), 1)

    def test_duplikat_s_drugim_krajem_zaustavi_apply(self):
        api = LazniApi(self.postojeci('07:55', '13:00'), ekipe=self.ekipe)
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored], api), 1)
        self.assertEqual(api.pisanja(), [])
        self.assertIn('duplikat', self.fajl('unos_zadnji.md'))

    def test_vec_unesen_event_se_ne_stvara_ponovno(self):
        api = LazniApi(self.postojeci('07:55', '13:25'), ekipe=self.ekipe)
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored], api), 0)
        posts = api.pisanja()
        self.assertEqual([p[2]['startDateTime'] for p in posts], [U._iso(self.utc('13:30'), '.000')])  # samo drugi
        ids = [e['id'] for e in self.fajl('unos_robot.json')['events']]
        self.assertEqual(ids[0], 'e' * 24)
        self.assertTrue(ids[1] and ids[1] != ids[0])
        self.assertIn('već unesen, ne stvara se ponovno', self.fajl('unos_zadnji.md'))
        self.assertIn('APPLY: stvoreno 1 evenata. Već uneseno ranije', self.fajl('unos_zadnji.md'))
        self.assertIn('Apply bi stvorio 1 evenata', (self.run_('dry', ['--raspored', self.raspored],
                                                                LazniApi(self.postojeci('07:55', '13:25'), ekipe=self.ekipe)), self.fajl('unos_zadnji.md'))[1])

    def test_vec_unesen_event_smije_biti_u_tijeku(self):
        p = self.csv(['09:10'], 'danas.csv')  # event 08:50 do 10:05, a "sada" je 09:00 tog dana
        with mock.patch.object(dnevnik, 'sada', return_value=self.utc('09:00')):
            self.assertEqual(self.run_('apply', ['--raspored', p], LazniApi(self.postojeci('08:50', '10:05', status='live'), ekipe=self.ekipe)), 0)
            self.assertEqual(self.api.pisanja(), [])
            self.assertEqual(self.fajl('unos_robot.json')['events'][0]['id'], 'e' * 24)
            self.assertEqual(self.run_('apply', ['--raspored', p]), 1)  # bez postojećeg: event u prošlosti, ne stvara se
            self.assertEqual(self.api.pisanja(), [])
            self.assertIn('event počinje u prošlosti', self.fajl('unos_zadnji.md'))

    def test_najvise_stvori_samo_prvih_n_i_ne_upisuje(self):
        self.zivo()
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--najvise', '1', '--upisi']), 0)
        self.assertEqual(len(self.api.pisanja()), 1)
        ids = [e['id'] for e in self.fajl('unos_robot.json')['events']]
        self.assertEqual((bool(ids[0]), ids[1]), (True, None))
        self.assertIn('još 1 evenata čeka idući run', self.fajl('unos_zadnji.md'))
        self.assertIn('NIJE UPISANO', self.fajl('unos_zadnji.md'))
        self.assertEqual(self.fajl('zivo_robot.json'), self.stari_robot)
        # idući run s istim rasporedom: prvi se prepozna, stvori se samo drugi, i tek tada se upisuje
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--upisi'], self.api), 0)
        self.assertEqual(len(self.api.pisanja()), 2)
        self.assertEqual([e['id'] for e in self.fajl('zivo_robot.json')['events']][1:], [ids[0], self.fajl('unos_robot.json')['events'][1]['id']])
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.run_('dry', ['--raspored', self.raspored, '--najvise', '0'])

    def zivo(self, kraj_starog='2026-11-28T12:25:00Z', delay=10):
        """Živi fajlovi robota u privremenoj mapi: jedan stari event i jedna stara tekma (prošli vikend)."""
        self.stari_robot = {'events': [{'id': 's' * 24, 'start': '2026-11-28T06:55:00Z', 'end': kraj_starog}], 'offset_min': 7, 'delay_min': delay}
        self.stari_raspored = [{'start': '2026-11-28T07:15:00Z', 'group': '2019 B2', 'home': 'ŽNK DINAMO', 'away': 'NK ZELENGAJ B',
                                'homeId': ID['ŽNK DINAMO'], 'awayId': ID['NK ZELENGAJ B'], 'oldEventId': None}]
        self.cfg['ekipe_live'].update(robot_json=os.path.join(self.out, 'zivo_robot.json'), raspored_json=os.path.join(self.out, 'zivo_raspored.json'))
        for ime, podaci in (('zivo_robot.json', self.stari_robot), ('zivo_raspored.json', self.stari_raspored)):
            with open(os.path.join(self.out, ime), 'w', encoding='utf-8') as f:
                json.dump(podaci, f)

    def test_upisi_spaja_zive_fajlove(self):
        self.zivo()
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--upisi']), 0)
        rob, ras = self.fajl('zivo_robot.json'), self.fajl('zivo_raspored.json')
        self.assertEqual([e['id'] for e in rob['events']], ['s' * 24] + [e['id'] for e in self.fajl('unos_robot.json')['events']])
        self.assertTrue(all(e['id'] for e in rob['events']))
        self.assertEqual((rob['offset_min'], rob['delay_min']), (7, 0))  # stari event je završio: kašnjenje se vraća na 0
        self.assertEqual(len(ras), 13)
        self.assertEqual(ras[0], self.stari_raspored[0])
        self.assertEqual(ras[1:], self.fajl('unos_raspored.json'))
        self.assertIn('UPISANO: robot/raspored.json i robot/robot.json', self.fajl('unos_zadnji.md'))
        # isti raspored još jednom (ispravak): dan se zamijeni, ne udvostruči, i ništa se ne stvara ponovno
        prije = len(self.api.pisanja())
        self.assertEqual(self.run_('apply', ['--raspored', self.csv(svakih35('08:15', 11), 'kraci.csv'), '--upisi'], self.api), 1)  # kraj drugog eventa se promijenio
        self.assertEqual(len(self.api.pisanja()), prije)
        self.assertEqual(self.fajl('zivo_raspored.json'), ras)
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--upisi'], self.api), 0)
        self.assertEqual(len(self.api.pisanja()), prije)
        self.assertEqual((self.fajl('zivo_robot.json'), self.fajl('zivo_raspored.json')), (rob, ras))

    def test_upisi_cuva_kasnjenje_dok_stari_event_traje(self):
        self.zivo(kraj_starog=U._iso(dnevnik.sada() + dt.timedelta(hours=1)))
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--upisi']), 0)
        self.assertEqual(self.fajl('zivo_robot.json')['delay_min'], 10)

    def test_upisi_ne_pise_u_dry_ni_uz_greske_ni_bez_zastavice(self):
        self.zivo()
        for mode, argv in (('dry', ['--raspored', self.raspored, '--upisi']), ('apply', ['--raspored', self.raspored]),
                           ('apply', ['--raspored', self.csv(['08:15'], 'los.csv', domaci='BARCELONA'), '--upisi'])):
            self.run_(mode, argv)
            self.assertEqual((self.fajl('zivo_robot.json'), self.fajl('zivo_raspored.json')), (self.stari_robot, self.stari_raspored))
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--upisi'], PadaDrugiPost(ekipe=self.ekipe)), 1)
        self.assertEqual(self.fajl('zivo_robot.json'), self.stari_robot)  # drugi POST pao: nema svih ID-eva

    def stranica(self, live=None):
        """Javna stranica rasporeda u privremenoj mapi: jedna stara tekma u popisu i jedan stari link na live."""
        self.zivo()
        self.cfg['unos'].update(stranica_html=os.path.join(self.out, 'index.html'), stranica_live=os.path.join(self.out, 'live.json'),
                                grbovi_json=os.path.join(self.out, 'grbovi.json'), javni_pokusaja=3)
        self.html = ('<script>\nconst M=[{"t": "2026-11-28T07:15:00Z", "g": "2019 B2", "h": "STARA", "a": "TEKMA", "hl": "", "al": ""}];\n'
                     '// ostatak stranice [1];\n</script>\n')
        self.stari_live = live or {'events': [{'start': '2026-11-28T06:55:00Z', 'end': '2026-11-28T12:25:00Z', 'url': 'https://x/stari/'}]}
        with open(os.path.join(self.out, 'index.html'), 'w', encoding='utf-8', newline='') as f:
            f.write(self.html)
        for ime, podaci in (('live.json', self.stari_live), ('grbovi.json', {'ŽNK DINAMO': 'https://grb/dinamo.png'})):
            with open(os.path.join(self.out, ime), 'w', encoding='utf-8') as f:
                json.dump(podaci, f)

    def javni_od(self, poziv):
        """Lažni javni API: oba nova eventa pokaže tek od zadanog poziva (kao pravi, koji kasni nekoliko sekundi)."""
        self.javnih_poziva = 0
        par = {'homeTeam': {'name': 'ŽNK DINAMO'}, 'awayTeam': {'name': 'NK ZELENGAJ B'}}

        def javni(status):
            self.javnih_poziva += 1
            return [] if self.javnih_poziva < poziv else [
                {'_id': f'javni{i}', 'gameStartDate': self.utc(hm).timestamp() * 1000, 'eventTeams': par} for i, hm in enumerate(('07:55', '13:30'), 1)]
        return javni

    def test_stranica_upisuje_tekme_i_linkove(self):
        self.stranica()
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--upisi', '--stranica'], javni=self.javni_od(2)), 0)
        self.assertEqual(self.javnih_poziva, 2)  # prvi put javni API još nema evente, drugi put ih ima oba
        html_novi = self.fajl('index.html')
        self.assertTrue(html_novi.startswith('<script>\nconst M=[{"t": '))
        self.assertTrue(html_novi.endswith('];\n// ostatak stranice [1];\n</script>\n'))
        self.assertNotIn('STARA', html_novi)
        M = json.loads(html_novi[html_novi.index('['):html_novi.index('];') + 1])
        self.assertEqual(len(M), 12)
        self.assertEqual(M[0], {'t': U._iso(self.utc('08:15')), 'g': '2019 B2', 'h': 'ŽNK DINAMO', 'a': 'NK ZELENGAJ B',
                                'hl': 'https://grb/dinamo.png', 'al': 'dobermann.png'})
        rob = self.fajl('unos_robot.json')['events']
        self.assertEqual(self.fajl('live.json')['events'], self.stari_live['events'] + [
            {'start': e['start'], 'end': e['end'], 'url': f'https://www.legacysports.app/events/javni{i}/'} for i, e in enumerate(rob, 1)])
        md = self.fajl('unos_zadnji.md')
        self.assertIn('STRANICA: upisano 12 tekmi', md)
        self.assertIn('bez grba', md)
        self.assertIn('NK ZELENGAJ B', md.split('bez grba')[1])
        self.assertNotIn('još nema javni link', md)
        # isti raspored još jednom: ništa se ne stvara ni ne udvostručuje
        prije, live = len(self.api.pisanja()), self.fajl('live.json')
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--upisi', '--stranica'], self.api, javni=self.javni_od(1)), 0)
        self.assertEqual((len(self.api.pisanja()), self.fajl('live.json'), self.fajl('index.html')), (prije, live, html_novi))

    def test_stranica_bez_javnog_linka_cuva_stari_ili_izostavi(self):
        prvi = {'start': U._iso(self.utc('07:55')), 'end': U._iso(self.utc('13:25')), 'url': 'https://x/vec-upisan/'}
        self.stranica(live={'events': [prvi]})
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--upisi', '--stranica'], javni=self.javni_od(99)), 0)
        self.assertEqual(self.javnih_poziva, 3)  # javni_pokusaja
        self.assertEqual(self.fajl('live.json')['events'], [prvi])  # prvi zadrži stari link, drugi bez linka se izostavi
        self.assertIn('1 evenata još nema javni link', self.fajl('unos_zadnji.md'))
        self.assertEqual(len(json.loads(self.fajl('index.html').split('const M=')[1].split('];')[0] + ']')), 12)

    def test_stranica_ne_pise_u_dry_ni_bez_zastavice_ni_bez_svih_id(self):
        self.stranica()
        for mode, argv, api in (('dry', ['--raspored', self.raspored, '--upisi', '--stranica'], None),
                                ('apply', ['--raspored', self.raspored, '--upisi'], None),
                                ('apply', ['--raspored', self.raspored, '--upisi', '--stranica'], PadaDrugiPost(ekipe=self.ekipe)),
                                ('apply', ['--raspored', self.csv(['08:15'], 'los.csv', domaci='BARCELONA'), '--stranica'], None)):
            self.run_(mode, argv, api)
            self.assertEqual((self.fajl('index.html'), self.fajl('live.json')), (self.html, self.stari_live), argv)
        self.run_('dry', ['--raspored', self.raspored, '--stranica'])
        self.assertIn('STRANICA NIJE UPISANA: ovo je dry. Upis bi stavio 12 tekmi', self.fajl('unos_zadnji.md'))

    def test_stranica_bez_popisa_tekmi_ne_rusi_unos(self):
        self.stranica()
        with open(os.path.join(self.out, 'index.html'), 'w', encoding='utf-8') as f:
            f.write('<html>nema popisa</html>')
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored, '--upisi', '--stranica'], javni=self.javni_od(1)), 0)
        self.assertIn('STRANICA NIJE UPISANA, greška', self.fajl('unos_zadnji.md'))
        self.assertEqual(self.fajl('live.json'), self.stari_live)
        self.assertEqual(len(self.fajl('zivo_robot.json')['events']), 3)  # fajlovi robota su svejedno upisani

    def test_godina_iz_docxa_oko_nove_godine(self):
        p = os.path.join(self.out, 'r.docx')
        docx(p, 'SUBOTA 9.1.', [['SATI', 'GOD', 'UTAKMICA'], ['08:15', '19B2', 'ŽNK DINAMO – ZELENGAJ B'], ['08:50', '', '']])
        g = lambda danas, godina=None: U.citaj_s_godinom(p, godina, danas)[0]['datum'].year
        self.assertEqual(g(dt.date(2026, 12, 28)), 2027)   # siječanj poslan u prosincu
        self.assertEqual(g(dt.date(2027, 1, 5)), 2027)
        self.assertEqual(g(dt.date(2027, 1, 20)), 2027)    # 11 dana nakon: i dalje ista godina (greška "u prošlosti" je glasna)
        self.assertEqual(g(dt.date(2026, 12, 28), 2026), 2026)  # zadana godina se poštuje

    def test_popis_ekipa_samo_cita(self):
        api = LazniApi(ekipe=dict(self.ekipe, n1={'name': 'NK GORICA A', 'shortName': 'DMC-999'}))
        self.assertEqual(self.run_('dry', ['--popis-ekipa'], api=api), 0)
        self.assertEqual(api.pisanja(), [])
        md = self.fajl('unos_zadnji.md')
        self.assertIn('| NK GORICA A | DMC-999 | n1 |', md)
        self.assertNotIn('ŽNK DINAMO', md)

    def test_druga_kamera_i_zavrseni_ne_smetaju_blizu_je_upozorenje(self):
        ev = dict(self.postojeci('13:00', '14:00', system='druga'))
        ev['f' * 24] = dict(self.postojeci('13:00', '14:00', status='vod')['e' * 24])
        ev['a' * 24] = dict(self.postojeci('07:00', '07:53')['e' * 24])  # 2 min prije našeg prvog
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored], LazniApi(ev, ekipe=self.ekipe)), 0)
        self.assertEqual(len(self.api.pisanja()), 2)
        self.assertIn('bliže od 5 min', self.fajl('unos_zadnji.md'))

    def test_ekipa_ne_postoji_u_pixellotu(self):
        del self.ekipe[ID['NK ZELENGAJ B']]
        self.assertEqual(self.run_('apply', ['--raspored', self.raspored]), 1)
        self.assertEqual(self.api.pisanja(), [])
        self.assertIn('GET 404 (ne postoji)', self.fajl('unos_zadnji.md'))

    def test_greska_u_rasporedu_zaustavi_apply(self):
        p = self.csv(['08:15', '08:50'], 'los.csv', domaci='BARCELONA')
        self.assertEqual(self.run_('apply', ['--raspored', p]), 1)
        self.assertEqual(self.api.pisanja(), [])
        self.assertEqual(self.run_('dry', ['--raspored', p]), 1)
        self.assertIn('apply bi bio odbijen', self.fajl('unos_zadnji.md'))

    def test_raspored_u_proslosti_zaustavi_apply(self):
        self.dan = dt.date(2026, 11, 28)
        self.assertEqual(self.run_('apply', ['--raspored', self.csv(['08:15'], 'star.csv')]), 1)
        self.assertEqual(self.api.pisanja(), [])
        self.assertIn('event počinje u prošlosti', self.fajl('unos_zadnji.md'))

    def test_post_padne_stane(self):
        p = self.csv(svakih35('08:15', 21))  # 3 eventa
        self.assertEqual(self.run_('apply', ['--raspored', p], PadaDrugiPost(ekipe=self.ekipe)), 1)
        self.assertEqual(len(self.api.pisanja()), 2)  # prvi stvoren, drugi pao, treći nije ni poslan
        ids = [e['id'] for e in self.fajl('unos_robot.json')['events']]
        self.assertEqual((bool(ids[0]), ids[1:]), (True, [None, None]))
        self.assertIn('APPLY STAO', self.fajl('unos_zadnji.md'))

    def test_bez_rasporeda_dry_je_primjer_a_apply_odbijen(self):
        self.cfg = copy.deepcopy(CFG)
        self.cfg['unos']['referenca_json'] = os.path.join(self.out, 'nema.json')
        self.assertEqual(self.run_('dry', []), 0)
        self.assertIn('OVO JE PRIMJER', self.fajl('unos_zadnji.md'))
        self.assertEqual(len(self.fajl('unos_raspored.json')), 41)
        self.assertEqual(len(self.fajl('unos_robot.json')['events']), 6)
        self.assertEqual(self.run_('apply', []), 1)
        self.assertEqual(self.api.pozivi, [])
        self.assertIn('ODBIJENO: apply bez --raspored', self.fajl('unos_zadnji.md'))

    def test_bez_logina_dry_radi_offline_apply_ne(self):
        stari = {k: os.environ.pop(k, None) for k in ('PIXELLOT_EMAIL', 'PIXELLOT_PASSWORD')}
        self.addCleanup(lambda: os.environ.update({k: v for k, v in stari.items() if v}))
        for mode, rc in (('dry', 0), ('apply', 1)):
            api = LazniApi(ekipe=self.ekipe)
            dn = dnevnik.Dnevnik('unos', mode, self.out)
            px = Pixellot(mode, dn, http=api)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(U.pokreni(px, dn, self.cfg, ['--raspored', self.raspored], javni_eventi=lambda s: []), rc)
            self.assertEqual(api.pozivi, [])
            self.assertIn('online provjera nije rađena (nema logina)', self.fajl('unos_zadnji.md'))

    def test_fajl_ne_postoji(self):
        self.assertEqual(self.run_('dry', ['--raspored', os.path.join(self.out, 'nema.csv')]), 1)
        self.assertIn('GREŠKA', self.fajl('unos_zadnji.md'))


if __name__ == '__main__':
    unittest.main()
