import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import speech_recognition as sr

from herramientas.registro_audio_eco import RegistroAudioEco
from herramientas.diagnosticar_eco_textual import diagnosticar


def test_conserva_pcm_y_referencia_antes_de_borrar_temporal(tmp_path):
    registro = RegistroAudioEco(tmp_path / "audio")
    audio = sr.AudioData(b"\x01\x00" * 1600, 16000, 2)
    temporal = tmp_path / "tts.mp3"

    async def generar(texto, archivo, **kwargs):
        Path(archivo).write_bytes(b"referencia")
        return ["tiempo palabra"]

    voz = SimpleNamespace(recognizer=SimpleNamespace(listen=lambda *a, **k: audio),
                          _generate_audio=generar)
    registro.conectar(voz)
    assert voz.recognizer.listen(None) is audio
    assert asyncio.run(voz._generate_audio("guion", temporal, opciones_voz=None)) == ["tiempo palabra"]
    temporal.unlink()
    micro, tts = registro.registros
    with sr.AudioFile(micro["archivo"]) as source:
        recuperado = sr.Recognizer().record(source)
    assert recuperado.frame_data == audio.frame_data
    assert micro["segundos"] == .1
    assert Path(tts["archivo"]).read_bytes() == b"referencia"
    assert tts["guion"] == "guion"


def test_no_pisa_una_toma_anterior(tmp_path):
    RegistroAudioEco(tmp_path / "audio")
    with pytest.raises(FileExistsError):
        RegistroAudioEco(tmp_path / "audio")


def test_diagnostico_no_confunde_reproduccion_textual_con_validacion_acustica():
    fixture = json.loads((Path(__file__).parent / "fixtures/eco_confirmado_2026-10-04.json").read_text(encoding="utf-8"))
    resultado = diagnosticar(fixture)
    assert len(resultado["ecos"]) == 5
    assert not resultado["validacion_acustica"]
    assert resultado["interrupciones_descartadas"] == 0
