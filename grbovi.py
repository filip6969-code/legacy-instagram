"""Povuče profilne slike (grbove) klubova s Instagrama preko službenog Graph API-ja (business_discovery).

Pokretanje: GitHub Actions, mode = grbovi. Čita grbovi.txt (jedan username po retku, # = komentar),
sprema slike u docs/grbovi/<username>.jpg i ispiše koje postoje i koje su veličine.
Radi samo za Business/Creator račune. Ništa ne objavljuje.
"""
import json, os, struct, sys, urllib.request
import publish as P

OUT = os.path.join(P.ROOT, 'docs', 'grbovi')


def jpeg_size(b):
    i = 2
    while i < len(b):
        if b[i] != 0xFF:
            i += 1
            continue
        m = b[i + 1]
        if m in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack('>HH', b[i + 5:i + 9])
            return f'{w}x{h}'
        i += 2 + struct.unpack('>H', b[i + 2:i + 4])[0]
    return '?'


def main():
    names = [l.split('#')[0].strip().lstrip('@') for l in open(os.path.join(P.ROOT, 'grbovi.txt'), encoding='utf-8')]
    names = [n for n in names if n]
    os.makedirs(OUT, exist_ok=True)
    report = {}
    for n in names:
        try:
            r = P.api('GET', P.CFG['ig_user_id'], {'fields': f'business_discovery.username({n}){{username,name,profile_picture_url}}'})
            bd = r['business_discovery']
            url = bd.get('profile_picture_url')
            if not url:
                report[n] = 'nema sliku'
                continue
            b = urllib.request.urlopen(url, timeout=30).read()
            open(os.path.join(OUT, n + '.jpg'), 'wb').write(b)
            report[n] = f"OK {bd.get('name')} {jpeg_size(b)}"
        except Exception as e:
            report[n] = 'NEMA: ' + str(e)[:160]
        print(n, '->', report[n], flush=True)
    json.dump(report, open(os.path.join(OUT, 'izvjestaj.json'), 'w'), ensure_ascii=False, indent=1)
    if P.IN_ACTIONS:
        P.push('grbovi s Instagrama', ['docs/grbovi'])


if __name__ == '__main__':
    main()
