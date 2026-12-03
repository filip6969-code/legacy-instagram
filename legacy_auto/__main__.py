"""Jedan ulaz: python -m legacy_auto <robot> [--mode dry|apply] [opcije robota]

Apply ima dvije brave:
  1. --mode apply mora biti izričito naveden (zadano je dry),
  2. robot mora biti u postavke.json "apply_dozvoljen" (Filipovo "da" po robotu = jedan commit).
"""
import argparse, importlib, sys, traceback

from . import dnevnik, postavke
from .pixellot import Pixellot

ROBOTI = {
    'sakrij_testove': 'testnim eventima postavlja isTest true (ništa ne briše)',
    'thumbs': 'thumbnail grb vs grb s logom kategorije za evente bez vlastitog thumbnaila',
    'stories': 'Instagram storyji (pregled dana, story utakmice)',
    'unos': 'eventi iz rasporeda: provjera, plan, tek onda unos',
    'cijeli_prijenosi': 'dugi live nakon kraja ide u CIJELI PRIJENOSI (naziv, ekipe, kategorija, thumbnail, naplata)',
    'fix_vods': 'uploadane Dobermann snimke: naziv, skupina, ekipe, naplata, thumbnail',
    'ekipe_live': 'u dugom live eventu mijenja ekipe po satnici',
    'cuvar': 'čuvar livea i dnevnik kvarova (ne piše u Pixellot)',
}


def pokreni_robota(ime, mode, argv, cfg):
    dn = dnevnik.Dnevnik(ime, mode)
    px = Pixellot(mode, dn)
    try:
        return int(importlib.import_module(f'.roboti.{ime}', __package__).pokreni(px, dn, cfg, argv) or 0)
    finally:
        dn.zatvori()


def main(argv=None):
    dnevnik.utf8_ispis()
    ap = argparse.ArgumentParser(prog='python -m legacy_auto', description='Legacy Sports automatizacija. Dry je zadano.')
    ap.add_argument('robot', choices=[*ROBOTI, 'sve', 'popis'])
    ap.add_argument('--mode', default='dry', choices=['dry', 'apply'])
    args, ostalo = ap.parse_known_args(argv)
    cfg = postavke.ucitaj()

    if args.robot == 'popis':
        for ime, opis in ROBOTI.items():
            print(f"{ime:17} {'apply dozvoljen' if ime in cfg['apply_dozvoljen'] else 'samo dry':16} {opis}")
        return 0
    if args.robot == 'sve':  # svi roboti redom, uvijek dry; jedna greška ne ruši ostale
        if args.mode != 'dry':
            sys.exit('"sve" radi samo u dry načinu.')
        pali = []
        for ime in cfg['sve_dry']:
            print(f'\n===== {ime} (dry) =====', flush=True)
            try:
                if pokreni_robota(ime, 'dry', [], cfg):
                    pali.append(ime)
            except Exception:
                traceback.print_exc()
                pali.append(ime)
        print('\nPALI: ' + (', '.join(pali) or 'nijedan'), flush=True)
        return 1 if pali else 0
    if args.mode == 'apply' and args.robot not in cfg['apply_dozvoljen']:
        sys.exit(f'Apply za "{args.robot}" nije uključen (postavke.json, apply_dozvoljen). Radi samo dry dok Filip ne kaže "da".')
    return pokreni_robota(args.robot, args.mode, ostalo, cfg)


if __name__ == '__main__':
    sys.exit(main())
