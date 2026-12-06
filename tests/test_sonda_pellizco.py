from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from gestos_engine import LLAVE
from gestos_registro import cargar_toma, reproducir_toma
from herramientas import probar_pellizco as prueba
from tests.test_gestos import mano
from tests.test_sonda_gestos import resultado


def preparar(monkeypatch, fallo=False, esc=False, clic_no_pedido=False):
    reloj = SimpleNamespace(t=0., titulo="", clic_extra=False)
    cap, detector = Mock(), Mock()

    def leer():
        reloj.t += .1
        return True, np.zeros((480, 640, 3), dtype=np.uint8)

    def procesar(*args):
        if fallo:
            raise RuntimeError("detector roto")
        cerrar = "PELLIZCO: MANTEN" in reloj.titulo
        if (clic_no_pedido and reloj.titulo == "MANO ABIERTA Y QUIETA"
                and reloj.t >= .5 and not reloj.clic_extra):
            cerrar = True
            reloj.clic_extra = True
        return resultado([mano(LLAVE, x=.2), mano(separacion=.2 if cerrar else 1., x=.7)])

    cap.read.side_effect = leer
    cap.reloj_prueba = reloj
    monkeypatch.setattr(prueba, "time", SimpleNamespace(perf_counter=lambda: reloj.t))
    monkeypatch.setattr(prueba.sonda, "crear_detector", lambda **kw: (detector, procesar, None))
    monkeypatch.setattr(prueba.sonda, "abrir_camara", lambda indice: cap)
    monkeypatch.setattr(prueba.sonda, "_a_imagen_mp", lambda marco: marco)
    monkeypatch.setattr(prueba.sonda, "_dibujar_pareja", lambda *args: None)

    def cartel(marco, titulo, *args):
        reloj.titulo = titulo

    monkeypatch.setattr(prueba.sonda, "_cartel", cartel)
    for nombre in ("namedWindow", "setWindowProperty", "imshow", "destroyAllWindows"):
        monkeypatch.setattr(prueba.sonda.cv2, nombre, Mock())
    monkeypatch.setattr(prueba.sonda.cv2, "waitKey", lambda *args: 27 if esc else -1)
    return cap, detector


def pasos_cortos():
    return [dict(p, duracion=.6) for p in prueba.pasos_pellizco()]


@pytest.mark.parametrize("confirmar", [False, True])
def test_guion_completo_cuenta_cinco_cierres_y_se_reproduce(monkeypatch, tmp_path, confirmar):
    cap, detector = preparar(monkeypatch)
    ruta = tmp_path / "pellizco.json"
    prueba.ejecutar(guardar=ruta, arranque=0., pasos=pasos_cortos(), confirmar_cierre=confirmar)
    toma = cargar_toma(ruta)
    rs = toma["resumen"]["pasos"]
    assert toma["resumen"]["motivo_fin"] == "tiempo_completado"
    assert [r["clics"] for r in rs if r["id"].startswith("cerrar_")] == [1] * 5
    assert all(r["clics"] == 0 for r in rs if not r["clics_esperados"])
    assert all(r["cobertura"] == 1 for r in rs)
    assert len(reproducir_toma(toma)["eventos"]) == 5
    assert reproducir_toma(toma)["diferencias"] == []
    cap.release.assert_called_once()
    detector.close.assert_called_once()


def test_un_clic_no_pedido_no_se_confunde_con_un_cierre_voluntario(monkeypatch, tmp_path):
    preparar(monkeypatch, clic_no_pedido=True)
    ruta = tmp_path / "clic_extra.json"
    prueba.ejecutar(guardar=ruta, arranque=0., pasos=pasos_cortos())
    toma = cargar_toma(ruta)
    negativa = toma["resumen"]["pasos"][0]
    assert negativa["clics_esperados"] == 0
    assert negativa["clics"] == 1
    assert negativa["pellizco_minimo"] < .48
    assert reproducir_toma(toma)["diferencias"] == []


@pytest.mark.parametrize("esc,fallo", [(True, False), (False, True)])
def test_abortar_o_fallar_guarda_toma_incompleta_y_libera_recursos(monkeypatch, tmp_path, esc, fallo):
    cap, detector = preparar(monkeypatch, esc=esc, fallo=fallo)
    ruta = tmp_path / "incompleta.json"
    if fallo:
        with pytest.raises(RuntimeError, match="detector roto"):
            prueba.ejecutar(guardar=ruta, arranque=0.)
    else:
        prueba.ejecutar(guardar=ruta, arranque=0.)
    toma = cargar_toma(ruta)
    assert toma["resumen"]["motivo_fin"] == ("error" if fallo else "esc")
    assert all(r["fotogramas"] == 0 for r in toma["resumen"]["pasos"])
    cap.release.assert_called_once()
    detector.close.assert_called_once()


def test_fallo_de_cierre_no_oculta_error_del_detector_ni_pierde_registro(monkeypatch, tmp_path):
    cap, detector = preparar(monkeypatch, fallo=True)
    detector.close.side_effect = RuntimeError("detector no cierra")
    ruta = tmp_path / "fallo_y_cierre.json"
    with pytest.raises(RuntimeError, match="detector roto"):
        prueba.ejecutar(guardar=ruta, arranque=0.)
    toma = cargar_toma(ruta)
    assert toma["resumen"]["motivo_fin"] == "error"
    assert toma["resumen"]["errores_limpieza"][0]["recurso"] == "detector"
    cap.release.assert_called_once()
    prueba.sonda.cv2.destroyAllWindows.assert_called_once()


def test_el_reloj_no_consume_un_cierre_sin_pareja_o_sin_apertura():
    paso = dict(prueba.pasos_pellizco(1)[3], duracion=4.)
    reloj = prueba.RelojDeGuion([paso])
    abierto = {"habilitado": True, "pellizco_preparado": True}
    reloj.actualizar(0., abierto)
    reloj.actualizar(1., abierto)
    assert reloj.transcurrido == 1.
    reloj.actualizar(2., {"habilitado": False})
    reloj.actualizar(15., {"habilitado": False})
    reloj.actualizar(20., {"habilitado": True, "pellizco_preparado": False})
    assert reloj.transcurrido == 1.
    reloj.actualizar(21., abierto)
    assert reloj.transcurrido == 1.  # Recuperar permiso no suma el intervalo perdido.
    reloj.actualizar(23., abierto)
    assert reloj.transcurrido == 3.
    assert reloj.actualizar(24., abierto)[0] is None


def test_teclado_mide_tiempo_real_aunque_la_actora_no_se_vea():
    reloj = prueba.RelojDeGuion(prueba.pasos_teclado_raton())
    sin_pareja = {"habilitado": False}
    reloj.actualizar(0., sin_pareja, actividad={"teclas": 1})
    paso, restante, pausa = reloj.actualizar(10., sin_pareja, actividad={"teclas": 1})
    assert paso["id"] == "teclado"
    assert restante == 10.
    assert not pausa


def test_inputs_con_pareja_no_cuentan_el_tiempo_fuera_de_cuadro():
    reloj = prueba.RelojDeGuion(prueba.pasos_inputs_con_pareja())
    reloj.actualizar(0., {"habilitado": False}, actividad={"teclas": 10})
    reloj.actualizar(30., {"habilitado": False}, actividad={"teclas": 20})
    assert reloj.transcurrido == 0. and reloj.espera == "pareja"
    reloj.actualizar(31., {"habilitado": True}, actividad={"teclas": 20})
    reloj.actualizar(36., {"habilitado": True}, actividad={"teclas": 25})
    assert reloj.transcurrido == 5.
    reloj.actualizar(70., {"habilitado": False}, actividad={"teclas": 80})
    assert reloj.transcurrido == 5.


def test_actividad_con_permiso_no_incluye_teclas_de_la_pausa():
    pasos = prueba.pasos_inputs_con_pareja()
    fotogramas = [{"contexto": {"paso": "teclado", "actividad": {"teclas": n}},
                   "diagnostico": {"habilitado": permiso}, "manos": [], "intenciones": []}
                  for n, permiso in [(10, False), (20, False), (21, True), (22, True)]]
    resumen = prueba.resumir_pasos(pasos, fotogramas)[0]
    assert resumen["actividad_con_permiso"]["teclas"] == 2


def test_cierre_confirmado_espera_el_evento_antes_de_medir_sostenido():
    paso = dict(prueba.pasos_pellizco(1)[3], esperar_cierre=True, duracion=3.)
    reloj = prueba.RelojDeGuion([paso])
    abierto = {"habilitado": True, "pellizco_preparado": True, "cerrado": False}
    cerrado = dict(abierto, cerrado=True)
    reloj.actualizar(0., abierto)
    reloj.actualizar(12., abierto)
    assert reloj.transcurrido == 0.
    assert reloj.espera == "cierre"
    reloj.actualizar(13., cerrado, ["gesto_clic"])
    reloj.actualizar(14., cerrado)
    assert reloj.transcurrido == 1.
    reloj.actualizar(15., abierto)
    assert reloj.transcurrido == 1.
    assert reloj.espera == "sostener"
    reloj.actualizar(16., cerrado)
    assert reloj.actualizar(18., cerrado)[0] is None


def test_teclado_no_comienza_sin_una_tecla_recibida():
    reloj = prueba.RelojDeGuion(prueba.pasos_teclado_raton())
    reloj.actualizar(0., {"habilitado": False})
    reloj.actualizar(25., {"habilitado": False})
    assert reloj.transcurrido == 0.
    assert reloj.espera == "tecla"
    reloj.actualizar(26., {"habilitado": False}, actividad={"teclas": 1})
    assert reloj.transcurrido == 0.
    assert reloj.actualizar(46., {"habilitado": False}, actividad={"teclas": 5})[0]["id"] == "raton"


def test_teclado_y_raton_guardan_cantidades_sin_guardar_teclas(monkeypatch, tmp_path):
    cap, _ = preparar(monkeypatch)
    callback = {}
    monkeypatch.setattr(prueba.sonda.cv2, "setMouseCallback",
                        lambda titulo, fn: callback.update(fn=fn))
    pasos_actividad = prueba.pasos_teclado_raton()
    monkeypatch.setattr(prueba, "pasos_teclado_raton",
                        lambda: [dict(p, duracion=.6) for p in pasos_actividad])

    def tecla(*args):
        if cap.reloj_prueba.titulo == "ESCRIBE CON LA ACTORA":
            return ord("a")
        if cap.reloj_prueba.titulo == "USA EL RATON CON LA ACTORA":
            callback["fn"](prueba.sonda.cv2.EVENT_MOUSEMOVE, 5, 10, 0, None)
            callback["fn"](prueba.sonda.cv2.EVENT_LBUTTONDOWN, 5, 10, 0, None)
        return -1

    monkeypatch.setattr(prueba.sonda.cv2, "waitKey", tecla)
    ruta = tmp_path / "actividad.json"
    prueba.ejecutar(guardar=ruta, arranque=0., pasos=pasos_cortos(), teclado_raton=True)
    toma = cargar_toma(ruta)
    actividad = toma["resumen"]["actividad"]
    assert actividad["teclado"]["teclas"] > 0
    assert actividad["raton"]["movimientos_raton"] > 0
    assert actividad["raton"]["pulsaciones_raton"] > 0
    assert any(f["contexto"].get("actividad", {}).get("teclas", 0) > 0
               for f in toma["fotogramas"])
    assert all(r["clics"] == 0 for r in toma["resumen"]["pasos"][-2:])
    assert reproducir_toma(toma)["diferencias"] == []
