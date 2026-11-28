import robot as R, json
H={'X-Authorization':'Bearer '+R.login()}
for p in ['/files/multipart-upload-id','/files/multipart-upload-id?contentType=video/mp4','/files/multipart-upload-part']:
    s,d=R.http('GET',R.API+p,None,H); print('MP',p,s,json.dumps(d)[:1500])
s,d=R.http('POST',R.API+'/files/complete-multipart-upload',{},H); print('MP complete',s,json.dumps(d)[:1500])
