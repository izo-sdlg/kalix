"""Regresiones P1 del despacho y sus pendientes, sin motores ni acciones reales."""
import ast
from pathlib import Path
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tests.test_prioridad_media_nucleo import modulo, nucleo  # noqa: F401
from comms_manager import CommsManager
from config_manager import ConfigManager
from terminal_agent import TerminalAgent


def intencion_de(nucleo, texto):
    entrada = nucleo._sin_nombre(texto).lower().strip()
    intencion = nucleo.registro.resolver(entrada)
    return intencion.id if intencion else None


def test_todas_las_intenciones_de_texto_exigen_prefijo(nucleo):
    assert all(i.prefijos_orden for i in nucleo.registro if not i.solo_gesto)
    assert all(not i.casa("escribe clic") for i in nucleo.registro if i.solo_gesto)


@pytest.mark.parametrize("texto", [
    "¿Qué significa 'suspende el equipo'?",
    "¿Cómo hago para que no apaga el equipo?",
    "No suspende el equipo",
    "Si alguien dice vacía la papelera, ¿qué pasa?",
    "Explícame qué hace desactiva el wifi",
    "¿Qué ocurre cuando dices bloquea la pantalla?",
    "¿Qué significa apaga las luces rgb?",
    "No enciende las luces rgb",
    "¿Qué ocurre con pausa retroarch?",
    "No cancela la macro 3",
    "¿Cómo funciona ejecuta en la terminal date 10/01/2026?",
])
def test_preguntas_y_negaciones_no_disparan_acciones_citadas(nucleo, texto):
    candidata = intencion_de(nucleo, texto)
    # Una petición de explicación conserva su manejador académico.
    assert candidata in (None, "explicame")


@pytest.mark.parametrize("texto,esperada", [
    ("escribe suspende el equipo", "escribe"),
    ("recuerda que suspende el equipo es una orden", "recuerda_que"),
    ("resume este texto: suspende el equipo", "resume_texto"),
    ("guarda que uso RetroArch y guarda el estado", "recuerda_que"),
    ("pon una canción de Spotify llamada apaga las luces rgb", "spotify"),
    ("busca en internet cómo apaga las luces rgb", "busca_en_internet"),
    ("escribe un correo a Ada diciendo Hola API", "enviar_correo"),
    ("elimina el archivo llamado macro 3", "elimina_el_archivo"),
    ("manda este texto al portapapeles: envía un correo a Ada diciendo Hola", None),
])
def test_el_contenido_de_la_orden_no_se_convierte_en_otra_accion(nucleo, texto, esperada):
    assert intencion_de(nucleo, texto) == esperada


@pytest.mark.parametrize("texto,esperada", [
    ("manda un correo a ada@example.invalid diciendo hola", "enviar_correo"),
    ("agenda la macro Rutina para las 8:30", "agendar_macro"),
    ("ver macros", "ver_macros"),
    ("qué macros tengo", "ver_macros"),
    ("elimina la macro 3", "eliminar_macro"),
    ("enciende las luces rgb", "luces_rgb"),
    ("pon las luces rgb azul", "luces_rgb"),
    ("pausa retroarch", "retroarch"),
    ("estado de retroarch", "retroarch"),
    ("cómo está retroarch", "retroarch"),
    ("pon Spotify NASA", "spotify"),
    ("reproduce YouTube NASA", "youtube"),
    ("nueva pestaña", "nueva_pestana"),
    ("muestra el escritorio", "minimiza_todo"),
    ("abre spotify", "abrir_programa"),
    ("cierra la ventana del navegador", "control_de_ventana"),
])
def test_ordenes_directas_y_consultas_especiales_se_conservan(nucleo, texto, esperada):
    assert intencion_de(nucleo, texto) == esperada


@pytest.mark.parametrize("texto", [
    "Kalix, por favor escribe Hola API",
    "¿Kalix, podrías por favor escribe Hola API?",
    "Kalix, quiero que escribe Hola API",
])
def test_cortesia_y_nombre_preservan_el_literal(nucleo, texto):
    esperado = "Hola API?" if texto.endswith("?") else "Hola API"
    assert nucleo.procesar_comando(texto) is True
    nucleo.manos.escribir_texto.assert_called_once_with(esperado)


def test_cortesia_dentro_del_payload_es_texto_literal(nucleo):
    assert nucleo.procesar_comando("Kalix, por favor escribe por favor Hola API") is True
    nucleo.manos.escribir_texto.assert_called_once_with("por favor Hola API")


@pytest.mark.parametrize("preposicion", ["de", "del"])
def test_control_de_ventana_conserva_objetivo_con_contraccion(nucleo, preposicion):
    nucleo.manos.resolver_alias_navegador.return_value = "chrome"
    assert nucleo.procesar_comando(f"cierra la ventana {preposicion} navegador") is True
    nucleo.manos.resolver_alias_navegador.assert_called_once_with("navegador")
    nucleo.ui_nativa.cerrar_ventana.assert_called_once_with("chrome")


@pytest.mark.parametrize("texto,metodo", [
    ("enciende las luces rgb, no las apaga", "encender"),
    ("apaga las luces rgb y luego escribe enciende", "apagar"),
    ("pon las luces rgb azul como la canción Apaga", "set_color"),
])
def test_rgb_decide_accion_por_la_orden_y_no_por_su_argumento(nucleo, texto, metodo):
    nucleo.rgb = Mock(COLORES={"azul": (0, 0, 255)})
    assert nucleo.procesar_comando(texto) is True
    getattr(nucleo.rgb, metodo).assert_called_once()
    for otra in ({"encender", "apagar", "set_color"} - {metodo}):
        getattr(nucleo.rgb, otra).assert_not_called()


@pytest.mark.parametrize("texto,metodo", [
    ("guarda el estado de RetroArch llamado pausa", "guardar_estado"),
    ("carga el estado en RetroArch llamado reinicia", "cargar_estado"),
    ("estado de RetroArch: pausa y reinicia son comandos", "obtener_estado"),
    ("RetroArch pausa y no reinicia", "pausar"),
    ("RetroArch: pausa y no reinicia", "pausar"),
    ("avance rápido en RetroArch sin pausa", "avance_rapido"),
])
def test_retroarch_decide_accion_por_orden_y_no_por_contenido(nucleo, texto, metodo):
    nucleo.retroarch = Mock()
    assert nucleo.procesar_comando(texto) is True
    getattr(nucleo.retroarch, metodo).assert_called_once()
    for otra in ({"pausar", "reiniciar", "guardar_estado", "cargar_estado",
                  "obtener_estado", "avance_rapido"} - {metodo}):
        getattr(nucleo.retroarch, otra).assert_not_called()


@pytest.mark.parametrize("texto,esperada", [
    ("escribe modo silencio", "escribe"),
    ("¿Qué significa modo silencio?", None),
    ("recuerda que vete a dormir es una orden", "recuerda_que"),
    ("No deja de escuchar", None),
])
def test_el_silencio_no_se_activa_desde_payload_o_pregunta(nucleo, texto, esperada):
    nucleo.brain.memory.remember.return_value = (True, "guardado")
    nucleo.procesar_comando(texto, origen="voz")
    assert not nucleo.modo_silencio
    assert nucleo.ultima_intencion == esperada


@pytest.mark.parametrize("texto", [
    "No despierta", "¿Qué significa despierta?", "escribe vuelve a escuchar",
])
def test_el_silencio_no_se_desactiva_por_mencion_o_negacion(nucleo, texto):
    nucleo.modo_silencio = True
    nucleo.procesar_comando(texto, origen="voz")
    assert nucleo.modo_silencio
    nucleo.manos.escribir_texto.assert_not_called()


def preparar_pendientes(nucleo):
    accion = Mock(return_value="acción simulada")
    nucleo._confirmacion_pendiente = {
        "accion": accion, "descripcion": "acción simulada", "creado": time.time()}
    nucleo.terminal = TerminalAgent(nivel_seguridad="normal")
    nucleo.terminal._ejecutar_real = Mock(return_value="comando simulado")
    assert nucleo.terminal.ejecutar("date 10/01/2026")[0] == "confirmar"
    google = Mock()
    nucleo.comms = CommsManager(google_agent=google)
    assert nucleo.comms.preparar_envio(
        "correo", "ada@example.invalid", "Hola API")[0]
    return accion, google


@pytest.mark.parametrize("ruta", ["rapida", "normal", "freno"])
def test_cancelar_desarma_los_tres_gestores_y_confirmar_no_actua(nucleo, ruta):
    accion, google = preparar_pendientes(nucleo)
    if ruta == "rapida":
        nucleo.voice.is_speaking = True
        assert nucleo.encolar("Kalix, cancelar") is None
    elif ruta == "normal":
        nucleo._h_cancelar("cancelar", "cancelar")
    else:
        nucleo.autopilot = Mock(activo=False)
        nucleo.motor_macros = Mock(grabando=False)
        nucleo.motor_macros.cancelar_reproduccion.return_value = False
        nucleo.centinela_activo = nucleo.gestos_activos = nucleo.lector_continuo_activo = False
        nucleo.freno_de_emergencia()
    assert nucleo._confirmacion_pendiente is None
    assert not nucleo.terminal.hay_pendiente()
    assert not nucleo.comms.hay_borrador_pendiente()
    nucleo._h_confirmar("confirmar", "confirmar")
    nucleo._h_confirmar_comando("confirmar comando", "confirmar comando")
    nucleo._h_confirmar_envio("confirmar envío", "confirmar envío")
    accion.assert_not_called()
    nucleo.terminal._ejecutar_real.assert_not_called()
    google.enviar_correo.assert_not_called()


def test_cancelar_durante_el_aviso_no_deja_confirmacion_armada(nucleo):
    nucleo.config.get = lambda categoria, clave: (
        True if (categoria, clave) == ("Automation", "confirm_destructive") else "kalix")
    nucleo.terminal.hay_pendiente.return_value = False
    nucleo.comms = Mock()
    nucleo.comms.hay_borrador_pendiente.return_value = False
    nucleo.voice.is_speaking = True
    accion = Mock()
    nucleo._responder.side_effect = lambda *args, **kwargs: nucleo.encolar("cancelar")
    nucleo._pedir_confirmacion("acción simulada", accion)
    nucleo._responder.side_effect = None
    nucleo._confirmar()
    accion.assert_not_called()
    assert nucleo._confirmacion_pendiente is None


@pytest.mark.parametrize("confirmacion", ["especifica", "general"])
def test_confirmar_revalida_nivel_estricto_actual(nucleo, confirmacion):
    _, google = preparar_pendientes(nucleo)
    nucleo.config.get = lambda categoria, clave: (
        "estricto" if (categoria, clave) == ("System", "security_level") else None)
    if confirmacion == "especifica":
        nucleo._h_confirmar_comando("confirmar comando", "confirmar comando")
    else:
        nucleo._h_confirmar("confirmar", "confirmar")
    assert nucleo.terminal.nivel_seguridad == "estricto"
    nucleo.terminal._ejecutar_real.assert_not_called()
    google.enviar_correo.assert_not_called()


@pytest.mark.parametrize("guardado,corriendo,esperado", [
    (False, True, False), (True, False, False), (True, True, True),
])
def test_persistencia_diferida_consulta_privacidad_actual(nucleo, guardado, corriendo, esperado):
    nucleo.config.get = lambda categoria, clave: guardado
    nucleo.running = corriendo
    nucleo._guardar_conversacion_si_permitida("texto", "respuesta")
    assert bool(nucleo.brain.memory.guardar_conversacion.call_count) is esperado


def test_settings_publica_seguridad_privacidad_y_timeout_en_instancia_viva(tmp_path):
    ruta = tmp_path / "config.json"
    viva = ConfigManager(ruta)
    panel = ConfigManager(ruta)
    panel.set_many({"System": {"security_level": "estricto"},
                    "IA": {"save_history": False},
                    "Automation": {"confirm_destructive": True, "confirm_timeout": 9}})
    fuente = Path(__file__).resolve().parent.parent / "kalix_settings.py"
    arbol = ast.parse(fuente.read_text(encoding="utf-8-sig"))
    clase = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == "SettingsWindow")
    funcion = next(n for n in clase.body if isinstance(n, ast.FunctionDef) and n.name == "_aplicar_en_caliente")
    espacio = {}
    exec(compile(ast.Module(body=[funcion], type_ignores=[]), str(fuente), "exec"), espacio)
    terminal = TerminalAgent(nivel_seguridad="normal")
    ventana = SimpleNamespace(neural=SimpleNamespace(config=viva, terminal=terminal))
    texto = espacio["_aplicar_en_caliente"](SimpleNamespace(main_window=ventana, config=panel))
    assert terminal.nivel_seguridad == "estricto"
    assert viva.get("IA", "save_history") is False
    assert viva.get("Automation", "confirm_timeout") == 9
    assert viva.get("Automation", "confirm_destructive") is True
    assert "seguridad, privacidad y confirmaciones" in texto


def test_comandos_eclipsados_y_rotos_subetapa_1b(nucleo):
    # 1. resume el documento X -> leer_o_abrir_archivo (no resume_texto)
    assert intencion_de(nucleo, "resume el documento tesis") == "leer_o_abrir_archivo"
    # 2. búscame X en youtube -> youtube (no busca_en_internet)
    assert intencion_de(nucleo, "búscame lo-fi en youtube") == "youtube"
    # 3. mis macros -> ver_macros
    assert intencion_de(nucleo, "mis macros") == "ver_macros"
    # 4. abre google chrome -> abrir_programa("google chrome"), NO abrir_url("google.com")
    nucleo.manos.abrir_programa.return_value = "Abriendo Chrome"
    nucleo.manos.abrir_url.reset_mock()
    assert nucleo._h_abrir_programa("abre google chrome", "abre google chrome") is True
    nucleo.manos.abrir_programa.assert_called_once_with("google chrome")
    nucleo.manos.abrir_url.assert_not_called()
    # 5. analiza el archivo de código X -> dev_agent.analizar_archivo("voice_engine.py")
    nucleo.dev_agent = Mock(analizar_archivo=Mock(return_value="ok"))
    nucleo._h_analiza_tu_codigo(
        "analiza el archivo de código voice_engine",
        "analiza el archivo de código voice_engine",
    )
    nucleo.dev_agent.analizar_archivo.assert_called_once_with("voice_engine.py")
    # 6. activa el piloto automático X -> autopilot.iniciar("granja", repeticiones=3)
    nucleo.autopilot = Mock(iniciar=Mock(return_value=(True, "iniciado")))
    nucleo._h_activa_el_piloto_automatico(
        "activa el piloto automático granja 3 veces",
        "activa el piloto automático granja 3 veces",
    )
    nucleo.autopilot.iniciar.assert_called_once_with("granja", repeticiones=3)
    # 7. agéndame la macro... -> db.agregar_tarea(..., "20:30")
    nucleo.db = Mock()
    nucleo._h_agendar_macro(
        "agéndame la macro mate para las 8:30 pm",
        "agéndame la macro mate para las 8:30 pm",
    )
    nucleo.db.agregar_tarea.assert_called_once_with("Ejecutar macro mate", "macro:mate", "20:30")
    # 8. prende las luces rgb / púrpura / verde lima
    from rgb_controller import RGBController
    nucleo.rgb = Mock(COLORES=RGBController.COLORES)
    nucleo.procesar_comando("prende las luces rgb")
    nucleo.rgb.encender.assert_called_once()
    nucleo.procesar_comando("pon las luces rgb púrpura")
    nucleo.rgb.set_color.assert_called_with("purpura")
    nucleo.procesar_comando("pon las luces rgb verde lima")
    nucleo.rgb.set_color.assert_called_with("verde lima")
    # 9. cual era el paso (sin tilde) -> repetir_paso
    nucleo.simplificador = Mock(activa=True, repetir_paso=Mock(return_value="Paso 1"))
    nucleo.procesar_comando("cual era el paso")
    nucleo.simplificador.repetir_paso.assert_called_once()
    # 10. elimina la macro 3. -> eliminar_tarea(3)
    nucleo.db = Mock(eliminar_tarea=Mock(return_value=True))
    nucleo._h_eliminar_macro("elimina la macro 3.", "elimina la macro 3.")
    nucleo.db.eliminar_tarea.assert_called_once_with(3)
