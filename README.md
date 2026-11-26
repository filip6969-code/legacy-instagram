# Legacy Sports – automatski Instagram storyji

Svaki sat (GitHub Actions) skripta povuče utakmice s javnog Legacy API-ja i sama objavi storyje na @legacysports.app:

- **ujutro od 7:00** pregled dana za svaku ligu s 2+ utakmice
- **do 3 sata prije početka** story za svaku utakmicu (osim liga u `no_match_stories`, npr. Dobermann ima samo pregled)

Ništa se ne objavljuje dvaput (`state.json`). Slike se spremaju u `docs/stories/<datum>/` i brišu nakon 14 dana.

Instagram API ne dopušta link sticker na automatskim storyjima, zato je u biou link na stranicu
`docs/index.html` (GitHub Pages). Ona sama otvori utakmicu koja je upravo uživo, a ako ih je više ili nijedna, pokaže popis.

## Postavke

- `config.json`: Instagram ID, sat pregleda, koliko sati prije utakmice ide story, lige bez pojedinačnih storyja, lige koje se preskaču
- GitHub → Settings → Secrets and variables → Actions:
  - secret `IG_TOKEN`: token iz Meta appa (LegacySports App → Instagram API → API setup with Unified login → Generate token)
  - variable `DRY_RUN` = `1`: samo pravi slike, ne objavljuje (za probu). Obriši ili stavi `0` za pravu objavu.

## Ručno

- Actions → Instagram storyji → Run workflow, `mode: check` provjeri token
- lokalno: `pip install playwright && python -m playwright install chromium`, pa `python publish.py` (bez tokena je samo proba)
