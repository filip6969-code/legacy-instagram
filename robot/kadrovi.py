import subprocess,os,base64,io
from PIL import Image,ImageDraw
B='https://d2xmwwnz8ujmjr.cloudfront.net/legacysports/'
CUT=B+'6b1deaf1e5d46ef1772cba42/venue_hls/hd_hls/hd_8002711/hd_8002711.m3u8'
CLOUD=B+'6b1c1e0b9f8c79cbebb8088c/cloud_hls/0_hd_hls/0_hd_2000.m3u8'
def frame(url,t,path):
    subprocess.run(['ffmpeg','-loglevel','error','-y','-ss',str(t),'-i',url,'-frames:v','1','-vf','scale=480:-1',path],timeout=120)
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
# rez: 41 min, pocetak 18:07Z = 19:07 lokalno
t=[0,60,180,300,480,720,960,1200,1500,1800,2100,2400]
sheet(CUT,t,[f'rez +{x//60}m = 19:{7+x//60:02d}' if 7+x//60<60 else f'rez +{x//60}m' for x in t],'rez')
# cloud: start 16:36:06Z; 17:40Z..19:00Z svakih 5 min
import datetime
st=datetime.datetime(2026,12,12,16,36,6)
ts=[];lb=[]
for m in range(0,85,5):
    at=datetime.datetime(2026,12,12,17,40)+datetime.timedelta(minutes=m)
    ts.append(int((at-st).total_seconds())); lb.append('cloud '+(at+datetime.timedelta(hours=1)).strftime('%H:%M')+' lok')
sheet(CLOUD,ts,lb,'cloud')
