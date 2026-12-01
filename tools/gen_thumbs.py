import json, hashlib, random, datetime as dt, zoneinfo, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter
ANTON='Anton-Regular.ttf'; BAR='BarlowCondensed-SemiBold.ttf'; BARB='BarlowCondensed-Bold.ttf'
GOLD=(211,172,54); GOLD_L=(245,214,120); GOLD_D=(150,112,30)
TZ=zoneinfo.ZoneInfo('Europe/Zagreb'); DAYS=['PONEDJELJAK','UTORAK','SRIJEDA','ČETVRTAK','PETAK','SUBOTA','NEDJELJA']
BASE=os.path.dirname(os.path.abspath(__file__)); os.chdir(BASE)
_HD=[os.path.join(BASE,'..','..','grbovi_hd'),os.path.join(BASE,'..','docs','grbovi_hd')]  # D:\LEGACY raspored, pa raspored repoa
HD=next((p for p in _HD if os.path.isdir(p)),_HD[0])+os.sep
# Pixellot zona datuma (1920x1080): ovdje ne smije biti ime, grb ni datum
ZONE=(0,840,640,1080)
HDMAP={'NK ZELENGAJ':'zelengaj','NK VELIKA MLAKA':'velika_mlaka','NK ZAPRUĐE':'zaprude','NK ODRA':'odra','NK DINAMO (OO)':'dinamo_oo','NK KOBRE SAMOBOR':'kobre','MŠN LAVIĆI':'lavici','NK BAN JELAČIĆ':'ban_jelacic','NK MLADOST (P)':'mladost_petrinja','NK TRNOVČICA':'trnovcica'}
W,H=1920,1080
logo=Image.open('logo-ad88710bac0845f6441a1d0dec8ba8339e41787697522199.png').convert('RGBA')
leg=Image.open('legacy.png').convert('RGBA'); leg=leg.crop(leg.getchannel('A').getbbox())

def background(seed=3):
    img=Image.new('RGB',(W,H),(8,8,8))
    g=Image.new('L',(W,H),0); d=ImageDraw.Draw(g); r=int(H*0.8)
    for cx in (W*0.25,W*0.75): d.ellipse((cx-r,H*0.5-r,cx+r,H*0.5+r),fill=95)
    g=g.filter(ImageFilter.GaussianBlur(H*0.35))
    img=Image.composite(Image.new('RGB',(W,H),(70,52,12)),img,g)
    beams=Image.new('L',(W,H),0); d=ImageDraw.Draw(beams)
    for x0,wd in [(W*0.36,80),(W*0.48,34),(W*0.66,56)]:
        d.polygon([(x0,0),(x0+wd,0),(x0+wd-H*0.9,H),(x0-H*0.9,H)],fill=22)
    img=Image.composite(Image.new('RGB',(W,H),(120,95,30)),img,beams.filter(ImageFilter.GaussianBlur(20)))
    img=img.convert('RGBA'); rnd=random.Random(seed); sn=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(sn)
    for _ in range(int(W*H/4200)):
        x,y=rnd.uniform(0,W),rnd.uniform(0,H); s=rnd.choice([1,1,1.5,2,2.5,3.5])
        d.ellipse((x-s,y-s,x+s,y+s),fill=(255,255,255,rnd.randint(40,140)))
    img.alpha_composite(sn.filter(ImageFilter.GaussianBlur(1.2)))
    vg=Image.radial_gradient('L').resize((W,H))
    return Image.composite(Image.new('RGBA',(W,H),(0,0,0,255)),img,vg.point(lambda p:int(p*0.5)))
BG=background()

def gold_text(text,size,skew=0.0,pad=30):
    f=ImageFont.truetype(ANTON,size); l,t,r,b=f.getbbox(text)
    w,h=r-l+pad*2+int((b-t)*abs(skew))+20,b-t+pad*2
    m=Image.new('L',(w,h),0); ImageDraw.Draw(m).text((pad-l,pad-t),text,font=f,fill=255)
    col=Image.composite(Image.new('RGB',(w,h),GOLD_D),Image.new('RGB',(w,h),GOLD_L),Image.linear_gradient('L').resize((w,h)))
    lay=col.convert('RGBA'); lay.putalpha(m)
    sh=Image.new('RGBA',(w,h),(0,0,0,0)); sh.putalpha(m.filter(ImageFilter.GaussianBlur(10)).point(lambda v:int(v*.8)))
    out=Image.new('RGBA',(w,h),(0,0,0,0)); out.alpha_composite(sh,(6,8)); out.alpha_composite(lay)
    if skew: out=out.transform(out.size,Image.AFFINE,(1,skew,-skew*h*.5,0,1,0),Image.BICUBIC)
    return out.crop(out.getbbox())

def spaced(d,cx,y,text,font,fill,sp):
    ws=[font.getlength(c) for c in text]; tot=sum(ws)+sp*(len(text)-1); x=cx-tot/2
    for c,w in zip(text,ws): d.text((x,y),c,font=font,fill=fill); x+=w+sp
    return tot

def fit(im,w,h=None):
    h=h or w; im=im.copy(); im=im.crop(im.getchannel('A').getbbox()) if im.mode=='RGBA' else im
    f=min(w/im.size[0],h/im.size[1]); return im.resize((round(im.size[0]*f),round(im.size[1]*f)),Image.LANCZOS)

def glow_paste(img,im,xy,radius=40,strength=0.45):
    p=radius*3; a=Image.new('L',(im.size[0]+2*p,im.size[1]+2*p),0); a.paste(im.getchannel('A'),(p,p))
    a=a.filter(ImageFilter.GaussianBlur(radius)).point(lambda v:int(v*strength))
    g=Image.new('RGBA',a.size,GOLD+(0,)); g.putalpha(a); img.alpha_composite(g,(xy[0]-p,xy[1]-p)); img.alpha_composite(im,xy)

def base_name(n):
    for suf in (' A',' B',' 1948',' BIJELI'):
        if n.endswith(suf) and n[:-len(suf)] in HDMAP: return n[:-len(suf)]
    return n

def crest(name,url):
    name=name.strip(); b=base_name(name)
    if b in HDMAP: return Image.open(HD+HDMAP[b]+'.png').convert('RGBA')
    if url: return Image.open('logos/'+hashlib.md5(url.encode()).hexdigest()+'.png').convert('RGBA')
    # grb od inicijala
    s=600; im=Image.new('RGBA',(s,s),(0,0,0,0)); d=ImageDraw.Draw(im)
    pts=[(60,40),(540,40),(540,300),(300,570),(60,300)]
    d.polygon(pts,fill=(25,25,25),outline=GOLD,width=14)
    core=name.split(' ',1)[1] if ' ' in name else name
    t=''.join(w[0] for w in core.replace('(','').split()[:2]); f=ImageFont.truetype(ANTON,230)
    d.text((300,250),t,font=f,fill=GOLD_L,anchor='mm'); return im

def split(n):
    pre,_,rest=n.partition(' ')
    return (pre,rest) if pre in ('NK','HNK','ŽNK','MŠN','GNK') else ('',n)

DISPLAY={'NK MLADOST (P)':'NK MLADOST PETRINJA'}
def name_block(img,cx,y,name):
    name=DISPLAY.get(name.strip(),name.strip())
    d=ImageDraw.Draw(img); pre,core=split(name)
    size=84; f=ImageFont.truetype(ANTON,size)
    while f.getlength(core)>700 and size>50: size-=4; f=ImageFont.truetype(ANTON,size)
    if pre: spaced(d,cx,y,pre,ImageFont.truetype(BARB,40),GOLD,8)
    d.text((cx+3,y+44+4),core,font=f,fill=(0,0,0),anchor='ma')
    d.text((cx,y+44),core,font=f,fill=(245,245,245),anchor='ma')

def thumb(e):
    eid,start,title,t1,t2,l1,l2=e[:7]
    s=dt.datetime.fromisoformat(start.replace('Z','+00:00')).astimezone(TZ)
    img=BG.copy(); d=ImageDraw.Draw(img)
    # vrh: logo + liga + generacija
    L=fit(logo,190); glow_paste(img,L,(W//2-L.size[0]//2,34),30,0.4)
    gen=title.replace('DOBERMANN','').strip()
    spaced(d,W//2,250,'ZIMSKA LIGA DOBERMANN',ImageFont.truetype(BAR,38),(225,225,225),9)
    fb=ImageFont.truetype(BARB,52); tw=spaced(d,-9999,0,gen,fb,(0,0,0),6)
    bx0,bx1=W//2-tw/2-34,W//2+tw/2+34; d.rounded_rectangle((bx0,304,bx1,376),10,fill=(18,14,6),outline=GOLD,width=3)
    spaced(d,W//2,308,gen,fb,GOLD_L,6)
    # grbovi
    for cx,n,u in ((480,t1,l1),(W-480,t2,l2)):
        C=fit(crest(n,u),340,280); glow_paste(img,C,(cx-C.size[0]//2,535-C.size[1]//2),45,0.5)
        name_block(img,cx,683,n)
    vs=gold_text('VS',190,skew=0.12); img.alpha_composite(vs,(W//2-vs.size[0]//2,465))
    # dno
    h=100; d=ImageDraw.Draw(img); d.rectangle((0,H-h,W,H),fill=(6,6,6)); d.rectangle((0,H-h-5,W,H-h),fill=GOLD)
    txt=f"{DAYS[s.weekday()]} {s.day}.{s.month}.{s.year}.   •   {s:%H:%M}"
    fd=ImageFont.truetype(BAR,50); wd=sum(fd.getlength(c) for c in txt)+6*(len(txt)-1)
    spaced(d,max(1010,680+wd/2),H-h/2-29,txt,fd,(240,240,240),6)  # lijevi rub teksta najmanje x 680 (zona je do 640)
    LS=fit(leg,62); img.alpha_composite(LS,(W-390,int(H-h/2-LS.size[1]/2)))
    spaced(ImageDraw.Draw(img),W-185,H-h/2-17,'LEGACY SPORTS',ImageFont.truetype(BAR,30),GOLD,5)
    return img.convert('RGB')

if __name__=='__main__':
    import sys
    OUT=os.environ.get('OUT','out')
    ev=json.load(open('ev.json',encoding='utf-8')); os.makedirs(OUT,exist_ok=True)
    sel=ev if 'all' in sys.argv else [ev[i] for i in (0,1,4,6,30)]
    for e in sel:
        im=thumb(e); q=90
        while True:
            im.save(f'{OUT}/{e[0]}.jpg',quality=q,optimize=True,progressive=True)
            if os.path.getsize(f'{OUT}/{e[0]}.jpg')<900_000 or q<60: break
            q-=5
        print(e[0],e[3],'-',e[4],os.path.getsize(f'{OUT}/{e[0]}.jpg')//1024,'KB')
