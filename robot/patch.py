import robot as R, json
# samo validacijske probe: tijela su namjerno nepotpuna, event se ne smije kreirati
tests = [
 {"mp4FileInfo": {}},
 {"mp4FileInfo": {"fileKey": "tmp/x.mp4"}},
 {"name":"PROBE","tenant":"legacysports","clubId":"6b012effa0008c882924d9cd","mp4FileInfo":{"fileKey":"tmp/x.mp4"}},
]
for b in tests:
    s,d=R.api('POST','/events',b)
    print('PROBE', s, json.dumps(d)[:3000])
    if s in (200,201): print('UPS kreirano', d)
