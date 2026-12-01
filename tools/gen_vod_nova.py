# Nove slike za Dobermann VOD-ove 28./29.11. (kandidati_vod.json iz patch.yml dry run #77). Ne dira out/ ni vod/.
import json, os, hashlib, urllib.request, sys
import gen_thumbs as T
OUT = os.environ.get('OUT', 'vod_nova'); os.makedirs(OUT, exist_ok=True)
K = json.load(open('kandidati_vod.json', encoding='utf-8'))
L = K['logos']
def logo(n):
    if T.base_name(n.strip()) in T.HDMAP: return ''          # ima HD grb lokalno
    u = L.get(n, '')
    if u:
        fn = 'logos/' + hashlib.md5(u.encode()).hexdigest() + '.png'
        if not os.path.exists(fn): urllib.request.urlretrieve(u, fn)
    return u
for eid, start, name, t1, t2 in K['cands']:
    group = name.split(' · ')[0]
    im = T.thumb([eid, start, 'DOBERMANN ' + group, t1, t2, logo(t1), logo(t2)])
    q = 90
    while True:
        im.save(f'{OUT}/{eid}.jpg', quality=q, optimize=True, progressive=True)
        if os.path.getsize(f'{OUT}/{eid}.jpg') < 900_000 or q < 60: break
        q -= 5
print(len(os.listdir(OUT)), 'slika u', OUT)
