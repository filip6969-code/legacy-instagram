# legacy_auto

Sva Legacy automatizacija u jednom paketu. Jedan ulaz, dry je zadan.

```
python -m legacy_auto popis                      # roboti i smije li koji apply
python -m legacy_auto <robot>                    # dry: što bi napravio, ništa ne šalje
python -m legacy_auto <robot> --help             # opcije robota
python -m legacy_auto sve                        # svi roboti redom, uvijek dry
python -m legacy_auto <robot> --mode apply       # samo ako je robot u postavke.json "apply_dozvoljen"
python -X utf8 -m unittest discover -s legacy_auto/tests -t .
```

Pixellot login traži tajne `PIXELLOT_EMAIL` i `PIXELLOT_PASSWORD` iz okoline. One postoje samo u GitHub Actions, zato se roboti koji čitaju admin pokreću kroz workflow:

- `automatizacija v2` (v2.yml): robot ili `sve`, mode dry ili apply. Dry job ne može pisati. Apply traži odobrenje (okolina pixellot-admin).
- `automatizacija v2 uživo (samo dry)` (v2_live.yml): `ekipe_live` ili `cuvar` kroz cijeli dan prijenosa, usporedno sa starim robotom.
- `unos rasporeda (Dobermann)` (unos.yml): pali se sam kad se raspored ubaci u mapu `rasporedi/` na mainu. Provjera u dry, zatim uz odobrenje unos dugih evenata i upis `robot/raspored.json` i `robot/robot.json`. Upute: `rasporedi/README.md`.

## Roboti
| robot | što radi |
|---|---|
| sakrij_testove | testnim eventima stavlja isTest true (ništa ne briše) |
| thumbs | thumbnail grb vs grb, mali logo kategorije uz naziv na vrhu, samo gdje nema vlastitog. Ručne zamjene grbova (DINAMO, HAJDUK, RIJEKA...) su u `podaci/grbovi/zamjene.json` |
| stories | Instagram storyji (pregled dana, story utakmice) |
| unos | Tonijev raspored (docx, csv, txt): provjera, plan dugih evenata, tek onda unos. Već unesen event ne stvara ponovno. `--najvise N` za probu, `--upisi` za žive fajlove robota, `--stranica` upiše i javnu stranicu rasporeda (docs/raspored), grbovi su u `podaci/grbovi-dobermann.json`, `--popis-ekipa` ispiše ekipe iz Pixellota kojih nema u našem popisu (samo čitanje) |
| cijeli_prijenosi | dugi live nakon kraja ide u CIJELI PRIJENOSI |
| fix_vods | uploadani klipovi: naziv, skupina, ekipe, naplata, thumbnail |
| uploadi | novi upload iz Control appa veže na `robot/raspored.json` (ekipe + vrijeme, ili kamera + vrijeme), pa upiše ekipe, thumbnail, naziv, klub i ligu. Ide svakih 30 min u thumbs.yml, prije thumbnaila. Što nije sigurno ne dira: popis je u `logs/v2/uploadi_zadnji.md`, a run s novim takvim uploadom je crven. Bez upisanog rasporeda za taj dan ne može ništa vezati |
| ekipe_live | u dugom liveu mijenja ekipe po satnici |
| cuvar | čuvar livea i dnevnik kvarova (ne piše u Pixellot) |

## Pravila koja kod provodi
- Dry: klijent odbija sve osim GET-a. Uz okolinu `LEGACY_SAMO_DRY=1` apply se odbija što god pisalo u argumentima.
- Apply: prije svakog PATCH-a svježi GET i staro stanje u `logs/v2/<robot>.jsonl`, nakon PATCH-a provjera da je sjelo.
- Klijent nema DELETE.
- Postavke su na jednom mjestu: `postavke.json`.

## Izlaz
`logs/v2/` (ili mapa iz okoline `LEGACY_OUT`): `<robot>_zadnji.md` (izvještaj), `<robot>_plan.json` (što bi napravio), `<robot>.jsonl` (staro stanje i rezultati, samo apply), `LOG_IZMJENA_redovi.md`.

## Novi robot
`roboti/<ime>.py` s funkcijom `pokreni(px, dn, cfg, argv) -> int`, ime u `ROBOTI` u `__main__.py`, postavke u `postavke.json`, testovi u `tests/test_<ime>.py` na lažnom API-ju (`tests/lazni.py`). Svaka izmjena eventa ide kroz `px.promijeni`.
