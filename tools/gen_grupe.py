from PIL import Image, ImageDraw, ImageFont, ImageFilter
import random, math

F = ''
ANTON = F + 'Anton-Regular.ttf'
BAR = F + 'BarlowCondensed-SemiBold.ttf'
GOLD = (211, 172, 54)
GOLD_L = (245, 214, 120)
GOLD_D = (150, 112, 30)

logo = Image.open('dob_logo.png').convert('RGBA'); logo = logo.crop(logo.getchannel('A').getbbox())
smart = Image.open('smart.png').convert('RGBA'); smart = smart.crop(smart.getchannel('A').getbbox())
ls = Image.open('legacy.png').convert('RGBA'); ls = ls.crop(ls.getchannel('A').getbbox())


def fit(im, w, h=None):
    h = h or w; im = im.copy(); im.thumbnail((w, h), Image.LANCZOS); return im


def background(W, H, glow_xy, seed=3):
    img = Image.new('RGB', (W, H), (8, 8, 8))
    # zlatni sjaj
    g = Image.new('L', (W, H), 0); d = ImageDraw.Draw(g)
    cx, cy = glow_xy; r = int(H * 0.9)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=120)
    g = g.filter(ImageFilter.GaussianBlur(H * 0.45))
    img = Image.composite(Image.new('RGB', (W, H), (70, 52, 12)), img, g)
    # dijagonalni snopovi svjetla
    beams = Image.new('L', (W, H), 0); d = ImageDraw.Draw(beams)
    for x0, wdt in [(W * 0.30, 70), (W * 0.42, 30), (W * 0.62, 50)]:
        d.polygon([(x0, 0), (x0 + wdt, 0), (x0 + wdt - H * 0.9, H), (x0 - H * 0.9, H)], fill=26)
    beams = beams.filter(ImageFilter.GaussianBlur(18))
    img = Image.composite(Image.new('RGB', (W, H), (120, 95, 30)), img, beams)
    # mreža gola (lijevo, blago)
    net = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(net)
    for i in range(0, int(W * 0.22), 18):
        d.line([(i, 0), (i + 40, H)], fill=(255, 255, 255, 14))
    for j in range(0, H, 18):
        d.line([(0, j), (W * 0.22, j + 10)], fill=(255, 255, 255, 14))
    mask = Image.linear_gradient('L').rotate(90).resize((W, H))  # fade udesno
    net.putalpha(Image.composite(net.getchannel('A'), Image.new('L', (W, H), 0), mask.point(lambda v: 255 - v)))
    img = img.convert('RGBA'); img.alpha_composite(net)
    # snijeg
    rnd = random.Random(seed); sn = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(sn)
    for _ in range(int(W * H / 3500)):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H); s = rnd.choice([1, 1, 1.5, 2, 2.5, 3.5])
        d.ellipse((x - s, y - s, x + s, y + s), fill=(255, 255, 255, rnd.randint(40, 150)))
    sn2 = sn.filter(ImageFilter.GaussianBlur(1.2))
    img.alpha_composite(sn2)
    # vinjeta
    v = Image.new('L', (W, H), 0); ImageDraw.Draw(v).rectangle((0, 0, W, H), fill=0)
    vg = Image.radial_gradient('L').resize((W, H))
    img = Image.composite(Image.new('RGBA', (W, H), (0, 0, 0, 255)), img, vg.point(lambda p: int(p * 0.55)))
    return img


def gold_text(text, font_path, size, skew=0.0, pad=30):
    f = ImageFont.truetype(font_path, size); l, t, r, b = f.getbbox(text)
    W, H = r - l + pad * 2 + int((b - t) * abs(skew)) + 20, b - t + pad * 2
    m = Image.new('L', (W, H), 0); ImageDraw.Draw(m).text((pad - l, pad - t), text, font=f, fill=255)
    grad = Image.linear_gradient('L').resize((W, H))
    col = Image.composite(Image.new('RGB', (W, H), GOLD_D), Image.new('RGB', (W, H), GOLD_L), grad)
    lay = col.convert('RGBA'); lay.putalpha(m)
    sh = Image.new('RGBA', (W, H), (0, 0, 0, 0)); sh.putalpha(m.filter(ImageFilter.GaussianBlur(10)).point(lambda v: int(v * 0.8)))
    out = Image.new('RGBA', (W, H), (0, 0, 0, 0)); out.alpha_composite(sh, (6, 8)); out.alpha_composite(lay)
    if skew:
        out = out.transform(out.size, Image.AFFINE, (1, skew, -skew * H * 0.5, 0, 1, 0), Image.BICUBIC)
    return out.crop(out.getbbox())


def spaced(d, cx, y, text, font, fill, sp, center=True):
    ws = [font.getlength(c) for c in text]; tot = sum(ws) + sp * (len(text) - 1)
    x = cx - tot / 2 if center else cx
    for c, w in zip(text, ws): d.text((x, y), c, font=font, fill=fill); x += w + sp
    return tot


def glow_paste(img, im, xy, radius=30, strength=0.5):
    p = radius * 3; a = Image.new('L', (im.size[0] + 2 * p, im.size[1] + 2 * p), 0)
    a.paste(im.getchannel('A'), (p, p)); a = a.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: int(v * strength))
    g = Image.new('RGBA', a.size, GOLD + (0,)); g.putalpha(a); img.alpha_composite(g, (xy[0] - p, xy[1] - p)); img.alpha_composite(im, xy)


def bar(img, h, fs, cx=None):
    W, H = img.size; d = ImageDraw.Draw(img)
    d.rectangle((0, H - h, W, H), fill=(6, 6, 6)); d.rectangle((0, H - h - 4, W, H - h), fill=GOLD)
    f = ImageFont.truetype(BAR, fs)
    spaced(d, cx or W / 2, H - h / 2 - fs * 0.62, 'UŽIVO   •   SNIMKE UTAKMICA   •   SAŽECI', f, (235, 235, 235), 6)



GRUPE = ['2017 B1','2017 B2','2018 A','2018 B1','2018 B2','2018 B3','2019 A','2019 B1','2019 B2','2020 A','2020 B']

def web(g, seed):
    god, sk = g.split()
    W, H = 1900, 475
    img = background(W, H, (300, 200), seed)
    L = fit(logo, 300, 300); glow_paste(img, L, (150, 195 - L.size[1] // 2 - 10), 40, 0.45)
    d = ImageDraw.Draw(img)
    d.line([(520, 70), (520, 330)], fill=GOLD, width=2)
    spaced(d, 575, 52, 'ZIMSKA LIGA DOBERMANN', ImageFont.truetype(BAR, 50), (225, 225, 225), 12, center=False)
    t = gold_text('GODIŠTE ' + god, ANTON, 158, skew=0.12); img.alpha_composite(t, (560, 104))
    f2 = ImageFont.truetype(BAR, 40); w = spaced(d, 578, 318, '2026/2027', f2, GOLD, 10, center=False)
    bx = 578 + w + 40; fb = ImageFont.truetype(BAR, 34); tw = spaced(d, -9999, 0, 'SKUPINA ' + sk, fb, (0,0,0), 5, center=False)
    d.rounded_rectangle((bx, 312, bx + tw + 60, 368), 8, outline=GOLD, width=2)
    spaced(d, bx + 30, 318, 'SKUPINA ' + sk, fb, (240, 240, 240), 5, center=False)
    LS = fit(ls, 86); img.alpha_composite(LS, (1700 - LS.size[0] // 2, 40))
    spaced(d, 1700, 138, 'LEGACY SPORTS', ImageFont.truetype(BAR, 28), GOLD, 7)
    d.line([(1580, 196), (1820, 196)], fill=(70, 70, 70), width=1)
    spaced(d, 1700, 212, 'POWERED BY', ImageFont.truetype(BAR, 20), (150, 150, 150), 6)
    S = fit(smart, 200, 90); img.alpha_composite(S, (1700 - S.size[0] // 2, 250))
    bar(img, 70, 34)
    return img.convert('RGB')

def mob(g, seed):
    god, sk = g.split()
    W, H = 1440, 720
    img = background(W, H, (720, 230), seed)
    L = fit(logo, 210, 210); glow_paste(img, L, (720 - L.size[0] // 2, 26), 40, 0.45)
    d = ImageDraw.Draw(img)
    spaced(d, 720, 252, 'ZIMSKA LIGA DOBERMANN', ImageFont.truetype(BAR, 44), (225, 225, 225), 11)
    t = gold_text('GODIŠTE ' + god, ANTON, 150, skew=0.12); img.alpha_composite(t, (720 - t.size[0] // 2, 300))
    fb = ImageFont.truetype(BAR, 40); txt = '2026/2027   •   SKUPINA ' + sk
    spaced(d, 720, 512, txt, fb, GOLD, 6)
    LS = fit(ls, 40); img.alpha_composite(LS, (470, 592))
    spaced(d, 520, 598, 'LEGACY SPORTS', ImageFont.truetype(BAR, 26), GOLD, 6, center=False)
    spaced(d, 845, 600, 'POWERED BY', ImageFont.truetype(BAR, 18), (150, 150, 150), 5, center=False)
    S = fit(smart, 110, 50); img.alpha_composite(S, (980, 588))
    bar(img, 64, 34)
    return img.convert('RGB')

import os
os.makedirs('out', exist_ok=True)
for i, g in enumerate(GRUPE):
    n = g.replace(' ', '_')
    web(g, 3 + i).save(f'out/web_{n}.jpg', quality=90)
    mob(g, 7 + i).save(f'out/mob_{n}.jpg', quality=90)
print('ok')
