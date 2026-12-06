"""Dueño de audio en un proceso independiente de Qt, Torch y MediaPipe.

El hijo posee el único stream duplex y el AEC continuo. Los comandos de
reproducción y el PCM residual cruzan IPC; la interfaz pública conserva la
salida del motor y AudioSource. Ninguna acción externa se ejecuta aquí.
"""
import multiprocessing as mp
import queue
import threading
import time
import sys

import numpy as np


def _dueno_audio(conexion, entrada, errores, estado, opciones, simulado):
    from audio_duplex_experimental import AudioDuplexExperimental, MotorDuplex
    audio = None
    generacion = 0
    entrada.cancel_join_thread()
    try:
        if simulado:
            class Aec:
                def process(self, near, far): return near
            audio = MotorDuplex(Aec())
            audio.close = lambda: setattr(audio, "cerrado", True)
        else:
            audio = AudioDuplexExperimental(**opciones)
        audio._emparejar_entrada = True
        def foto_estado():
            pesados = [n for n in ("torch", "kalix_neural", "kalix_window", "PyQt6")
                       if n in sys.modules]
            if simulado:
                return {"experimental": True, "error": audio.error, "cerrado": audio.cerrado,
                        "fotogramas": audio.fotogramas,
                        "fotogramas_con_salida": audio.fotogramas_con_salida, "tasa": audio.tasa,
                        "modulos_pesados_cargados": pesados}
            return {**audio.diagnostico(), "modulos_pesados_cargados": pesados}
        conexion.send((True, foto_estado()))
        ultimo_error = None
        while not audio.cerrado:
            if conexion.poll(.005):
                metodo, argumento = conexion.recv()
                try:
                    resultado = None
                    if metodo == "cargar": audio.cargar_pcm(argumento)
                    elif metodo == "play": audio.play()
                    elif metodo == "stop": audio.stop()
                    elif metodo == "unload": audio.unload()
                    elif metodo == "abrir":
                        audio.abrir_lectura()
                        generacion += 1
                        resultado = generacion
                    elif metodo == "cerrar": audio.cerrar_lectura()
                    elif metodo == "foto": resultado = audio.ultimo_pcm()
                    elif metodo == "diagnostico": resultado = foto_estado()
                    elif metodo == "close":
                        audio.close()
                        resultado = foto_estado()
                    else: raise ValueError("Comando IPC desconocido")
                    with estado.get_lock():
                        estado[:] = [float(audio._activo or time.monotonic() < audio._final_audible),
                                     float(audio.get_pos()), audio.fotogramas,
                                     audio.fotogramas_con_salida, bool(audio.error), audio.cerrado]
                    conexion.send((True, resultado))
                except Exception as error:
                    conexion.send((False, str(error)))
            if simulado and not audio.cerrado:
                audio.procesar(bytes(640), 320)
            for _ in range(100):
                try:
                    bloque = audio._entrada.get_nowait()
                except queue.Empty:
                    break
                entrada.put_nowait((generacion, bloque))
            with estado.get_lock():
                estado[:] = [float(audio._activo or time.monotonic() < audio._final_audible),
                             float(audio.get_pos()), audio.fotogramas,
                             audio.fotogramas_con_salida, bool(audio.error), audio.cerrado]
            if audio.error and audio.error != ultimo_error:
                errores.put(audio.error)
                ultimo_error = audio.error
    except Exception as error:
        errores.put(str(error))
        with estado.get_lock():
            estado[4] = 1
        try:
            conexion.send((False, str(error)))
        except Exception:
            pass
    finally:
        if audio is not None:
            audio.close()
        with estado.get_lock():
            estado[5] = 1
        conexion.close()


class AudioDuplexAislado:
    tasa = 16000

    def __init__(self, indice_microfono=None, directorio_registro=None, simulado=False):
        contexto = mp.get_context("spawn")
        self._conexion, remoto = contexto.Pipe()
        self._entrada = contexto.Queue(maxsize=2000)
        self._errores = contexto.Queue()
        self._estado_compartido = contexto.Array("d", 6)
        self._lock_ipc = threading.Lock()
        self._cerrado = False
        self._error = None
        self._diagnostico = {}
        self._pendiente = bytearray()
        self._pendiente_crudo = bytearray()
        self._ultimo_pcm_entregado_crudo = b""
        self._pares_residual = bytearray()
        self._pares_crudo = bytearray()
        self._generacion_lectura = None
        self._proceso = contexto.Process(target=_dueno_audio,
            args=(remoto, self._entrada, self._errores, self._estado_compartido,
                  {"indice_microfono": indice_microfono, "directorio_registro": directorio_registro},
                  simulado), name="KALIX-AudioDuplex", daemon=True)
        self._proceso.start()
        remoto.close()
        try:
            if not self._conexion.poll(15.):
                raise RuntimeError("No arrancó el proceso de audio")
            correcto, resultado = self._conexion.recv()
            if not correcto:
                raise RuntimeError(resultado)
            self._diagnostico = resultado
        except Exception:
            self.close()
            raise

    def _rpc(self, metodo, argumento=None):
        with self._lock_ipc:
            if not self._proceso.is_alive():
                raise RuntimeError(self.error or "Proceso de audio cerrado")
            self._conexion.send((metodo, argumento))
            if not self._conexion.poll(3.):
                raise RuntimeError(f"Sin respuesta del audio: {metodo}")
            correcto, resultado = self._conexion.recv()
            if not correcto:
                raise RuntimeError(resultado)
            return resultado

    @property
    def error(self):
        if self._cerrado:
            return self._error or self._diagnostico.get("error")
        try:
            self._error = self._errores.get_nowait()
        except (queue.Empty, ValueError):
            pass
        if self._estado_compartido[4] and self._error is None:
            return "Fallo del proceso de audio"
        if not self._cerrado and not self._proceso.is_alive():
            return self._error or "Proceso de audio terminó inesperadamente"
        return self._error

    @property
    def cerrado(self): return self._cerrado or bool(self._estado_compartido[5])
    @property
    def fotogramas(self):
        return int(self._diagnostico.get("fotogramas", 0) if self._cerrado else self._estado_compartido[2])
    @property
    def fotogramas_con_salida(self):
        return int(self._diagnostico.get("fotogramas_con_salida", 0) if self._cerrado else self._estado_compartido[3])

    def cargar_pcm(self, pcm): self._rpc("cargar", np.asarray(pcm, dtype=np.int16))
    def load(self, archivo):
        from herramientas.evaluar_aec_grabado import decodificar
        self.cargar_pcm(decodificar(archivo))
    def play(self): self._rpc("play")
    def stop(self): self._rpc("stop")
    def unload(self): self._rpc("unload")
    def get_busy(self):
        if self.error: raise RuntimeError(self.error)
        return bool(self._estado_compartido[0])
    def get_pos(self): return int(self._estado_compartido[1])
    def ultimo_pcm(self): return self._rpc("foto")

    def abrir_lectura(self):
        self._pendiente.clear()
        self._pendiente_crudo.clear()
        self._ultimo_pcm_entregado_crudo = b""
        self._pares_residual.clear()
        self._pares_crudo.clear()
        self._generacion_lectura = self._rpc("abrir")
    def cerrar_lectura(self):
        self._rpc("cerrar")
        self._generacion_lectura = None
    def read(self, cantidad):
        objetivo = cantidad * 2
        while len(self._pendiente) < objetivo:
            if self.cerrado or self.error:
                raise RuntimeError(self.error or "Audio cerrado")
            try:
                generacion, bloque = self._entrada.get(timeout=.5)
            except queue.Empty:
                raise RuntimeError("No llegan muestras del proceso de audio")
            if generacion == self._generacion_lectura:
                residual, crudo = bloque
                self._pendiente.extend(residual)
                self._pendiente_crudo.extend(crudo)
                self._pares_residual.extend(residual)
                self._pares_crudo.extend(crudo)
                # Mantener memoria acotada; alineación siempre por muestras.
                exceso = len(self._pares_residual) - self.tasa * 2 * 30
                if exceso > 0:
                    del self._pares_residual[:exceso]
                    del self._pares_crudo[:exceso]
        resultado = bytes(self._pendiente[:objetivo])
        if len(self._pendiente_crudo) < objetivo:
            raise RuntimeError("PCM crudo no emparejado con la lectura residual")
        self._ultimo_pcm_entregado_crudo = bytes(self._pendiente_crudo[:objetivo])
        del self._pendiente[:objetivo]
        del self._pendiente_crudo[:objetivo]
        return resultado

    def read_para_palabra_clave(self, cantidad):
        self.read(cantidad)
        return self._ultimo_pcm_entregado_crudo

    def read_pareado_para_palabra(self, cantidad):
        residual = self.read(cantidad)
        return self._ultimo_pcm_entregado_crudo, residual

    def crudo_de_captura(self, residual):
        """Solo devuelve pares inequívocos de la captura vigente."""
        if not residual or len(residual) % 2:
            return None
        inicio = self._pares_residual.find(residual)
        if inicio < 0 or inicio % 2 or self._pares_residual.find(residual, inicio + 2) >= 0:
            return None
        return bytes(self._pares_crudo[inicio:inicio + len(residual)])

    def close(self):
        if self._cerrado: return
        try:
            if self._proceso.is_alive():
                self._diagnostico = self._rpc("close")
        except Exception as error:
            self._error = str(error)
        finally:
            self._cerrado = True
            self._proceso.join(timeout=3.)
            if self._proceso.is_alive():
                self._error = self._error or "El audio requirió terminación forzada"
                self._proceso.terminate()
                self._proceso.join(timeout=2.)
            self._conexion.close()
            self._entrada.close()
            self._errores.close()

    def diagnostico(self):
        if not self._cerrado:
            self._diagnostico = self._rpc("diagnostico")
        return {**self._diagnostico, "proceso_aislado": True,
                "proceso_activo": self._proceso.is_alive(), "error": self._error or self._diagnostico.get("error"),
                "cerrado": self.cerrado}
