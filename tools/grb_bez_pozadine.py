from PIL import Image, ImageDraw, ImageFilter, ImageChops
import sys
MAG=(255,0,255)
def flood(im, thresh, step=8):
    w=im.copy().convert('RGB'); W,H=w.size
    seeds=[(x,0) for x in range(0,W,step)]+[(x,H-1) for x in range(0,W,step)]+[(0,y) for y in range(0,H,step)]+[(W-1,y) for y in range(0,H,step)]
    for s in seeds:
        if w.getpixel(s)!=MAG: ImageDraw.floodfill(w,s,MAG,thresh=thresh)
    r,g,b=w.split()
    m=Image.eval(r,lambda v:255 if v==255 else 0)
    m=ImageChops.multiply(m,Image.eval(g,lambda v:255 if v==0 else 0))
    m=ImageChops.multiply(m,Image.eval(b,lambda v:255 if v==255 else 0))
    return m  # 255 = pozadina
def largest(m):
    import numpy as np
    from scipy import ndimage
    a=np.array(m)>127; lab,n=ndimage.label(a)
    if n<=1: return m
    sz=ndimage.sum(a,lab,range(1,n+1)); big=[i+1 for i,v in enumerate(sz) if v>=0.002*a.size]
    return Image.fromarray((np.isin(lab,big)*255).astype('uint8'))
def finish(im, bgmask):
    keep=largest(Image.eval(bgmask,lambda v:255-v)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1))
    o=im.convert('RGBA'); o.putalpha(keep); return o.crop(o.getchannel('A').point(lambda v:255 if v>20 else 0).getbbox())
def circle(im, r=0.475):
    W,H=im.size; S=4; m=Image.new('L',(W*S,H*S),0); R=min(W,H)*r*S
    ImageDraw.Draw(m).ellipse((W*S/2-R,H*S/2-R,W*S/2+R,H*S/2+R),fill=255)
    o=im.convert('RGBA'); o.putalpha(m.resize((W,H),Image.LANCZOS)); return o.crop(o.getchannel('A').getbbox())
def up(im, mn=900):
    if max(im.size)<mn:
        f=mn/max(im.size); im=im.resize((round(im.size[0]*f),round(im.size[1]*f)),Image.LANCZOS)
    return im
P={'dinamo_oo':('flood',40),'kobre':('flood',18),'lavici':('flood',40),'odra':('circle',0.476),'velika_mlaka':('flood',40),'zaprude':('flood',40),'zelengaj':('flood',40)}
for k,(m,v) in P.items():
    im=up(Image.open(k+'.jpg').convert('RGB'))
    o=circle(im,v) if m=='circle' else finish(im,flood(im,v))
    if max(o.size)>1000: o.thumbnail((1000,1000),Image.LANCZOS)
    o.save(k+'.png'); print(k,o.size)
