import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import pytest

import audio_duplex_config
import audio_duplex_aislado
from voice_engine import VoiceEngine


def test_opcion_solo_de_arranque_sin_persistencia(monkeypatch, tmp_path):
    monkeypatch.setattr(audio_duplex_config, "_opciones", None)
    assert audio_duplex_config.opciones_de_arranque() is None
    with pytest.raises(ValueError):
        audio_duplex_config.configurar_arranque(tmp_path)
    (tmp_path / "pywebrtc_audio").mkdir()
    audio_duplex_config.configurar_arranque(tmp_path)
    opciones = audio_duplex_config.opciones_de_arranque()
    opciones["stt_pareado"] = False
    assert audio_duplex_config.opciones_de_arranque()["stt_pareado"]
    assert list(tmp_path.iterdir()) == [tmp_path / "pywebrtc_audio"]


def test_producto_recupera_aec_guardado_sin_grabacion_ni_banderas(monkeypatch, tmp_path):
    from types import SimpleNamespace
    monkeypatch.setattr(audio_duplex_config, "_opciones", None)
    monkeypatch.setattr("kalix_paths.project_root", lambda: tmp_path)
    biblioteca = tmp_path / "kalix_backups/aec_laboratorio/pywebrtc_0_2_0"
    (biblioteca / "pywebrtc_audio").mkdir(parents=True)
    config = SimpleNamespace(get=lambda *a: "aec_continuo")
    opciones = audio_duplex_config.opciones_para_producto(config)
    assert opciones == {"biblioteca": biblioteca, "stt_pareado": True}
    assert audio_duplex_config.opciones_de_arranque() is None


def test_backend_elegido_ausente_no_se_degrada_en_silencio(monkeypatch, tmp_path):
    from types import SimpleNamespace
    monkeypatch.setattr(audio_duplex_config, "_opciones", None)
    monkeypatch.setattr("kalix_paths.project_root", lambda: tmp_path)
    with pytest.raises(RuntimeError, match="Falta el backend anti-eco"):
        audio_duplex_config.opciones_para_producto(SimpleNamespace(get=lambda *a: "aec_continuo"))
    assert audio_duplex_config.opciones_para_producto(SimpleNamespace(get=lambda *a: "normal")) is None


def test_sonda_explicita_no_depende_del_backend_guardado(monkeypatch, tmp_path):
    from types import SimpleNamespace
    opciones = {"biblioteca": tmp_path, "stt_pareado": False}
    monkeypatch.setattr(audio_duplex_config, "_opciones", opciones)
    assert audio_duplex_config.opciones_para_producto(SimpleNamespace(get=lambda *a: "normal")) == opciones


def test_activar_antes_de_escuchar_y_conservar_dueño_al_releer_config(monkeypatch, tmp_path):
    motor = Mock(tasa=16000)
    crear = Mock(return_value=motor)
    monkeypatch.setattr(audio_duplex_aislado, "AudioDuplexAislado", crear)
    monkeypatch.setattr("voice_engine.pygame.mixer.quit", Mock())
    voz = VoiceEngine.__new__(VoiceEngine)
    voz.mic_index = 3
    voz.activar_duplex_experimental(tmp_path)
    crear.assert_called_once_with(indice_microfono=3)
    assert voz.microphone.motor is motor and voz.salida_audio is motor
    assert voz.UMBRAL_MULTIPLICADOR_HABLANDO == 1.
    assert voz.SEGUNDOS_DE_FRASE_HABLANDO == voz.SEGUNDOS_DE_FRASE_NORMAL
    assert voz.seleccionar_microfono(3)
    assert not voz.seleccionar_microfono(4)
    assert voz.microphone.motor is motor and voz.mic_index == 3
    with pytest.raises(RuntimeError):
        voz.activar_duplex_experimental(tmp_path)


def test_entrada_windows_spawn_no_importa_nucleo_ni_ventana():
    raiz = Path(__file__).resolve().parent.parent
    resultado = subprocess.run([sys.executable, str(raiz / "kalix_arranque.py"),
        "--comprobar-audio-aislado"], capture_output=True, text=True, timeout=25, cwd=raiz)
    assert resultado.returncode == 0, resultado.stderr
    informe = json.loads(resultado.stdout)
    assert informe["cerrado"] and not informe["proceso_activo"]
    assert informe["error"] is None and informe["modulos_pesados_cargados"] == []


@pytest.mark.parametrize("mostrar", [False, True])
def test_mostrar_es_opcion_de_arranque_sin_cambiar_preferencias(monkeypatch, mostrar):
    import types
    import kalix_arranque
    ventana = Mock(return_value=17)
    monkeypatch.delenv("KALIX_ENTRADA_APLAUSOS", raising=False)
    monkeypatch.setitem(sys.modules, "kalix_window", types.SimpleNamespace(main=ventana))
    monkeypatch.setattr(sys, "argv", ["KALIX.exe", *(["--mostrar"] if mostrar else [])])
    assert kalix_arranque.main() == 17
    ventana.assert_called_once_with(mostrar=mostrar, animar_entrada=False, escena_inicial=None)
    assert sys.argv == ["KALIX.exe"]
