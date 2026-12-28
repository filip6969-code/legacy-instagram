import json, os, re, subprocess, sys, base64
sys.path.insert(0, 'cut')
import rez_dan as R
pl = json.load(open('/tmp/out/plan.json'))
p = [x for x in pl if x.get('kljuc') == 't1230-NKSTU-NKCRO' and x['tip'] == 'rez'][0]
m = R.get(p['hls']); L = m.splitlines()
print('PROBA ss', p['ss'], 'dur', p['dur'], 'segmenata', m.count('#EXTINF'), 'discontinuity', m.count('#EXT-X-DISCONTINUITY\n'), p['hls'][-60:])
t = 0; pr = None
for l in L:
    if l.startswith('#EXTINF'): t += float(re.search(r'[\d.]+', l[8:]).group())
    if l.startswith(('#EXT-X-DISC', '#EXT-X-PROGRAM')) : print('PROBA tag', l[:80], round(t)) if (l.startswith('#EXT-X-DISC') or pr is None) else None; pr = 1
r = R.izrezi(p['hls'], p['ss'], p['dur'], '/tmp/p.mp4')
print('PROBA trajanje', r, os.path.getsize('/tmp/p.mp4'))
for s in (60, 200, 1200, 2400):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(s), '-i', '/tmp/p.mp4', '-frames:v', '1', '-vf', 'scale=480:-1', '-q:v', '9', f'/tmp/f{s}.jpg'])
    if os.path.exists(f'/tmp/f{s}.jpg'): print(f'FRAME{s}', base64.b64encode(open(f'/tmp/f{s}.jpg', 'rb').read()).decode())
