# Rasporedi (Zimska liga Dobermann)

Ovdje se ubacuje raspored vikenda. Robot ga sam provjeri i, uz jedno odobrenje, unese duge evente u Pixellot.

## Kako
1. Na github.com otvori ovu mapu, pa Add file, Upload files. Ubaci raspored i potvrdi (Commit changes).
2. Podržano: `.docx` (Tonijev Word), `.csv` i `.txt`. Jedan raspored po uploadu.
3. Pokrene se "unos rasporeda (Dobermann)" (kartica Actions):
   - **provjera**: ekipe, skupine, vremena, preklapanje i duplikati na kameri. Ništa se ne šalje u Pixellot.
   - ako provjera nađe grešku, run je crven i u izvještaju piše koji red ne valja. Ispravi raspored i ubaci ga ponovno.
   - ako je sve u redu, **unos** čeka odobrenje (Review deployments, Approve). Nakon toga robot stvori duge evente i upiše `robot/raspored.json` i `robot/robot.json`.

## Dobro je znati
- Event koji već postoji s istim startom i krajem se ne stvara ponovno. Isti raspored smiješ ubaciti dvaput.
- Robot ništa ne briše. Ako se nakon unosa promijene vremena, stari eventi ostaju i novi raspored će javiti preklapanje. To se rješava ručno u adminu.
- Skupinu piši do kraja (20A, 20B). Samo "20" robot razriješi po prošlom kolu, a ako ne može, javi grešku umjesto da pogađa.
- Kamera je zadana u `legacy_auto/postavke.json`. Za drugu kameru: Actions, "unos rasporeda (Dobermann)", Run workflow, polje kamera.
- U Wordu nema godine. Robot uzima tekuću, a oko Nove godine iduću.
- Repo je javan. Word fajl u svojstvima nosi ime autora.
- `primjer-28-29-11.csv` je primjer csv oblika (stari raspored, provjera ga odbija jer je u prošlosti).
