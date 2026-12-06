"""Control local de Kalix mediante secuencias de aplausos."""
from array import array
from collections import deque
from contextlib import ExitStack, contextmanager
import ctypes
from ctypes import wintypes
from functools import cache
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

from kalix_paths import data_root


class DetectorAplausos:
    """Identifica impulsos breves y espera una pausa antes de contar la serie."""

    PAUSA_SECUENCIA = .72
    PAUSA_APAGADO = .28

    def __init__(self):
        self.ruido = 120.
        self.armado = True
        self.ultimo = float("-inf")
        self.cantidad = 0
        self.pico_anterior = 0
        self.ganancia_eco = .13
        self.salida_reciente_hasta = 0.
        self.serie_con_musica = False
        self.serie_con_acento = False

    def avanzar(self, muestras, instante, *, salida=(0, 0.)):
        pico, rms = niveles(muestras)
        accion = None
        intervalo = instante - self.ultimo
        pausa = self.PAUSA_APAGADO if self.cantidad == 3 else self.PAUSA_SECUENCIA
        if self.cantidad and intervalo > pausa:
            if not self.serie_con_musica or self.serie_con_acento:
                accion = {2: "abrir", 3: "apagar"}.get(self.cantidad)
            self.cantidad = 0
            self.serie_con_musica = False
            self.serie_con_acento = False
        pico_salida, rms_salida = salida
        hay_salida = rms_salida >= 35
        if hay_salida:
            self.salida_reciente_hasta = instante + .45
        eco_pico = self.ganancia_eco * pico_salida if hay_salida else 0.
        eco_rms = self.ganancia_eco * rms_salida if hay_salida else 0.
        if rms < max(460., 2 * self.ruido, 1.6 * eco_rms):
            self.armado = True
        # Un golpe fuerte puede saturar la entrada y perder su relación pico/RMS.
        ataque_saturado = pico >= 30_000 and pico >= 4 * self.pico_anterior
        minimo, margen_ruido, margen_eco = (1150., 3.7, 2.) if hay_salida else (1500., 8., 0.)
        es_impulso = (pico >= max(minimo, margen_ruido * self.ruido, margen_eco * eco_pico)
                      and (pico >= 2.6 * rms or ataque_saturado))
        self.pico_anterior = pico
        if self.armado and intervalo >= .12 and es_impulso:
            self.armado = False
            self.ultimo = instante
            self.cantidad += 1
            # Con música, una serie puede incluir golpes suaves, pero debe
            # contener al menos un golpe bien separado del eco estimado.
            self.serie_con_musica |= instante < self.salida_reciente_hasta
            self.serie_con_acento |= pico >= max(5000., 4.2 * eco_pico)
        elif self.armado:
            self.ruido = .96 * self.ruido + .04 * rms
            if hay_salida and not ataque_saturado:
                ganancia = min(12., rms / rms_salida)
                self.ganancia_eco = .96 * self.ganancia_eco + .04 * ganancia
        return accion


def niveles(muestras):
    if not muestras:
        return 0, 0.
    return max(map(abs, muestras)), math.sqrt(sum(m * m for m in muestras) / len(muestras))


class RastroSalida:
    """Conserva niveles recientes para comparar la salida con el micrófono."""

    VENTANA = .20

    def __init__(self):
        self.bloques = deque(maxlen=96)

    def registrar(self, muestras, instante):
        pico, rms = niveles(muestras)
        self.bloques.append((instante, pico, rms))

    def recien_reproducido(self, instante):
        limite = instante - self.VENTANA
        recientes = [(pico, rms) for tiempo, pico, rms in tuple(self.bloques)
                     if limite <= tiempo <= instante]
        return max(recientes, key=lambda nivel: nivel[1], default=(0, 0.))


@contextmanager
def referencia_salida():
    rastro = RastroSalida()
    with ExitStack() as recursos:
        try:
            import pyaudiowpatch as loopback
            audio = recursos.enter_context(loopback.PyAudio())
            dispositivos = list(audio.get_loopback_device_info_generator())
        except (ImportError, OSError):
            dispositivos = []

        def recibir_salida(datos, _frames, _tiempos, _estado):
            if datos:
                rastro.registrar(array("h", datos), monotonic())
            return None, loopback.paContinue

        flujos = 0
        for equipo in dispositivos:
            tasa = round(equipo["defaultSampleRate"])
            try:
                recursos.enter_context(audio.open(
                    format=loopback.paInt16, channels=equipo["maxInputChannels"],
                    rate=tasa, frames_per_buffer=tasa // 50, input=True,
                    input_device_index=equipo["index"], stream_callback=recibir_salida,
                ))
                flujos += 1
            except OSError:
                continue
        if flujos:
            recursos.enter_context(recibir("referencia-aplausos"))
        yield rastro


@cache
def _kernel():
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    firmas = {
        "CreateEventW": ([ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
        "OpenEventW": ([wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
        "WaitForSingleObject": ([wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
        "SetEvent": ([wintypes.HANDLE], wintypes.BOOL),
        "CloseHandle": ([wintypes.HANDLE], wintypes.BOOL),
    }
    for nombre, (argumentos, resultado) in firmas.items():
        funcion = getattr(api, nombre)
        funcion.argtypes = argumentos
        funcion.restype = resultado
    return api


def _identidad():
    return sha256(str(data_root()).casefold().encode("utf-8")).hexdigest()[:24]


def _nombre_evento(canal):
    return "Local\\Kalix-" + _identidad() + "-" + canal


class EventoAplausos:
    def __init__(self, handle, nuevo):
        self.handle = handle
        self.nuevo = nuevo

    def esperar(self, milisegundos=0):
        return _kernel().WaitForSingleObject(self.handle, milisegundos) == 0


@contextmanager
def recibir(canal):
    api = _kernel()
    handle = api.CreateEventW(None, False, False, _nombre_evento(canal))
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    try:
        yield EventoAplausos(handle, error != 183)
    finally:
        api.CloseHandle(handle)


def _comunicar(canal, *, enviar=False):
    api = _kernel()
    permiso = 0x0002 if enviar else 0x00100000  # EVENT_MODIFY_STATE o SYNCHRONIZE
    handle = api.OpenEventW(permiso, False, _nombre_evento(canal))
    if not handle:
        return False
    try:
        return bool(api.SetEvent(handle)) if enviar else True
    finally:
        api.CloseHandle(handle)


def detector_activo():
    return _comunicar("detener")


def microfono_activo():
    return _comunicar("escuchando")


def comando(*argumentos):
    if getattr(sys, "frozen", False):
        return [sys.executable, *argumentos]
    entrada = Path(__file__).resolve().with_name("kalix_arranque.py")
    return [sys.executable, str(entrada), *argumentos]


def lanzar(*argumentos):
    entorno = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    if "--mostrar" in argumentos:
        entorno["KALIX_ENTRADA_APLAUSOS"] = "1"
    return subprocess.Popen(
        comando(*argumentos), cwd=data_root(),
        env=entorno,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        close_fds=True,
    )


def configurar_detector(activar):
    """Guarda el arranque del detector para la sesión de Windows del usuario."""
    import winreg

    clave = r"Software\Microsoft\Windows\CurrentVersion\Run"
    nombre = "Kalix_Aplausos_" + _identidad()
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, clave, access=winreg.KEY_SET_VALUE) as registro:
        if activar:
            winreg.SetValueEx(registro, nombre, 0, winreg.REG_SZ, subprocess.list2cmdline(comando("--aplausos")))
            if not detector_activo():
                try:
                    lanzar("--aplausos")
                except OSError:
                    winreg.DeleteValue(registro, nombre)
                    raise
        else:
            try:
                winreg.DeleteValue(registro, nombre)
            except FileNotFoundError:
                pass
            _comunicar("detener", enviar=True)


class AccionesAplausos:
    def __init__(self):
        self.proceso = None

    def aplicar(self, accion):
        if accion == "apagar":
            _comunicar("apagar", enviar=True)
        elif accion == "abrir" and not _comunicar("mostrar", enviar=True):
            if self.proceso is None or self.proceso.poll() is not None:
                self.proceso = lanzar("--mostrar")


def _microfono_elegido():
    try:
        with (data_root() / "kalix_config.json").open(encoding="utf-8-sig") as archivo:
            indice = int(json.load(archivo)["Voice"]["mic_index"])
        return indice if indice >= 0 else None
    except (OSError, KeyError, ValueError, TypeError):
        return None


def _abrir_microfono(audio, formato):
    indice = _microfono_elegido()
    if indice is not None:
        try:
            elegido = audio.get_device_info_by_index(indice)
            if elegido["maxInputChannels"] > 0:
                return _flujo(audio, formato, elegido)
        except (OSError, ValueError):
            pass
    return _flujo(audio, formato, audio.get_default_input_device_info())


def _flujo(audio, formato, dispositivo):
    tasa = round(dispositivo["defaultSampleRate"])
    bloque = tasa // 50
    flujo = audio.open(
        format=formato, channels=1, rate=tasa, input=True,
        input_device_index=dispositivo["index"], frames_per_buffer=bloque)
    return flujo, bloque, tasa


def escuchar_aplausos():
    import pyaudio

    with recibir("detener") as detener:
        if not detener.nuevo:
            return 0
        acciones = AccionesAplausos()
        while not detener.esperar():
            audio = None
            try:
                audio = pyaudio.PyAudio()
                flujo, bloque, tasa = _abrir_microfono(audio, pyaudio.paInt16)
                try:
                    detector = DetectorAplausos()
                    instante = 0.
                    with referencia_salida() as salida, recibir("escuchando"):
                        while not detener.esperar():
                            datos = flujo.read(bloque, exception_on_overflow=False)
                            instante += bloque / tasa
                            accion = detector.avanzar(
                                array("h", datos), instante,
                                salida=salida.recien_reproducido(monotonic()),
                            )
                            if accion:
                                acciones.aplicar(accion)
                        return 0
                finally:
                    flujo.close()
            except OSError:
                if detener.esperar(2000):
                    return 0
            finally:
                if audio is not None:
                    audio.terminate()
    return 0
