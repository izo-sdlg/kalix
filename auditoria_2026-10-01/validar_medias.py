"""Ejecuta pytest con almacenamiento temporal y sin cargar secretos personales."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
import dotenv
dotenv.load_dotenv = lambda *args, **kwargs: False
import kalix_paths
import pytest

with TemporaryDirectory(prefix="kalix_medias_") as temporal:
    datos = Path(temporal) / "datos"
    datos.mkdir()
    kalix_paths.data_root = lambda: datos
    os.chdir(temporal)
    archivos = [str(RAIZ / nombre) for nombre in sys.argv[1:]] or [str(RAIZ / "tests")]
    try:
        resultado = pytest.main([*archivos, "-q", "-p", "no:cacheprovider",
                                 "--rootdir", str(RAIZ), "--basetemp", str(Path(temporal) / "pytest")])
    finally:
        os.chdir(RAIZ)
sys.exit(resultado)
