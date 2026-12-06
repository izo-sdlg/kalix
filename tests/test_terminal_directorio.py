"""La navegación de terminal usa su propio directorio, sin cambiar el proceso."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from terminal_agent import TerminalAgent


def test_rutas_relativas_siguen_el_directorio_del_agente(tmp_path, monkeypatch):
    trabajo = tmp_path / "trabajo"
    scripts = trabajo / "scripts"
    subcarpeta = trabajo / "sub carpeta"
    proceso = tmp_path / "proceso"
    for carpeta in (scripts, subcarpeta, proceso):
        carpeta.mkdir(parents=True)
    monkeypatch.chdir(proceso)
    agente = TerminalAgent(directorio_trabajo=str(scripts))

    assert "Directorio de trabajo" in agente.cambiar_directorio("..")
    assert Path(agente.directorio) == trabajo
    agente.cambiar_directorio('"sub carpeta"')
    assert Path(agente.directorio) == subcarpeta
    assert Path.cwd() == proceso


def test_destino_absoluto_conserva_su_ruta(tmp_path, monkeypatch):
    actual = tmp_path / "actual"
    destino = tmp_path / "destino"
    for carpeta in (actual, destino):
        carpeta.mkdir()
    monkeypatch.chdir(tmp_path)
    agente = TerminalAgent(directorio_trabajo=str(actual))

    agente.cambiar_directorio(str(destino))

    assert Path(agente.directorio) == destino
    assert Path.cwd() == tmp_path


def test_carpeta_inexistente_no_cambia_el_directorio(tmp_path):
    agente = TerminalAgent(directorio_trabajo=str(tmp_path))

    assert "no existe" in agente.cambiar_directorio("inexistente")
    assert Path(agente.directorio) == tmp_path
