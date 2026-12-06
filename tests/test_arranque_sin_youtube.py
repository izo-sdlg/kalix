"""Las acciones locales funcionan sin importar el cliente de YouTube."""
import subprocess
import sys
from pathlib import Path


def test_controlador_importa_sin_youtube_y_lo_carga_solo_al_usarlo():
    codigo = """
import sys
from types import SimpleNamespace
sys.modules['pywhatkit'] = None
from system_controller import SystemController
controlador = SystemController.__new__(SystemController)
assert 'problema' in controlador.reproducir_en_youtube('musica')
llamadas = []
sys.modules['pywhatkit'] = SimpleNamespace(playonyt=llamadas.append)
assert controlador.reproducir_en_youtube('mi musica') == 'Reproduciendo mi musica en YouTube.'
assert llamadas == ['mi musica']
"""
    resultado = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True,
                               cwd=Path(__file__).resolve().parents[1])
    assert resultado.returncode == 0, resultado.stderr
