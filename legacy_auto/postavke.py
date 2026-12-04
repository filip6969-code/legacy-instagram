"""Postavke na jednom mjestu: legacy_auto/postavke.json. Tajne nikad ovdje, samo iz okoline."""
import json, os

PAKET = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(PAKET)  # korijen repoa


def ucitaj(put=None):
    with open(put or os.path.join(PAKET, 'postavke.json'), encoding='utf-8') as f:
        return json.load(f)


def out_dir():
    """Kamo idu dnevnici i izvještaji. U Actions dry runu LEGACY_OUT=/tmp/out (artifact), inače logs/v2 u repou."""
    d = os.environ.get('LEGACY_OUT') or os.path.join(ROOT, 'logs', 'v2')
    os.makedirs(d, exist_ok=True)
    return d


def put(rel):
    """Putanja iz postavki (relativna na korijen repoa) kao apsolutna."""
    return rel if os.path.isabs(rel) else os.path.join(ROOT, *rel.split('/'))
