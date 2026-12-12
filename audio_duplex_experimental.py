"""WebRTC continuo para sondas: un stream PyAudio posee entrada y salida.

No se activa desde preferencias ni cambia el producto por defecto. La
referencia es exactamente el PCM enviado al altavoz. El AEC sigue vivo en
silencios y entre capturas; no se reinicia al empezar una orden.
"""
import queue
import threading
import time
from pathlib import Path

import numpy as np
import speech_recognition as sr


class MotorDuplex:
    def __init__(self, aec, tasa=16000, registrar=False):
        self.aec, self.tasa = aec, tasa
        self._lock = threading.Lock()
        # listen mantiene el contexto abierto mientras Whisper transcribe.
        # Dar margen a esa pausa; la siguiente captura vacía esta cola.
        self._entrada = queue.Queue(maxsize=2000)
        self._pcm = np.zeros(0, dtype=np.int16)
        self._cursor = 0
        self._activo = False
        self._latencia_salida = 0.
        self._final_audible = 0.
        self._recibiendo = False
        self._pendiente = bytearray()
        self.cerrado = False
        self.error = None
        self.fotogramas = 0
        self.fotogramas_con_salida = 0
        self._registrar = registrar
        self._registro_pcm = ([], [], [])
        self._ultimo_crudo = b""
        self._emparejar_entrada = False

    def cargar_pcm(self, pcm):
        with self._lock:
            self._pcm = np.asarray(pcm, dtype=np.int16).copy()
            self._cursor = 0
            self._activo = False

    def play(self):
        with self._lock:
            if self.cerrado or self.error:
                raise RuntimeError(self.error or "Duplex cerrado")
            self._cursor = 0
            self._activo = bool(len(self._pcm))

    def stop(self):
        with self._lock:
            self._activo = False
            self._final_audible = 0.

    def unload(self):
        with self._lock:
            self._activo = False
            self._pcm = np.zeros(0, dtype=np.int16)

    def get_busy(self):
        if self.error:
            raise RuntimeError(self.error)
        with self._lock:
            return self._activo or time.monotonic() < self._final_audible

    def get_pos(self):
        with self._lock:
            return max(0, round((self._cursor / self.tasa - self._latencia_salida) * 1000))

    def procesar(self, crudo, cantidad):
        # No hay un lector de referencia con otro reloj: la misma callback
        # elige la salida, alimenta AEC y entrega PCM al hardware.
        with self._lock:
            far = np.zeros(cantidad, dtype=np.int16)
            if self._activo:
                n = min(cantidad, len(self._pcm) - self._cursor)
                far[:n] = self._pcm[self._cursor:self._cursor+n]
                self._cursor += n
                self._activo = self._cursor < len(self._pcm)
                if self._latencia_salida > 0:
                    self._final_audible = time.monotonic() + self._latencia_salida + cantidad/self.tasa
            near = np.frombuffer(crudo, dtype=np.int16).copy()
            if len(near) != cantidad:
                raise RuntimeError("Fotograma de micrófono incompleto")
            limpio = self.aec.process(near, far)
            if self._registrar:
                self._registro_pcm[0].append(crudo)
                self._registro_pcm[1].append(far.astype("<i2").tobytes())
                self._registro_pcm[2].append(limpio.astype("<i2").tobytes())
            self.fotogramas += 1
            self._ultimo_crudo = crudo
            self.fotogramas_con_salida += bool(np.any(far))
            if self._recibiendo:
                # Un atasco no se disimula tirando audio ni entregando una
                # orden vieja segundos después: invalida la sonda.
                residual = limpio.astype("<i2").tobytes()
                try:
                    self._entrada.put_nowait((residual, crudo) if self._emparejar_entrada else residual)
                except queue.Full as exc:
                    raise RuntimeError("Cola de entrada duplex desbordada") from exc
            return far.astype("<i2").tobytes()

    def ultimo_pcm(self):
        """Foto no destructiva para el orbe; nunca consume la cola STT."""
        with self._lock:
            return self.fotogramas, self._ultimo_crudo

    def abrir_lectura(self):
        with self._lock:
            if self._recibiendo:
                raise RuntimeError("Ya hay una escucha duplex")
            while not self._entrada.empty():
                try:
                    self._entrada.get_nowait()
                except queue.Empty:
                    break
            self._pendiente.clear()
            self._recibiendo = True

    def cerrar_lectura(self):
        with self._lock:
            self._recibiendo = False

    def read(self, cantidad):
        objetivo = cantidad * 2
        while len(self._pendiente) < objetivo:
            if self.cerrado or self.error:
                raise RuntimeError(self.error or "Duplex cerrado")
            try:
                self._pendiente.extend(self._entrada.get(timeout=.25))
            except queue.Empty:
                if self.cerrado or self.error:
                    raise RuntimeError(self.error or "Duplex cerrado")
                # Callback detenida sin avisar: no bloquear la limpieza.
                raise RuntimeError("No llegan fotogramas duplex")
        resultado = bytes(self._pendiente[:objetivo])
        del self._pendiente[:objetivo]
        return resultado


class FuenteDuplex(sr.AudioSource):
    def __init__(self, motor):
        self.motor = motor
        self.SAMPLE_RATE = motor.tasa
        self.SAMPLE_WIDTH = 2
        self.CHUNK = motor.tasa // 100
        self.stream = None

    def __enter__(self):
        self.motor.abrir_lectura()
        self.stream = self.motor
        return self

    def __exit__(self, *args):
        self.motor.cerrar_lectura()
        self.stream = None


class AudioDuplexExperimental(MotorDuplex):
    def __init__(self, tasa=16000, indice_microfono=None, directorio_registro=None):
        from pywebrtc_audio import EchoCanceller
        import pyaudio
        super().__init__(EchoCanceller(sample_rate=tasa, num_channels=1,
                                      stream_delay_ms=20), tasa, registrar=directorio_registro is not None)
        self._directorio_registro = Path(directorio_registro) if directorio_registro is not None else None
        if self._directorio_registro is not None:
            self._directorio_registro.mkdir(parents=True, exist_ok=False)
        self._sellos_primera_callback = None
        self.archivos_continuos = []
        self.reinicios_arranque = 0
        self._retardo_aec_ms = 20
        self._pa = pyaudio.PyAudio()
        self._stream = None

        def callback(crudo, cantidad, tiempos, estado):
            try:
                if self._sellos_primera_callback is None:
                    self._sellos_primera_callback = {"hora_sistema": time.time(),
                                                    "portaudio": dict(tiempos)}
                if estado:
                    # La carga inicial de modelos puede detener Python. No
                    # hubo audio ni captura que preservar: rearmar antes de
                    # la primera exposición es seguro. Durante escucha o
                    # después de cualquier reproducción, el fallo invalida.
                    with self._lock:
                        expuesto = self._activo or self._recibiendo or self.fotogramas_con_salida > 0
                    if expuesto:
                        raise RuntimeError(f"Desbordamiento PyAudio: {estado}")
                    self.aec.reset()
                    self.reinicios_arranque += 1
                salida = self.procesar(crudo, cantidad)
                return salida, pyaudio.paContinue
            except Exception as fallo:
                self.error = str(fallo) or type(fallo).__name__
                return b"\0" * (cantidad * 2), pyaudio.paAbort

        try:
            self._stream = self._pa.open(format=pyaudio.paInt16, channels=1,
                                        rate=tasa, input=True, output=True,
                                        input_device_index=indice_microfono,
                                        # 20 ms de presupuesto Python; la biblioteca
                                        # divide internamente en fotogramas de 10 ms.
                                        frames_per_buffer=tasa//50,
                                        stream_callback=callback, start=False)
            self._latencia_salida = self._stream.get_output_latency()
            self._retardo_aec_ms = round((self._stream.get_input_latency()
                                         + self._latencia_salida) * 1000)
            self.aec.stream_delay_ms = self._retardo_aec_ms
            self._stream.start_stream()
        except Exception:
            self.close()
            raise

    def close(self):
        if self.cerrado:
            return
        self.cerrado = True
        self.stop()
        try:
            if self._stream is not None:
                try:
                    self._stream.stop_stream()
                finally:
                    self._stream.close()
        finally:
            self._pa.terminate()
            if self._directorio_registro is not None and self._directorio_registro.is_dir():
                import wave
                for nombre, bloques in zip(("microfono_crudo", "referencia_salida", "residual_aec"),
                                           self._registro_pcm):
                    ruta = self._directorio_registro / f"duplex_{nombre}.wav"
                    if ruta.exists():
                        self.error = f"No sobrescribir audio existente: {ruta}"
                        continue
                    with wave.open(str(ruta), "wb") as archivo:
                        archivo.setnchannels(1)
                        archivo.setsampwidth(2)
                        archivo.setframerate(self.tasa)
                        for bloque in bloques:
                            archivo.writeframesraw(bloque)
                    self.archivos_continuos.append(str(ruta.resolve()))
                for bloques in self._registro_pcm:
                    bloques.clear()

    def diagnostico(self):
        return {"experimental": True, "error": self.error,
                "cerrado": self.cerrado, "fotogramas": self.fotogramas,
                "fotogramas_con_salida": self.fotogramas_con_salida,
                "tasa": self.tasa, "puerta_sobre_residual": True,
                "archivos_continuos": self.archivos_continuos,
                "primera_callback": self._sellos_primera_callback,
                "reinicios_antes_de_exposicion": self.reinicios_arranque,
                "retardo_aec_ms": self._retardo_aec_ms,
                "latencia_salida_segundos": self._latencia_salida}


def decodificar(ruta, tasa=16000):
    """Decodifica un archivo de audio (WAV/MP3) a PCM mono int16."""
    import av

    partes = []
    resampler = av.AudioResampler(format="s16", layout="mono", rate=tasa)
    with av.open(str(ruta)) as archivo:
        for frame in archivo.decode(audio=0):
            partes.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(frame))
        partes.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(None))
    return np.concatenate(partes).astype(np.int16) if partes else np.zeros(0, dtype=np.int16)
