"""Thumbnail utakmice za Legacy Sports: grb vs grb, iza osjencano ime kategorije.
Samo crta sliku. Slanje u Pixellot radi thumb_robot.py."""
import re, io, os, colorsys, datetime as dt, zoneinfo, urllib.request, hashlib
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.environ.get('THUMB_FONTS', os.path.join(HERE, 'assets') + '/')
ANTON, BAR, BARB = FONTS + 'Anton-Regular.ttf', FONTS + 'BarlowCondensed-SemiBold.ttf', FONTS + 'BarlowCondensed-Bold.ttf'
LEG = os.environ.get('THUMB_LEGACY', os.path.join(HERE, 'assets', 'legacy.png'))
GHOST = {'2. NL KADETI I JUNIORI': '2. NL|KADETI I JUNIORI', 'MEĐUNARODNI MEMORIJALNI TURNIR ĆIRO BLAŽEVIĆ': 'MEMORIJAL|ĆIRO BLAŽEVIĆ'}
GOLD, GOLD_L, GOLD_D = (211, 172, 54), (245, 214, 120), (150, 112, 30)
W, H = 1920, 1080
TZ = zoneinfo.ZoneInfo('Europe/Zagreb')
DANI = ['PONEDJELJAK', 'UTORAK', 'SRIJEDA', 'ČETVRTAK', 'PETAK', 'SUBOTA', 'NEDJELJA']
CACHE = os.environ.get('THUMB_CACHE', '/tmp/thumb_cache/')
os.makedirs(CACHE, exist_ok=True)


def clean(s):
    return re.sub(r'\s+', ' ', (s or '').replace('"', '').replace('“', '').replace('”', '')).strip().upper()


def font(path, size):
    return ImageFont.truetype(path, size)


def load_logo(src):
    if not src:
        return None
    if src.startswith('http'):
        p = CACHE + hashlib.md5(src.encode()).hexdigest() + '.png'
        if not os.path.exists(p):
            req = urllib.request.Request(src, headers={'User-Agent': 'Mozilla/5.0'})
            data = urllib.request.urlopen(req, timeout=30).read()
            Image.open(io.BytesIO(data)).convert('RGBA').save(p)
        src = p
    im = strip_bg(Image.open(src).convert('RGBA'))
    bb = im.getchannel('A').getbbox()
    return im.crop(bb) if bb else im


def safe_logo(src):
    try:
        return load_logo(src)
    except Exception as x:
        print('grb nije dostupan, idu inicijali:', src, x)
        return None


def strip_bg(im):
    """Makne jednoliku pozadinu (bijeli/plavi kvadrat iza grba) flood fillom od rubova."""
    w, h = im.size
    cs = [im.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    if min(c[3] for c in cs) < 250:
        return im
    ref = cs[0]
    if max(sum(abs(c[i] - ref[i]) for i in range(3)) for c in cs) > 60:
        return im
    rgb = im.convert('RGB')
    mark = (255, 0, 255)
    for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        ImageDraw.floodfill(rgb, p, mark, thresh=48)
    m = Image.eval(rgb.convert('RGB'), lambda v: v)
    mask = Image.new('L', (w, h), 255)
    px, mp = rgb.load(), mask.load()
    for y in range(h):
        for x in range(w):
            if px[x, y] == mark:
                mp[x, y] = 0
    mask = mask.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1))
    out = im.copy()
    out.putalpha(Image.composite(im.getchannel('A'), Image.new('L', (w, h), 0), mask))
    return out


def fit(im, w, h):
    f = min(w / im.size[0], h / im.size[1])
    return im.resize((max(1, round(im.size[0] * f)), max(1, round(im.size[1] * f))), Image.LANCZOS)


def dominant(im):
    sm = im.resize((48, 48))
    best, score = (40, 60, 120), 0
    acc = {}
    for r, g, b, a in sm.getdata():
        if a < 200:
            continue
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s < 0.35 or v < 0.25:
            continue
        k = (r // 32, g // 32, b // 32)
        acc[k] = acc.get(k, 0) + 1
    if acc:
        k = max(acc, key=acc.get)
        best = tuple(min(255, c * 32 + 16) for c in k)
    return best


def initials_crest(name):
    s = 600
    im = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon([(60, 40), (540, 40), (540, 300), (300, 570), (60, 300)], fill=(22, 28, 48), outline=GOLD, width=14)
    words = [w for w in clean(name).replace('(', '').replace(')', '').split() if w not in ('NK', 'HNK', 'GNK', 'ŽNK', 'HŠK', 'FK', 'MŠN')]
    words = [w for w in words if not w.isdigit()] or ['?']
    t = ''.join(w[0] for w in words[:2])
    d.text((300, 255), t, font=font(ANTON, 230), fill=GOLD_L, anchor='mm')
    return im


def spaced(d, cx, y, text, f, fill, sp):
    ws = [f.getlength(c) for c in text]
    tot = sum(ws) + sp * (len(text) - 1)
    x = cx - tot / 2
    for c, w in zip(text, ws):
        d.text((x, y), c, font=f, fill=fill)
        x += w + sp
    return tot


def gold_text(text, size, skew=0.1, pad=30):
    f = font(ANTON, size)
    l, t, r, b = f.getbbox(text)
    w, h = r - l + pad * 2 + int((b - t) * abs(skew)) + 20, b - t + pad * 2
    m = Image.new('L', (w, h), 0)
    ImageDraw.Draw(m).text((pad - l, pad - t), text, font=f, fill=255)
    col = Image.composite(Image.new('RGB', (w, h), GOLD_D), Image.new('RGB', (w, h), GOLD_L), Image.linear_gradient('L').resize((w, h)))
    lay = col.convert('RGBA')
    lay.putalpha(m)
    sh = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    sh.putalpha(m.filter(ImageFilter.GaussianBlur(10)).point(lambda v: int(v * .8)))
    out = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    out.alpha_composite(sh, (6, 8))
    out.alpha_composite(lay)
    out = out.transform(out.size, Image.AFFINE, (1, skew, -skew * h * .5, 0, 1, 0), Image.BICUBIC)
    return out.crop(out.getbbox())


def glow_paste(img, im, xy, color, radius=45, strength=0.55):
    p = radius * 3
    a = Image.new('L', (im.size[0] + 2 * p, im.size[1] + 2 * p), 0)
    a.paste(im.getchannel('A'), (p, p))
    a = a.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: int(v * strength))
    g = Image.new('RGBA', a.size, color + (0,))
    g.putalpha(a)
    img.alpha_composite(g, (xy[0] - p, xy[1] - p))
    img.alpha_composite(im, xy)


def wrap2(text, f, maxw):
    """Najvise 2 reda, prijelom gdje su redovi najujednaceniji."""
    if '|' in text:
        return [t.strip() for t in text.split('|')]
    words = text.split()
    if f.getlength(text) <= maxw or len(words) == 1:
        return [text]
    best = None
    for i in range(1, len(words)):
        a, b = ' '.join(words[:i]), ' '.join(words[i:])
        m = max(f.getlength(a), f.getlength(b))
        if best is None or m < best[0]:
            best = (m, [a, b])
    return best[1]


def ghost_layer(text):
    """Veliko osjencano ime kategorije iza grbova."""
    lay = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(lay)
    size = 420
    while True:
        f = font(ANTON, size)
        lines = wrap2(text, f, W - 140)
        lh = f.getbbox('ĐŠ')[3] - f.getbbox('ĐŠ')[1]
        tot = lh * len(lines) + 30 * (len(lines) - 1)
        if max(f.getlength(l) for l in lines) <= W - 140 and tot <= H - 330:
            break
        size -= 10
    y = (H - tot) // 2 - 10
    for l in lines:
        top = f.getbbox(l)[1]
        d.text((W // 2, y - top), l, font=f, fill=255, anchor='ma')
        y += lh + 30
    lay = lay.transform(lay.size, Image.AFFINE, (1, 0.12, -0.12 * H * .5, 0, 1, 0), Image.BICUBIC)
    return lay


def background(cat_text, c1, c2):
    img = Image.new('RGB', (W, H))
    top, bot = (14, 24, 52), (3, 5, 12)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    img = img.convert('RGBA')
    # boje klubova lijevo i desno
    for cx, col in ((W * 0.2, c1), (W * 0.8, c2)):
        m = Image.new('L', (W, H), 0)
        r = 520
        ImageDraw.Draw(m).ellipse((cx - r, H * .48 - r, cx + r, H * .48 + r), fill=120)
        m = m.filter(ImageFilter.GaussianBlur(220))
        img = Image.composite(Image.new('RGBA', (W, H), col + (255,)), img, m)
    # osjencana kategorija: tamna sjena + svijetli rub, blago zamuceno
    g = ghost_layer(cat_text)
    fill = g.filter(ImageFilter.GaussianBlur(3)).point(lambda v: int(v * 0.16))
    img = Image.composite(Image.new('RGBA', (W, H), (235, 225, 190, 255)), img, fill)
    edge = g.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.GaussianBlur(1.5)).point(lambda v: int(min(255, v * 1.2) * 0.35))
    img = Image.composite(Image.new('RGBA', (W, H), GOLD + (255,)), img, edge)
    # vinjeta
    vg = Image.radial_gradient('L').resize((W, H)).point(lambda p: int(p * 0.55))
    img = Image.composite(Image.new('RGBA', (W, H), (0, 0, 0, 255)), img, vg)
    d = ImageDraw.Draw(img)
    for off, wd in ((0, 14), (40, 5)):
        d.line([(-60 + off, 240), (240 + off, -60)], fill=GOLD, width=wd)
        d.line([(W - 240 - off, H + 60), (W + 60 - off, H - 240)], fill=GOLD, width=wd)
    return img


def name_text(d, cx, y, name, maxw=640):
    size = 72
    f = font(ANTON, size)
    while f.getlength(name) > maxw and size > 40:
        size -= 3
        f = font(ANTON, size)
    d.text((cx + 3, y + 4), name, font=f, fill=(0, 0, 0), anchor='mm')
    d.text((cx, y), name, font=f, fill=(245, 245, 245), anchor='mm')


def make(ev, out):
    """ev: main, sub (ili ''), team1, team2, logo1, logo2 (url/putanja/None), start (datetime)"""
    main = clean(ev['main'])
    label = clean(ev.get('label', ''))
    t1, t2 = clean(ev['team1']), clean(ev['team2'])
    L1 = safe_logo(ev.get('logo1')) or initials_crest(t1)
    L2 = safe_logo(ev.get('logo2')) or initials_crest(t2)
    c1, c2 = dominant(L1), dominant(L2)
    img = background(ev.get('ghost') or GHOST.get(main, main), c1, c2)
    d = ImageDraw.Draw(img)
    # vrh: puno ime kategorije + generacija
    spaced(d, W // 2, 62, main, font(BAR, 48), (235, 235, 235), 10)
    if label:
        f = font(BARB, 46)
        tw = spaced(d, -9999, 0, label, f, (0, 0, 0), 5)
        d.rounded_rectangle((W / 2 - tw / 2 - 40, 136, W / 2 + tw / 2 + 40, 204), 34, fill=GOLD)
        spaced(d, W // 2, 141, label, f, (10, 18, 40), 5)
    # grbovi
    cy, cs = 520, 440
    for L, cx, col in ((L1, 470, c1), (L2, W - 470, c2)):
        C = fit(L, cs, cs)
        glow_paste(img, C, (cx - C.size[0] // 2, cy - C.size[1] // 2), col)
    v = gold_text('VS', 190)
    img.alpha_composite(v, (W // 2 - v.size[0] // 2, cy - v.size[1] // 2))
    d = ImageDraw.Draw(img)
    name_text(d, 470, cy + cs // 2 + 75, t1)
    name_text(d, W - 470, cy + cs // 2 + 75, t2)
    # dno
    s = ev['start'].astimezone(TZ)
    txt = f"{DANI[s.weekday()]}  ·  {s.day}.{s.month}.{s.year}."
    spaced(d, W // 2, H - 96, txt, font(BARB, 50), (220, 196, 130), 8)
    leg = load_logo(LEG)
    LS = fit(leg, 110, 110)
    img.alpha_composite(LS, (W - LS.size[0] - 54, H - LS.size[1] - 46))
    im = img.convert('RGB')
    q = 90
    while True:
        im.save(out, quality=q, optimize=True, progressive=True)
        if os.path.getsize(out) < 900_000 or q < 60:
            break
        q -= 5
    return out
