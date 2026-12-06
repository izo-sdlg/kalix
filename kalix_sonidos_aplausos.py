"""Efectos y frases locales para las entradas y salidas de KALIX."""
from contextlib import closing
from datetime import date
import sqlite3

from kalix_paths import data_root, project_root


def primer_saludo_del_dia():
    carpeta = data_root() / ".kalix-preview"
    try:
        carpeta.mkdir(exist_ok=True)
        with closing(sqlite3.connect(carpeta / "saludos-aplausos.sqlite3", timeout=.2)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS saludos (dia TEXT PRIMARY KEY)")
            registro = db.execute("INSERT OR IGNORE INTO saludos VALUES (?)", (date.today().isoformat(),))
            return registro.rowcount == 1
    except (OSError, sqlite3.Error):
        return False


def reproducir_clip(nombre):
    try:
        import winsound

        ruta = project_root() / "disenos" / "isla" / "sonidos" / f"aplausos-{nombre}.wav"
        winsound.PlaySound(str(ruta), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except (ImportError, OSError, RuntimeError):
        return False
