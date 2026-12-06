"""Pruebas automatizadas para las animaciones de entrada (2 aplausos) y cierre (3 aplausos)."""
import os
from types import SimpleNamespace
from unittest.mock import Mock

from PyQt6 import sip
from PyQt6.QtCore import QEventLoop, QSettings, QTimer
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtWidgets import QApplication

import kalix_aplausos as aplausos
from disenos.isla.escena_aplausos import EscenaAplausos
from disenos.isla.isla import Island


_APP = None


def _app():
    global _APP
    if _APP is None:
        _APP = QApplication.instance() or QApplication([])
    return _APP


def _esperar_hasta(condicion, timeout_ms=1500):
    app = _app()
    bucle = QEventLoop()
    reloj = QTimer()
    reloj.setInterval(15)
    reloj.timeout.connect(lambda: bucle.quit() if condicion() else None)
    limite = QTimer()
    limite.setSingleShot(True)
    limite.timeout.connect(bucle.quit)
    reloj.start()
    limite.start(timeout_ms)
    if not condicion():
        bucle.exec()
    reloj.stop()
    limite.stop()
    app.processEvents()
    return condicion()


def _pixeles_visibles(escena, y0_frac, y1_frac):
    img = QImage(escena.size(), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    painter = QPainter(img)
    escena.render(painter)
    painter.end()
    h = img.height()
    w = img.width()
    y0 = max(0, int(h * y0_frac))
    y1 = min(h, int(h * y1_frac))
    conteo = 0
    for y in range(y0, y1, 2):
        for x in range(0, w, 2):
            if img.pixelColor(x, y).alpha() > 20:
                conteo += 1
    return conteo


def test_escena_aplausos_dibuja_todos_los_tramos_de_entrada_y_salida():
    _app()
    escena = EscenaAplausos()
    escena.resize(340, 600)

    # Entrada: 2 aplausos (abajo -> centro -> arriba en muesca)
    escena.modo = "entrada"
    for progreso, zona in (
        (0.08, (0.72, 1.00)),  # 1: gota emergiendo desde abajo
        (0.22, (0.45, 0.90)),  # 2: subiendo al centro
        (0.38, (0.35, 0.62)),  # 3: materializa en el centro con ojos cerrados
        (0.58, (0.35, 0.62)),  # 4: mira izquierda / derecha y parpadea
        (0.82, (0.05, 0.55)),  # 5: gotita subiendo a su posición
        (0.96, (0.00, 0.16)),  # 6: acoplado arriba en posición normal
    ):
        escena.progreso = progreso
        assert _pixeles_visibles(escena, *zona) > 25, f"Sin píxeles en entrada progreso={progreso}"

    # Salida: 3 aplausos (muesca con '!!' -> gotita bajando -> centro -> abajo)
    escena.modo = "salida"
    for progreso, zona in (
        (0.06, (0.00, 0.18)),  # 1: 3 aplausos detectados en muesca
        (0.26, (0.00, 0.18)),  # 2: caen dos '!' + cara incómoda en la muesca
        (0.46, (0.02, 0.55)),  # 3: se desprende en gotita
        (0.62, (0.35, 0.62)),  # 4: centro, cierra ojos y se licúa
        (0.78, (0.50, 0.95)),  # 5: baja estirándose hacia abajo
        (0.90, (0.78, 1.00)),  # 6: absorbido por el borde inferior
    ):
        escena.progreso = progreso
        assert _pixeles_visibles(escena, *zona) > 20, f"Sin píxeles en salida progreso={progreso}"

    escena.close()
    _app().processEvents()
    sip.delete(escena)


def test_isla_reproduce_entrada_y_cierre_de_aplausos(tmp_path):
    _app()
    ajustes = QSettings(str(tmp_path / "isla.ini"), QSettings.Format.IniFormat)
    isla = Island(ajustes, connected=False, media_enabled=False)
    isla.motion = True
    try:
        termino_entrada = []
        isla.reproducir_entrada_aplausos(duracion=90, al_terminar=lambda: termino_entrada.append(True))
        assert not isla.isVisible()
        assert isla.escena_aplausos is not None and isla.escena_aplausos.isVisible()
        assert _esperar_hasta(lambda: bool(termino_entrada))
        assert isla.isVisible()
        assert not isla.opened
        assert not isla.escena_aplausos.isVisible()

        # Ahora probamos el cierre desde estado desplegado
        isla.expand(True)
        termino_cierre = []
        isla.reproducir_cierre_aplausos(duracion=90, al_terminar=lambda: termino_cierre.append(True))
        assert not isla.isVisible()
        assert not isla.opened
        assert isla.escena_aplausos.isVisible()
        assert _esperar_hasta(lambda: bool(termino_cierre))
        assert not isla.isVisible()
        assert not isla.escena_aplausos.isVisible()
    finally:
        isla.close()
        _app().processEvents()
        sip.delete(isla)


def test_isla_respeta_movimiento_desactivado_en_aplausos(tmp_path):
    _app()
    ajustes = QSettings(str(tmp_path / "isla_sin_mov.ini"), QSettings.Format.IniFormat)
    isla = Island(ajustes, connected=False, media_enabled=False)
    isla.motion = False
    try:
        llamadas = []
        isla.reproducir_entrada_aplausos(al_terminar=lambda: llamadas.append("entrada"))
        assert calls_eq(llamadas, ["entrada"])
        assert isla.isVisible()
        assert isla.escena_aplausos is None

        isla.reproducir_cierre_aplausos(al_terminar=lambda: llamadas.append("salida"))
        assert calls_eq(llamadas, ["entrada", "salida"])
        assert not isla.isVisible()
    finally:
        isla.close()
        _app().processEvents()
        sip.delete(isla)


def test_entrada_independiente_conserva_el_ultimo_cuadro_hasta_la_entrega():
    _app()
    escena = EscenaAplausos()
    termino = Mock()
    try:
        escena.iniciar("entrada", duracion=90, al_terminar=termino, conservar_final=True)
        assert _esperar_hasta(lambda: termino.called)
        assert escena.progreso == 1
        assert escena.isVisible()
        escena.cancelar()
        assert not escena.isVisible()
    finally:
        escena.close()
        sip.delete(escena)


def test_saludo_persiste_para_la_primera_entrada_de_cada_dia(monkeypatch, tmp_path):
    from datetime import date
    from kalix_window import KalixWindow
    import kalix_sonidos_aplausos as sonidos

    calendario = Mock()
    calendario.today.side_effect = [date(2026, 12, 2), date(2026, 12, 2), date(2026, 12, 3)]
    reproducir = Mock()
    monkeypatch.setattr(sonidos, "data_root", lambda: tmp_path)
    monkeypatch.setattr(sonidos, "date", calendario)
    monkeypatch.setattr(sonidos, "reproducir_clip", reproducir)
    config = SimpleNamespace(get=lambda *clave: clave == ("System", "voice_enabled"))
    for _ in range(3):
        KalixWindow.saludar_por_aplausos(SimpleNamespace(config=config))
    assert [llamada.args for llamada in reproducir.call_args_list] == [("saludo",), ("saludo",)]


def calls_eq(actual, expected):
    return actual == expected


def test_lanzar_con_mostrar_marca_entorno_entrada_aplausos(monkeypatch, tmp_path):
    capturado = {}

    def popen_falso(cmd, **kwargs):
        capturado["cmd"] = cmd
        capturado["env"] = kwargs.get("env", {})
        return Mock()

    monkeypatch.setattr(aplausos, "data_root", lambda: tmp_path)
    monkeypatch.setattr(aplausos.subprocess, "Popen", popen_falso)

    aplausos.lanzar("--mostrar")
    assert capturado["env"].get("KALIX_ENTRADA_APLAUSOS") == "1"

    capturado.clear()
    aplausos.lanzar("--aplausos")
    assert "KALIX_ENTRADA_APLAUSOS" not in capturado["env"] or (
        os.environ.get("KALIX_ENTRADA_APLAUSOS") == capturado["env"].get("KALIX_ENTRADA_APLAUSOS")
    )


def test_ventana_apagar_por_aplausos_evita_doble_disparo():
    from kalix_window import KalixWindow

    cerrada = []
    isla_falsa = SimpleNamespace(
        reproducir_cierre_aplausos=Mock(side_effect=lambda **kw: kw["al_terminar"]()),
    )
    ventana_falsa = SimpleNamespace(
        modo_isla=True,
        isla=isla_falsa,
        config=SimpleNamespace(get=lambda *clave: clave == ("System", "voice_enabled")),
        close_application=lambda: cerrada.append(True),
    )

    KalixWindow.apagar_por_aplausos(ventana_falsa, duracion=80)
    KalixWindow.apagar_por_aplausos(ventana_falsa, duracion=80)

    isla_falsa.reproducir_cierre_aplausos.assert_called_once()
    assert isla_falsa.reproducir_cierre_aplausos.call_args.kwargs["despedir"] is True
    assert cerrada == [True]
