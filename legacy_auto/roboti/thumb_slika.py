"""Thumbnail utakmice: grb vs grb, iza osjenčano ime kategorije, mali logo kategorije uz naziv na vrhu.
Samo crta sliku (preneseno iz tools/thumb_auto/gen_match_thumb.py). Slanje u Pixellot radi thumbs.py."""
import colorsys, functools, hashlib, io, os, re, tempfile, urllib.request, zoneinfo

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .. import postavke

GHOST = {'2. NL KADETI I JUNIORI': '2. NL|KADETI I JUNIORI', 'MEĐUNARODNI MEMORIJALNI TURNIR ĆIRO BLAŽEVIĆ': 'MEMORIJAL|ĆIRO BLAŽEVIĆ'}
GOLD, GOLD_L, GOLD_D = (211, 172, 54), (245, 214, 120), (150, 112, 30)
W, H = 1920, 1080
GRB = 440                       # veličina grba ekipe; logo kategorije nikad nije veći
ZONA = [0, 840, 640, 1080]      # Pixellot preko kartice lijepi datum; zadano ako ga nema u postavkama
TZ = zoneinfo.ZoneInfo('Europe/Zagreb')
DANI = ['PONEDJELJAK', 'UTORAK', 'SRIJEDA', 'ČETVRTAK', 'PETAK', 'SUBOTA', 'NEDJELJA']
CACHE = os.path.join(tempfile.gettempdir(), 'legacy_thumb_cache')
ASSETS = postavke.put('tools/thumb_auto/assets')


def clean(s):
    return re.sub(r'\s+', ' ', (s or '').replace('"', '').replace('“', '').replace('”', '')).strip().upper()


@functools.lru_cache(maxsize=None)
def _font(put, size):
    return ImageFont.truetype(put, size)


def font(ime, size):
    return _font(os.path.join(ASSETS, ime + '.ttf'), size)


def anton(size):
    return font('Anton-Regular', size)


def load_logo(src):
    if not src:
        return None
    if src.startswith('http'):
        os.makedirs(CACHE, exist_ok=True)
        p = os.path.join(CACHE, hashlib.md5(src.encode()).hexdigest() + '.png')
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
        print('slika nije dostupna, ide bez nje:', src, x)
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
    best, acc = (40, 60, 120), {}
    for r, g, b, a in im.resize((48, 48)).getdata():
        if a < 200:
            continue
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s < 0.35 or v < 0.25:
            continue
        k = (r // 32, g // 32, b // 32)
        acc[k] = acc.get(k, 0) + 1
    if acc:
        best = tuple(min(255, c * 32 + 16) for c in max(acc, key=acc.get))
    return best


def initials_crest(name):
    s = 600
    im = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon([(60, 40), (540, 40), (540, 300), (300, 570), (60, 300)], fill=(22, 28, 48), outline=GOLD, width=14)
    words = [w for w in clean(name).replace('(', '').replace(')', '').split() if w not in ('NK', 'HNK', 'GNK', 'ŽNK', 'HŠK', 'FK', 'MŠN')]
    words = [w for w in words if not w.isdigit()] or ['?']
    d.text((300, 255), ''.join(w[0] for w in words[:2]), font=anton(230), fill=GOLD_L, anchor='mm')
    return im


def spaced_w(text, f, sp):
    return sum(f.getlength(c) for c in text) + sp * (len(text) - 1)


def spaced(d, cx, y, text, f, fill, sp):
    """Tekst s razmakom među slovima, centriran na cx. Vrati okvir (x0, y0, x1, y1)."""
    x = x0 = cx - spaced_w(text, f, sp) / 2
    for c in text:
        d.text((x, y), c, font=f, fill=fill)
        x += f.getlength(c) + sp
    b = f.getbbox(text)
    return (round(x0), y + b[1], round(x - sp), y + b[3])


def gold_text(text, size, skew=0.1, pad=30):
    f = anton(size)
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
    """Najviše 2 reda, prijelom gdje su redovi najujednačeniji."""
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
    """Veliko osjenčano ime kategorije iza grbova."""
    lay = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(lay)
    size = 420
    while True:
        f = anton(size)
        lines = wrap2(text, f, W - 140)
        lh = f.getbbox('ĐŠ')[3] - f.getbbox('ĐŠ')[1]
        tot = lh * len(lines) + 30 * (len(lines) - 1)
        if (max(f.getlength(l) for l in lines) <= W - 140 and tot <= H - 330) or size <= 40:
            break
        size -= 10
    y = (H - tot) // 2 - 10
    for l in lines:
        d.text((W // 2, y - f.getbbox(l)[1]), l, font=f, fill=255, anchor='ma')
        y += lh + 30
    return lay.transform(lay.size, Image.AFFINE, (1, 0.12, -0.12 * H * .5, 0, 1, 0), Image.BICUBIC)


def background(cat_text, c1, c2, logo=None, logo_xy=None):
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
    # osjenčana kategorija: tamna sjena + svijetli rub, blago zamućeno
    g = ghost_layer(cat_text)
    fill = g.filter(ImageFilter.GaussianBlur(3)).point(lambda v: int(v * 0.16))
    img = Image.composite(Image.new('RGBA', (W, H), (235, 225, 190, 255)), img, fill)
    edge = g.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.GaussianBlur(1.5)).point(lambda v: int(min(255, v * 1.2) * 0.35))
    img = Image.composite(Image.new('RGBA', (W, H), GOLD + (255,)), img, edge)
    if logo:  # ispod vinjete, da ostane dio pozadine
        img.alpha_composite(logo, logo_xy)
    # vinjeta
    vg = Image.radial_gradient('L').resize((W, H)).point(lambda p: int(p * 0.55))
    img = Image.composite(Image.new('RGBA', (W, H), (0, 0, 0, 255)), img, vg)
    d = ImageDraw.Draw(img)
    for off, wd in ((0, 14), (40, 5)):
        d.line([(-60 + off, 240), (240 + off, -60)], fill=GOLD, width=wd)
        d.line([(W - 240 - off, H + 60), (W + 60 - off, H - 240)], fill=GOLD, width=wd)
    return img


def name_font(name, maxw=640):
    size = 72
    while anton(size).getlength(name) > maxw and size > 40:
        size -= 3
    return anton(size)


def name_text(d, cx, y, name, f):
    """Ime ekipe sa sjenom. Vrati okvir zajedno sa sjenom."""
    d.text((cx + 3, y + 4), name, font=f, fill=(0, 0, 0), anchor='mm')
    d.text((cx, y), name, font=f, fill=(245, 245, 245), anchor='mm')
    b = d.textbbox((cx, y), name, font=f, anchor='mm')
    return (b[0], b[1], b[2] + 3, b[3] + 4)


def sijece(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def u_zoni(granice, zona=ZONA):
    """Imena bitnih elemenata koji ulaze u zonu Pixellot datuma. Logo kategorije je pozadina, ne gleda se."""
    return [k for k, b in granice.items() if k != 'logo_kategorije' and sijece(b, zona)]


def slozi(ev, cfg=None):
    """ev: main, label, team1, team2, logo1, logo2, logo_kategorije (url/putanja/None), start (datetime).
    Vrati (slika RGB, granice): granice su okviri bitnih elemenata {ime: (x0, y0, x1, y1)}."""
    global ASSETS
    cfg = cfg or {}
    c = cfg.get('thumbs') or {}
    zona = cfg.get('zona_datuma') or ZONA
    ASSETS = postavke.put(c.get('assets', 'tools/thumb_auto/assets'))
    main = clean(ev['main'])
    label = clean(ev.get('label', ''))
    t1, t2 = clean(ev['team1']), clean(ev['team2'])
    L1 = safe_logo(ev.get('logo1')) or initials_crest(t1)
    L2 = safe_logo(ev.get('logo2')) or initials_crest(t2)
    c1, c2 = dominant(L1), dominant(L2)
    g = {}
    cy = 520
    # logo kategorije: mala značka lijevo uz naziv kategorije na vrhu (polozaj "naslov", zadano)
    # ili stari način, proziran na sredini iza VS (polozaj "sredina")
    lk = c.get('logo_kategorije') or {}
    K = safe_logo(ev.get('logo_kategorije')) if lk.get('ukljucen', True) else None
    sredina = lk.get('polozaj', 'naslov') == 'sredina'
    kxy = None
    if K:
        v = min(int(lk.get('velicina', 300 if sredina else 76)), GRB)
        K = fit(K, v, v)
        alfa = float(lk.get('prozirnost', 0.22 if sredina else 1.0))
        if alfa < 1:
            K.putalpha(K.getchannel('A').point(lambda a: int(a * alfa)))
    fn = font('BarlowCondensed-SemiBold', 48)
    tw, gap = spaced_w(main, fn, 10), 24
    tcx = W // 2
    if K and sredina:
        kxy = (W // 2 - K.size[0] // 2, cy - K.size[1] // 2)
    elif K:
        tcx = round(W / 2 + (K.size[0] + gap) / 2)
        tb = fn.getbbox(main)
        kxy = (round(tcx - tw / 2 - gap - K.size[0]), 62 + (tb[1] + tb[3]) // 2 - K.size[1] // 2)
    if K:
        g['logo_kategorije'] = kxy + (kxy[0] + K.size[0], kxy[1] + K.size[1])
    img = background(ev.get('ghost') or GHOST.get(main, main), c1, c2, K if sredina else None, kxy)
    if K and not sredina:
        img.alpha_composite(K, kxy)
    d = ImageDraw.Draw(img)
    # vrh: puno ime kategorije + generacija
    spaced(d, tcx, 62, main, fn, (235, 235, 235), 10)
    if label:
        f = font('BarlowCondensed-Bold', 46)
        tw = spaced_w(label, f, 5)
        g['oznaka'] = (round(W / 2 - tw / 2 - 40), 136, round(W / 2 + tw / 2 + 40), 204)
        d.rounded_rectangle(g['oznaka'], 34, fill=GOLD)
        spaced(d, W // 2, 141, label, f, (10, 18, 40), 5)
    # grbovi
    for k, L, cx, col in (('grb1', L1, 470, c1), ('grb2', L2, W - 470, c2)):
        C = fit(L, GRB, GRB)
        xy = (cx - C.size[0] // 2, cy - C.size[1] // 2)
        glow_paste(img, C, xy, col)
        g[k] = xy + (xy[0] + C.size[0], xy[1] + C.size[1])
    v = gold_text('VS', 190)
    img.alpha_composite(v, (W // 2 - v.size[0] // 2, cy - v.size[1] // 2))
    d = ImageDraw.Draw(img)
    # imena: ime domaćina mora ostati iznad zone datuma, pa se oba dižu koliko treba
    f1, f2 = name_font(t1), name_font(t2)
    y = cy + GRB // 2 + 75
    y -= max(0, d.textbbox((470, y), t1, font=f1, anchor='mm')[3] + 4 - (zona[1] - 3))
    g['ime1'] = name_text(d, 470, y, t1, f1)
    g['ime2'] = name_text(d, W - 470, y, t2, f2)
    # dno: datum centriran, a kad bi ušao u zonu, pomakne se udesno od nje
    s = ev['start'].astimezone(TZ)
    txt = f"{DANI[s.weekday()]}  ·  {s.day}.{s.month}.{s.year}."
    f = font('BarlowCondensed-Bold', 50)
    g['datum'] = spaced(d, max(W // 2, zona[2] + 20 + spaced_w(txt, f, 8) / 2), H - 96, txt, f, (220, 196, 130), 8)
    LS = fit(load_logo(os.path.join(ASSETS, 'legacy.png')), 110, 110)
    img.alpha_composite(LS, (W - LS.size[0] - 54, H - LS.size[1] - 46))
    return img.convert('RGB'), g


def napravi(ev, out, cfg=None):
    """Nacrta i spremi JPG ispod 1 MB. Vrati granice bitnih elemenata (vidi slozi)."""
    im, g = slozi(ev, cfg)
    q = 90
    while True:
        im.save(out, quality=q, optimize=True, progressive=True)
        if os.path.getsize(out) < 900_000 or q < 60:
            break
        q -= 5
    return g


def pregled(putovi, out, zona=ZONA, cols=4, w=480):
    """Contact sheet sa zonom datuma u crvenom okviru (okvir je samo ovdje, ne na pravoj slici)."""
    if not putovi:
        return
    h = w * H // W
    sheet = Image.new('RGB', (cols * w, (len(putovi) + cols - 1) // cols * h), (15, 15, 15))
    d = ImageDraw.Draw(sheet)
    for i, p in enumerate(putovi):
        x, y = (i % cols) * w, (i // cols) * h
        sheet.paste(Image.open(p).resize((w, h)), (x, y))
        d.rectangle((x + zona[0] * w // W, y + zona[1] * h // H, x + zona[2] * w // W - 1, y + zona[3] * h // H - 1), outline=(255, 0, 0), width=3)
    sheet.save(out, quality=82, optimize=True)
