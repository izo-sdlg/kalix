"""Control local de Kalix mediante eventos de Windows y atajo global Ctrl+Shift+Alt+K."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from functools import cache
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep

from kalix_paths import data_root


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
    """Envoltorio de evento nativo de Windows para coordinar arranque, animación y cierre."""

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


def atajo_activo():
    return _comunicar("detener-atajo")


def comando(*argumentos, sin_consola=False):
    if getattr(sys, "frozen", False):
        return [sys.executable, *argumentos]
    ejecutable = Path(sys.executable)
    if sin_consola and sys.platform == "win32":
        pythonw = ejecutable.with_name("pythonw.exe")
        if pythonw.is_file():
            ejecutable = pythonw
    entrada = Path(__file__).resolve().with_name("kalix_arranque.py")
    return [str(ejecutable), str(entrada), *argumentos]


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


def limpiar_aplausos_legados():
    """Detiene cualquier proceso antiguo de aplausos y borra su entrada de inicio en Windows."""
    _comunicar("detener", enviar=True)
    if sys.platform != "win32":
        return
    try:
        import winreg

        clave = r"Software\Microsoft\Windows\CurrentVersion\Run"
        nombre = "Kalix_Aplausos_" + _identidad()
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, clave, access=winreg.KEY_SET_VALUE) as registro:
            try:
                winreg.DeleteValue(registro, nombre)
            except FileNotFoundError:
                pass
    except OSError:
        pass


class AccionesAtajo:
    """Alterna Kalix con un solo atajo: abre con animación o cierra con animación."""

    COOLDOWN = 1.2

    def __init__(self, reloj=monotonic):
        self.proceso = None
        self._reloj = reloj
        self._ultimo = float("-inf")

    def alternar(self):
        ahora = self._reloj()
        if ahora - self._ultimo < self.COOLDOWN:
            return "ignorado"
        self._ultimo = ahora

        if _comunicar("apagar", enviar=True):
            return "apagar"
        if self.proceso is not None and self.proceso.poll() is None:
            return "iniciando"
        self.proceso = lanzar("--mostrar")
        return "abrir"


def alternar_kalix():
    """
    Acción única para scripts o accesos directos (p. ej. Ctrl+Shift+Alt+K):
    si Kalix está abierto, lanza la animación de cierre y lo apaga por completo;
    si está cerrado, lo abre con su animación de entrada.
    """
    if sys.platform == "win32":
        with recibir("alternar-lock") as candado:
            if not candado.nuevo:
                return "ignorado"
            if _comunicar("apagar", enviar=True):
                return "apagar"
            proceso = lanzar("--mostrar")
            if isinstance(proceso, subprocess.Popen):
                limite = monotonic() + 3.0
                while monotonic() < limite:
                    if _comunicar("apagar") or proceso.poll() is not None:
                        break
                    sleep(0.05)
            return "abrir"
    if _comunicar("apagar", enviar=True):
        return "apagar"
    lanzar("--mostrar")
    return "abrir"


def configurar_atajo(activar):
    """Activa o desactiva el escuchador global en segundo plano para Ctrl+Shift+Alt+K."""
    import winreg

    limpiar_aplausos_legados()
    clave = r"Software\Microsoft\Windows\CurrentVersion\Run"
    nombre = "Kalix_Atajo_" + _identidad()
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, clave, access=winreg.KEY_SET_VALUE) as registro:
        if activar:
            winreg.SetValueEx(
                registro, nombre, 0, winreg.REG_SZ,
                subprocess.list2cmdline(comando("--atajo", sin_consola=True)),
            )
            if not atajo_activo():
                try:
                    proceso = lanzar("--atajo")
                    if isinstance(proceso, subprocess.Popen):
                        limite = monotonic() + 2.5
                        while monotonic() < limite:
                            if atajo_activo() and proceso.poll() is None:
                                break
                            codigo = proceso.poll()
                            if codigo is not None:
                                if codigo == 2:
                                    raise OSError("Ctrl+Shift+Alt+K ya está en uso por otra aplicación.")
                                raise OSError(f"El servicio de atajo terminó inesperadamente (código {codigo}).")
                            sleep(0.05)
                        else:
                            if not atajo_activo():
                                raise OSError("El servicio de atajo no respondió a tiempo.")
                except OSError:
                    try:
                        winreg.DeleteValue(registro, nombre)
                    except FileNotFoundError:
                        pass
                    raise
        else:
            try:
                winreg.DeleteValue(registro, nombre)
            except FileNotFoundError:
                pass
            _comunicar("detener-atajo", enviar=True)


def escuchar_atajo():
    """
    Escucha globalmente Ctrl+Shift+Alt+K en Windows usando RegisterHotKey nativo
    (0% CPU, sin micrófono) y alterna Kalix con sus animaciones de entrada/salida.
    """
    if sys.platform != "win32":
        return 1

    MOD_ALT = 0x0001
    MOD_CONTROL = 0x0002
    MOD_SHIFT = 0x0004
    MOD_NOREPEAT = 0x4000
    VK_K = 0x4B
    WM_HOTKEY = 0x0312
    PM_REMOVE = 0x0001
    QS_ALLINPUT = 0x04FF
    WAIT_OBJECT_0 = 0x00000000
    WAIT_FAILED = 0xFFFFFFFF
    INFINITE = 0xFFFFFFFF
    HOTKEY_ID = 1

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    user32.RegisterHotKey.restype = wintypes.BOOL
    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.UnregisterHotKey.restype = wintypes.BOOL
    user32.PeekMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT
    ]
    user32.PeekMessageW.restype = wintypes.BOOL
    user32.MsgWaitForMultipleObjects.argtypes = [
        wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE), wintypes.BOOL, wintypes.DWORD, wintypes.DWORD
    ]
    user32.MsgWaitForMultipleObjects.restype = wintypes.DWORD

    if atajo_activo():
        return 0
    registrado = bool(user32.RegisterHotKey(
        None, HOTKEY_ID, MOD_CONTROL | MOD_SHIFT | MOD_ALT | MOD_NOREPEAT, VK_K
    ))
    if not registrado:
        return 2
    try:
        with recibir("detener-atajo") as detener:
            if not detener.nuevo:
                return 0
            acciones = AccionesAtajo()
            manejadores = (wintypes.HANDLE * 1)(detener.handle)
            msg = wintypes.MSG()
            while True:
                resultado = user32.MsgWaitForMultipleObjects(
                    1, manejadores, False, INFINITE, QS_ALLINPUT
                )
                if resultado == WAIT_OBJECT_0:
                    return 0
                if resultado == WAIT_FAILED:
                    return 3
                while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                    if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                        acciones.alternar()
    finally:
        user32.UnregisterHotKey(None, HOTKEY_ID)
    return 0
