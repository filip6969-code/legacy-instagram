"""Izrezi tekmu iz Pixellot VOD HLS-a, uploadaj multipartom i napravi VOD event.
python cut/cut.py <hls> <ss_sec> <dur_sec> <name> <startISO> <team1Id> <team2Id> <main> <sub1,sub2>"""
import sys, os, json, subprocess, uuid, datetime as dt, requests
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'robot'))
import robot as R
hls, ss, dur, name, start, t1, t2, main, subs = sys.argv[1:10]
out = '/tmp/clip.mp4'
subprocess.run(['ffmpeg','-v','error','-y','-ss',ss,'-i',hls,'-t',dur,'-c','copy','-bsf:a','aac_adtstoasc','-movflags','+faststart',out], check=True)
size = os.path.getsize(out)
real = float(json.loads(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','json',out],capture_output=True,text=True).stdout)['format']['duration'])
print('CLIP', size, real, flush=True)
H = lambda: {'X-Authorization': 'Bearer ' + R.login()}
fn = '$' + uuid.uuid4().hex
s, d = R.http('GET', f'{R.API}/files/multipart-upload-id?fileName={fn}', None, H()); print('UPID', s, str(d)[:120])
uid = d['data']['uploadId']; parts = []; CH = 100*1024*1024
with open(out, 'rb') as f:
    n = 1
    while True:
        blob = f.read(CH)
        if not blob: break
        s, d = R.http('GET', f'{R.API}/files/multipart-upload-part?' + requests.compat.urlencode({'fileName': fn, 'uploadId': uid, 'partNumber': n}), None, H())
        url = d['data']['preSignedUrl']
        r = requests.put(url, data=blob, headers={'Content-Type': 'video/mp4'}); 
        parts.append({'ETag': r.headers.get('ETag'), 'PartNumber': n}); print('PART', n, r.status_code, flush=True); n += 1
s, d = R.http('POST', f'{R.API}/files/complete-multipart-upload', {'fileName': fn, 'uploadId': uid, 'parts': parts}, H())
print('COMPLETE', s, json.dumps(d)[:400]); dd = d.get('data', d)
st = dt.datetime.fromisoformat(start.replace('Z','+00:00')); en = st + dt.timedelta(seconds=int(real))
z = lambda t: t.strftime('%Y-%m-%dT%H:%M:%S.000Z')
naplata = 'premium' if st.date().isoformat() >= '2026-12-12' else 'members'  # Dobermann premium_od (postavke.json)
body = {"name": name, "clubId": "6b012effa0008c882924d9cd", "status": "vod", "streamType": "vod", "permission": "club",
        "system": {"id": "69961836d23a5a0499c55b35"},  # kamera 82; bez system POST vraca 422
        "startDateTime": z(st), "endDateTime": z(en),
        "gameInfo": {"name": "soccer", "type": "game", "team1Id": t1, "team2Id": t2,
                     "team1Color": "#000000", "team2Color": "#000000", "autoProduction": "true",
                     "cameraAutoProduction": "auto-camera", "numberOfPlayers": "8x8", "gender": "male"},  # isto kao unos
        "commerceType": naplata, "vodCommerceType": naplata,
        "categories": [{"main": main, "sub": [x for x in subs.split(',') if x]}],
        "mp4FileInfo": {"key": dd.get('key'), "location": dd.get('location'), "duration": real}}
print('BODY', json.dumps(body))
s, d = R.api('POST', '/events', body)
print('POST', s, json.dumps(d)[:3000])
if not 200 <= s < 300:
    sys.exit(f'POST nije prosao ({s}), event nije napravljen')
