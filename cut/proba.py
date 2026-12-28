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
subprocess.run(['ffmpeg','-v','error','-y','-version'])
P = 8400
r = R.izrezi(p['hls'], P, 460, '/tmp/p.mp4')
print('PROBA trajanje', r)
for s in range(0, 451, 30):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(s), '-i', '/tmp/p.mp4', '-frames:v', '1', '-vf', 'scale=400:-1', '-q:v', '10', f'/tmp/f{s}.jpg'])
    if os.path.exists(f'/tmp/f{s}.jpg'): print(f'FRAME{s}', base64.b64encode(open(f'/tmp/f{s}.jpg', 'rb').read()).decode())
