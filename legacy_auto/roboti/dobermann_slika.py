"""Dobermann thumbnail utakmice (zlatno na crnom, grb vs grb). Isti izgled kao tools/gen_thumbs.py,
samo bez ručnih fajlova: znak lige je docs/dobermann/logo.png, fontovi i Legacy znak iz thumbs.assets."""
import functools, os, random

from PIL import Image, ImageDraw, ImageFilter

from .. import postavke
from . import thumb_slika as G

W, H, GOLD, GOLD_L = G.W, G.H, G.GOLD, G.GOLD_L
PREFIKSI = ('NK', 'HNK', 'ŽNK', 'MŠN', 'GNK')
PRIKAZ = {'NK MLADOST (P)': 'NK MLADOST PETRINJA'}


@functools.lru_cache(maxsize=1)
def pozadina():
    img = Image.new('RGB', (W, H), (8, 8, 8))
    g, r = Image.new('L', (W, H), 0), int(H * 0.8)
    for cx in (W * 0.25, W * 0.75):
        ImageDraw.Draw(g).ellipse((cx - r, H * 0.5 - r, cx + r, H * 0.5 + r), fill=95)
    img = Image.composite(Image.new('RGB', (W, H), (70, 52, 12)), img, g.filter(ImageFilter.GaussianBlur(H * 0.35)))
    zrake = Image.new('L', (W, H), 0)
    for x0, wd in ((W * 0.36, 80), (W * 0.48, 34), (W * 0.66, 56)):
        ImageDraw.Draw(zrake).polygon([(x0, 0), (x0 + wd, 0), (x0 + wd - H * 0.9, H), (x0 - H * 0.9, H)], fill=22)
    img = Image.composite(Image.new('RGB', (W, H), (120, 95, 30)), img, zrake.filter(ImageFilter.GaussianBlur(20))).convert('RGBA')
    rnd, snijeg = random.Random(3), Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(snijeg)
    for _ in range(int(W * H / 4200)):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        s = rnd.choice([1, 1, 1.5, 2, 2.5, 3.5])
        d.ellipse((x - s, y - s, x + s, y + s), fill=(255, 255, 255, rnd.randint(40, 140)))
    img.alpha_composite(snijeg.filter(ImageFilter.GaussianBlur(1.2)))
    vinjeta = Image.radial_gradient('L').resize((W, H)).point(lambda p: int(p * 0.5))
    return Image.composite(Image.new('RGBA', (W, H), (0, 0, 0, 255)), img, vinjeta)


def ime_ekipe(img, cx, y, ime):
    """Prefiks kluba zlatno iznad, ime ispod. Vrati okvir imena."""
    ime = PRIKAZ.get(ime.strip(), ime.strip())
    pre, _, ostalo = ime.partition(' ')
    pre, ostalo = (pre, ostalo) if pre in PREFIKSI else ('', ime)
    d, size = ImageDraw.Draw(img), 84
    while G.anton(size).getlength(ostalo) > 700 and size > 50:
        size -= 4
    if pre:
        G.spaced(d, cx, y, pre, G.font('BarlowCondensed-Bold', 40), GOLD, 8)
    d.text((cx + 3, y + 48), ostalo, font=G.anton(size), fill=(0, 0, 0), anchor='ma')
    d.text((cx, y + 44), ostalo, font=G.anton(size), fill=(245, 245, 245), anchor='ma')
    return d.textbbox((cx, y + 44), ostalo, font=G.anton(size), anchor='ma')


def napravi(ev, out, cfg=None):
    """ev: skupina, team1, team2, logo1, logo2 (putanja ili URL, oba moraju postojati), start (datetime).
    Spremi JPG ispod 1 MB i vrati granice bitnih elemenata (za G.u_zoni)."""
    G.ASSETS = postavke.put(((cfg or {}).get('thumbs') or {}).get('assets', 'tools/thumb_auto/assets'))
    polu, puni = 'BarlowCondensed-SemiBold', 'BarlowCondensed-Bold'
    img, g = pozadina().copy(), {}
    L = G.fit(G.load_logo(postavke.put('docs/dobermann/logo.png')), 190, 190)
    G.glow_paste(img, L, (W // 2 - L.size[0] // 2, 34), GOLD, 30, 0.4)
    d = ImageDraw.Draw(img)
    G.spaced(d, W // 2, 250, 'ZIMSKA LIGA DOBERMANN', G.font(polu, 38), (225, 225, 225), 9)
    f = G.font(puni, 52)
    pola = G.spaced_w(ev['skupina'], f, 6) / 2 + 34
    d.rounded_rectangle((W // 2 - pola, 304, W // 2 + pola, 376), 10, fill=(18, 14, 6), outline=GOLD, width=3)
    G.spaced(d, W // 2, 308, ev['skupina'], f, GOLD_L, 6)
    for i, cx in ((1, 480), (2, W - 480)):
        C = G.fit(G.load_logo(ev[f'logo{i}']), 340, 280)
        xy = (cx - C.size[0] // 2, 535 - C.size[1] // 2)
        G.glow_paste(img, C, xy, GOLD, 45, 0.5)
        g[f'grb{i}'] = xy + (xy[0] + C.size[0], xy[1] + C.size[1])
        g[f'ime{i}'] = ime_ekipe(img, cx, 683, ev[f'team{i}'])
    vs = G.gold_text('VS', 190, skew=0.12)
    img.alpha_composite(vs, (W // 2 - vs.size[0] // 2, 465))
    d, h = ImageDraw.Draw(img), 100
    d.rectangle((0, H - h, W, H), fill=(6, 6, 6))
    d.rectangle((0, H - h - 5, W, H - h), fill=GOLD)
    s = ev['start'].astimezone(G.TZ)
    txt, f = f"{G.DANI[s.weekday()]} {s.day}.{s.month}.{s.year}.   •   {s:%H:%M}", G.font(polu, 50)
    g['datum'] = G.spaced(d, max(1010, 680 + G.spaced_w(txt, f, 6) / 2), H - h / 2 - 29, txt, f, (240, 240, 240), 6)
    LS = G.fit(G.load_logo(os.path.join(G.ASSETS, 'legacy.png')), 62, 62)
    img.alpha_composite(LS, (W - 390, int(H - h / 2 - LS.size[1] / 2)))
    G.spaced(ImageDraw.Draw(img), W - 185, H - h / 2 - 17, 'LEGACY SPORTS', G.font(polu, 30), GOLD, 5)
    img, q = img.convert('RGB'), 90
    while True:
        img.save(out, quality=q, optimize=True, progressive=True)
        if os.path.getsize(out) < 900_000 or q < 60:
            return g
        q -= 5
