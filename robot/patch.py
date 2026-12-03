"""DRY provjera paketa legacy_auto kroz postojeći workflow patch.yml, pokrenut s grane automatizacija-v2:
  gh workflow run patch.yml --ref automatizacija-v2 -f mode=dry

Uvijek dry. MODE=apply se odbija: apply ide samo kroz legacy_auto (postavke.json, apply_dozvoljen) i workflow v2.yml.
Prijašnji sadržaj ovog fajla (jednokratni zadaci, zadnji: ponovni upload 39 Dobermann thumbnaila) ostaje u povijesti gita.
"""
import os, subprocess, sys

if os.environ.get('MODE') == 'apply':
    sys.exit('Ovaj patch.py radi samo dry. Apply ide kroz legacy_auto i workflow v2.yml.')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('LEGACY_OUT', '/tmp/out')
py = [sys.executable, '-X', 'utf8', '-m']
subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', 'pillow'])
testovi = subprocess.call(py + ['unittest', 'discover', '-s', 'legacy_auto/tests', '-t', '.', '-q'], cwd=ROOT)
sys.exit(subprocess.call(py + ['legacy_auto', 'sve'], cwd=ROOT) or testovi)
