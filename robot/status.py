"""Samo čitanje (grana rez-12-12-pregled): poravnanje cloud HLS (seq*6 s) i uploada s kamere usporedbom kadrova pano."""
import subprocess, sys, datetime as d, numpy as np
B = 'https://d2xmwwnz8ujmjr.cloudfront.net/legacysports/'
T0 = d.datetime(2020, 1, 1)
W, H = 192, 45
def frames(url, ss, n, fps=1):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(ss), '-i', url, '-t', str(n / fps), '-vf', f'fps={fps},scale={W}:{H},format=gray',
                        '-f', 'rawvideo', '-'], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    return a[: a.size // (W * H) * W * H].reshape(-1, H, W).astype(np.float32)
PAIRS = [  # (ime, cloud pano, cloud seq0, upload pano, upload start)
    ('Ponikve 75', B + '6b1aec2b8a6d240e785f8923/cloud_hls/0_pano_hls.m3u8', 36537352,
     B + '6b1d8366194a655f147f5ca9/venue_hls/pano_hls/pano_hls.m3u8', '2026-12-12T07:54:38'),
    ('Tres T2 85', B + '6b1d042dea2d417e20566785/cloud_hls/0_pano_hls.m3u8', 36537880,
     B + '6b1dac01253a06b1611969c5/venue_hls/pano_hls/pano_hls.m3u8', '2026-12-12T08:26:49'),
]
for name, cu, seq, uu, ust in PAIRS:
    up_at = 900
    t_real = d.datetime.fromisoformat(ust) + d.timedelta(seconds=up_at)
    c0 = T0 + d.timedelta(seconds=seq * 6)       # pocetak clouda bez pomaka
    base = (t_real - c0).total_seconds()         # offset u cloudu ako je pomak 0
    U = frames(uu, up_at, 8)
    lo = int(base) - 120
    C = frames(cu, max(0, lo), 600)               # pokriva pomak -120 .. +480 s
    print(name, 'U', U.shape, 'C', C.shape, 'base', base, flush=True)
    best = []
    for k in range(0, C.shape[0] - U.shape[0]):
        e = float(np.mean((C[k:k + U.shape[0]] - U) ** 2))
        best.append((e, k))
    best.sort()
    for e, k in best[:5]:
        pomak = (max(0, lo) + k) - base
        print('  MSE', round(e, 1), 'cloud offset', max(0, lo) + k, '=> cloud kasni za', pomak, 's (seq*6 +', -pomak, ')')
    print('  median MSE', round(float(np.median([b[0] for b in best])), 1))
