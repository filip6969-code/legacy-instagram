"""Samo čitanje (grana provjera-upload-18-12): dry plan sređivanja uploada 13.12."""
import os, subprocess, sys
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), '..', 'cut', 'uploadi_sredi.py'), '--dan', '2026-12-13',
                    '--kamere', '82,81,74', '--mode', 'dry',
                    '--sakrij', '6b24df2578220a6e81edd0a7,6b24e0c174697b15ecc08ee6,6b24e123a27a37ebe5b30004,6b24e1561d286fc2aac7d04a,6b24e176a27a37ebe5b303d4'])
sys.exit(r.returncode)
