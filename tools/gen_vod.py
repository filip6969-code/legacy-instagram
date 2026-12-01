import gen_thumbs as T
from PIL import Image, ImageDraw, ImageFont
import datetime as dt, os, hashlib, urllib.request
DUGO='https://d36t7dxy4sauub.cloudfront.net/teams/6b06071a2143c4abda3487a0/logo.feb89c75a4ba430781eff79e91233ccdac4f3755b4b8913f-480x-1.png'
VOD=[('6b01b75d94c8de7d4e3e839a','2026-11-21T13:09:25Z','DOBERMANN 2018 B3','NK DUGO SELO B','NK ZELENGAJ B'),
('6b01bc40bb3fa43b164ac401','2026-11-21T12:33:53Z','DOBERMANN 2018 B3','NK BAN JELAČIĆ B','NK DUGO SELO B'),
('6b01c4a54dcb524dbfab791a','2026-11-21T11:58:20Z','DOBERMANN 2018 B3','NK BAN JELAČIĆ B','NK ODRA B'),
('6b01cc3e94c8de7d4e3f8036','2026-11-21T11:20:58Z','DOBERMANN 2018 B1','NK MLADOST (P)','NK ODRA A'),
('6b01d51eed7fe6b50452f070','2026-11-21T10:09:50Z','DOBERMANN 2018 B1','NK MLADOST (P)','NK BAN JELAČIĆ A'),
('6b01db0b94c8de7d4e402a61','2026-11-21T09:36:18Z','DOBERMANN 2018 B1','NK ZELENGAJ A','NK BAN JELAČIĆ A')]
KZ=('6b0165086b9d6b74e6454e3a','2026-11-21T09:35:00Z','DOBERMANN 2026/2027','NK KURILOVEC','NK MLADOST ZABOK')
U={'NK KURILOVEC':'https://d36t7dxy4sauub.cloudfront.net/events/6b0165086b9d6b74e6454e3a/teams/36f5860d8c42654814eb34c2304cb7e9d22f3a9a047dbf72.png','NK MLADOST ZABOK':'https://d36t7dxy4sauub.cloudfront.net/events/6b0165086b9d6b74e6454e3a/teams/7d2103bbff1cd9ee2bb3984a00b07d5cca59d8ab9ebe8055.png'}
def logo_url(n): return U.get(n) or (DUGO if n.startswith('NK DUGO SELO') else '')
def fetch_logos():
    for u in U.values():
        fn='logos/'+hashlib.md5(u.encode()).hexdigest()+'.png'
        if not os.path.exists(fn): urllib.request.urlretrieve(u,fn)
def cover(e):
    eid,start,title,t1,t2=e
    img=T.thumb([eid,start,title,t1,t2,logo_url(t1),logo_url(t2)])
    d=ImageDraw.Draw(img); h=100; W,H=img.size
    d.rectangle((0,H-h,W-420,H),fill=(6,6,6))
    s=dt.datetime.fromisoformat(start.replace('Z','+00:00')).astimezone(T.TZ)
    # tekst desno od Pixellot zone (x 0 do 640), centar x 1070
    T.spaced(d,1085,H-h/2-26,f"{T.DAYS[s.weekday()]} {s.day}.{s.month}.{s.year}.   •   SNIMKA UTAKMICE",ImageFont.truetype(T.BAR,42),(240,240,240),4)
    return img
def opci():
    img=T.BG.copy().convert('RGBA'); W,H=img.size; d=ImageDraw.Draw(img)
    L=T.fit(T.logo,420); T.glow_paste(img,L,(W//2-L.size[0]//2,70),50,0.5)
    T.spaced(d,W//2,540,'ZIMSKA LIGA DOBERMANN',ImageFont.truetype(T.BAR,64),(230,230,230),14)
    t=T.gold_text('SVE UTAKMICE DANA',150,skew=0.12); img.alpha_composite(t,(W//2-t.size[0]//2,620))
    h=100; d=ImageDraw.Draw(img); d.rectangle((0,H-h,W,H),fill=(6,6,6)); d.rectangle((0,H-h-5,W,H-h),fill=T.GOLD)
    T.spaced(d,W//2,H-h/2-29,'SUBOTA 21.11.2026.   •   CIJELI PRIJENOS',ImageFont.truetype(T.BAR,50),(240,240,240),6)
    LS=T.fit(T.leg,62); img.alpha_composite(LS,(W-390,int(H-h/2-LS.size[1]/2)))
    T.spaced(ImageDraw.Draw(img),W-185,H-h/2-17,'LEGACY SPORTS',ImageFont.truetype(T.BAR,30),T.GOLD,5)
    return img.convert('RGB')
if __name__=='__main__':
    OUT=os.environ.get('OUT','vod'); os.makedirs(OUT,exist_ok=True)
    fetch_logos()
    for e in VOD+[KZ]: cover(e).save(f'{OUT}/{e[0]}.jpg',quality=88,optimize=True,progressive=True)
    print(sorted(os.listdir(OUT)))
