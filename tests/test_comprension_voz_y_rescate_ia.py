"""Pruebas para la tolerancia a errores de voz, rescate de acciones desde IA y Whisper turbo."""
from unittest.mock import Mock

import pytest

import kalix_personalidades as personalidades
from kalix_intenciones import prefijo_orden_casa
from test_prioridad_alta_intenciones import intencion_de
from test_prioridad_media_nucleo import modulo, nucleo  # noqa: F401


@pytest.mark.parametrize("frase,busqueda", [
    ("reproduzco una canción de bad bunny en spotify", "bad bunny"),
    ("reproduzca thriller en spotify", "thriller"),
    ("reproduse despacito en spotify", "despacito"),
    ("ponga Queen en spotify", "Queen"),
    ("oye, me puedes poner Coldplay en spotify", "Coldplay"),
    ("hey kalix quiero escuchar Daft Punk en spotify", "Daft Punk"),
    ("¿me podrías buscar Soda Stereo en spotify?", "Soda Stereo"),
])
def test_spotify_tolera_transcripcion_imperfecta_y_cortesia(nucleo, frase, busqueda):
    assert intencion_de(nucleo, frase) == "spotify"
    assert nucleo.procesar_comando(frase) is True
    nucleo.manos.reproducir_en_spotify.assert_called_once_with(busqueda)


@pytest.mark.parametrize("frase,esperada,metodo,argumento", [
    ("reproduzco lofi hip hop en youtube", "youtube", "reproducir_en_youtube", "lofi hip hop"),
    ("ábreme discord", "abrir_programa", "abrir_programa", "discord"),
    ("abro notepad", "abrir_programa", "abrir_programa", "notepad"),
    ("oye, me puedes abrir calculadora", "abrir_programa", "abrir_programa", "calculadora"),
    ("ciérrame chrome", "cerrar_programa", "cerrar_programa", "chrome"),
    ("cierro el excel", "cerrar_programa", "cerrar_programa", "excel"),
])
def test_variantes_naturales_de_youtube_y_programas(nucleo, frase, esperada, metodo, argumento):
    assert intencion_de(nucleo, frase) == esperada
    nucleo.procesar_comando(frase)
    getattr(nucleo.manos, metodo).assert_called_once_with(argumento)


@pytest.mark.parametrize("frase", [
    "No reproduzco música en spotify",
    "¿Por qué no reproduce spotify?",
    "¿Puedes explicarme qué significa apaga el equipo?",
    "Oye, ¿qué hace elimina el archivo?",
    "No abro spotify nunca",
])
def test_tolerancia_no_dispara_negaciones_ni_preguntas(nucleo, frase):
    assert intencion_de(nucleo, frase) in (None, "explicame")


def test_prefijo_orden_casa_conservador():
    assert prefijo_orden_casa("reproduzco bad bunny en spotify", ["reproduce"]) is True
    assert prefijo_orden_casa("reproduse bad bunny en spotify", ["reproduce"]) is True
    assert prefijo_orden_casa("que pasa con spotify", ["reproduce", "pon"]) is False
    assert prefijo_orden_casa("habla de spotify", ["abre", "reproduce"]) is False


def _activar_chat_real(nucleo):
    # El fixture compartido sustituye _chat_con_ia por un Mock; aquí probamos el real.
    del nucleo._chat_con_ia
    nucleo._turno = 1
    nucleo._pensando_turno = None
    nucleo._cerebro_degradado = None
    nucleo.ia_estado_signal = Mock()
    nucleo.brain.ultimo_proveedor = "gemini"
    nucleo.brain.PROVEEDORES_LOCALES = frozenset({"ollama"})
    nucleo.brain.personalidad_nombre = "Prueba"


def test_rescate_ia_ejecuta_intencion_segura(nucleo):
    _activar_chat_real(nucleo)
    nucleo.brain.generate.return_value = "[[ACCION: reproduce Bad Bunny en spotify]]"

    assert nucleo.procesar_comando("me apetece algo de Bad Bunny donde escucho música") is True
    nucleo.manos.reproducir_en_spotify.assert_called_once_with("Bad Bunny")
    assert nucleo.ultima_intencion == "spotify"


@pytest.mark.parametrize("directiva", [
    "[[ACCION: apaga el equipo]]",
    "[[ACCION: elimina el archivo notas.txt]]",
    "[[ACCION: ejecuta en la terminal dir]]",
    "[[ACCION: manda un correo a ada@example.invalid diciendo hola]]",
])
def test_rescate_ia_bloquea_acciones_destructivas_o_sensibles(nucleo, directiva):
    _activar_chat_real(nucleo)
    nucleo.brain.generate.return_value = directiva
    nucleo.manos.apagar_pc = Mock()
    nucleo.file_controller.eliminar_archivo = Mock()
    nucleo.terminal.ejecutar = Mock()

    assert nucleo.procesar_comando("haz algo raro") is True
    nucleo.manos.apagar_pc.assert_not_called()
    nucleo.file_controller.eliminar_archivo.assert_not_called()
    nucleo.terminal.ejecutar.assert_not_called()
    # Nunca debe leer ni mostrar la marca interna en voz alta.
    respuestas = [
        str(call.args[0]) for call in nucleo._responder.call_args_list if call.args
    ]
    assert respuestas
    assert all("ACCION" not in texto and "[[" not in texto for texto in respuestas)


def test_prompt_incluye_capacidades_locales_antes_del_contrato():
    for p in personalidades.listar():
        prompt = personalidades.construir(p.id)
        assert personalidades.CAPACIDADES_LOCALES in prompt
        assert prompt.index(personalidades.CAPACIDADES_LOCALES) < prompt.index(
            personalidades.CONTRATO_DE_VOZ
        )


def test_voice_engine_acepta_large_v3_turbo():
    from voice_engine import VoiceEngine

    voz = VoiceEngine.__new__(VoiceEngine)
    voz.motor_stt = "whisper"
    voz.whisper_modelo = "small"
    voz.whisper_computo = "int8"
    voz._whisper = object()
    voz._whisper_generacion = 0
    voz._whisper_roto = False
    import threading
    voz._whisper_config_lock = threading.Lock()
    voz.recognizer = Mock(energy_threshold=300, dynamic_energy_threshold=True)
    voz.voz_neuronal = "es-MX-DaliaNeural"
    voz.tts_rate = 0
    voz.tts_volume = 0
    voz.habilitada = True
    voz.mic_index = None
    voz.umbral_manual = 0
    voz.seleccionar_microfono = Mock()
    voz._aplicar_palabra_clave = Mock()

    datos = {
        ("Voice", "motor_stt"): "whisper",
        ("Voice", "whisper_modelo"): "large-v3-turbo",
        ("Voice", "whisper_computo"): "int8",
    }
    config = Mock()
    config.get.side_effect = lambda cat, key, default=None: datos.get((cat, key), default)

    voz.aplicar_config(config)
    assert voz.whisper_modelo == "large-v3-turbo"
    assert voz._whisper is None
