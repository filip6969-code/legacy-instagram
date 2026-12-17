import datetime as dt, json, os, tempfile, unittest

from legacy_auto import postavke, semafor as S
from legacy_auto.roboti import semafor_unos as R
from legacy_auto.tests.lazni import LazniApi, klijent

CFG = postavke.ucitaj()
U = CFG['semafor']
KL = U['klubovi']


def li(match, kolo, datum, dom, gost, r1='-', r2='-', teren='Teren', sidebar=False):
    comp = '<div class="competition">SuperSport HNL</div>' if sidebar else ''
    dat = '' if sidebar else f'<div class="date">{datum}</div>'
    return (f'<li class="row hidden" data-round="{kolo}" data-match="{match}"><div><div class="expand"><i></i></div>{comp}{dat}'
            f'<div class="club1" data-id="{dom[0]}"><a href="/klubovi/{dom[0]}/x/">{dom[1]}<div class="logo"><img src="a.png" alt="x"></div></a></div>'
            f'<div class="result"><div class="resRegular"><div class="res1">{r1}</div><div class="sep">:</div><div class="res2">{r2}</div></div></div>'
            f'<div class="club2" data-id="{gost[0]}"><a href="/klubovi/{gost[0]}/x/">{gost[1]}<div class="logo"><img src="b.png"></div></a></div>'
            f'<div class="facility">{teren}</div><div class="link nolink"></div></div></li>')


DRAG, KARL, VAN = ('636', 'NK Hrvatski dragovoljac (Z)'), ('5422', 'NK Karlovac 1919'), ('999', 'NK Nepoznati')
HTML = ('<html><body><ul>' + li('1', 17, '', ('594', 'NK Lokomotiva'), ('609', 'GNK Dinamo'), '0', '4', sidebar=True)
        + li('10', 11, '21.02.2027. 10:00', DRAG, KARL, teren='ŠNC Stjepan Spajić, Siget')
        + li('11', 9, 'Odgođeno', KARL, DRAG)
        + li('12', 1, '30.08.2026. 15:00', KARL, DRAG, '2', '1')
        + li('10', 11, '21.02.2027. 10:00', DRAG, KARL) + '</ul></body></html>')


class Citanje(unittest.TestCase):
    def test_parsiraj(self):
        t = S.parsiraj(HTML)
        self.assertEqual([x['match'] for x in t], ['10', '11', '12'])   # bočni red i duplikat preskočeni
        self.assertEqual(t[0], {'match': '10', 'kolo': 11, 'datum': '2027-02-21', 'sat': '10:00', 'status': 'najavljeno',
                                'domaci': 'NK Hrvatski dragovoljac (Z)', 'domaci_id': '636', 'gosti': 'NK Karlovac 1919',
                                'gosti_id': '5422', 'rezultat': '', 'teren': 'ŠNC Stjepan Spajić, Siget'})
        self.assertEqual((t[1]['status'], t[1]['datum']), ('odgodjeno', None))
        self.assertEqual((t[2]['status'], t[2]['rezultat']), ('odigrano', '2:1'))

    def test_kratki_zapis(self):
        d = S.iz_kratkog('K,1,6,2026-10-04,1500,96443,636,1:1 J,2,6,2026-10-04,1700,96443,636,-:-', KL, '2026-10-01T00:00:00+00:00', U['natjecanja'])
        k, j = d['natjecanja']['2. NL KADETI B']['tekme'][0], d['natjecanja']['2. NL JUNIORI B']['tekme'][0]
        self.assertEqual((k['sat'], k['status'], k['domaci'], k['rezultat']), ('15:00', 'odigrano', 'HNK ORIJENT', '1:1'))
        self.assertEqual((j['status'], j['rezultat']), ('najavljeno', ''))

    def test_prazna_stranica_je_greska(self):
        with self.assertRaises(RuntimeError):
            S.procitaj({'X': '1'}, dohvat=lambda cid: '<html>Attention Required! | Cloudflare</html>')


def podaci(tekme_k, tekme_j):
    return {'procitano': dt.datetime.now(dt.timezone.utc).isoformat(), 'natjecanja': {
        '2. NL KADETI B': {'id': '1', 'tekme': tekme_k}, '2. NL JUNIORI B': {'id': '2', 'tekme': tekme_j}}}


def tk(datum, sat, dom='636', gost='5422', status='najavljeno'):
    return {'match': datum + sat + dom, 'kolo': 1, 'datum': datum, 'sat': sat, 'status': status, 'domaci': 'D', 'domaci_id': dom,
            'gosti': 'G', 'gosti_id': gost, 'rezultat': '', 'teren': ''}


class Robot(unittest.TestCase):
    def pokreni(self, pod, argv, eventi=None, mode='dry', danas=dt.date(2027, 2, 18)):
        tmp = tempfile.mkdtemp()
        put = os.path.join(tmp, 'p.json')
        with open(put, 'w', encoding='utf-8') as f:
            json.dump(pod, f)
        api = LazniApi(eventi=eventi or {})
        px, dn = klijent(mode, api, tmp, 'semafor_unos')
        rc = R.pokreni(px, dn, CFG, ['--json', put, *argv], danas=danas)
        dn.zatvori()
        with open(dn.put('semafor_unos_eventi.json'), encoding='utf-8') as f, open(dn.put('semafor_unos_zadnji.md'), encoding='utf-8') as g:
            return rc, json.load(f), api, g.read()

    def test_kadeti_i_juniori_jedan_event(self):
        rc, ev, api, md = self.pokreni(podaci([tk('2027-02-21', '10:30')], [tk('2027-02-21', '12:30')]), [])
        self.assertEqual(len(ev), 1)
        b = ev[0]['body']
        self.assertEqual((b['startDateTime'], b['endDateTime']), ('2027-02-21T09:15:00.000Z', '2027-02-21T13:25:00.000Z'))
        self.assertEqual(b['name'], 'NK HRVATSKI DRAGOVOLJAC vs NK KARLOVAC 1919')
        self.assertEqual(b['system']['id'], KL['636']['system_id'])
        self.assertEqual(b['categories'], [{'main': U['main'], 'sub': [KL['636']['sub'], KL['5422']['sub']]}])
        self.assertEqual((b['gameInfo']['team1Id'], b['gameInfo']['team2Id']), (KL['636']['ekipa'], KL['5422']['ekipa']))
        self.assertEqual(api.pisanja(), [])          # dry ništa ne šalje
        self.assertIn('bi stvorio', md)

    def test_zadani_sat_upozorenje_i_izvan_prozora(self):
        _, ev, _, md = self.pokreni(podaci([tk('2027-02-21', '10:00'), tk('2027-03-21', '10:00')], [tk('2027-02-21', '12:00')]), [])
        self.assertEqual(len(ev), 1)
        self.assertIn('zadanom terminu', ev[0]['upozorenja'][-1])

    def test_predug_se_dijeli(self):
        _, ev, _, _ = self.pokreni(podaci([tk('2027-02-21', '09:00')], [tk('2027-02-21', '16:00')]), [])
        self.assertEqual(len(ev), 2)

    def test_klub_vec_ima_event(self):
        post = {'a' * 24: {'name': 'X', 'status': 'upcoming', 'clubId': KL['636']['klub'], 'system': {'id': 'drugi'},
                           'startDateTime': '2027-02-21T09:00:00Z', 'endDateTime': '2027-02-21T13:00:00Z'}}
        _, ev, _, md = self.pokreni(podaci([tk('2027-02-21', '10:00')], [tk('2027-02-21', '12:00')]), [], eventi=post)
        self.assertTrue(ev[0]['postoji'])
        self.assertIn('već postoji', md)

    def test_kamera_zauzeta(self):
        post = {'b' * 24: {'name': 'Tuđi', 'status': 'upcoming', 'clubId': 'drugi', 'system': {'id': KL['636']['system_id']},
                           'startDateTime': '2027-02-21T11:00:00Z', 'endDateTime': '2027-02-21T12:00:00Z'}}
        _, ev, _, _ = self.pokreni(podaci([tk('2027-02-21', '10:00')], [tk('2027-02-21', '12:00')]), [], eventi=post)
        self.assertIn('kamera zauzeta', ev[0]['greske'][0])

    def test_ista_kamera_s_imenom_kluba_je_postojeci_a_obrisani_se_ne_broji(self):
        post = {'c' * 24: {'name': 'NK Hrvatski Dragovoljac vs X', 'status': 'upcoming', 'clubId': 'drugi', 'system': {'id': KL['636']['system_id']},
                           'startDateTime': '2027-02-21T09:00:00Z', 'endDateTime': '2027-02-21T10:00:00Z'},
                'd' * 24: {'name': 'Tuđi', 'status': 'deleted', 'clubId': 'drugi', 'system': {'id': KL['636']['system_id']},
                           'startDateTime': '2027-02-21T11:00:00Z', 'endDateTime': '2027-02-21T12:00:00Z'}}
        _, ev, _, _ = self.pokreni(podaci([tk('2027-02-21', '10:00')], [tk('2027-02-21', '12:00')]), [], eventi=post)
        self.assertIn('samo dio', ev[0]['postoji'])
        self.assertEqual(ev[0]['greske'], [])

    def test_domacin_izvan_tablice(self):
        _, ev, _, md = self.pokreni(podaci([tk('2027-02-21', '10:00', dom='999')], []), [])
        self.assertEqual(ev, [])
        self.assertIn('nije u tablici', md)

    def test_unatrag_ne_stvara_ni_u_applyju(self):
        rc, ev, api, md = self.pokreni(podaci([tk('2026-10-04', '10:00')], [tk('2026-10-04', '12:00')]),
                                       ['--od', '2026-10-03', '--do', '2026-10-04'], mode='apply')
        self.assertEqual(api.pisanja(), [])
        self.assertIn('nije bilo livea', md)

    def test_apply_stvori_i_makne_klupski_thumb(self):
        rc, ev, api, md = self.pokreni(podaci([tk('2027-02-21', '10:30')], [tk('2027-02-21', '12:30')]), [], mode='apply')
        self.assertEqual([p[0] for p in api.pisanja()], ['POST', 'PATCH'])
        self.assertEqual(api.pisanja()[1][2], {'thumbnails': {'hd': None}})


if __name__ == '__main__':
    unittest.main()
