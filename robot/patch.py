import os, runpy
os.environ['ONLY']='6b0c7fc98e47e35046ba8ea0,6b0c7cbf6fd0e1bbdc785947'
os.environ['FORCE']='6b0c7fc98e47e35046ba8ea0=6b08630dd74831ce22102980,6b0c7cbf6fd0e1bbdc785947=6b08630ed74831ce221029b8'
runpy.run_path('fix_vods.py', run_name='__main__')
