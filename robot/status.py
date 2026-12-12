"""Samo čitanje (grana rez-12-12-pregled): Last-Modified segmenata cloud HLS-a = stvarno vrijeme snimanja?"""
import json, sys, re, urllib.request, urllib.parse
def get(u, head=False):
    rq = urllib.request.Request(u, method='HEAD' if head else 'GET', headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(rq, timeout=30) as r:
        return (r.headers, None) if head else (r.headers, r.read().decode(errors='replace'))
for be in ['6b1c444c76a8012465899873', '6b1aec1776a80124658993cc']:
    base = f'https://d2xmwwnz8ujmjr.cloudfront.net/legacysports/{be}/cloud_hls/'
    h, m = get(base + '0_hd_hls.m3u8')
    var = [l for l in m.splitlines() if l and not l.startswith('#')]
    print('VAR', var)
    vu = urllib.parse.urljoin(base, var[-1]); h, t = get(vu)
    L = t.splitlines(); print('\n'.join(L[:12]))
    segs = []; acc = 0.0; dur = None
    for l in L:
        if l.startswith('#EXTINF:'): dur = float(l[8:].split(',')[0])
        elif l and not l.startswith('#'): segs.append((acc, l)); acc += dur
    print('SEGS', len(segs), acc, segs[:2], segs[-2:])
    for i in list(range(0, len(segs), max(1, len(segs)//25))) + [len(segs)-1]:
        try:
            hh, _ = get(urllib.parse.urljoin(vu, segs[i][1]), head=True)
            print('LM', i, round(segs[i][0]), hh.get('Last-Modified'), hh.get('Content-Length'))
        except Exception as ex: print('LM', i, 'ERR', ex)
