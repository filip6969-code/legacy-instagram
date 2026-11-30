import os
os.environ['MODE']='apply'
SKIP={'6b0c7fc98e47e35046ba8ea0'}
_src=open('fix_vods.py').read().replace("    if ONLY and e['id'] not in ONLY: continue","    if ONLY and e['id'] not in ONLY: continue\n    if e['id'] in SKIP or not a.get('startDateTime','').startswith('2026-11-28'): continue")
exec(_src)
