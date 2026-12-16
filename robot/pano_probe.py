"""VALIDACIJSKA PROBA: POST /events s namjerno nepotpunim tijelom (bez clubId, name, startDateTime),
pa event ne može nastati. Iz poruka greške čitamo zna li API polje za panoramu. Ništa se ne mijenja."""
import json
import robot as R

tests = [
    ('kontrola nepoznato polje', {'nepostojecePoljeXyz': 1}),
    ('mp4FileInfo prazno', {'mp4FileInfo': {}}),
    ('mp4FileInfo kriv tip', {'mp4FileInfo': 5}),
    ('mp4FileInfo + pano kljuc', {'mp4FileInfo': {'key': 'x', 'location': 'x', 'duration': 1, 'panoKey': 'x', 'pano': {}}}),
    ('panoMp4FileInfo', {'panoMp4FileInfo': 5}),
    ('panoFileInfo', {'panoFileInfo': 5}),
    ('panoramaFileInfo', {'panoramaFileInfo': 5}),
    ('mp4PanoFileInfo', {'mp4PanoFileInfo': 5}),
    ('urls.pano', {'urls': 5}),
    ('localFiles', {'localFiles': 5}),
    ('venueUpload', {'venueUpload': 5}),
]
for opis, b in tests:
    if 'clubId' in b or 'name' in b:
        raise SystemExit('stop: tijelo ne smije biti potpuno')
    s, d = R.api('POST', '/events', b)
    print('PROBE', opis, s, json.dumps(d, ensure_ascii=False)[:2500])
    if s in (200, 201):
        print('!!! UPS KREIRANO', d)
        raise SystemExit(1)
