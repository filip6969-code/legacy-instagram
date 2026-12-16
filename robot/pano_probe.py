"""VALIDACIJSKA PROBA: POST /events s namjerno nepotpunim tijelom (bez clubId, name, startDateTime),
pa event ne može nastati. Iz poruka greške čitamo zna li API polje za panoramu. Ništa se ne mijenja."""
import json
import robot as R

tests = [
    ('mp4FileInfo nepoznat kljuc', {'mp4FileInfo': {'key': 'x', 'location': 'x', 'duration': 1, 'xyzzy': 1}}),
    ('mp4FileInfo pano kriv tip', {'mp4FileInfo': {'key': 'x', 'location': 'x', 'duration': 1, 'pano': 5}}),
    ('mp4FileInfo panoKey kriv tip', {'mp4FileInfo': {'key': 'x', 'location': 'x', 'duration': 1, 'panoKey': 5}}),
    ('mp4FileInfo key kriv tip', {'mp4FileInfo': {'key': 5, 'location': 'x', 'duration': 1}}),
]
for opis, b in tests:
    if 'clubId' in b or 'name' in b:
        raise SystemExit('stop: tijelo ne smije biti potpuno')
    s, d = R.api('POST', '/events', b)
    print('PROBE', opis, s, json.dumps(d, ensure_ascii=False)[:2500])
    if s in (200, 201):
        print('!!! UPS KREIRANO', d)
        raise SystemExit(1)
