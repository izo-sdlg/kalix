"""
Tests de la interfaz de KALIX: ventana, HUD y Panel de Control.

Por qué existe este archivo
---------------------------
Los 618 tests que había cubrían el despachador, la voz y el registro de
intenciones — todo lo que se puede probar sin pintar nada. La interfaz
quedaba fuera, y ahí es exactamente donde estaban los fallos que un
usuario nota: teclas anunciadas que no existían, un micrófono con dos
estados que se separaban, ajustes que se guardaban y no los leía nadie.

Ninguno de esos fallos rompía un test. Este archivo cierra ese hueco.

Cómo funciona
-------------
Qt corre con la plataforma `offscreen`: se construyen ventanas de verdad,
con sus widgets y sus señales, pero no se pinta ninguna ventana en
pantalla ni hace falta un escritorio.

Los motores pesados (micrófono, cámara, ChromaDB, Whisper) se sustituyen
por dobles ANTES de importar kalix_window, igual que hace tests/arnes.py.
Sin eso, construir la ventana abriría el micrófono de verdad y KALIX se
pondría a escuchar en mitad de la suite.
"""
import os
import sys
import types
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

# Debe ir antes de importar cualquier cosa de PyQt6.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PyQt6.QtWidgets", reason="La interfaz necesita PyQt6")

from PyQt6.QtWidgets import QApplication  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QKeySequence  # noqa: E402

import kalix_paletas  # noqa: E402
from config_manager import ConfigManager  # noqa: E402
from kalix_overlay import KalixOverlay  # noqa: E402


# ==========================================================
# 🧰 ANDAMIO
# ==========================================================
@pytest.fixture(scope="session")
def app():
    """Una sola QApplication para toda la sesión: Qt no admite dos."""
    aplicacion = QApplication.instance() or QApplication(sys.argv)
    # El sandbox de Windows no enumera las fuentes instaladas para Qt offscreen.
    from PyQt6.QtGui import QFontDatabase
    for nombre in ("segoeui.ttf", "seguisb.ttf"):
        ruta_fuente = Path("C:/Windows/Fonts") / nombre
        if ruta_fuente.is_file():
            QFontDatabase.addApplicationFont(str(ruta_fuente))
    yield aplicacion


@pytest.fixture
def config_aislada(tmp_path, monkeypatch):
    """
    Un ConfigManager que escribe en un archivo temporal.

    Sin esto, cualquier test que guarde ajustes pisaría el
    kalix_config.json real del usuario.
    """
    destino = tmp_path / "kalix_config.json"
    import kalix_paths
    monkeypatch.setattr(kalix_paths, "data_root", lambda: tmp_path)
    original = ConfigManager.__init__

    def init_aislado(self, config_file="kalix_config.json"):
        original(self, str(destino))

    monkeypatch.setattr(ConfigManager, "__init__", init_aislado)
    return destino


class NucleoFalso:
    """Lo mínimo que la ventana le pide al hilo neural."""

    def __init__(self):
        self.modo_silencio = False
        self.gestos_activos = False
        self.comandos = []
        self.estudiante = types.SimpleNamespace(activo=False)
        self.voice = types.SimpleNamespace(
            is_speaking=False, speech_id=0, last_speech_text="",
            palabras=[], posicion_ms=lambda: -1,
        )
        self.manos = types.SimpleNamespace(
            capturar_pantalla=lambda carpeta: ("captura falsa", None))

    def procesar_comando_manual(self, texto):
        self.comandos.append(texto)

    def cambiar_sensibilidad_gestos(self, valor):
        self.sensibilidad_gestos = valor


@pytest.fixture
def ventana(app, config_aislada, monkeypatch, request):
    """
    Una KalixWindow real, con los arranques de hardware desactivados.

    Se parchean los cinco `_start_*` en la CLASE antes de instanciar: son
    los que abren micrófono, cámara, hilos de red y el espía global de
    teclado. Todo lo demás -widgets, señales, atajos, paleta- se
    construye de verdad, que es lo que se quiere probar.
    """
    import kalix_window

    # Estas pruebas de widgets no necesitan consultar el registro de Windows.
    monkeypatch.setattr(kalix_window.KalixWindow, "check_autostart", lambda self: False)

    for metodo in ("_start_heartbeat", "_start_network_scanner",
                   "_start_scheduler", "_arrancar_atajo_de_emergencia"):
        monkeypatch.setattr(kalix_window.KalixWindow, metodo,
                            lambda self: None, raising=True)

    def neural_falso(self):
        self.neural = NucleoFalso()
        self.lector_nivel = None
        self._refrescar_chips()

    monkeypatch.setattr(kalix_window.KalixWindow, "_start_neural_engine",
                        neural_falso, raising=True)
    # El motor de macros toma pynput; no hace falta para probar la interfaz.
    monkeypatch.setattr(kalix_window, "MacroEngine",
                        lambda *a, **k: types.SimpleNamespace(grabando=False),
                        raising=True)

    w = kalix_window.KalixWindow(modo_isla=getattr(request, "param", False))
    yield w
    # No dejar animaciones y ventanas huérfanas para el siguiente processEvents.
    from PyQt6 import sip
    from PyQt6.QtCore import QAbstractAnimation, QTimer
    for animacion in w.findChildren(QAbstractAnimation):
        animacion.stop()
    for temporizador in w.findChildren(QTimer):
        temporizador.stop()
    w.espacio.cerrar()
    if w.modo_isla and w.isla is not None:
        w.isla.finalizar()
        sip.delete(w.isla)
    else:
        sip.delete(w.mascota)
        sip.delete(w.overlay)
    sip.delete(w)


@pytest.fixture
def panel(app, config_aislada, ventana):
    """El Panel de Control colgado de una ventana de verdad."""
    from kalix_settings import SettingsWindow
    dialogo = SettingsWindow(ventana)
    yield dialogo
    dialogo.deleteLater()


# ==========================================================
# ⌨️ ATAJOS DE TECLADO
# ==========================================================
class TestAtajosDeVentana:
    """
    Las teclas F1, F2 y F3 estaban ANUNCIADAS en dos sitios y no existían
    en ninguno: no había un solo QShortcut en el proyecto. Y las dos
    listas se contradecían, así que ni siquiera se podía saber qué
    versión era la buena.
    """

    def test_las_tres_teclas_existen_de_verdad(self, ventana):
        teclas = {a.key().toString() for a in ventana.atajos_ventana}
        assert teclas == {"F1", "F2", "F3"}

    def test_son_de_la_aplicacion_y_no_del_sistema(self, ventana):
        """
        Deliberadamente NO globales: secuestrar F1 en todo Windows le
        quitaría la ayuda a cualquier otro programa. El único atajo
        global es el freno de emergencia, que sí lo necesita.
        """
        for atajo in ventana.atajos_ventana:
            assert atajo.context() == Qt.ShortcutContext.ApplicationShortcut

    def test_la_tarjeta_de_atajos_dice_lo_mismo_que_hace(self, ventana):
        """La tarjeta se construye desde la misma tabla que los QShortcut."""
        for tecla, accion, nombre in ventana.ATAJOS_VENTANA:
            assert ventana.val_atajos[accion].text() == tecla

    def test_la_ventana_y_el_hud_no_se_contradicen(self, ventana):
        """
        El HUD pinta la tecla al lado de cada acción. Antes decía
        F1=Modo estudiante mientras la ventana decía F1=HUD macros.
        """
        hud = ventana.overlay
        pintado_en_el_hud = {
            fila.lbl_atajo.text(): fila.lbl_nombre.text()
            for fila in hud.filas if fila.lbl_atajo.text()
        }
        assert pintado_en_el_hud["F1"] == "Modo estudiante"
        assert pintado_en_el_hud["F2"] == "Captura de pantalla"
        assert pintado_en_el_hud["F3"] == "Silenciar micrófono"

        de_la_ventana = {t: a for t, a, _ in ventana.ATAJOS_VENTANA}
        assert de_la_ventana == {
            "F1": "modo_estudiante",
            "F2": "captura",
            "F3": "toggle_microfono",
        }

    def test_f3_silencia_el_microfono(self, ventana):
        assert ventana.neural.modo_silencio is False
        ventana._manejar_accion_overlay("toggle_microfono")
        assert ventana.neural.modo_silencio is True
        ventana._manejar_accion_overlay("toggle_microfono")
        assert ventana.neural.modo_silencio is False

    def test_f1_pide_el_modo_estudiante_por_el_camino_normal(self, ventana):
        ventana._manejar_accion_overlay("modo_estudiante")
        assert ventana.neural.comandos == ["modo estudiante"]


# ==========================================================
# 🎤 UN SOLO ESTADO DEL MICRÓFONO
# ==========================================================
class TestMicrofonoSincronizado:
    """
    El HUD llevaba su propio booleano. Silenciabas desde la ventana y la
    fila del HUD seguía diciendo "Silenciar micrófono": pulsarla volvía a
    silenciar en vez de reactivar, y hacían falta dos clics para deshacer
    uno.
    """

    def test_silenciar_desde_la_ventana_se_ve_en_el_hud(self, ventana):
        ventana._alternar_microfono()
        assert ventana.neural.modo_silencio is True
        assert ventana.overlay.micro_silenciado is True
        assert ventana.overlay.fila_mic.lbl_nombre.text() == "Micrófono silenciado"

    def test_el_boton_de_verdad_funciona_al_pulsarlo(self, ventana):
        """
        No basta con llamar al método: clicked() emite un booleano y Qt se
        lo pasa al primer parámetro del slot. Con la conexión directa, la
        bitácora decía "Micrófono silenciado desde False".
        """
        ventana.btn_micro.click()
        assert ventana.neural.modo_silencio is True
        registro = ventana.terminal_text.toPlainText()
        assert "desde la ventana" in registro
        assert "False" not in registro

    def test_silenciar_desde_el_hud_se_ve_en_la_ventana(self, ventana):
        ventana.overlay.toggle_microfono()      # emite la señal
        assert ventana.neural.modo_silencio is True
        assert ventana.btn_micro.nombre == "silencio"

    def test_un_clic_en_cada_sitio_deja_el_microfono_abierto(self, ventana):
        """El fallo original: dos clics en sitios distintos silenciaban dos veces."""
        ventana._alternar_microfono()           # silencia
        ventana.overlay.toggle_microfono()      # debe reactivar
        assert ventana.neural.modo_silencio is False
        assert ventana.overlay.micro_silenciado is False

    def test_el_vigia_recoge_el_silencio_puesto_por_voz(self, ventana):
        """
        "modo silencio" cambia neural.modo_silencio sin tocar ningún
        botón. El vigía de la voz, que late 30 veces por segundo, tiene
        que enterarse igual.
        """
        ventana.neural.modo_silencio = True
        ventana._vigilar_voz()
        assert ventana.overlay.micro_silenciado is True
        assert ventana.btn_micro.nombre == "silencio"

    def test_el_vigia_recoge_el_modo_estudiante_puesto_por_voz(self, ventana):
        ventana.neural.estudiante.activo = True
        ventana._vigilar_voz()
        assert ventana.overlay.fila_estudiante.activa is True

    def test_cambiar_de_paleta_no_reactiva_un_microfono_silenciado(self, ventana):
        """
        _aplicar_paleta() repintaba el botón con el color de señal sin
        mirar el estado: un micrófono silenciado volvía a verse activo.
        """
        ventana._alternar_microfono()
        ventana.paleta = kalix_paletas.obtener("hielo")
        ventana._aplicar_paleta()
        assert ventana.btn_micro.nombre == "silencio"


# ==========================================================
# 🛑 FRENO DE EMERGENCIA REMONTABLE
# ==========================================================
class TestIndicadorGestos:
    def test_sensibilidad_del_panel_aplica_y_se_conserva(self, ventana):
        menu = ventana.overlay.menu_gestos
        assert menu.sensibilidad.value() == 30
        menu.sensibilidad.setValue(20)
        assert ventana.neural.sensibilidad_gestos == 20
        menu._guardar()
        assert ventana.config.get("Gestos", "sensibilidad_puntero") == 20

    @pytest.mark.parametrize("diseno", [0, 1, 2])
    def test_disenos_muestran_camara_sin_solapar_diagnostico(self, ventana, app, diseno):
        import numpy as np
        menu = ventana.overlay.menu_gestos
        menu.diseno.setCurrentIndex(diseno)
        menu.set_estado("armado")
        menu.mostrar()
        app.processEvents()
        menu.set_vista({"rgb": np.zeros((480, 640, 3), np.uint8),
                        "manos": ["Llave: Palma abierta · 90%", "Actora: V de victoria · 85%"],
                        "diagnostico": {"habilitado": True, "pose": "Victory", "pose_veces": 2}},
                       "Atajo enviado: ventana al otro monitor")
        app.processEvents()
        assert not menu.camara.pixmap().isNull()
        assert menu.deteccion.y() > menu.camara.geometry().bottom()
        assert menu.ultima_accion.y() > menu.deteccion.geometry().bottom()
        menu.set_estado("apagado")
        assert menu._rgb is None
        assert menu.camara.pixmap().isNull()

    def test_menu_se_abre_al_activar_se_puede_reabrir_y_no_se_repite_al_armar(self, ventana):
        hud = ventana.overlay
        assert not hud.menu_gestos.isVisible()
        hud.set_estado_gestos("esperando_llave")
        assert hud.menu_gestos.isVisible()
        hud.menu_gestos.hide()
        hud.set_estado_gestos("armado")
        hud._aplicar_paleta()
        assert not hud.menu_gestos.isVisible()
        hud.fila_guia_gestos.pulsada.emit()
        assert hud.menu_gestos.isVisible()
        hud.set_estado_gestos("apagado")
        assert not hud.menu_gestos.isVisible()

    def test_comandos_disponibles_sin_selector_de_modo(self, ventana):
        menu = ventana.overlay.menu_gestos
        assert not hasattr(menu, "modo")
        assert not hasattr(menu, "botones_modo")
        assert "sin cambiar de modo" in menu.ayuda_control.text()

    @pytest.mark.parametrize("diseno,fondo", [(0, "#0c141b"), (1, "#f3f5f8"), (2, "#14121d")])
    def test_el_tema_global_no_pinta_bloques_grises(self, ventana, app, diseno, fondo):
        from PyQt6.QtCore import QPoint
        from PyQt6.QtGui import QPalette
        menu = ventana.overlay.menu_gestos
        menu.diseno.setCurrentIndex(diseno)
        menu.mostrar()
        app.processEvents()
        foto = menu.grab().toImage()
        for panel in (menu.izquierda, menu.derecha):
            punto = panel.mapTo(menu, QPoint(panel.width() - 8, 2))
            assert foto.pixelColor(punto).name() == fondo
        assert menu.deteccion.palette().color(QPalette.ColorRole.WindowText).name() == (
            "#182a3b" if diseno == 1 else "#e6f0f5" if diseno == 0 else "#f0ecfa")

    def test_el_boton_del_hud_activa_sin_depender_del_microfono(self, ventana):
        ventana.neural.modo_silencio = True
        ventana.overlay.fila_gestos.pulsada.emit()
        assert ventana.neural.comandos == ["activa los gestos"]
        assert ventana.neural.modo_silencio
        # La solicitud no inventa que la cámara ya está funcionando.
        assert ventana.overlay.lbl_gestos.text() == "Gestos · apagados"

    def test_el_boton_pide_apagado_segun_el_estado_real_del_nucleo(self, ventana):
        ventana.neural.gestos_activos = True
        ventana.overlay.fila_gestos.pulsada.emit()
        assert ventana.neural.comandos == ["desactiva los gestos"]

    def test_el_boton_sigue_al_candado_y_al_apagado_por_puno(self, ventana):
        for estado in ("esperando_llave", "armado"):
            ventana.overlay.set_estado_gestos(estado)
            assert ventana.overlay.fila_gestos.lbl_nombre.text() == "Desactivar gestos"
            assert ventana.overlay.fila_gestos.activa
        ventana.overlay.set_estado_gestos("apagado")
        assert ventana.overlay.fila_gestos.lbl_nombre.text() == "Activar gestos"
        assert not ventana.overlay.fila_gestos.activa

    def test_armar_muestra_el_hud_y_apagar_actualiza_su_indicador(self, ventana):
        ventana.neural.gestos_activos = True
        ventana.overlay.hide()
        ventana._actualizar_estado_gestos("armado")
        assert ventana.overlay.isVisible()
        assert ventana.overlay.lbl_gestos.text() == "Gestos · armado · puño para apagar"
        ventana.neural.gestos_activos = False
        ventana._actualizar_estado_gestos("armado")  # aviso tardío del hilo
        assert ventana.overlay.lbl_gestos.text() == "Gestos · apagados"

    def test_el_estado_de_voz_y_la_paleta_no_borran_el_candado(self, ventana):
        ventana.overlay.set_estado_gestos("esperando_llave")
        ventana.overlay.set_estado("hablando")
        ventana.overlay._aplicar_paleta()
        assert "esperando palma" in ventana.overlay.lbl_gestos.text()


class TestFrenoRemontable:
    """
    El atajo se montaba una sola vez, en el __init__. Cambiarlo en el
    Panel lo guardaba en el JSON y no lo vigilaba nadie — mientras el
    propio panel anunciaba "no hace falta reiniciar".
    """

    def test_la_ventana_sabe_remontarlo(self, ventana):
        assert hasattr(ventana, "remontar_atajo_de_emergencia")

    def test_remontar_cambia_la_combinacion_vigilada(self, ventana, monkeypatch):
        import kalix_window

        montados = []

        class AtajoFalso:
            def __init__(self, combinacion, al_frenar, al_apagar=None, **k):
                self.combinacion = combinacion
                self.motivo = ""
                self.activo = False

            def arrancar(self):
                self.activo = True
                montados.append(self.combinacion)
                return True

            def detener(self):
                self.activo = False

        monkeypatch.setattr(kalix_window, "AtajoDeEmergencia", AtajoFalso)

        ventana.atajo_emergencia = None
        assert ventana.remontar_atajo_de_emergencia("ctrl+shift+k") is True
        assert ventana.atajo_emergencia.combinacion == "ctrl+shift+k"
        assert montados == ["ctrl+shift+k"]

    def test_remontar_lo_mismo_no_hace_nada(self, ventana, monkeypatch):
        import kalix_window

        class AtajoFalso:
            def __init__(self, combinacion, al_frenar, al_apagar=None, **k):
                self.combinacion = combinacion
                self.motivo = ""
                self.activo = False

            def arrancar(self):
                self.activo = True
                return True

            def detener(self):
                self.activo = False

        monkeypatch.setattr(kalix_window, "AtajoDeEmergencia", AtajoFalso)
        ventana.atajo_emergencia = None
        ventana.remontar_atajo_de_emergencia("ctrl+shift+k")
        assert ventana.remontar_atajo_de_emergencia("ctrl+shift+k") is False

    def test_una_combinacion_mala_deja_el_freno_anterior_en_pie(self, ventana, monkeypatch):
        """
        Un freno que no existe y que el usuario cree tener es peor que no
        tenerlo. Si la combinación nueva no se puede montar, se vuelve a
        la de fábrica y se dice.
        """
        import kalix_window

        class AtajoQueSoloAceptaLoDeFabrica:
            def __init__(self, combinacion, al_frenar, al_apagar=None, **k):
                self.combinacion = combinacion
                self.motivo = "combinación no reconocida"
                self.activo = False

            def arrancar(self):
                self.activo = self.combinacion == "ctrl+shift+q"
                return self.activo

            def detener(self):
                self.activo = False

        monkeypatch.setattr(kalix_window, "AtajoDeEmergencia",
                            AtajoQueSoloAceptaLoDeFabrica)
        ventana.atajo_emergencia = None
        assert ventana.remontar_atajo_de_emergencia("tecla inventada") is False
        assert ventana.atajo_emergencia.combinacion == "ctrl+shift+q"
        assert ventana.atajo_emergencia.activo is True


# ==========================================================
# 🎛️ EL PANEL GUARDA TODO LO QUE LA VENTANA LEE
# ==========================================================
class TestPanelCubreLoQueSeLee:
    """
    Cuatro ajustes de apariencia (movimiento, densidad, tinte_estado,
    fondo_modo) y la carpeta de scripts se leían del JSON y no tenían
    ningún control: solo se podían tocar editando el archivo a mano.
    """

    #: Claves que la ventana lee de verdad y que, por tanto, el Panel
    #: tiene que poder escribir.
    CLAVES_GUI = (
        "theme", "opacity", "panel_alpha", "bg_image", "paleta",
        "espectro_forma", "espectro_tam", "texto_anim",
        "movimiento", "densidad", "tinte_estado", "fondo_modo",
    )

    def test_hay_un_control_por_cada_ajuste_de_apariencia(self, panel):
        controles = {
            "movimiento": "combo_movimiento",
            "densidad": "combo_densidad",
            "tinte_estado": "check_tinte",
            "fondo_modo": "combo_fondo_modo",
        }
        for clave, atributo in controles.items():
            assert hasattr(panel, atributo), f"falta el control de '{clave}'"

    def test_hay_control_para_la_carpeta_de_scripts(self, panel):
        assert hasattr(panel, "input_carpeta_scripts")
        assert hasattr(panel, "_choose_scripts_folder")

    def test_hay_control_para_siempre_encima_del_hud(self, panel):
        assert hasattr(panel, "check_hud_encima")

    def test_guardar_escribe_todas_las_claves_gui(self, panel, config_aislada, monkeypatch):
        """
        La prueba de fondo: guardar no puede dejar fuera ninguna clave
        que la ventana vaya a leer después.
        """
        monkeypatch.setattr(panel, "_aplicar_en_caliente", lambda: "")
        monkeypatch.setattr(panel, "accept", lambda: None)
        import kalix_settings
        monkeypatch.setattr(kalix_settings.QMessageBox, "information",
                            staticmethod(lambda *a, **k: None))
        monkeypatch.setattr(panel, "_ofrecer_reinicio", lambda aplicados: None)
        # set_key escribe en el .env real; aquí no interesa.
        monkeypatch.setattr(kalix_settings, "set_key", lambda *a, **k: None)
        monkeypatch.setattr(kalix_settings, "find_dotenv", lambda: str(config_aislada))

        panel._save_settings()

        guardado = ConfigManager()
        for clave in self.CLAVES_GUI:
            assert guardado.config_data["GUI"].get(clave) is not None or clave == "bg_image", \
                f"'{clave}' no se guardó"
        assert "always_on_top" in guardado.config_data["Overlay"]
        assert "scripts_folder" in guardado.config_data["Paths"]

    def test_guardar_en_caliente_muestra_solo_un_aviso_en_la_isla(self, panel, monkeypatch):
        from types import SimpleNamespace
        from unittest.mock import Mock
        import kalix_settings

        aviso = Mock()
        modal = Mock()
        monkeypatch.setattr(panel.main_window, "isla", SimpleNamespace(notify=aviso))
        monkeypatch.setattr(panel, "_aplicar_en_caliente", lambda: "")
        monkeypatch.setattr(kalix_settings, "set_key", lambda *a, **k: None)
        monkeypatch.setattr(kalix_settings.QMessageBox, "information", modal)
        estado = {"provider": panel.combo_proveedor.currentData()}
        monkeypatch.setattr(panel, "_snapshot_reinicio", lambda: estado.copy())
        monkeypatch.setattr(panel, "_estado_inicial_reinicio", estado.copy())

        panel._save_settings()

        aviso.assert_called_once_with("Ajustes guardados")
        modal.assert_not_called()

    def test_restablecer_apariencia_toca_los_controles_nuevos(self, panel):
        """Restablecer no puede dejar a medias los ajustes que acaban de aparecer."""
        panel.combo_movimiento.setCurrentIndex(3)      # "quieto"
        panel.check_tinte.setChecked(False)
        panel._restablecer_apariencia()
        assert panel.combo_movimiento.currentData() == "entrada_pulso"
        assert panel.check_tinte.isChecked() is True


# ==========================================================
# 👁️ LA PREVISUALIZACIÓN SE DESHACE AL CANCELAR
# ==========================================================
class TestCancelarDeshaceLaPrevia:
    """
    Los deslizadores de opacidad y tamaño pintan sobre la ventana
    mientras se arrastran — tienen que hacerlo, si no se elegiría a
    ciegas. Pero «Cancelar» solo cerraba el diálogo: la ventana se
    quedaba con los valores que se estaban probando.
    """

    def test_cancelar_devuelve_la_opacidad_de_la_ventana(self, panel, ventana):
        antes = ventana.windowOpacity()
        panel.op_slider.setValue(30)
        assert ventana.windowOpacity() == pytest.approx(0.30, abs=0.01)
        panel.reject()
        assert ventana.windowOpacity() == pytest.approx(antes, abs=0.01)

    def test_cancelar_devuelve_el_tamano_del_espectro(self, panel, ventana):
        antes = ventana.espectro.width()
        panel.tam_slider.setValue(260)
        assert ventana.espectro.width() == 260
        panel.reject()
        assert ventana.espectro.width() == antes

    def test_cancelar_devuelve_la_opacidad_del_hud(self, panel, ventana):
        antes = ventana.overlay.windowOpacity()
        panel.overlay_slider.setValue(25)
        assert ventana.overlay.windowOpacity() == pytest.approx(0.25, abs=0.01)
        panel.reject()
        assert ventana.overlay.windowOpacity() == pytest.approx(antes, abs=0.01)


# ==========================================================
# 📐 LA VENTANA RECUERDA SU TAMAÑO
# ==========================================================
class TestTamanoDeVentana:
    """
    window_width y window_height se leían al arrancar desde siempre y no
    los escribía nadie: la ventana volvía a 1000x600 en cada arranque.
    """

    def test_guardar_el_tamano_lo_escribe_en_la_configuracion(self, ventana):
        ventana.resize(1234, 789)
        ventana._guardar_tamano_ventana()
        guardado = ConfigManager()
        assert guardado.get("GUI", "window_width") == 1234
        assert guardado.get("GUI", "window_height") == 789

    def test_un_tamano_absurdo_no_se_guarda(self, ventana):
        """Una ventana de 10x10 px no es una preferencia, es un accidente."""
        ventana._guardar_tamano_ventana()          # deja un valor sano
        previo = ConfigManager().get("GUI", "window_width")
        ventana.resize(10, 10)
        ventana._guardar_tamano_ventana()
        assert ConfigManager().get("GUI", "window_width") == previo

    def test_cerrar_a_modo_fantasma_guarda_el_tamano(self, ventana):
        from PyQt6.QtGui import QCloseEvent
        ventana.resize(1111, 666)
        ventana.closeEvent(QCloseEvent())
        assert ConfigManager().get("GUI", "window_width") == 1111


# ==========================================================
# 🪟 EL HUD OBEDECE «SIEMPRE ENCIMA»
# ==========================================================
class TestHudSiempreEncima:
    """
    Overlay.always_on_top existía en los valores de fábrica desde el
    principio y su única aparición en todo el código era esa línea.
    """

    def test_por_defecto_va_encima(self, app, config_aislada):
        hud = KalixOverlay()
        assert bool(hud.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        hud.close()

    def test_apagarlo_en_la_configuracion_lo_baja(self, app, config_aislada):
        config = ConfigManager()
        config.set("Overlay", "always_on_top", False)
        hud = KalixOverlay()
        assert not (hud.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        hud.close()

    def test_se_puede_cambiar_en_caliente(self, app, config_aislada):
        hud = KalixOverlay()
        hud.aplicar_siempre_encima(False)
        assert not (hud.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        hud.aplicar_siempre_encima(True)
        assert bool(hud.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        hud.close()


# ==========================================================
# 🏷️ LOS CHIPS DE LA BARRA DE TÍTULO DICEN LA VERDAD
# ==========================================================
class TestChipsAlDia:
    def test_hablando_solo_cuando_empieza_la_reproduccion(self, ventana):
        voz = ventana.neural.voice
        voz.is_speaking = True
        voz.is_playing = False
        ventana._vigilar_voz()
        assert ventana._estado_visual != "hablando"

        voz.is_playing = True
        ventana._vigilar_voz()
        assert ventana._estado_visual == "hablando"

        voz.is_playing = False
        ventana._vigilar_voz()
        assert ventana._estado_visual != "hablando"

    def test_el_chip_refleja_respaldo_local_y_recuperacion(self, ventana):
        ventana.neural.voice.is_speaking = True
        ventana.neural.voice.is_playing = True
        ventana.neural.voice.voz_respaldo_activa = True
        ventana._vigilar_voz()
        assert ventana.chip_voz.text() == "VOZ · LOCAL"
        assert ventana.overlay.lbl_detalle.text() == "voz local de respaldo"
        ventana.neural.voice.voz_respaldo_activa = False
        ventana._vigilar_voz()
        assert "LOCAL" not in ventana.chip_voz.text()
        assert ventana.overlay.lbl_detalle.text() == "KALIX está respondiendo"

    """
    chip_modelo y chip_voz se escribían una sola vez, al arrancar el
    núcleo. La voz sí cambiaba en caliente al guardar; el chip que la
    anuncia, no.
    """

    def test_la_cola_solo_se_ve_cuando_hay_espera(self, ventana):
        """
        comando_signal existía desde que existe la cola y no la escuchaba
        nadie: se podían apilar cinco órdenes sin ninguna señal en pantalla.
        """
        from kalix_neural import Estado

        assert ventana.chip_cola.isVisible() is False

        ventana._on_estado_de_comando("cmd1", "abre spotify", Estado.ENCOLADO)
        ventana._on_estado_de_comando("cmd2", "qué hora es", Estado.ENCOLADO)
        assert ventana.chip_cola.text() == "COLA · 2"

        ventana._on_estado_de_comando("cmd1", "abre spotify", Estado.EJECUTANDO)
        assert ventana.chip_cola.text() == "COLA · 1"

        ventana._on_estado_de_comando("cmd2", "qué hora es", Estado.CANCELADO)
        assert ventana.chip_cola.text() == ""
        assert "Descartado de la cola" in ventana.terminal_text.toPlainText()

    def test_los_chips_siguen_a_la_configuracion(self, ventana):
        config = ConfigManager()
        config.set("Voice", "tts_voice", "es-ES-AlvaroNeural")
        config.set("IA", "provider", "openai")
        ventana.aplicar_config_visual()
        assert "ALVARO" in ventana.chip_voz.text()
        assert ventana.chip_modelo.text() == "OPENAI"
