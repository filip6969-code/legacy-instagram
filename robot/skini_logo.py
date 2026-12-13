# samo čitanje: skine slike i ispiše base64 (za lokalni generator thumbova)
import sys, base64, urllib.request, hashlib
for u in sys.argv[1:]:
    b = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read()
    print('B64', hashlib.md5(u.encode()).hexdigest(), base64.b64encode(b).decode(), flush=True)
