import datetime as dt, json, os, tempfile, unittest
from unittest import mock

from legacy_auto import postavke
from legacy_auto.roboti import stories
from legacy_auto.roboti.stories import TZ, plan, red_objave
from legacy_auto.tests.lazni import LazniApi, klijent

CFG = {'overview_hour': 7, 'story_hours_before': 3, 'no_match_stories': ['ZIMSKA LIGA DOBERMANN'],
       'skip_leagues': ['PRESKOČENA'], 'max_posts_per_run': 15, 'league_groups': {}}
DOB, NL = 'ZIMSKA LIGA DOBERMANN', '2. NL KADETI I JUNIORI'


def t(s):
    return dt.datetime.fromisoformat(s).replace(tzinfo=TZ)


def tekma(eid, liga, kad):
    return {'event_id': eid, 'league': liga, 'iso': t(kad).isoformat(), 'time': kad[11:], 'link': 'https://x/' + eid,
            'home': {'full': 'NK A'}, 'away': {'full': 'NK B'}}


RASPORED = [
    tekma('d1', DOB, '2026-12-05T08:00'), tekma('d2', DOB, '2026-12-05T08:40'), tekma('d3', DOB, '2026-12-05T13:00'),
    tekma('n1', NL, '2026-12-05T11:00'), tekma('n2', NL, '2026-12-05T15:30'),
    tekma('s1', 'SAMA', '2026-12-05T10:00'), tekma('p1', 'PRESKOČENA', '2026-12-05T12:00'), tekma('p2', 'PRESKOČENA', '2026-12-05T14:00'),
    tekma('d4', DOB, '2026-12-06T09:00'), tekma('d5', DOB, '2026-12-06T09:40'),
    tekma('n3', NL, '2026-12-06T00:30'), tekma('s2', 'SAMA', '2026-12-06T23:30'),
]


def dan(sada):
    return [m for m in RASPORED if m['iso'][:10] == sada.date().isoformat()]


def citaj(put):
    with open(put, encoding='utf-8') as f:
        return f.read()


def referenca(now, matches, CFG, posted, pre):
    """Izrazi due / overview / stories prepisani iz publish.main, samo kao funkcija."""
    today = now.date().isoformat()
    matches = [m for m in matches if m['league'] not in CFG['skip_leagues']]
    by_league = {}
    for m in matches:
        by_league.setdefault(m['league'], []).append(m)

    def due(key):
        p = posted.get(pre + key)
        return not p or (p.get('error') and p.get('attempts', 0) < 3)

    overview = {lg for lg, ms in by_league.items()
                if now.hour >= CFG['overview_hour'] and len(ms) >= 2 and due(f'overview:{today}:{lg}')}
    stories = {m['event_id'] for m in matches
               if m['league'] not in CFG['no_match_stories']
               and 0 < (dt.datetime.fromisoformat(m['iso']) - now).total_seconds() <= CFG['story_hours_before'] * 3600
               and due(f"story:{m['event_id']}")}
    return overview, stories


class Plan(unittest.TestCase):
    def p(self, kad, objavljeno=None, dry=False, utakmice=None):
        return plan(t(kad), dan(t(kad)) if utakmice is None else utakmice, CFG, objavljeno or {}, dry)

    def test_sat_pregleda_i_prag_dvije_utakmice(self):
        self.assertEqual(self.p('2026-12-05T06:59')[0], set())
        self.assertEqual(self.p('2026-12-05T07:00')[0], {DOB, NL})   # SAMA ima jednu, PRESKOČENA se preskače
        self.assertEqual(self.p('2026-12-06T07:00')[0], {DOB})       # NL u nedjelju ima samo jednu

    def test_prozor_tri_sata(self):
        self.assertEqual(self.p('2026-12-05T07:59')[1], {'s1'})      # n1 je za 3 h i 1 min
        self.assertEqual(self.p('2026-12-05T08:00')[1], {'s1', 'n1'})
        self.assertEqual(self.p('2026-12-05T10:00')[1], {'n1'})      # s1 upravo počinje: 0 nije više od 0
        self.assertEqual(self.p('2026-12-05T11:01')[1], set())

    def test_dobermann_bez_story_utakmice_i_preskocene_lige(self):
        for kad in ('2026-12-05T07:30', '2026-12-05T11:30', '2026-12-06T08:00'):
            pregledi, storyji = self.p(kad)
            self.assertFalse(storyji & {'d1', 'd2', 'd3', 'd4', 'd5', 'p1', 'p2'})
            self.assertNotIn('PRESKOČENA', pregledi)

    def test_nista_dvaput_i_pokusaji_nakon_greske(self):
        ok = {'at': 'x', 'file': 'y'}
        obj = {f'overview:2026-12-05:{DOB}': ok, 'story:s1': ok,
               f'overview:2026-12-05:{NL}': {'error': 'e', 'attempts': 2}, 'story:n1': {'error': 'e', 'attempts': 3}}
        self.assertEqual(self.p('2026-12-05T08:30', obj), ({NL}, set()))

    def test_dry_kljucevi_su_odvojeni(self):
        obj = {f'dry:overview:2026-12-05:{DOB}': {'at': 'x'}, 'story:s1': {'at': 'x'}}
        self.assertEqual(self.p('2026-12-05T08:30', obj, dry=True), ({NL}, {'s1', 'n1'}))
        self.assertEqual(self.p('2026-12-05T08:30', obj, dry=False), ({DOB, NL}, {'n1'}))

    def test_svaki_sat_kroz_dva_dana_svaki_kljuc_jednom(self):
        obj, vidjeno = {}, []
        for i in range(48):
            sada = t('2026-12-05T00:07') + dt.timedelta(hours=i)
            pregledi, storyji = plan(sada, dan(sada), CFG, obj, True)
            kljucevi = [f'overview:{sada.date()}:{lg}' for lg in pregledi] + [f'story:{e}' for e in storyji]
            vidjeno += kljucevi
            obj.update({'dry:' + k: {'at': 'x'} for k in kljucevi})
        self.assertEqual(sorted(vidjeno), sorted(set(vidjeno)))
        self.assertEqual(set(vidjeno), {f'overview:2026-12-05:{DOB}', f'overview:2026-12-05:{NL}', f'overview:2026-12-06:{DOB}',
                                        'story:n1', 'story:n2', 'story:s1', 'story:n3', 'story:s2'})

    def test_ekvivalencija_s_publish_main(self):
        ok = {'at': 'x', 'file': 'y'}
        stanja = [{}, {f'overview:2026-12-05:{DOB}': ok, 'story:n1': ok, 'dry:story:s1': ok, f'dry:overview:2026-12-06:{DOB}': ok},
                  {f'{pre}{k}': {'error': 'e', 'attempts': n} for pre in ('', 'dry:')
                   for k, n in ((f'overview:2026-12-05:{NL}', 1), ('story:n2', 3), ('story:s2', 2), (f'overview:2026-12-06:{DOB}', 3))}]
        n = 0
        for i in range(97):  # svakih 30 min kroz dva dana
            sada = t('2026-12-05T00:00') + dt.timedelta(minutes=30 * i)
            for utakmice in (dan(sada), RASPORED):
                for obj in stanja:
                    for dry in (True, False):
                        ref = referenca(sada, utakmice, CFG, obj, 'dry:' if dry else '')
                        self.assertEqual(plan(sada, utakmice, CFG, obj, dry), ref, (sada, dry))
                        n += bool(ref[0] or ref[1])
        self.assertGreater(n, 300)  # usporedba nije prazna

    def test_red_objave_pregledi_pa_storyji_po_vremenu(self):
        st = [{'kind': 'utakmica', 'iso': '2026-12-05T15:30', 'event_id': 'n2', 'league': NL},
              {'kind': 'raspored', 'league': NL},
              {'kind': 'utakmica', 'iso': '2026-12-05T11:00', 'event_id': 'n1', 'league': NL},
              {'kind': 'raspored', 'league': DOB}]
        self.assertEqual([k for k, _ in red_objave(st, '2026-12-05')],
                         [f'overview:2026-12-05:{NL}', f'overview:2026-12-05:{DOB}', 'story:n1', 'story:n2'])


def lazne_slike(utakmice, pregledi, storyji, mapa):
    """Zamjena za render: iste stavke kao stories.html, bez Chromea i bez fajlova."""
    out = [{'name': f'{lg}_raspored.jpg', 'kind': 'raspored', 'league': lg, 'link': 'https://x/kat', 'path': os.path.join(mapa, f'{lg}_raspored.jpg')}
           for lg in sorted(pregledi)]
    return out + [{'name': m['event_id'] + '.jpg', 'kind': 'utakmica', 'league': m['league'], 'link': m['link'], 'iso': m['iso'],
                   'event_id': m['event_id'], 'path': os.path.join(mapa, m['event_id'] + '.jpg')} for m in utakmice if m['event_id'] in storyji]


class Prolaz(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = {'stories': dict(CFG, ig_user_id='1', api_host='https://graph.invalid', api_version='v0')}
        self.sada = t('2026-12-05T08:30')
        self.mape = []
        self.objava = {ime: mock.Mock(name=ime) for ime in ('objavi_story', 'push', 'git', 'cekaj_javno', 'api')}

        def slike(utakmice, pregledi, storyji, mapa):
            self.mape.append(mapa)
            return lazne_slike(utakmice, pregledi, storyji, mapa)

        zakrpe = [mock.patch.object(stories, 'get_matches', lambda *a: dan(self.sada)), mock.patch.object(stories, 'slike', slike),
                  mock.patch.object(stories.time, 'sleep', lambda s: None),
                  mock.patch.object(stories.dt, 'datetime', mock.Mock(wraps=dt.datetime, **{'now.return_value': self.sada})),
                  *(mock.patch.object(stories, ime, m) for ime, m in self.objava.items())]
        for z in zakrpe:
            z.start()
            self.addCleanup(z.stop)

    def pokreni(self, mode, okolina, argv=()):
        px, dn = klijent(mode, LazniApi(), self.tmp.name, 'stories')
        with mock.patch.dict(os.environ, okolina), \
                mock.patch('subprocess.run', side_effect=AssertionError('git')) as run, \
                mock.patch('urllib.request.urlopen', side_effect=AssertionError('mreža')) as urlopen:
            for k in ('IG_TOKEN', 'DRY_RUN', 'GITHUB_ACTIONS', 'GITHUB_REPOSITORY'):   # test ne smije ovisiti o okolini Actions
                if k not in okolina:
                    os.environ.pop(k, None)
            rez = stories.pokreni(px, dn, self.cfg, list(argv))
        self.assertFalse(run.called or urlopen.called)
        return rez, dn

    def stanje(self):
        p = os.path.join(self.tmp.name, 'stories_state.json')
        return json.loads(citaj(p))['posted'] if os.path.exists(p) else None

    def test_dry_ne_zove_objavu_ni_git(self):
        sve = {'IG_TOKEN': 'x', 'GITHUB_ACTIONS': 'true'}
        for mode, okolina in (('dry', {}), ('dry', sve), ('apply', {}), ('apply', dict(sve, DRY_RUN='1')), ('apply', sve)):
            # zadnji slučaj: sve je uključeno, ali je stanje izvan repoa pa bi se u Actions izgubilo
            rez, dn = self.pokreni(mode, okolina)
            self.assertEqual(rez, 0)
            for m in self.objava.values():
                m.assert_not_called()
        self.assertEqual(set(self.stanje()), {f'dry:overview:2026-12-05:{DOB}', f'dry:overview:2026-12-05:{NL}', 'dry:story:s1', 'dry:story:n1'})
        self.assertTrue(all(m.startswith(self.tmp.name) for m in self.mape))    # ništa u docs/stories
        self.assertEqual(len(self.mape), 1)                                      # drugi prolaz nema što: ništa dvaput
        self.assertIn('PROBA', citaj(dn.put('stories_zadnji.md')))

    def test_sada_ne_zapisuje_stanje_i_nikad_ne_objavljuje(self):
        rez, dn = self.pokreni('apply', {'IG_TOKEN': 'x'}, ['--sada', '2026-12-05T08:30'])
        self.assertEqual(rez, 0)
        self.assertIsNone(self.stanje())
        self.objava['objavi_story'].assert_not_called()
        self.assertEqual(len(dn.planovi), 4)

    def test_limit_po_runu(self):
        self.cfg['stories']['max_posts_per_run'] = 3
        self.pokreni('dry', {})
        self.assertEqual(set(self.stanje()), {f'dry:overview:2026-12-05:{DOB}', f'dry:overview:2026-12-05:{NL}', 'dry:story:s1'})

    def test_bez_playwrighta_samo_plan(self):
        with mock.patch.object(stories, 'slike', side_effect=ImportError('nema playwright')):
            rez, dn = self.pokreni('dry', {})
        self.assertEqual(rez, 0)
        self.assertIsNone(self.stanje())
        self.assertIn('story: 11:00', citaj(dn.put('stories_zadnji.md')))

    def test_apply_objavi_zapamti_i_broji_greske(self):
        self.objava['push'].return_value = 'abc123'
        self.objava['objavi_story'].side_effect = ['m1', RuntimeError('pad'), 'm3', 'm4']
        rez, _ = self.pokreni('apply', {'IG_TOKEN': 'x'})
        self.assertEqual(rez, 1)
        s = self.stanje()
        self.assertEqual(s[f'overview:2026-12-05:{NL}']['media_id'], 'm1')
        self.assertEqual(s[f'overview:2026-12-05:{DOB}']['attempts'], 1)
        self.assertEqual(s['story:n1']['media_id'], 'm4')
        self.assertEqual(self.mape, [os.path.join(postavke.ROOT, 'docs', 'stories', '2026-12-05')])
        url = self.objava['objavi_story'].call_args_list[0].args[2]
        self.assertTrue(url.startswith('https://raw.githubusercontent.com/LOKALNO/legacy-instagram/abc123/docs/stories/2026-12-05/'))
        rez, _ = self.pokreni('apply', {'IG_TOKEN': 'x'})   # drugi prolaz: samo ono što je palo
        self.assertEqual(self.objava['objavi_story'].call_count, 5)

    def test_provjera_bez_tokena(self):
        rez, _ = self.pokreni('dry', {}, ['--provjera'])
        self.assertEqual(rez, 1)
        self.objava['api'].assert_not_called()


if __name__ == '__main__':
    unittest.main()
