"""Registro local y optativo de entradas STT y referencias TTS para diagnóstico.

No modifica el audio ni lo envía fuera del equipo. Los tiempos de captura
son estimaciones del banco, no sellos del dispositivo ni alineación AEC.
"""
from pathlib import Path
import shutil
import threading


class RegistroAudioEco:
    def __init__(self, directorio):
        self.directorio = Path(directorio)
        # Una sesión nueva nunca pisa una toma anterior.
        self.directorio.mkdir(parents=True, exist_ok=False)
        self.registros = []
        self._lock = threading.Lock()

    def captura(self, audio, fin):
        with self._lock:
            nombre = f"captura_{len(self.registros):04d}.wav"
            ruta = self.directorio / nombre
            ruta.write_bytes(audio.get_wav_data())
            duracion = len(audio.frame_data) / (audio.sample_rate * audio.sample_width)
            self.registros.append({"tipo": "microfono", "archivo": str(ruta.resolve()),
                                   "desde_estimado": fin - duracion, "hasta_estimado": fin,
                                   "segundos": duracion})

    def referencia(self, texto, archivo):
        with self._lock:
            ruta = self.directorio / f"referencia_{len(self.registros):04d}.mp3"
            shutil.copyfile(archivo, ruta)
            self.registros.append({"tipo": "tts_generado", "archivo": str(ruta.resolve()),
                                   "guion": texto})

    def conectar(self, voz):
        escuchar = voz.recognizer.listen
        generar = voz._generate_audio

        def escuchar_y_guardar(*args, **kwargs):
            import time
            audio = escuchar(*args, **kwargs)
            self.captura(audio, time.time())
            return audio

        async def generar_y_guardar(texto, archivo, **kwargs):
            resultado = await generar(texto, archivo, **kwargs)
            self.referencia(texto, archivo)
            return resultado

        voz.recognizer.listen = escuchar_y_guardar
        voz._generate_audio = generar_y_guardar
