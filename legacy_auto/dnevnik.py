"""Dnevnik: staro stanje prije svakog PATCH-a (jsonl), plan dry runa, izvještaj i redovi za LOG_IZMJENA.md.

Fajlovi u out_dir() (logs/v2 ili LEGACY_OUT):
  <robot>.jsonl            staro stanje i rezultat svake izmjene (samo apply, samo se dopisuje)
  <robot>_plan.json        što bi dry napravio (prepisuje se svakim runom)
  <robot>_zadnji.md        izvještaj zadnjeg runa (prepisuje se)
  LOG_IZMJENA_redovi.md    gotovi redovi za docs/LOG_IZMJENA.md (samo se dopisuje, da se ništa ne izgubi između runova)
"""
import datetime as dt, json, os, sys

from . import postavke

UTC = dt.timezone.utc


def sada():
    return dt.datetime.now(UTC)


class Dnevnik:
    def __init__(self, robot, mode='dry', out=None):
        self.robot, self.mode = robot, mode
        self.out = out or postavke.out_dir()
        os.makedirs(self.out, exist_ok=True)
        self.planovi, self.redovi_log = [], []

    def put(self, ime):
        return os.path.join(self.out, ime)

    def zapisi(self, red):
        """Jedan red u <robot>.jsonl, odmah na disk. Ako ovo padne, PATCH se ne šalje (vidi Pixellot.promijeni)."""
        red = dict({'t': sada().isoformat(timespec='seconds'), 'robot': self.robot}, **red)
        with open(self.put(self.robot + '.jsonl'), 'a', encoding='utf-8') as f:
            f.write(json.dumps(red, ensure_ascii=False, default=str) + '\n')
            f.flush()
            os.fsync(f.fileno())

    def plan(self, red):
        self.planovi.append(dict({'t': sada().isoformat(timespec='seconds')}, **red))

    def log_izmjena(self, tekst):
        self.redovi_log.append(f"- {sada():%Y-%m-%d %H:%M} UTC ({self.robot}): {tekst}")

    def izvjestaj(self, linije):
        tekst = '\n'.join(linije) + '\n'
        print(tekst, flush=True)
        if os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
                f.write(tekst)
        with open(self.put(self.robot + '_zadnji.md'), 'w', encoding='utf-8') as f:
            f.write(tekst)

    def zatvori(self):
        with open(self.put(self.robot + '_plan.json'), 'w', encoding='utf-8') as f:
            json.dump({'robot': self.robot, 'mode': self.mode, 'vrijeme': sada().isoformat(timespec='seconds'),
                       'plan': self.planovi}, f, ensure_ascii=False, indent=1, default=str)
        if self.redovi_log:
            with open(self.put('LOG_IZMJENA_redovi.md'), 'a', encoding='utf-8') as f:
                f.write('\n'.join(self.redovi_log) + '\n')


def utf8_ispis():
    """Windows konzola je cp1252 i puca na č, ć, š."""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
