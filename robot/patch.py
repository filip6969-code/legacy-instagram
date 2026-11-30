import json, robot as R
for i in ['6b014e1894c8de7d4e3afa68','6b0161d4e92e8299017efc03','6b0a1165a315a70ed74b4087','6b0c5b255c2687b7a3de3877']:
    s,d=R.api('PATCH','/events/'+i,{'commerceType':'members'}); print('CT',i,'staro=premium',s,'' if s==200 else json.dumps(d)[:250])
