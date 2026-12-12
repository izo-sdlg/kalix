from PyQt6.QtTest import QTest
import pytest
from test_interfaz import app, config_aislada, ventana  # noqa: F401


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_portapapeles_en_la_isla_conserva_la_seleccion_y_permite_borrar(app, ventana, monkeypatch):
    from PyQt6.QtWidgets import QApplication
    from disenos.isla.isla import Card
    from disenos.isla.spotify import SpotifySession

    assert app.platformName() == "offscreen"
    portapapeles = QApplication.clipboard()
    portapapeles.setText("Texto de ejemplo anterior al historial")
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    isla.expand(True)
    isla.nav["Escritorio"].click()
    tarjeta = next(w for w in isla.pages.currentWidget().findChildren(Card) if w.title == "Portapapeles")
    tarjeta.click()
    panel = isla.panel_portapapeles
    assert panel.isVisible() and not panel.activar.isChecked()
    panel.traer.click()
    assert isla.seccion == "Contexto" and ventana.espacio.contexto_texto.toPlainText() == portapapeles.text()
    isla.selector.click()
    isla.menu_secciones.destinos["Portapapeles"].click()
    panel.activar.click()
    assert not panel.lista.count()
    fragmento = "  Primera línea\nSegunda línea  "
    portapapeles.setText(fragmento)
    isla.expand(False)
    portapapeles.setText("Notas de la reunión")
    isla.expand(True)
    assert panel.isVisible() and panel.lista.count() == 2 and panel.lista.currentRow() == 1
    panel.usar.click()
    assert isla.seccion == "Contexto" and ventana.espacio.contexto_texto.toPlainText() == fragmento
    assert portapapeles.text() == "Notas de la reunión"
    isla.abrir("Portapapeles")
    panel.copiar.click()
    assert portapapeles.text() == fragmento and panel.lista.count() == 2 and panel.lista.currentRow() == 0
    panel.borrar.click()
    assert panel.lista.count() == 1 and portapapeles.text() == fragmento
    panel.vaciar.click()
    assert panel.activar.isChecked() and not panel.vaciar.isEnabled() and not panel.usar.isEnabled()
    isla.expand(False)
    isla.expand(True)
    assert panel.lista.count() == 0 and portapapeles.text() == fragmento
    portapapeles.setText("Copia posterior al borrado")
    assert panel.lista.count() == 1
    panel.activar.click()
    portapapeles.setText("Texto fuera de la sesión")
    assert not panel.lista.count()
    panel.activar.click()
    portapapeles.setText("Antes de salir")
    isla.finalizar()
    portapapeles.setText("Después de salir")
    assert not panel.lista.count() and not panel.activar.isChecked()


def test_historial_limites_formatos_y_exclusiones_de_windows(app):
    from PyQt6.QtCore import QMimeData, QUrl
    from disenos.isla.portapapeles_ui import PanelPortapapeles

    assert app.platformName() == "offscreen"
    panel = PanelPortapapeles(lambda: None)
    panel.activar.click()
    try:
        for formato, contenido in (
                ('application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"', b"1"),
                ('application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"', bytes(4))):
            datos = QMimeData()
            datos.setText("Fragmento excluido de ejemplo")
            datos.setData(formato, contenido)
            panel.portapapeles.setMimeData(datos)
        datos = QMimeData()
        datos.setUrls([QUrl.fromLocalFile("C:/ejemplo.txt")])
        panel.portapapeles.setMimeData(datos)
        panel.portapapeles.setText("  ")
        panel.portapapeles.setText("x" * 45_001)
        assert not panel.lista.count()
        for numero in range(21):
            panel.portapapeles.setText(f"Ejemplo {numero}")
        assert panel.lista.count() == 20 and panel.lista.item(19).text() == "Ejemplo 1"
        panel.portapapeles.setText("Ejemplo 10")
        assert panel.lista.count() == 20 and panel.lista.item(0).text() == "Ejemplo 10"
    finally:
        panel.activar.setChecked(False)
        panel.deleteLater()


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_bandeja_consulta_en_su_tarjeta_y_conserva_el_resultado_al_plegar(app, ventana, monkeypatch):
    from threading import Event
    from unittest.mock import Mock
    from disenos.isla.isla import Card
    from disenos.isla.spotify import SpotifySession

    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    continuar = Event()
    filas = [("Equipo de diseño", "Revisión de las propuestas"),
             ("Ana Torres", "Notas de la reunión del jueves"),
             ("Biblioteca", "Tu reserva está lista"),
             ("Luis Vega", "Fotos del taller"),
             ("Club de lectura", "Próximo encuentro")]

    def consulta_lenta():
        assert continuar.wait(5)
        return filas

    google = ventana.neural.google = Mock()
    google.correos_recientes.side_effect = consulta_lenta
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    isla.expand(True)
    isla.nav["Escritorio"].click()
    tarjeta = next(w for w in isla.pages.currentWidget().findChildren(Card) if w.title == "Bandeja")
    tarjeta.click()
    panel = isla.panel_bandeja
    assert panel.estado.isVisible() and "Consultando" in panel.estado.text()
    isla.expand(False)
    isla.expand(True)
    assert not panel.actualizar.isEnabled() and panel.estado.isVisible()
    isla.expand(False)
    continuar.set()

    def esperar_resultado():
        for _ in range(200):
            QTest.qWait(10)
            if panel.actualizar.isEnabled():
                return
        pytest.fail("La vista de Bandeja no recibió el resultado")

    esperar_resultado()
    assert not isla.opened
    isla.expand(True)
    assert panel.lista.isVisible() and isla.seccion == "Bandeja"
    assert [(panel.lista.topLevelItem(i).text(0), panel.lista.topLevelItem(i).text(1))
            for i in range(panel.lista.topLevelItemCount())] == filas
    google.correos_recientes.assert_called_once_with()
    assert ventana.neural.comandos == []

    from googleapiclient.errors import HttpError
    from httplib2 import Response
    api_desactivada = HttpError(Response({"status": "403"}),
                               b'{"error":{"errors":[{"reason":"accessNotConfigured"}]}}')
    sin_permiso = HttpError(Response({"status": "403"}),
                           b'{"error":{"errors":[{"reason":"insufficientPermissions"}]}}')
    google.correos_recientes.side_effect = [[], None, OSError(), api_desactivada, sin_permiso, filas]
    for texto in ("vacía", "Gmail no está conectado", "No se pudo consultar",
                  "API de Gmail está desactivada", "no concedió permiso"):
        panel.actualizar.click()
        esperar_resultado()
        assert panel.estado.isVisible() and texto in panel.estado.text()
        assert panel.lista.topLevelItemCount() == 0
    isla.selector.click()
    isla.menu_secciones.destinos["Bandeja"].click()
    esperar_resultado()
    assert panel.lista.isVisible() and panel.lista.topLevelItemCount() == 5
    assert {w for w in app.topLevelWidgets() if w.isVisible()} == {isla}


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_volumen_sigue_la_salida_sin_escribir_al_refrescar(app, ventana, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from kalix_volumen import SalidaWindows
    from disenos.isla.spotify import SpotifySession
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    control = Mock()
    control.GetMasterVolumeLevelScalar.return_value = .37
    control.GetMute.return_value = False
    equipo = SimpleNamespace(id="a", FriendlyName="Altavoces", EndpointVolume=control)
    obtener = Mock(return_value=equipo)
    monkeypatch.setattr(SalidaWindows, "_predeterminada", obtener)
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    isla.expand(True)
    isla.nav["Sistema"].click()
    tarjeta = isla.cards["Volumen"]
    assert tarjeta.value == "37 %" and tarjeta.caption == "Altavoces"
    tarjeta.click()
    panel = isla.panel_volumen
    control.GetMasterVolumeLevelScalar.return_value = .81
    control.GetMute.return_value = True
    isla.tick_clock()
    assert panel.nivel.value() == 81 and tarjeta.value == "Silenciado"
    control.SetMasterVolumeLevelScalar.assert_not_called()
    control.SetMute.assert_not_called()
    panel.silencio.click()
    control.SetMute.assert_called_once_with(0, None)
    panel.nivel.setValue(46)
    control.SetMasterVolumeLevelScalar.assert_called_once_with(.46, None)
    panel.nivel.setSliderDown(True)
    panel.nivel.setSliderPosition(75)
    equipo.id, equipo.FriendlyName = "b", "Auriculares"
    isla.tick_clock()
    panel.nivel.setSliderDown(False)
    assert control.SetMasterVolumeLevelScalar.call_count == 1
    assert tarjeta.caption == "Auriculares" and panel.nivel.value() == 81
    obtener.side_effect = OSError()
    isla.tick_clock()
    assert not panel.nivel.isEnabled() and not panel.silencio.isEnabled()
    obtener.side_effect = None
    isla.tick_clock()
    assert panel.nivel.isEnabled()
    isla.expand(False)
    obtener.reset_mock()
    isla.tick_clock()
    obtener.assert_not_called()


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_mimo_dentro_de_isla_al_plegar_ocultar_y_volver(app, ventana, monkeypatch):
    from PyQt6.QtCore import Qt
    from disenos.isla.spotify import SpotifySession
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla, mimo = ventana.isla, ventana.mascota
    isla.motion = False
    isla.abrir("Mimo")
    ventana.establecer_mascota_visible(True)
    barra = mimo.barra
    assert barra.window() is mimo.window() is isla
    assert mimo.reloj.isActive()
    QTest.mouseClick(mimo, Qt.MouseButton.LeftButton)
    assert mimo._gesto == "saludo"
    barra.microfono.click()
    assert ventana.neural.modo_silencio and barra.microfono.text() == "Activar micrófono"
    isla.expand(False)
    assert not mimo.reloj.isActive()
    isla.expand(True)
    assert mimo.reloj.isActive() and mimo.isVisible() and barra.acciones.isVisible()
    alto = isla.height()
    barra.ocultar.click()
    assert not mimo.isVisible() and not mimo.reloj.isActive() and isla.height() < alto
    assert not ventana.config.get("Mascota", "visible") and barra.mostrar.isVisible()
    barra.mostrar.click()
    assert mimo.isVisible() and ventana.config.get("Mascota", "visible")
    isla.abrir("Encargos")
    isla.abrir("Mimo")
    barra.abrir.click()
    assert isla.seccion == "Encargos"
    assert {w for w in app.topLevelWidgets() if w.isVisible()} == {isla}


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_control_manos_plegado_y_estado_real(app, ventana, monkeypatch):
    import numpy as np
    from disenos.isla.spotify import SpotifySession
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla, hud = ventana.isla, ventana.overlay
    menu = hud.menu_gestos
    isla.motion = False
    isla.abrir("Control de manos")
    assert ventana.neural.comandos == [] and not menu.camara.isVisible()
    menu.apagar.click()
    assert ventana.neural.comandos == ["activa los gestos"] and menu._estado == "apagado"
    ventana.neural.gestos_activos = True
    ventana._actualizar_estado_gestos("armado")
    vista = {"rgb": np.zeros((240, 320, 3), np.uint8), "manos": ["Mano llave", "Mano actora"],
             "diagnostico": {"habilitado": True, "control": "puntero"}}
    menu.set_vista(vista, "Mover el cursor")
    assert menu.camara.isVisible() and not menu.camara.pixmap().isNull()
    menu.sensibilidad.setValue(52)
    menu.vistas.setCurrentIndex(1)
    menu.diseno.setCurrentIndex(menu.diseno.findData("lateral"))
    isla.expand(False)
    isla.expand(True)
    assert menu.derecha.isVisible() and menu.freno.isVisible() and menu.apagar.isVisible()
    assert not menu.camara.isVisible() and ventana.neural.sensibilidad_gestos == 52
    assert ventana.neural.comandos == ["activa los gestos"]
    menu.apagar.click()
    assert ventana.neural.comandos[-1] == "desactiva los gestos"
    ventana.neural.gestos_activos = False
    ventana._actualizar_estado_gestos("apagado")
    menu.set_vista(vista)
    assert menu._rgb is None and menu.camara.pixmap().isNull()
    menu.ocultar.click()
    assert isla.seccion == "Voz y gestos" and hud.isVisible()


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_lectura_de_bitacora_al_plegar_y_rotar_historial(app, ventana, monkeypatch):
    from PyQt6.QtCore import QPoint
    from PyQt6.QtWidgets import QAbstractSlider
    from disenos.isla.spotify import SpotifySession
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla, panel = ventana.isla, ventana.cajon
    isla.motion = False
    isla.abrir("Bitácora")
    registro = panel.registro
    registro.LIMITE = len(registro.entradas) + 30
    panel.busqueda.setText("lectura")
    panel.filtro.setCurrentIndex(1)
    for n in range(registro.LIMITE):
        registro.append(f"[USER] Lectura {n} <literal>\nlínea dos")
    app.processEvents()
    barra = registro.verticalScrollBar()
    assert barra.value() == barra.maximum() > 0
    barra.triggerAction(QAbstractSlider.SliderAction.SliderPageStepSub)
    assert not panel.seguir.isChecked()
    punto = QPoint(4, 9)
    bloque = registro.cursorForPosition(punto).block().text()
    assert "Lectura" in bloque
    isla.expand(False)
    registro.append("[USER] Lectura nueva")
    registro.append("[VOZ] Mensaje fuera del filtro")
    isla.expand(True)
    app.processEvents()
    assert registro.cursorForPosition(punto).block().text() == bloque
    assert panel.busqueda.text() == "lectura" and panel.filtro.currentIndex() == 1
    assert "Lectura nueva" in registro.toPlainText() and "fuera del filtro" not in registro.toPlainText()
    assert "Lectura 0 <literal>" not in registro.toPlainText()
    panel.seguir.click()
    assert barra.value() == barra.maximum()


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_retomar_momento_y_editar_rutina_al_plegar(app, ventana, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from kalix_database import KalixDatabase
    from disenos.isla.spotify import SpotifySession
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    db = KalixDatabase(tmp_path / "rutinas.db")
    eventos = [{"tipo": tipo, "tecla": "KeyCode.65", "retraso": .1}
               for tipo in ("teclado_press", "teclado_release")]
    db.guardar_macro("Notas", eventos * 2)
    ventana.motor_macros = SimpleNamespace(db=db, grabando=False,
                                          guardar_eventos=lambda nombre, pasos: db.guardar_macro(nombre, pasos) or True)
    ventana.iniciar_isla()
    isla, e = ventana.isla, ventana.espacio
    isla.motion = False
    e._capturar_momento("Grafo", "Dos vértices", "Clase", "Una arista")
    isla.abrir("Momentos")
    e.buscar_momento.setText("clase")
    e.momentos_lista.setCurrentRow(0)
    isla.expand(False)
    isla.expand(True)
    assert e.buscar_momento.text() == "clase" and e.lectura_momento.isVisible()
    isla.abrir("Rutinas")
    isla.abrir("Momentos")
    assert e._momento_actual()["titulo"] == "Grafo"
    e.btn_retomar.click()
    assert isla.seccion == "Encargos" and isla.geometry() == isla.target()
    assert e.objetivo.text() == "Continuar: Grafo" and "Una arista" in e._encargo["contexto"]
    isla.abrir("Rutinas")
    e.vistas_rutina.setCurrentIndex(1)
    e.rutinas_lista.setCurrentRow(0)
    e.abrir_guardada.click()
    e.nombre_rutina.setText("Notas nuevas")
    e.eventos_lista.setCurrentRow(3)
    e.retirar_eventos()
    e.eventos_lista.setCurrentRow(2)
    e.retirar_eventos()
    e.nombre_rutina.setCursorPosition(3)
    isla.expand(False)
    isla.expand(True)
    assert e.nombre_rutina.cursorPosition() == 3 and e.nombre_rutina.text() == "Notas nuevas"
    assert e._eventos_editados() == eventos
    e.guardar_rutina()
    e.vistas_rutina.setCurrentIndex(1)
    e.rutinas_lista.setCurrentRow(db.obtener_todas_macros().index("Notas nuevas"))
    e.abrir_guardada.click()
    assert e.nombre_rutina.text() == "Notas nuevas" and e._eventos_editados() == eventos


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_conversacion_hud_y_preferencias_comparten_isla(app, ventana, monkeypatch):
    from disenos.isla.spotify import SpotifySession
    from PyQt6.QtCore import Qt
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla, hud = ventana.isla, ventana.overlay
    isla.motion = False
    isla.abrir("Conversación")
    alto_inicial = isla.height()
    ventana.command_input.setText("Mensaje pendiente")
    ventana._mostrar_respuesta_kalix("El uso es del 24 %", con_karaoke=False)
    assert ventana.lbl_cifra.text() == "24" and ventana.barra_dato.value() == 24
    assert isla.height() > alto_inicial and ventana.tarjeta_kalix.isVisible()
    ventana.espacio.ver_equipo.click()
    assert ventana.chip_modelo.isVisible() and ventana.mini_atajos.isVisible()
    isla.abrir("Voz y gestos")
    hud.setWindowOpacity(.25)
    assert isla.windowOpacity() == 1 and hud._estado_voz == ventana._estado_visual
    alto_hud = isla.height()
    hud.btn_herramientas.click()
    assert hud.fila_guia_gestos.isVisible() and isla.height() > alto_hud
    QTest.keyClick(hud.fila_consola, Qt.Key.Key_Return)
    assert ventana.command_input.isVisible() and ventana.command_input.text() == "Mensaje pendiente"
    isla.abrir("Ajustes de Kalix")
    panel = isla.edicion
    tam_original = ventana.espectro.width()
    panel.tam_slider.setValue(90)
    assert ventana.espectro.width() < tam_original
    for n, boton in enumerate(panel.botones_seccion):
        QTest.keyClick(boton, Qt.Key.Key_Space)
        app.processEvents()
        assert panel.paginas.currentIndex() == n
        assert panel.lbl_titulo_seccion.text() == panel.SECCIONES[n][1]
        assert panel.btn_save.visibleRegion().contains(panel.btn_save.rect().center())
    panel.btn_cancel.click()
    assert isla.edicion is None and ventana.espectro.width() == tam_original
    assert {w for w in app.topLevelWidgets() if w.isVisible()} == {isla}


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_transiciones_y_navegacion_interna(app, ventana, monkeypatch):
    from disenos.isla.spotify import SpotifySession
    from PyQt6.QtCore import Qt
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla, espacio = ventana.isla, ventana.espacio
    isla.motion = True
    isla.abrir("Contexto")
    QTest.qWait(isla.animation.duration() + 35)
    espacio.contexto_texto.setPlainText("Conservar este fragmento.")
    isla.selector.click()
    QTest.qWait(isla.animation.duration() + 35)
    assert isla.menu_secciones.isVisible() and isla.menu_secciones.window() is isla
    QTest.keyClick(isla.menu_secciones.destinos["Contexto"], Qt.Key.Key_Escape)
    QTest.qWait(isla.animation.duration() + 35)
    assert not isla.en_menu and espacio.contexto_texto.isVisible()
    isla.selector.click()
    isla.menu_secciones.destinos["Encargos"].click()
    isla.expand(False)
    isla.expand(True)
    QTest.qWait(isla.animation.duration() + 35)
    assert isla.seccion == "Encargos" and espacio.objetivo.isVisible() and isla.cambio.isHidden()
    espacio.objetivo.setText("Preparar un resumen")
    espacio.ver_plan.click()
    espacio.plan.item(0).setText("Leer el fragmento")
    espacio.tabs_encargo[1].click()
    assert espacio.entrega.isVisible() and not espacio.objetivo.isVisible()
    espacio.tabs_encargo[0].click()
    assert espacio.plan.item(0).text() == "Leer el fragmento"
    isla.motion = False
    isla.abrir("Contexto")
    assert isla.cambio.isHidden() and espacio.contexto_texto.toPlainText() == "Conservar este fragmento."
    assert not espacio.contexto_resultado.isVisible()
    espacio.contexto_resultado.setPlainText("Resultado")
    assert espacio.contexto_resultado.isVisible()


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_interfaz_principal_completa_dentro_de_isla(app, ventana, monkeypatch, tmp_path):
    from disenos.isla.spotify import SpotifySession
    from PyQt6.QtCore import Qt, QMimeData, QPointF, QUrl
    from PyQt6.QtGui import QDropEvent
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    assert not any(w.isVisible() for w in (ventana, ventana.overlay, ventana.mascota))
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    assert isla.isVisible() and not isla.opened
    assert ventana.overlay.window() is isla and ventana.mascota.window() is isla
    assert ventana.espacio.window() is isla and ventana.cajon.window() is isla
    isla.expand(True)
    isla.entrada.setText("qué hora es")
    QTest.keyClick(isla.entrada, Qt.Key.Key_Return)
    assert ventana.neural.comandos == ["qué hora es"]
    assert ventana.command_input.isVisible() and isla.seccion == "Conversación"
    ruta = tmp_path / "mis notas.md"
    ruta.write_text("Material de prueba", encoding="utf-8")
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(ruta)), QUrl.fromLocalFile(str(ruta))])
    evento = QDropEvent(QPointF(4, 4), Qt.DropAction.CopyAction, mime,
                        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    ventana.espacio.objetivo.setText("Preparar un esquema")
    isla.expand(False)
    isla.dropEvent(evento)
    assert evento.isAccepted() and isla.seccion == "Encargos" and isla.opened
    assert ventana.espacio._encargo["materiales"] == [str(ruta)]
    assert ventana.espacio.objetivo.text() == "Preparar un esquema"
    assert ventana.neural.comandos == ["qué hora es"]
    ventana.toggle_hud()
    ventana.overlay.fila_mic.pulsada.emit()
    assert ventana.neural.modo_silencio and ventana.overlay.isVisible()
    ventana.overlay.menu_gestos.mostrar()
    assert isla.seccion == "Control de manos" and ventana.overlay.menu_gestos.isVisible()
    assert ventana.overlay.menu_gestos.window() is isla
    isla.abrir("Contexto")
    ventana.espacio.contexto_texto.setPlainText("Borrador dentro de la isla")
    for nombre in ("Encargos", "Momentos", "Rutinas", "Bitácora", "Mimo", "Contexto"):
        isla.abrir(nombre)
        assert isla.seccion == nombre
    isla.expand(False)
    assert not isla.trabajo.isVisible() and isla.width() == 102
    isla.expand(True)
    assert ventana.espacio.contexto_texto.isVisible() and ventana.espacio.contexto_texto.toPlainText().startswith("Borrador")
    ventana._open_settings()
    assert isla.edicion.isVisible() and isla.edicion.window() is isla
    isla.edicion.reject()
    assert isla.edicion is None and isla.body.isVisible()
    isla.preferences()
    isla.edicion.motion.setChecked(False)
    isla.edicion.accept()
    assert isla.edicion is None and not isla.motion
    from unittest.mock import Mock
    ventana.motor_macros.iniciar_grabacion = Mock()
    ventana.motor_macros.detener_escucha = Mock(return_value=[])
    isla.abrir("Rutinas")
    ventana.espacio.grabar_rutina()
    assert isla.seccion == "Demostración" and ventana.espacio.grabador.window() is isla
    ventana.motor_macros.iniciar_grabacion.assert_called_once_with(isla)
    ventana.espacio.grabador.accept()
    assert isla.seccion == "Rutinas" and not ventana.espacio._grabando
    isla.close()
    assert isla.isVisible() and not isla.opened
    assert {w for w in app.topLevelWidgets() if w.isVisible()} == {isla}


def test_isla_principal_refleja_actividad_metricas_y_alterna_desde_bandeja(ventana, monkeypatch):
    from disenos.isla.spotify import SpotifySession
    from kalix_neural import Estado
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana._on_estado_de_comando("c1", "mi primera orden", Estado.EJECUTANDO)
    ventana._update_monitor_ui({"cpu": 19, "ram": 43})
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    assert isla.connected and isla.cards["Equipo"].value == "19 % CPU"
    assert isla.cards["Spotify"].title == "Sin reproducción"
    for _ in range(2):
        isla.expand(True)
        isla.detail("Actividad")
        assert "mi primera orden" in isla.detail_text.text() and not isla.action_buttons
        isla.expand(False)
    ventana._on_estado_de_comando("c2", "otra orden", Estado.ENCOLADO)
    assert "1 en cola" in isla.activity_detail
    ventana._on_estado_de_comando("c1", "mi primera orden", Estado.TERMINADO)
    assert isla.activity_summary == "En cola" and isla.notice == "Listo"
    ventana._on_estado_de_comando("c2", "otra orden", Estado.FALLIDO)
    assert isla.activity_summary == "Fallido"
    ventana._set_estado_visual("hablando")
    assert isla.state == 3
    ventana._update_monitor_ui({"cpu": 7, "ram": 38})
    assert isla.cards["Equipo"].value == "7 % CPU"
    assert ventana.neural.comandos == []
    assert ventana.accion_isla.text() == "Mostrar / plegar isla"
    ventana.accion_isla.trigger()
    assert isla.opened is True
    ventana.accion_isla.trigger()
    assert isla.opened is False

@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_portapapeles_acompana_la_geometria_y_se_puede_invertir(app, ventana, monkeypatch):
    from disenos.isla.isla import Card
    from disenos.isla.spotify import SpotifySession

    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.show()
    isla.motion = False
    isla.expand(True)
    isla.section("Escritorio")
    inicio = isla.geometry()
    isla.motion = True
    tarjeta = next(w for w in isla.pages.currentWidget().findChildren(Card) if w.title == "Portapapeles")
    tarjeta.click()
    destino = isla.target()
    animacion = isla.animation
    animacion.setCurrentTime(animacion.duration() // 2)
    mitad = isla.geometria_visual()
    assert isla.geometry() == inicio.united(destino)

    assert inicio.height() < mitad.height() < destino.height()
    assert abs(inicio.center().x() - mitad.center().x()) <= 1
    assert isla.cambio.fraccion == pytest.approx(0.5)
    assert isla.cambio.isVisible() and not isla.panel_portapapeles.isVisible()

    isla.expand(False)
    assert isla.geometria_visual() == mitad
    assert not isla.cambio.anterior.isNull()
    animacion.setCurrentTime(animacion.duration() // 2)
    cerrando = isla.geometria_visual()
    isla.expand(True)
    assert isla.geometria_visual() == cerrando
    animacion.setCurrentTime(animacion.duration())

    assert isla.geometry() == destino
    assert isla.panel_portapapeles.isVisible()
    assert isla.cambio.isHidden()

@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_menu_captura_la_pagina_nueva_y_el_dialogo_espera_al_encargo(app, ventana, monkeypatch):
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtGui import QColor
    from PyQt6.QtWidgets import QWidget
    from disenos.isla.spotify import SpotifySession

    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla, espacio = ventana.isla, ventana.espacio
    isla.motion = True
    isla.abrir("Contexto")
    animacion = isla.animation
    animacion.setCurrentTime(animacion.duration())
    isla.alternar_menu()
    animacion.setCurrentTime(animacion.duration())

    pagina = espacio.paginas.widget(isla.ESPACIO.index("Rutinas"))
    muestra = QWidget(pagina)
    muestra.setStyleSheet("background: #ee2401")
    muestra.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    muestra.setGeometry(18, 36, 25, 25)
    muestra.show()
    muestra.raise_()
    isla.menu_secciones.destinos["Rutinas"].click()

    destino = isla.cambio.siguiente
    pixel = muestra.mapTo(isla.trabajo, QPoint(12, 12)) * destino.devicePixelRatio()
    assert destino.toImage().pixelColor(pixel) == QColor("#ee2401")
    assert not espacio.paginas.cambio.isVisible()
    animacion.setCurrentTime(animacion.duration())

    aperturas = []
    monkeypatch.setattr(espacio, "anadir_materiales",
                        lambda: aperturas.append((isla.cambio.isVisible(), espacio.btn_material.isVisible())))
    isla.elegir_archivos()
    assert not aperturas
    animacion.setCurrentTime(animacion.duration())
    app.processEvents()
    assert aperturas == [(False, True)]


@pytest.mark.parametrize("ventana", [True], indirect=True)
@pytest.mark.parametrize("durante_animacion", [True, False])
def test_salir_de_encargos_cancela_el_selector_de_archivos_pendiente(
        app, ventana, monkeypatch, durante_animacion):
    from disenos.isla.spotify import SpotifySession

    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla, espacio = ventana.isla, ventana.espacio
    isla.motion = True
    isla.abrir("Contexto")
    animacion = isla.animation
    animacion.setCurrentTime(animacion.duration())
    aperturas = []
    monkeypatch.setattr(espacio, "anadir_materiales", lambda: aperturas.append(True))

    isla.elegir_archivos()
    if not durante_animacion:
        animacion.setCurrentTime(animacion.duration())
    isla.abrir("Contexto")
    isla.abrir("Encargos")
    animacion.setCurrentTime(animacion.duration())
    app.processEvents()

    assert not aperturas


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_ajuste_del_plan_conserva_control_y_acepta_inversion(app, ventana, monkeypatch):
    from disenos.isla.spotify import SpotifySession

    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla, espacio = ventana.isla, ventana.espacio
    isla.motion = False
    isla.abrir("Encargos")
    inicio = isla.geometry()
    espacio.ver_plan.setFocus()
    isla.motion = True

    espacio.ver_plan.click()
    assert espacio.plan.isVisible()
    assert isla.cambio.isVisible() and isla.cambio.sobre_contenido
    animacion = isla.animation
    paso = animacion.duration() // 2
    animacion.setCurrentTime(paso)
    mitad = isla.geometria_visual()
    assert inicio.height() < mitad.height() < isla.target().height()

    espacio.contexto_resultado.setPlainText("Resultado recibido en otra sección.")
    assert animacion.currentTime() == paso
    assert isla.geometria_visual() == mitad

    espacio.ver_plan.click()
    assert isla.geometria_visual() == mitad and espacio.plan.isHidden()
    animacion.setCurrentTime(animacion.duration())
    assert isla.geometry() == inicio and isla.cambio.isHidden()
    assert isla.focusWidget() is espacio.ver_plan

@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_inicio_y_espacio_cambian_en_sentidos_opuestos_y_recuerdan_la_vista(app, ventana, monkeypatch):
    from PyQt6.QtCore import Qt
    from disenos.isla.spotify import SpotifySession

    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla, espacio = ventana.isla, ventana.espacio
    isla.motion = False
    isla.show()
    isla.expand(True)
    inicio = isla.geometry()
    acceso = next(isla.navigation.itemAt(i).widget() for i in range(isla.navigation.count())
                  if getattr(isla.navigation.itemAt(i).widget(), "text", lambda: "")() == "Espacio")
    isla.motion = True

    QTest.mouseClick(acceso, Qt.MouseButton.LeftButton)
    animacion = isla.animation
    assert isla.cambio.direccion == 1 and isla.seccion == "Conversación"
    animacion.setCurrentTime(animacion.duration())
    conversacion = isla.geometry()
    assert isla.trabajo.isVisible() and isla.focusWidget() is isla.selector

    QTest.mouseClick(isla.atras, Qt.MouseButton.LeftButton)
    assert isla.cambio.direccion == -1 and isla.seccion == ""
    animacion.setCurrentTime(animacion.duration() // 2)
    assert inicio.height() < isla.geometria_visual().height() < conversacion.height()
    animacion.setCurrentTime(animacion.duration())
    assert isla.geometry() == inicio and isla.body.isVisible()

    isla.cards["Actividad"].click()
    assert isla.pages.cambio.direccion == 1
    isla.nav["Inicio"].click()
    assert isla.pages.cambio.direccion == -1
    isla.pages.fundido.setCurrentTime(isla.pages.fundido.duration())

    QTest.mouseClick(acceso, Qt.MouseButton.LeftButton)
    animacion.setCurrentTime(animacion.duration())
    espacio.ir(isla.ESPACIO.index("Contexto"))
    assert isla.cambio.direccion == 1 and not espacio.paginas.cambio.isVisible()
    animacion.setCurrentTime(animacion.duration())
    espacio.contexto_texto.setPlainText("Este borrador debe quedarse.")
    isla.volver()
    animacion.setCurrentTime(animacion.duration())
    QTest.mouseClick(acceso, Qt.MouseButton.LeftButton)
    animacion.setCurrentTime(animacion.duration())
    assert isla.seccion == "Contexto" and espacio.contexto_texto.isVisible()
    assert espacio.contexto_texto.toPlainText() == "Este borrador debe quedarse."

@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_contorno_interpola_fracciones_y_conserva_trazo_al_asentar(app, ventana, monkeypatch):
    from disenos.isla.spotify import SpotifySession

    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    isla.show()
    isla.expand(True)
    isla.motion = True
    isla.abrir_espacio()

    def contorno():
        marco = isla._marco_local()
        captura = isla.grab()
        imagen, escala = captura.toImage(), captura.devicePixelRatio()
        lado = round((marco.left() + 6) * escala)
        filas = (round(80 * escala), round((marco.bottom() - 8) * escala))
        alfas = tuple(imagen.pixelColor(x, y).alpha()
                      for y in filas for x in range(lado - 2, lado + 8))
        return marco, alfas

    isla._fotograma_geometria(.006)
    inicial, alfas_primero = contorno()
    isla._fotograma_geometria(.026)
    siguiente, alfas_despues = contorno()
    assert 0 < siguiente.left() - inicial.left() < .5
    assert round(inicial.left()) == round(siguiente.left())
    assert alfas_primero != alfas_despues

    actual = isla._geometria_contorno()
    isla.volver()
    assert isla._geometria_contorno() == actual
    isla.abrir_espacio()
    isla._fotograma_geometria(1.)
    _, ultimo_movimiento = contorno()
    assert isla.geometry() != isla.target()
    isla.animation.setCurrentTime(isla.animation.duration())
    assert isla.geometry() == isla.target() and isla._marco_animado is None
    _, reposo = contorno()
    assert ultimo_movimiento == reposo


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_conversacion_con_ia_y_notificaciones_no_muestra_barras_ni_recortes(app, ventana, monkeypatch):
    from disenos.isla.spotify import SpotifySession

    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    isla.abrir("Conversación")
    app.processEvents()

    def verificar_sin_barras():
        app.processEvents()
        pag0 = ventana.espacio.paginas.widget(0)
        assert not isla.espacio.horizontalScrollBar().isVisible()
        assert not isla.espacio.verticalScrollBar().isVisible()
        assert not pag0.horizontalScrollBar().isVisible()
        assert not pag0.verticalScrollBar().isVisible()
        assert not ventana.area_mensajes.horizontalScrollBar().isVisible()
        assert not ventana.area_mensajes.verticalScrollBar().isVisible()

    alto_vacio = isla.height()
    ventana._on_estado_ia("trabajando", "Trabajando en la tarea")
    ventana.show_dynamic_widget("Agente IA", "Trabajando en la tarea", "🤖", 0)
    aviso = ventana._widgets_activos["Agente IA"]
    aviso.anim.setCurrentTime(aviso.anim.duration())
    aviso._crecer.setCurrentTime(aviso._crecer.duration())
    ventana._mostrar_tarjeta_tu("crea un word sobre tres datos curiosos de marte y ponlo en mi escritorio y ábrelo")
    ventana._mostrar_respuesta_kalix("Dame un momento, estoy trabajando en eso.", con_karaoke=False)
    verificar_sin_barras()

    assert aviso.modo_isla and aviso._acento_hex == "#e69f45"
    assert isla.height() > alto_vacio
    # El botón de enviar nunca se recorta fuera del área visible de la isla
    assert ventana.btn_send_command.mapTo(isla, ventana.btn_send_command.rect().bottomRight()).x() <= isla.width() - 8

    # Una respuesta multilínea de IA hace crecer la conversación sin sacar barras
    alto_corto = isla.height()
    ventana.show_dynamic_widget("Agente IA", "Tarea completada.", "✅", 5000)
    ventana._mostrar_respuesta_kalix(
        "Listo, creé el archivo en tu escritorio.\n\n"
        "• Primer dato curioso sobre Marte.\n"
        "• Segundo dato curioso sobre Marte.\n"
        "• Tercer dato curioso sobre Marte.",
        con_karaoke=False,
    )
    verificar_sin_barras()
    assert aviso._acento_hex == "#4fd18b"
    assert isla.height() > alto_corto

    # Una respuesta muy larga sigue sin barras y permite desplazar internamente
    largo = "\n".join(f"{i}. Línea extensa de respuesta generada por IA sobre Marte y astronomía." for i in range(1, 22))
    ventana._mostrar_respuesta_kalix(largo, con_karaoke=False)
    verificar_sin_barras()
    bar = ventana.area_mensajes.verticalScrollBar()
    assert bar.maximum() > 0
    bar.setValue(min(40, bar.maximum()))
    assert bar.value() > 0


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_subetapa_1c_isla_timers_ajustes_glaciar_mimo_opacidad_y_gestos(app, ventana, monkeypatch):
    from disenos.isla.spotify import SpotifySession
    from PyQt6.QtCore import QMargins
    from gestos_menu import MenuDeGestos

    monkeypatch.setattr(SpotifySession, "start", lambda self: None)

    # Guardas de self.isla is None antes de iniciar_isla()
    assert ventana.isla is None
    ventana.mostrar_ventana()
    ventana.toggle_hud()
    ventana.alternar_cajon()
    ventana._open_settings()
    ventana.toggle_window()

    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False

    # 1. Cambiar de vista desde Ajustes no dispara doble animación (sin salto intermedio a "")
    isla.abrir("Ajustes de Kalix")
    assert isla.edicion is not None
    secciones_expand = []
    expand_orig = isla.expand

    def rastrear_expand(*args, **kwargs):
        secciones_expand.append(isla.seccion)
        return expand_orig(*args, **kwargs)

    monkeypatch.setattr(isla, "expand", rastrear_expand)
    isla.abrir("Conversación")
    assert secciones_expand == ["Conversación"]
    monkeypatch.setattr(isla, "expand", expand_orig)

    # 2. Opacidad en isla (Voz y gestos) aplica el alfa al fondo del panel
    isla.abrir("Voz y gestos")
    ventana.overlay.setWindowOpacity(0.35)
    assert ventana.overlay._opacidad_fondo_isla == pytest.approx(0.35)
    assert "rgba(18, 18, 26, 0.350)" in ventana.overlay.panel.styleSheet()

    # 3. Redimensionar a Mimo ajusta el ancho del escenario
    ventana.config.set("Mascota", "tamano", 170)
    ventana.mascota.aplicar_config()
    assert ventana.mascota.barra.escenario.width() >= 170 + 34

    # 4. Paleta Glaciar en modo isla mantiene texto claro y preserva márgenes (0,0,0,0) en Conversación
    isla.abrir("Conversación")
    ventana.config.set("GUI", "paleta", "glaciar")
    ventana.aplicar_config_visual()
    assert "#f5f5f7" in ventana.lbl_cifra.styleSheet()
    assert ventana.cuerpo.contentsMargins() == QMargins(0, 0, 0, 0)

    # 5. MenuDeGestos.__init__ no programa escritura de configuración al construirse
    menu = MenuDeGestos(config=ventana.config)
    try:
        assert not menu.guardar_timer.isActive()
    finally:
        menu.close()
        menu.deleteLater()

    # 6. Cerrar la isla detiene también los 6 timers/animaciones adicionales
    isla._timer_asomar_trabajo.start(5000)
    isla._timer_salida_hover.start(5000)
    isla._timer_trabajo_listo.start(5000)
    isla._ritmo_trabajo.start(50)
    isla._ritmo_mirada.start(50)
    isla._forma_arrastre.start()
    isla.finalizar()
    assert not isla._timer_asomar_trabajo.isActive()
    assert not isla._timer_salida_hover.isActive()
    assert not isla._timer_trabajo_listo.isActive()
    assert not isla._ritmo_trabajo.isActive()
    assert not isla._ritmo_mirada.isActive()
    assert isla._forma_arrastre.state() != isla._forma_arrastre.State.Running
