"""Samo čitanje (grana rez-12-12-pregled): puni atributi jednog eventa + uzorak m3u8."""
import json, sys, re, urllib.request, urllib.parse
import robot as R
for eid in ['6b1c444cff2a76609ff53d9f', '6b1c1e0b2baf69591962fa13', '6b1aec1886acc10ff6bb06e6']:
    s, d = R.api('GET', f'/events/{eid}'); a = d['data']['attributes']
    sm = {k: v for k, v in a.items() if k not in ('categories', 'thumbnails', 'graphics', 'urls')}
    print('ATTR', eid, json.dumps(sm, ensure_ascii=False)[:6000])
    print('URLS', json.dumps(a.get('urls'))[:1500])
    hls = [v for v in json.dumps(a.get('urls')).split('"') if v.startswith('http') and 'm3u8' in v]
    for h in hls[:2]:
        t = urllib.request.urlopen(urllib.request.Request(h, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read().decode()
        L = t.splitlines()
        print('M3U8', h, len(L)); print('\n'.join(L[:14])); print('...'); print('\n'.join(L[-6:]))
        segs = [l for l in L if l and not l.startswith('#')]
        nums = [int(m.group(1)) for x in segs for m in [re.search(r'(\d+)\.(ts|m4s|aac)', x)] if m]
        jumps = [(i, nums[i-1], nums[i]) for i in range(1, len(nums)) if nums[i] - nums[i-1] != 1]
        print('SEGNUM', nums[:3], nums[-3:], 'skokovi', jumps[:30])
        dis = [i for i, l in enumerate(L) if 'DISCONTINUITY' in l]
        print('DISC', dis[:10])
