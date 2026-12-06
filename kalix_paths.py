"""Rutas estables para recursos y datos de la distribución portátil de KALIX."""
from pathlib import Path
import sys


def project_root():
    """Recursos del código fuente o del bundle de PyInstaller."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)).resolve()
    return Path(__file__).resolve().parent


def data_root():
    """Datos junto al proyecto o al ejecutable portátil, independientes de cwd."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return project_root()


def data_path(nombre):
    return str(data_root() / nombre)
