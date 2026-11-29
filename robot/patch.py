import urllib.request, json, urllib.parse, time, os
os.makedirs('/tmp/out',exist_ok=True)
H={'User-Agent':'LegacySportsThumbs/1.0 (https://github.com/filip6969-code/legacy-instagram)'}
def get(u): return urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=30).read()
want={'neretva':['NK Neretva Metković'],'kustosija':['NK Kustošija Zagreb'],'gosk':['NK GOŠK Kaštel Gomilica','HNK GOŠK Kaštel Gomilica','GOŠK Kaštel Gomilica'],'solin':['NK Solin'],'sesvete':['NK Sesvete']}
for k,titles in want.items():
    for t in titles:
        try:
            d=json.loads(get(f'https://hr.wikipedia.org/w/api.php?action=query&titles={urllib.parse.quote(t)}&prop=pageimages&piprop=original|thumbnail&pithumbsize=800&format=json&redirects=1'))
            pg=list(d['query']['pages'].values())[0]
            src=(pg.get('thumbnail') or {}).get('source') or (pg.get('original') or {}).get('source')
            print('WIKI',k,t,src)
            if src:
                open(f'/tmp/out/{k}.'+src.split('?')[0].rsplit('.',1)[1],'wb').write(get(src.split('?')[0])); break
        except Exception as ex: print('ERR',k,t,ex)
        time.sleep(2)
if not os.path.exists('/tmp/out/gosk.png'):
    d=json.loads(get('https://hr.wikipedia.org/w/api.php?action=query&list=search&srsearch='+urllib.parse.quote('GOŠK Kaštel Gomilica nogometni klub')+'&format=json'))
    print('SEARCH',[x['title'] for x in d['query']['search'][:8]])
print(os.listdir('/tmp/out'))
