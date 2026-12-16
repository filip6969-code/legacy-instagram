"""TEST (Filip 16.12.): prima li Pixellot panoramu uz VOD upload (mp4FileInfo)?

Jedan testni event, isTest, BEZ kategorija (ne vidi se na stranici), ništa se ne briše ni ne mijenja na postojećim eventima.
  1. iz dugog livea Dobermann sub 12.12. 17:40 (6b1c1e0b2baf69591962fa13) izreže 120 s HD-a i 120 s panorame (ffmpeg -c copy)
  2. oba mp4 multipart upload (kao rez_dan)
  3. POST /events: mp4FileInfo = HD + pano kao dodatni ključevi. Ako validator odbije ključeve (422 additionalProperties),
     to je odgovor (nema panorame preko mp4FileInfo) i ništa se ne kreira.
  4. ako je event kreiran: 20 min prati urls dok se obradi, ispiše ima li pano.
  python cut/pano_test.py --mode dry|apply
"""
import argparse, datetime as dt, json, os, subprocess, sys, time, urllib.parse, urllib.request, uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault('LEGACY_OUT', '/tmp/out')
from legacy_auto.dnevnik import Dnevnik
from legacy_auto.pixellot import Pixellot, API

IZVOR = '6b1c1e0b2baf69591962fa13'
SS, DUR = 600, 120
ap = argparse.ArgumentParser()
ap.add_argument('--mode', default='dry', choices=['dry', 'apply'])
arg = ap.parse_args()
dn = Dnevnik('pano_test', arg.mode)
px = Pixellot(arg.mode, dn)

s, d = px.api('GET', f'/events/{IZVOR}')
a = d['data']['attributes']
u = a['urls']
hd = u['hd'].replace('0_hd_hls.m3u8', '0_hd_hls/0_hd_2000.m3u8')
pano = u['pano'].replace('0_pano_hls.m3u8', '0_pano_hls/0_pano_2000.m3u8')
print('IZVOR', a['name'], hd, pano)


def rez(src, out):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(SS), '-i', src, '-t', str(DUR), '-c', 'copy',
                    '-bsf:a', 'aac_adtstoasc', '-movflags', '+faststart', out], check=True, timeout=900)
    real = float(json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', out],
                                           capture_output=True, text=True).stdout)['format']['duration'])
    print('REZ', out, round(real, 1), 's', os.path.getsize(out) // 1024, 'KB')
    return real


r_hd = rez(hd, '/tmp/pt_hd.mp4')
r_pano = rez(pano, '/tmp/pt_pano.mp4')
if arg.mode != 'apply':
    print('DRY: upload i POST se ne šalju')
    sys.exit(0)

H = lambda: {'X-Authorization': 'Bearer ' + px.login()}
q = lambda x: urllib.parse.urlencode(dict(x, tenant='legacysports'))


def upload(path):
    fn = '$' + uuid.uuid4().hex
    s, d = px.http('GET', f'{API}/files/multipart-upload-id?' + q({'fileName': fn}), None, H())
    uid = d['data']['uploadId']
    s, d = px.http('GET', f'{API}/files/multipart-upload-part?' + q({'fileName': fn, 'uploadId': uid, 'partNumber': 1}), None, H())
    with open(path, 'rb') as f:
        rq = urllib.request.Request(d['data']['preSignedUrl'], data=f.read(), method='PUT', headers={'Content-Type': 'video/mp4'})
    with urllib.request.urlopen(rq, timeout=600) as r:
        parts = [{'ETag': r.headers.get('ETag'), 'PartNumber': 1}]
    s, d = px.http('POST', f'{API}/files/complete-multipart-upload?tenant=legacysports', {'fileName': fn, 'uploadId': uid, 'parts': parts}, H())
    if s >= 300:
        raise RuntimeError(f'complete-multipart {s} {str(d)[:300]}')
    dd = d.get('data', d)
    print('UPLOAD', path, dd.get('key'), dd.get('location'))
    return dd


f_hd, f_pano = upload('/tmp/pt_hd.mp4'), upload('/tmp/pt_pano.mp4')
gi0 = a.get('gameInfo') or {}
gi = {k: gi0.get(k) for k in ('name', 'type', 'autoProduction', 'cameraAutoProduction', 'numberOfPlayers', 'gender', 'team1Id', 'team2Id')
      if gi0.get(k) is not None}
gi.update(team1Color='#000000', team2Color='#000000')
st = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)).replace(second=0, microsecond=0)  # VOD ne smije biti u buducnosti (400)
body = {'name': 'TEST PANO (ne dirati, Claude 16.12.)', 'clubId': a['clubId'], 'status': 'vod', 'streamType': 'vod',
        'permission': 'club', 'system': {'id': (a.get('system') or {}).get('id')}, 'isTest': True,
        'startDateTime': st.strftime('%Y-%m-%dT%H:%M:%S.000Z'), 'endDateTime': (st + dt.timedelta(seconds=int(r_hd))).strftime('%Y-%m-%dT%H:%M:%S.000Z'),
        'gameInfo': gi, 'commerceType': 'premium', 'vodCommerceType': 'premium', 'categories': [],
        'mp4FileInfo': {'key': f_hd.get('key'), 'location': f_hd.get('location'), 'duration': r_hd,
                        'panoKey': f_pano.get('key'), 'panoLocation': f_pano.get('location'), 'panoDuration': r_pano,
                        'pano': {'key': f_pano.get('key'), 'location': f_pano.get('location'), 'duration': r_pano}}}
eid, s, d = px.stvori_event(body, 'pano test: mp4FileInfo s panoramom')
print('POST', s, eid, json.dumps(d, ensure_ascii=False)[:3000])
if not eid:
    print('REZULTAT: event NIJE kreiran (vidi POST odgovor gore)')
    sys.exit(0)
for i in range(40):
    time.sleep(30)
    s, d = px.api('GET', f'/events/{eid}')
    a2 = d['data']['attributes']
    print('STANJE', i, a2.get('status'), json.dumps(a2.get('urls')), json.dumps(a2.get('mp4FileInfo'))[:400])
    if (a2.get('urls') or {}).get('hd'):
        break
print('REZULTAT', eid, 'pano' if (a2.get('urls') or {}).get('pano') else 'BEZ panorame', json.dumps(a2.get('urls')))
