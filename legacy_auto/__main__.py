"""Jedan ulaz: python -m legacy_auto <robot> [--mode dry|apply] [opcije robota]

Apply ima dvije brave:
  1. --mode apply mora biti izričito naveden (zadano je dry),
  2. robot mora biti u postavke.json "apply_dozvoljen" (Filipovo "da" po robotu = jedan commit).
Treća, za dry jobove u Actions: uz okolinu LEGACY_SAMO_DRY=1 apply se odbija što god pisalo u argumentima.
"""
import argparse, importlib, os, sys, traceback

from . import dnevnik, postavke
from .pixellot import Pixellot

ROBOTI = {
    'sakrij_testove': 'testnim eventima postavlja isTest true (ništa ne briše)',
    'thumbs': 'thumbnail grb vs grb s logom kategorije za evente bez vlastitog thumbnaila',
    'stories': 'Instagram storyji (pregled dana, story utakmice)',
    'unos': 'eventi iz rasporeda: provjera, plan, tek onda unos',
    'cijeli_prijenosi': 'dugi live nakon kraja ide u CIJELI PRIJENOSI (naziv, ekipe, kategorija, thumbnail, naplata)',
    'fix_vods': 'uploadane Dobermann snimke: naziv, skupina, ekipe, naplata, thumbnail',
    'uploadi': 'novi uploadi s kamera: nađe utakmicu u rasporedu, upiše ekipe, thumbnail, naziv, klub i ligu',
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
    ap = argparse.ArgumentParser(prog='python -m legacy_auto', description='Legacy Sports automatizacija. Dry je zadano.',
                                 epilog='Opcije pojedinog robota: python -m legacy_auto <robot> --help', add_help=False,
                                 allow_abbrev=False)
    ap.add_argument('robot', nargs='?', choices=[*ROBOTI, 'sve', 'popis'])
    ap.add_argument('--mode', default='dry', choices=['dry', 'apply'])
    ap.add_argument('-h', '--help', action='store_true')
    args, ostalo = ap.parse_known_args(argv)
    if args.robot in ROBOTI and args.help:
        ostalo.append('--help')   # pomoć robota, ne glavnog ulaza
    elif args.help or not args.robot:
        ap.print_help()
        return 0 if args.help else 2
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
    if args.mode == 'apply' and os.environ.get('LEGACY_SAMO_DRY') == '1':   # dry job u Actions: apply ne prolazi ni kroz dodatne argumente
        sys.exit('Ovo okruženje radi samo dry (LEGACY_SAMO_DRY=1).')
    if args.mode == 'apply' and args.robot not in cfg['apply_dozvoljen']:
        sys.exit(f'Apply za "{args.robot}" nije uključen (postavke.json, apply_dozvoljen). Radi samo dry dok Filip ne kaže "da".')
    return pokreni_robota(args.robot, args.mode, ostalo, cfg)


if __name__ == '__main__':
    sys.exit(main())
