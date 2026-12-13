import subprocess,os,base64,io
from PIL import Image,ImageDraw
B='https://d2xmwwnz8ujmjr.cloudfront.net/legacysports/'
CUT=B+'6b1deaf1e5d46ef1772cba42/venue_hls/hd_hls/hd_8002711/hd_8002711.m3u8'
CLOUD=B+'6b1c1e0b9f8c79cbebb8088c/cloud_hls/0_hd_hls/0_hd_2000.m3u8'
def frame(url,t,path):
    subprocess.run(['ffmpeg','-loglevel','error','-y','-ss',str(t),'-i',url,'-frames:v','1','-vf','scale=960:-1',path],timeout=120)
    return os.path.exists(path)
def sheet(url,times,labels,name):
    ims=[]
    for t,l in zip(times,labels):
        p=f'/tmp/f_{name}_{t}.jpg'
        if frame(url,t,p):
            im=Image.open(p).convert('RGB')
        else:
            im=Image.new('RGB',(480,270),'red')
        d=ImageDraw.Draw(im); d.rectangle([0,0,200,26],fill='black'); d.text((4,4),l,fill='yellow')
        ims.append(im)
    w,h=ims[0].size; cols=4; rows=(len(ims)+cols-1)//cols
    S=Image.new('RGB',(w*cols,h*rows))
    for i,im in enumerate(ims): S.paste(im.resize((w,h)),((i%cols)*w,(i//cols)*h))
    b=io.BytesIO(); S.save(b,'JPEG',quality=60); print('B64',name,base64.b64encode(b.getvalue()).decode())
PANO=B+'6b1c1e0b9f8c79cbebb8088c/cloud_hls/0_pano_hls.m3u8'
import datetime
st=datetime.datetime(2026,12,12,16,36,6)
ts=[];lb=[]
for m in [45,55,65,70,75,80,85,90,95,100,105,110]:
    at=datetime.datetime(2026,12,12,17,0)+datetime.timedelta(minutes=m)
    ts.append(int((at-st).total_seconds())); lb.append('pano '+(at+datetime.timedelta(hours=1)).strftime('%H:%M')+' lok')
sheet(PANO,ts,lb,'pano')
