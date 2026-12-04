"""Slika 1920x1080 za karticu "CIJELI PRIJENOS" (Zimska liga Dobermann).

Samostalna verzija starog 20_grafike/alati/dobermann/gen_cijeli.py: isti izgled, ali tekst trake je
desno od zone u koju Pixellot lijepi oznaku datuma (stari ga je centrirao pa je ulazio u zonu).
"""
import functools, os, random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
TRAKA = 100                       # visina crne trake dolje
ZLATNA, ZLATNA_S, ZLATNA_T = (211, 172, 54), (245, 214, 120), (150, 112, 30)
DANI = ['PONEDJELJAK', 'UTORAK', 'SRIJEDA', 'ČETVRTAK', 'PETAK', 'SUBOTA', 'NEDJELJA']


@functools.lru_cache(maxsize=1)
def _podloga():
    img = Image.new('RGB', (W, H), (8, 8, 8))
    g = Image.new('L', (W, H), 0)
    d, r = ImageDraw.Draw(g), int(H * 0.8)
    for cx in (W * 0.25, W * 0.75):
        d.ellipse((cx - r, H * 0.5 - r, cx + r, H * 0.5 + r), fill=95)
    img = Image.composite(Image.new('RGB', (W, H), (70, 52, 12)), img, g.filter(ImageFilter.GaussianBlur(H * 0.35)))
    zrake = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(zrake)
    for x0, wd in [(W * 0.36, 80), (W * 0.48, 34), (W * 0.66, 56)]:
        d.polygon([(x0, 0), (x0 + wd, 0), (x0 + wd - H * 0.9, H), (x0 - H * 0.9, H)], fill=22)
    img = Image.composite(Image.new('RGB', (W, H), (120, 95, 30)), img, zrake.filter(ImageFilter.GaussianBlur(20))).convert('RGBA')
    rnd, snijeg = random.Random(3), Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(snijeg)
    for _ in range(int(W * H / 4200)):
        x, y, s = rnd.uniform(0, W), rnd.uniform(0, H), rnd.choice([1, 1, 1.5, 2, 2.5, 3.5])
        d.ellipse((x - s, y - s, x + s, y + s), fill=(255, 255, 255, rnd.randint(40, 140)))
    img.alpha_composite(snijeg.filter(ImageFilter.GaussianBlur(1.2)))
    vinjeta = Image.radial_gradient('L').resize((W, H)).point(lambda p: int(p * 0.5))
    img = Image.composite(Image.new('RGBA', (W, H), (0, 0, 0, 255)), img, vinjeta)
    d = ImageDraw.Draw(img)
    d.rectangle((0, H - TRAKA, W, H), fill=(6, 6, 6))
    d.rectangle((0, H - TRAKA - 5, W, H - TRAKA), fill=ZLATNA)
    return img


def podloga():
    """Pozadina s trakom, bez ijednog teksta i loga (test zone uspoređuje s njom)."""
    return _podloga().copy()


def _zlatni_tekst(tekst, font, kos=0.12, rub=30):
    l, t, r, b = font.getbbox(tekst)
    w, h = r - l + rub * 2 + int((b - t) * kos) + 20, b - t + rub * 2
    m = Image.new('L', (w, h), 0)
    ImageDraw.Draw(m).text((rub - l, rub - t), tekst, font=font, fill=255)
    sloj = Image.composite(Image.new('RGB', (w, h), ZLATNA_T), Image.new('RGB', (w, h), ZLATNA_S),
                           Image.linear_gradient('L').resize((w, h))).convert('RGBA')
    sloj.putalpha(m)
    sjena = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    sjena.putalpha(m.filter(ImageFilter.GaussianBlur(10)).point(lambda v: int(v * .8)))
    out = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    out.alpha_composite(sjena, (6, 8))
    out.alpha_composite(sloj)
    out = out.transform(out.size, Image.AFFINE, (1, kos, -kos * h * .5, 0, 1, 0), Image.BICUBIC)
    return out.crop(out.getbbox())


def _sirina(tekst, font, razmak):
    return sum(font.getlength(c) for c in tekst) + razmak * (len(tekst) - 1)


def _razmaknuto(d, x, y, tekst, font, boja, razmak):
    for c in tekst:
        d.text((x, y), c, font=font, fill=boja)
        x += font.getlength(c) + razmak


def _stane(im, w):
    im = im.crop(im.getchannel('A').getbbox())
    f = w / max(im.size)
    return im.resize((round(im.size[0] * f), round(im.size[1] * f)), Image.LANCZOS)


def slika(start, kraj, fontovi, logoi, zona=(0, 840, 640, 1080)):
    """start, kraj: datetime u lokalnom vremenu. fontovi: mapa s Anton i BarlowCondensed, logoi: mapa s dobermann.png i legacy.png."""
    anton = os.path.join(fontovi, 'Anton-Regular.ttf')
    barlow = os.path.join(fontovi, 'BarlowCondensed-SemiBold.ttf')
    img = podloga()
    d = ImageDraw.Draw(img)

    logo = _stane(Image.open(os.path.join(logoi, 'dobermann.png')).convert('RGBA'), 420)
    xy, p = (W // 2 - logo.size[0] // 2, 70), 150
    a = Image.new('L', (logo.size[0] + 2 * p, logo.size[1] + 2 * p), 0)
    a.paste(logo.getchannel('A'), (p, p))
    sjaj = Image.new('RGBA', a.size, ZLATNA + (0,))
    sjaj.putalpha(a.filter(ImageFilter.GaussianBlur(50)).point(lambda v: int(v * 0.5)))
    img.alpha_composite(sjaj, (xy[0] - p, xy[1] - p))
    img.alpha_composite(logo, xy)

    f = ImageFont.truetype(barlow, 64)
    _razmaknuto(d, W / 2 - _sirina('ZIMSKA LIGA DOBERMANN', f, 14) / 2, 540, 'ZIMSKA LIGA DOBERMANN', f, (230, 230, 230), 14)
    t = _zlatni_tekst('CIJELI PRIJENOS', ImageFont.truetype(anton, 160))
    img.alpha_composite(t, (W // 2 - t.size[0] // 2, 620))

    # Legacy znak desno u traci
    sy = H - TRAKA / 2
    znak = _stane(Image.open(os.path.join(logoi, 'legacy.png')).convert('RGBA'), 62)
    img.alpha_composite(znak, (W - 390, int(sy - znak.size[1] / 2)))
    f = ImageFont.truetype(barlow, 30)
    _razmaknuto(d, W - 185 - _sirina('LEGACY SPORTS', f, 5) / 2, sy - 17, 'LEGACY SPORTS', f, ZLATNA, 5)

    # dan, datum i sati: između zone datuma i Legacy znaka, font se smanjuje dok ne stane
    tekst = f"{DANI[start.weekday()]} {start.day}.{start.month}.{start.year}.   •   {start:%H:%M}–{kraj:%H:%M}"
    x0, x1, vel = zona[2] + 40, W - 390 - 40, 50
    while _sirina(tekst, ImageFont.truetype(barlow, vel), 6) > x1 - x0:
        vel -= 2
    f = ImageFont.truetype(barlow, vel)
    _razmaknuto(d, x0 + (x1 - x0 - _sirina(tekst, f, 6)) / 2, sy - vel * 0.58, tekst, f, (240, 240, 240), 6)
    return img.convert('RGB')


def spremi(img, put):
    os.makedirs(os.path.dirname(put), exist_ok=True)
    img.save(put, quality=88, optimize=True, progressive=True)
    if os.path.getsize(put) >= 1_000_000:
        raise RuntimeError(f'{put}: slika ima 1 MB ili više')
    return put
