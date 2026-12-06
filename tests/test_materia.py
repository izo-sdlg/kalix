"""Materia y Mimo: persistencia, ciclo de vida y recorridos sin hardware/red."""
import os
import threading
import time
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtTest import QTest

from config_manager import ConfigManager
from kalix_espacio import EspacioStore, leer_material, validar_eventos
from test_interfaz import app, config_aislada, ventana, panel  # noqa: F401


def esperar(app, condicion, timeout=5):
    fin = time.monotonic() + timeout
    while not condicion() and time.monotonic() < fin:
        app.processEvents()
        time.sleep(0.005)
    assert condicion(), "La operación no terminó dentro del plazo"


def test_store_conserva_fuentes_exclusion_y_entregas_tras_reabrir(tmp_path):
    ruta = tmp_path / "espacio.db"
    store = EspacioStore(ruta)
    m = store.guardar("momento", {"titulo": "Mapa", "contenido": "materia", "fuente": "apunte.md", "excluido": False})
    m["excluido"] = True
    store.guardar("momento", m)
    e = store.guardar("encargo", {"objetivo": "Guion", "paso": 1, "estado": "pausado", "entrega": "# Borrador"})
    reabierto = EspacioStore(ruta)
    assert reabierto.listar("momento")[0]["excluido"] is True
    assert reabierto.listar("momento")[0]["fuente"] == "apunte.md"
    assert reabierto.listar("encargo")[0]["entrega"] == "# Borrador"
    reabierto.eliminar("momento", e["id"])
    assert len(reabierto.listar("encargo")) == 1


def test_material_no_se_trunca_ni_acepta_archivos_ausentes(tmp_path):
    archivo = tmp_path / "apunte.md"
    archivo.write_text("Materia y energía", encoding="utf-8")
    assert leer_material(archivo) == "Materia y energía"
    with pytest.raises(ValueError, match="Divide"):
        leer_material(archivo, limite=4)
    with pytest.raises(ValueError, match="No encuentro"):
        leer_material(tmp_path / "ausente.md")


def test_ensayo_detecta_liberaciones_y_eventos_incompletos():
    eventos = [{"tipo": "teclado_press", "tecla": "KeyCode.65", "retraso": 0},
               {"tipo": "teclado_release", "tecla": "KeyCode.65", "retraso": 0.2}]
    assert validar_eventos(eventos)["duracion"] == 0.2
    with pytest.raises(ValueError, match="sin haberla pulsado"):
        validar_eventos(eventos[::-1])
    with pytest.raises(ValueError, match="Quedan teclas"):
        validar_eventos(eventos[:1])
    with pytest.raises(ValueError, match="clic incompleto"):
        validar_eventos([{"tipo": "raton_click", "retraso": 0}])


def test_mascota_permanece_al_ocultar_y_cerrar_principal_y_se_puede_ocultar(app, ventana):
    ventana.show()
    app.processEvents()
    mascota = ventana.mascota
    assert mascota.parentWidget() is None
    assert mascota.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert mascota.isVisible()
    ventana.hide()
    app.processEvents()
    assert mascota.isVisible()
    ventana.show()
    ventana.closeEvent(QCloseEvent())
    app.processEvents()
    assert not ventana.isVisible() and mascota.isVisible()
    ventana.accion_mascota.setChecked(False)
    assert not mascota.isVisible() and not mascota.reloj.isActive()
    assert ConfigManager().get("Mascota", "visible") is False
    ventana.espacio.btn_mascota.click()
    assert mascota.isVisible() and ventana.accion_mascota.isChecked()
    mascota.abrir_solicitado.emit()
    assert ventana.isVisible()
    mascara = mascota.grab().toImage()
    assert mascara.pixelColor(0, 0).alpha() == 0
    punto = mascota.limitar_posicion(QPoint(-50000, -50000))
    assert any(p.availableGeometry().contains(punto) for p in app.screens())


def test_ocultar_persiste_al_recrear_mascota_y_estado_no_la_reabre(ventana):
    from kalix_mascota import MascotaEscritorio
    from PyQt6 import sip
    ventana.establecer_mascota_visible(False)
    ventana._set_estado_visual("hablando")
    assert not ventana.mascota.isVisible()
    assert ventana.mascota.estado == "hablando"
    otra = MascotaEscritorio(ConfigManager())
    try:
        otra.setVisible(bool(otra.config.get("Mascota", "visible")))
        assert not otra.isVisible()
    finally:
        sip.delete(otra)


def test_contexto_guarda_procedencia_y_excluir_impide_retomar(app, ventana):
    espacio = ventana.espacio
    espacio._router_factory = lambda: SimpleNamespace(generate=lambda *a, **k: "La energía fluye.")
    espacio.contexto_texto.setPlainText("La energía pasa de productores a consumidores.")
    espacio.fuente.setText("Biología.md")
    espacio.consultar_contexto("Resumir")
    esperar(app, lambda: not espacio._consultas)
    assert espacio.contexto_resultado.toPlainText() == "La energía fluye."
    espacio.guardar_contexto()
    momentos = espacio.store.listar("momento")
    assert momentos[0]["fuente"] == "Biología.md"
    espacio.momentos_lista.setCurrentRow(0)
    espacio.excluir_momento()
    espacio.mostrar_excluidos.setChecked(True)
    espacio.momentos_lista.setCurrentRow(0)
    assert not espacio.btn_retomar.isEnabled()
    espacio.excluir_momento()
    espacio.momentos_lista.setCurrentRow(0)
    espacio.retomar_momento()
    assert espacio.paginas.currentIndex() == 2
    assert "energía" in espacio._encargo["contexto"]
    espacio.contexto_texto.setPlainText("Otro fragmento")
    assert not espacio.contexto_resultado.toPlainText()


def test_lente_sigue_abierta_con_principal_oculta_y_vuelve_sin_perder_texto(app, ventana):
    espacio = ventana.espacio
    espacio.contexto_texto.setPlainText("Un texto elegido")
    espacio.flotar_contexto()
    ventana.hide()
    app.processEvents()
    assert espacio.lente.isVisible()
    espacio.lente.reject()
    app.processEvents()
    assert espacio.lente is None
    assert espacio.contexto_texto.toPlainText() == "Un texto elegido"


def test_encargo_pausa_reanuda_y_persiste_tres_pasos(app, ventana):
    espacio = ventana.espacio
    arrancado, soltar = threading.Event(), threading.Event()
    llamadas = []
    def generar(prompt, **kwargs):
        llamadas.append(prompt)
        if len(llamadas) == 1:
            arrancado.set()
            assert soltar.wait(5)
        return f"# Entrega {len(llamadas)}"
    espacio._router_factory = lambda: SimpleNamespace(generate=generar)
    espacio.objetivo.setText("Un guion de tres minutos")
    espacio.ejecutar_encargo()
    assert arrancado.wait(3)
    espacio.pausar_encargo()
    soltar.set()
    esperar(app, lambda: not espacio._consultas)
    assert len(llamadas) == 1
    assert espacio._encargo["estado"] == "pausado"
    assert espacio._encargo["paso"] == 1
    espacio.ejecutar_encargo()
    esperar(app, lambda: espacio._encargo["estado"] == "completado")
    assert len(llamadas) == 3
    assert espacio.entrega.toPlainText() == "# Entrega 3"
    assert espacio.store.listar("encargo")[0]["paso"] == 3
    assert "Entrega 1" in llamadas[1]


def test_encargo_fallido_se_reintenta_y_cancelado_descarta_respuesta(app, ventana):
    espacio = ventana.espacio
    def error(*a, **k):
        raise RuntimeError("Proveedor sin conexión")
    espacio._router_factory = lambda: SimpleNamespace(generate=error)
    espacio.objetivo.setText("Un resumen")
    espacio.ejecutar_encargo()
    esperar(app, lambda: not espacio._consultas)
    assert espacio._encargo["estado"] == "fallido"
    assert "sin conexión" in espacio.encargo_estado.text()
    arrancado, soltar = threading.Event(), threading.Event()
    def generar(*a, **k):
        arrancado.set()
        assert soltar.wait(5)
        return "Resultado tardío"
    espacio._router_factory = lambda: SimpleNamespace(generate=generar)
    espacio.ejecutar_encargo()
    assert arrancado.wait(3)
    espacio.cancelar_encargo()
    soltar.set()
    esperar(app, lambda: not espacio._consultas)
    assert espacio._encargo["estado"] == "cancelado"
    assert espacio.entrega.toPlainText() == ""


def test_nacar_glaciar_y_visibilidad_se_aplican_sin_perder_contexto(ventana):
    espacio = ventana.espacio
    espacio.contexto_texto.setPlainText("Mi material")
    ventana.elegir_paleta("glaciar")
    assert ventana.paleta["clara"]
    assert ventana.mascota.paleta["senal"] == ventana.paleta["senal"]
    assert espacio.contexto_texto.toPlainText() == "Mi material"
    ventana.elegir_paleta("nacar")
    assert not ventana.paleta["clara"]


def test_mascota_en_ajustes_se_guarda_y_cancelar_no_cambia_visibilidad(panel, ventana, monkeypatch):
    import kalix_settings
    panel.check_mascota.setChecked(False)
    panel.reject()
    assert ventana.mascota.isVisible()
    monkeypatch.setattr(panel, "_aplicar_en_caliente", lambda: "")
    monkeypatch.setattr(panel, "_ofrecer_reinicio", lambda aplicados: None)
    monkeypatch.setattr(kalix_settings, "set_key", lambda *a, **k: None)
    monkeypatch.setattr(kalix_settings, "find_dotenv", lambda: "")
    monkeypatch.setattr(kalix_settings.QMessageBox, "information", lambda *a, **k: None)
    panel._save_settings()
    assert ConfigManager().get("Mascota", "visible") is False


def test_taller_revisa_y_guarda_en_motor_real_sin_reproducir(ventana, tmp_path):
    from kalix_database import KalixDatabase
    espacio = ventana.espacio
    db = KalixDatabase(tmp_path / "macros.db")
    motor = SimpleNamespace(db=db, grabando=False,
                            guardar_eventos=lambda nombre, eventos: (db.guardar_macro(nombre, eventos) or True))
    ventana.motor_macros = motor
    espacio._eventos = [
        {"tipo": "teclado_press", "tecla": "KeyCode.65", "retraso": 0},
        {"tipo": "teclado_release", "tecla": "KeyCode.65", "retraso": 0.1}]
    espacio._pintar_eventos()
    espacio.nombre_rutina.setText("Mi rutina")
    espacio.guardar_rutina()
    assert db.cargar_macro("Mi rutina")
    espacio.eventos_lista.takeItem(0)
    assert not espacio.comprobar_rutina()


def test_encargo_exporta_la_version_editada(ventana, tmp_path, monkeypatch):
    from kalix_espacio_ui import QFileDialog
    espacio = ventana.espacio
    ruta = tmp_path / "mi-entrega.md"
    espacio.entrega.setPlainText("# Mi revisión\n\nContenido corregido.")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(ruta), "Markdown"))
    espacio.exportar_entrega()
    assert ruta.read_text(encoding="utf-8") == "# Mi revisión\n\nContenido corregido."


def test_animacion_y_fondo_respetan_paleta_y_pausa(app, ventana):
    from PyQt6.QtCore import QPoint
    ventana.elegir_paleta("glaciar")
    ventana.show()
    app.processEvents()
    foto = ventana.central_widget.grab().toImage()
    assert foto.pixelColor(QPoint(200, 45)).name() == "#edf2f8"
    espectro = ventana.espectro
    espectro.set_movimiento(False)
    primera = espectro.grab().toImage()
    QTest.qWait(80)
    assert primera == espectro.grab().toImage()
    espectro.set_movimiento(True)
    QTest.qWait(120)
    assert primera != espectro.grab().toImage()


def test_demostracion_tiene_control_flotante_y_lo_cierra_al_detener(app, ventana):
    espacio = ventana.espacio
    eventos = [{"tipo": "teclado_press", "tecla": "KeyCode.65", "retraso": 0},
               {"tipo": "teclado_release", "tecla": "KeyCode.65", "retraso": 0.1}]
    motor = SimpleNamespace(grabando=False)
    def iniciar(control):
        motor.grabando = True
        motor.control = control
    def detener():
        motor.grabando = False
        return eventos
    motor.iniciar_grabacion = iniciar
    motor.detener_escucha = detener
    ventana.motor_macros = motor
    espacio.grabar_rutina()
    app.processEvents()
    assert espacio.grabador.isVisible()
    assert motor.control is espacio.grabador
    assert not ventana.isVisible()
    espacio.grabador.accept()
    app.processEvents()
    assert not motor.grabando and not espacio._grabando
    assert espacio.grabador is None
    assert ventana.isVisible() and espacio.eventos_lista.count() == 2
