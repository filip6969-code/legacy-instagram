import urllib.request, json, urllib.parse, os
os.makedirs('/tmp/out',exist_ok=True)
H={'User-Agent':'LegacySportsThumbs/1.0 (https://github.com/filip6969-code/legacy-instagram)'}
get=lambda u: urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=30).read()
for t in ['NK GOŠK Kaštela']:
    d=json.loads(get(f'https://hr.wikipedia.org/w/api.php?action=query&titles={urllib.parse.quote(t)}&prop=pageimages|images&piprop=original|thumbnail&pithumbsize=800&format=json&redirects=1'))
    pg=list(d['query']['pages'].values())[0]; print('WIKI', json.dumps(pg)[:800])
    src=(pg.get('thumbnail') or {}).get('source') or (pg.get('original') or {}).get('source')
    if src: open('/tmp/out/gosk.'+src.split('?')[0].rsplit('.',1)[1],'wb').write(get(src.split('?')[0]))
print(os.listdir('/tmp/out'))
