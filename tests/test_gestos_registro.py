import json
import subprocess
import sys
from pathlib import Path

import pytest

from gestos_engine import InterpreteDeGestos, LLAVE
from gestos_registro import RegistroDeGestos, cargar_toma, reproducir_toma
from tests.test_gestos import mano


def grabar(tmp_path):
    interprete = InterpreteDeGestos(exigir_candado=True)
    registro = RegistroDeGestos(interprete, origen=42.0)
    llave = mano(LLAVE, x=.2)
    secuencia = [[llave, mano(x=.7)]] * 3 + [[mano(separacion=.2, x=.7), llave],
                 [], [llave, mano(separacion=.2, x=.7)]]
    for n, manos in enumerate(secuencia):
        for m in manos:
            m.tamano = (640, 480)
        ahora = 42 + n / 15
        salida = interprete.observar(manos, ahora)
        registro.anotar(manos, ahora, salida, interprete.diagnostico)
    ruta = tmp_path / "toma.json"
    registro.guardar(ruta, fotogramas=len(secuencia))
    return ruta


def test_guardar_y_reproducir_preserva_geometria_orden_y_parpadeos(tmp_path):
    toma = cargar_toma(grabar(tmp_path))
    assert toma["fotogramas"][4]["manos"] == []
    assert toma["fotogramas"][3]["diagnostico"]["actor"] == 0
    assert toma["fotogramas"][3]["manos"][0]["tamano"] == [640, 480]
    informe = reproducir_toma(toma)
    assert [e["intencion"] for e in informe["eventos"]] == ["gesto_clic"]
    assert informe["diferencias"] == []
    assert len(informe["transiciones"]) == 3


def test_configuracion_alternativa_muestra_que_clic_cambia(tmp_path):
    toma = cargar_toma(grabar(tmp_path))
    informe = reproducir_toma(toma, {"umbral_cierre": .1})
    assert informe["eventos"] == []
    assert informe["diferencias"][0]["grabado"] == ["gesto_clic"]


@pytest.mark.parametrize("mutacion", ["tiempo", "puntos", "nan", "tamano"])
def test_no_reproduce_datos_corruptos(tmp_path, mutacion):
    toma = cargar_toma(grabar(tmp_path))
    if mutacion == "tiempo":
        toma["fotogramas"][1]["t"] = 0
    elif mutacion == "puntos":
        toma["fotogramas"][0]["manos"][0]["puntos"] = []
    elif mutacion == "nan":
        toma["fotogramas"][0]["manos"][0]["puntos"][0][0] = float("nan")
    else:
        toma["fotogramas"][0]["manos"][0]["tamano"] = [640, 0]
    with pytest.raises(ValueError):
        reproducir_toma(toma)


def test_no_inventa_secuencia_para_un_retrato_antiguo(tmp_path):
    ruta = tmp_path / "vieja.json"
    ruta.write_text('{"fotogramas": 100, "disparos": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="retratos antiguos"):
        cargar_toma(ruta)


def test_cli_sin_camara_verifica_y_guarda_el_informe(tmp_path):
    ruta = grabar(tmp_path)
    informe = tmp_path / "informe.json"
    script = Path(__file__).resolve().parents[1] / "herramientas" / "reproducir_gestos.py"
    resultado = subprocess.run([sys.executable, str(script), str(ruta), "--verificar",
                                "--guardar", str(informe)], capture_output=True, text=True)
    assert resultado.returncode == 0, resultado.stderr
    assert json.loads(informe.read_text(encoding="utf-8"))["diferencias"] == []
    config = tmp_path / "config.json"
    config.write_text('{"umbral_cierre": 0.1}', encoding="utf-8")
    cambiado = subprocess.run([sys.executable, str(script), str(ruta), "--verificar",
                               "--config", str(config)], capture_output=True, text=True)
    assert cambiado.returncode == 1


def test_reproduccion_no_importa_mediapipe_cv2_ni_acciones(tmp_path):
    ruta = grabar(tmp_path)
    codigo = ("import sys; sys.modules.update({n:None for n in "
              "('cv2','mediapipe','pyautogui')}); "
              "from gestos_registro import cargar_toma,reproducir_toma; "
              "assert not reproducir_toma(cargar_toma(sys.argv[1]))['diferencias']")
    resultado = subprocess.run([sys.executable, "-c", codigo, str(ruta)],
                                capture_output=True, text=True)
    assert resultado.returncode == 0, resultado.stderr
