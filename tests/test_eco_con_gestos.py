"""Una síntesis fallida no debe aprobar eco aunque no haya transcripciones."""
import json
import sys
import time
from unittest.mock import Mock

from herramientas import probar_eco_con_gestos, medir_eco
from tests.test_medir_eco import VozFalsa, ConfigFalsa


def test_pregunta_larga_visible_entera_en_el_aviso():
    import cv2
    texto = "DI AHORA: EXPLICAME COMO SE PRODUCE LA LLUVIA Y POR QUE ALGUNAS NUBES DEJAN CAER AGUA MIENTRAS OTRAS PASAN SIN LLOVER"
    lineas = probar_eco_con_gestos.lineas_instruccion(texto, 616)
    assert len(lineas) > 1
    assert " ".join(lineas) == texto
    assert all(cv2.getTextSize(linea, cv2.FONT_HERSHEY_SIMPLEX, .5, 1)[0][0] <= 616 for linea in lineas)


def test_sin_reproduccion_real_el_cero_de_eco_no_es_una_medicion_valida(monkeypatch, tmp_path):
    import cv2
    import gestos_camara
    from vision_engine import CamaraCompartida

    voz = VozFalsa()
    voz.is_playing = False
    voz.recognizer.listen = Mock()
    voz._es_eco = Mock(return_value=False)
    voz._apuntar_lo_dicho = Mock()
    voz.cancelar_escucha = Mock()
    # Como speak_blocking() cuando falla la síntesis: vuelve sin reproducir.
    voz.speak_blocking = Mock()
    monkeypatch.setattr(medir_eco, "motor_real", lambda args: (voz, ConfigFalsa(), None))
    monkeypatch.setattr(medir_eco, "SEGUNDOS_DE_COLA", .02)
    monkeypatch.setattr(cv2, "imshow", lambda *args: None)
    monkeypatch.setattr(cv2, "waitKey", lambda *args: (time.sleep(.005) or -1))
    monkeypatch.setattr(cv2, "destroyAllWindows", lambda: None)
    abrir = Mock(side_effect=AssertionError("El control sin gestos no abre cámara"))
    monkeypatch.setattr(CamaraCompartida, "_abrir_webcam", abrir)
    bucle = Mock(side_effect=AssertionError("El control sin gestos no crea detector"))
    monkeypatch.setattr(gestos_camara, "BucleDeGestos", bucle)
    ruta = tmp_path / "eco_sin_sonido.json"
    monkeypatch.setattr(sys, "argv", ["probar_eco_con_gestos.py", "--sin-gestos",
                                      "--frases", "1", "--arranque", "0",
                                      "--guardar", str(ruta)])
    assert probar_eco_con_gestos.main() == 1
    informe = json.loads(ruta.read_text(encoding="utf-8"))
    assert informe["resumen"]["por_minuto"] == 0
    assert informe["valida"] is False
    assert informe["reproducciones"] == []
    assert voz.apagado
    assert not informe["escucha_activa_al_final"]
    abrir.assert_not_called()
    bucle.assert_not_called()
