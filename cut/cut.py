"""Izrezi komad iz Pixellot VOD HLS-a i probaj ga uploadati kao mp4 event.
python cut.py <hls_url> <ss_sec> <dur_sec> <name> [create]"""
import sys, os, json, subprocess, requests
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'robot'))
import robot as R
hls, ss, dur, name = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
create = len(sys.argv) > 5 and sys.argv[5] == 'create'
out = '/tmp/clip.mp4'
subprocess.run(['ffmpeg','-v','error','-y','-ss',str(ss),'-i',hls,'-t',str(dur),'-c','copy','-bsf:a','aac_adtstoasc','-movflags','+faststart',out], check=True)
size = os.path.getsize(out); print('CLIP bytes', size)
pr = subprocess.run(['ffprobe','-v','error','-show_entries','format=duration:stream=width,height,codec_name','-of','json',out],capture_output=True,text=True).stdout
print('PROBE', pr.replace('\n',' '))
s, d = R.http('GET', R.API + '/files/signedUrl/temporary?contentType=video/mp4', None, {'X-Authorization': 'Bearer ' + R.login()})
print('SIGNED', s, json.dumps(d)[:300])
dd = d.get('data', d); dd = dd.get('attributes', dd) if isinstance(dd, dict) else dd
url = dd.get('url') or dd.get('signedUrl'); key = dd.get('fileKey') or dd.get('key')
with open(out,'rb') as f:
    r = requests.put(url, data=f, headers={'Content-Type':'video/mp4'})
print('PUT', r.status_code, r.text[:200]); print('FILEKEY', key)
real = float(json.loads(pr)['format']['duration'])
body = {"name": name, "tenant": "legacysports", "clubId": "6b012effa0008c882924d9cd",
        "permission": "club",
        "categories": [{"main": "6b09f832efeb8f2557544744", "sub": ["6b09f845b9ee9e5c814401db"]}],
        "mp4FileInfo": {"fileKey": key, "duration": int(real)}}
open('/tmp/body.json','w').write(json.dumps(body))
s, d = R.api('POST', '/events', body)
print('POST', s, json.dumps(d)[:2500])
