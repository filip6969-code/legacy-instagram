"""SAMO GET: traži u admin JS-u (club.pixellot.tv) CSV import evenata (Device_SN) i endpoint."""
import re, urllib.request
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60) as r:
            return r.status, r.read().decode(errors='replace')
    except Exception as x:
        return getattr(x, 'code', 0), str(x)
base = 'https://club.pixellot.tv/'
s, html = get(base)
q = [j if j.startswith('http') else base + j.lstrip('/') for j in re.findall(r'(?:src|href)="([^"]+\.js)"', html)]
seen, hits = set(), []
while q:
    u = q.pop()
    if u in seen: continue
    seen.add(u)
    s, t = get(u)
    if s != 200: continue
    for m in re.finditer(r'.{0,220}(Device_SN|Device SN|\.csv|text/csv|[Ii]mport [Ee]vents|importEvents|events/import|bulk|uploadCsv|csvFile|CSV).{0,220}', t):
        hits.append(u.rsplit('/', 1)[-1] + ' :: ' + m.group(0).replace('\n', ' '))
    for n in re.findall(r'["\'](/?(?:static/js/)?[\w.\-/]+\.js)["\']', t):
        if not n.startswith('http'): q.append(base + n.lstrip('/'))
print('JS', len(seen))
for h in list(dict.fromkeys(hits))[:120]:
    print('HIT', h[:600])
